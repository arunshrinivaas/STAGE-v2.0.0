"""
Migration 005: Cause Campaign Lifecycle Management & Change History Foundation.
Introduces:
1. Adds updated_at, paused_at, withdrawn_at, and status_reason columns to causes table.
2. Installs cause_change_history table for immutable, auditable tracking of cause campaign modifications and lifecycle transitions.
3. Installs indexes for cause query performance and status lookups.
"""
import sqlite3

VERSION = 5
NAME = "cause_lifecycle_and_history"


def apply(conn: sqlite3.Connection) -> None:
    """Applies Migration 005 schema changes and audit tables."""
    cursor = conn.cursor()

    # 1. Inspect existing columns in causes table
    cursor.execute("PRAGMA table_info(causes);")
    existing_cols = {col[1] for col in cursor.fetchall()}

    # 2. Add lifecycle timestamp and reason columns if missing
    if "updated_at" not in existing_cols:
        cursor.execute("ALTER TABLE causes ADD COLUMN updated_at TIMESTAMP;")
    if "paused_at" not in existing_cols:
        cursor.execute("ALTER TABLE causes ADD COLUMN paused_at TIMESTAMP;")
    if "withdrawn_at" not in existing_cols:
        cursor.execute("ALTER TABLE causes ADD COLUMN withdrawn_at TIMESTAMP;")
    if "status_reason" not in existing_cols:
        cursor.execute("ALTER TABLE causes ADD COLUMN status_reason TEXT;")

    # 3. Create cause_change_history table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS cause_change_history (
        id TEXT PRIMARY KEY,
        cause_id TEXT NOT NULL REFERENCES causes(id) ON DELETE CASCADE,
        actor_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        actor_name TEXT,
        actor_role TEXT NOT NULL,
        change_type TEXT NOT NULL CHECK(change_type IN ('status_change', 'details_update', 'created')),
        changed_fields TEXT NOT NULL,
        previous_values TEXT NOT NULL,
        new_values TEXT NOT NULL,
        reason TEXT,
        notification_refs TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 4. Performance and scoping indexes
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_cause_change_history_cause ON cause_change_history(cause_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_causes_status ON causes(status);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_causes_organizer_id ON causes(organizer_id);")
