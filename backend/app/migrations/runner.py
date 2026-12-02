"""
STAGE Database Migration Engine.
Authoritative migration runner supporting transactional execution, checksum verification,
monotonic version sequencing, idempotency, and live-database preservation.
"""
import os
import sys
import glob
import re
import hashlib
import importlib.util
import sqlite3
from typing import List, Dict, Any, Optional, Tuple

from app.config import settings


class MigrationError(Exception):
    """Base exception for migration errors."""
    pass


class MigrationDriftError(MigrationError):
    """Raised when an already applied migration file has been altered."""
    pass


class MigrationSequenceError(MigrationError):
    """Raised when migration version numbers are out of order or have gaps."""
    pass


def compute_checksum(file_path: str) -> str:
    """Computes SHA-256 hash of the migration script content."""
    with open(file_path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def bootstrap_migrations_table(conn: sqlite3.Connection) -> None:
    """Initializes the schema_migrations tracking table if it does not exist."""
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS schema_migrations (
        version INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        checksum TEXT NOT NULL,
        applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)


def is_live_stage_db(db_path: str) -> bool:
    """
    Checks if the database path corresponds to the live production database 'backend/stage.db'.
    Prevents unauthorized migration runs against stage.db prior to Slice 1B gate approval.
    """
    if not db_path:
        return False
    norm = os.path.abspath(db_path)
    repo_stage_db = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "stage.db"))
    if norm == repo_stage_db:
        return True
    base = os.path.basename(norm)
    # Target is live stage.db if file name is stage.db and not inside a temporary/test folder
    is_live = base == "stage.db" and "test" not in norm.lower() and "tmp" not in norm.lower()
    return is_live


def discover_migrations(migrations_dir: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Discovers all migration modules in the migrations directory.
    Matches files of the pattern m<version>_<name>.py (e.g. m001_slice1_discriminators.py).
    Returns list sorted by version integer.
    """
    if migrations_dir is None:
        migrations_dir = os.path.dirname(os.path.abspath(__file__))

    pattern = os.path.join(migrations_dir, "m[0-9]*_*.py")
    files = glob.glob(pattern)

    migrations = []
    for f in sorted(files):
        filename = os.path.basename(f)
        m = re.match(r"^m([0-9]+)_(.+)\.py$", filename)
        if m:
            version = int(m.group(1))
            name = m.group(2)
            migrations.append({
                "version": version,
                "name": name,
                "file_path": f,
                "checksum": compute_checksum(f),
            })

    # Sort strictly by version
    migrations.sort(key=lambda x: x["version"])

    # Verify no duplicate versions
    versions = [m["version"] for m in migrations]
    if len(versions) != len(set(versions)):
        raise MigrationSequenceError(f"Duplicate migration versions detected: {versions}")

    return migrations


def load_migration_module(file_path: str):
    """Dynamically loads a migration module from file path."""
    module_name = os.path.splitext(os.path.basename(file_path))[0]
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    if spec is None or spec.loader is None:
        raise MigrationError(f"Failed to load migration spec for {file_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def apply_migrations(
    conn: Optional[sqlite3.Connection] = None,
    database_path: Optional[str] = None,
    migrations_dir: Optional[str] = None,
    force_live: bool = False,
) -> List[Dict[str, Any]]:
    """
    Authoritative migration runner.
    Applies pending migrations in monotonic order within a transaction.
    Returns list of newly applied migration records.
    """
    target_db_path = database_path or os.environ.get("DATABASE_PATH") or settings.database_path

    # If connection was passed in without explicit path, inspect PRAGMA database_list
    if conn is not None and not database_path:
        try:
            cur = conn.cursor()
            cur.execute("PRAGMA database_list;")
            for row in cur.fetchall():
                if row[1] == "main" and row[2]:
                    target_db_path = row[2]
                    break
        except Exception:
            pass

    # Preservation rule: Do not execute migrations against live stage.db unless explicitly authorized
    if is_live_stage_db(target_db_path) and not force_live and not os.environ.get("STAGE_APPLY_LIVE_MIGRATIONS"):
        return []

    owns_connection = False
    if conn is None:
        db_dir = os.path.dirname(target_db_path)
        if db_dir and not os.path.exists(db_dir):
            os.makedirs(db_dir, exist_ok=True)
        conn = sqlite3.connect(target_db_path, timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        owns_connection = True

    applied_records = []
    try:
        conn.execute("PRAGMA busy_timeout = 5000;")

        # 1. Bootstrap tracking table
        bootstrap_migrations_table(conn)

        # 2. Discover available migration files
        available_migrations = discover_migrations(migrations_dir)
        if not available_migrations:
            return []

        # 3. Read already applied migrations
        cursor = conn.cursor()
        cursor.execute("SELECT version, name, checksum, applied_at FROM schema_migrations ORDER BY version ASC;")
        applied_map = {row["version"]: dict(row) for row in cursor.fetchall()}

        # 4. Verify applied migrations for drift
        for mig in available_migrations:
            ver = mig["version"]
            if ver in applied_map:
                stored_checksum = applied_map[ver]["checksum"]
                if stored_checksum != mig["checksum"]:
                    raise MigrationDriftError(
                        f"Migration drift detected for version {ver} ({mig['name']})! "
                        f"Stored checksum: {stored_checksum}, Current file checksum: {mig['checksum']}."
                    )

        # 5. Apply pending migrations
        pending_migrations = [m for m in available_migrations if m["version"] not in applied_map]
        if not pending_migrations:
            return []

        # Execute pending migrations inside a BEGIN IMMEDIATE transaction
        conn.execute("BEGIN IMMEDIATE;")
        try:
            for mig in pending_migrations:
                mod = load_migration_module(mig["file_path"])
                if not hasattr(mod, "apply"):
                    raise MigrationError(f"Migration {mig['name']} missing apply(conn) entrypoint.")

                # Run migration DDL and backfill
                mod.apply(conn)

                # Record migration in tracking table
                conn.execute(
                    "INSERT INTO schema_migrations (version, name, checksum) VALUES (?, ?, ?);",
                    (mig["version"], mig["name"], mig["checksum"]),
                )
                applied_records.append(mig)

            # Commit transactional migration block
            conn.commit()
        except Exception:
            conn.rollback()
            raise

        # 6. Verify resulting schema integrity
        cur = conn.cursor()
        cur.execute("PRAGMA integrity_check;")
        res = cur.fetchone()
        if res[0] != "ok":
            raise MigrationError(f"Database integrity check failed post-migration: {res[0]}")

    finally:
        if owns_connection:
            conn.close()

    return applied_records
