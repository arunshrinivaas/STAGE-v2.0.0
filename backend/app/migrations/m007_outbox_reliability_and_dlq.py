"""
Migration 007: Transactional Outbox Reliability, Multi-Worker Claiming & Dead-Letter Queue.
Introduces:
1. Adds status, claimed_by, claimed_at, claim_expires_at, first_failed_at, last_failed_at, dead_lettered_at to event_outbox.
2. Backfills status for existing records:
   - 'published' if published_at IS NOT NULL
   - 'dead_letter' if published_at IS NULL and attempts >= 10
   - 'pending' otherwise
3. Creates outbox_redrive_history table for administrative audit tracking.
4. Installs performance indexes on status, claim_expires_at, and aggregate_id.
"""
import sqlite3

VERSION = 7
NAME = "outbox_reliability_and_dlq"


def apply(conn: sqlite3.Connection) -> None:
    """Applies Migration 007 schema changes and tables."""
    cursor = conn.cursor()

    # 1. Update event_outbox columns
    cursor.execute("PRAGMA table_info(event_outbox);")
    outbox_cols = {col[1] for col in cursor.fetchall()}

    if "status" not in outbox_cols:
        cursor.execute("ALTER TABLE event_outbox ADD COLUMN status TEXT DEFAULT 'pending';")
    if "claimed_by" not in outbox_cols:
        cursor.execute("ALTER TABLE event_outbox ADD COLUMN claimed_by TEXT;")
    if "claimed_at" not in outbox_cols:
        cursor.execute("ALTER TABLE event_outbox ADD COLUMN claimed_at TIMESTAMP;")
    if "claim_expires_at" not in outbox_cols:
        cursor.execute("ALTER TABLE event_outbox ADD COLUMN claim_expires_at TIMESTAMP;")
    if "first_failed_at" not in outbox_cols:
        cursor.execute("ALTER TABLE event_outbox ADD COLUMN first_failed_at TIMESTAMP;")
    if "last_failed_at" not in outbox_cols:
        cursor.execute("ALTER TABLE event_outbox ADD COLUMN last_failed_at TIMESTAMP;")
    if "dead_lettered_at" not in outbox_cols:
        cursor.execute("ALTER TABLE event_outbox ADD COLUMN dead_lettered_at TIMESTAMP;")

    # 2. Backfill existing records
    cursor.execute("""
    UPDATE event_outbox
    SET status = CASE
        WHEN published_at IS NOT NULL THEN 'published'
        WHEN published_at IS NULL AND attempts >= 10 THEN 'dead_letter'
        ELSE 'pending'
    END
    WHERE status IS NULL OR status = 'pending';
    """)

    cursor.execute("""
    UPDATE event_outbox
    SET dead_lettered_at = CURRENT_TIMESTAMP
    WHERE status = 'dead_letter' AND dead_lettered_at IS NULL;
    """)

    # 3. Create outbox_redrive_history table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS outbox_redrive_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_id TEXT NOT NULL REFERENCES event_outbox(event_id) ON DELETE CASCADE,
        redriven_by TEXT NOT NULL,
        redriven_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        previous_attempts INTEGER DEFAULT 0,
        previous_last_error TEXT,
        reason TEXT
    );
    """)

    # 4. Performance indexes
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_outbox_status_claim ON event_outbox(status, claim_expires_at, attempts);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_outbox_aggregate ON event_outbox(aggregate_id, created_at);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_redrive_event ON outbox_redrive_history(event_id);")
