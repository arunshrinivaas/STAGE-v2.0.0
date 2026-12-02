"""
Migration 003: Security & Notification Isolation Remediation.
Introduces:
1. user_notification_reads table for per-user independent read receipts across both direct notifications and role broadcasts.
2. Safe backfill of verified direct recipient read states without fabricating broadcast receipts.
3. Replaces globally unique dedup_key constraint with recipient-scoped partial unique indexes:
   - idx_notifications_recipient_dedup for direct user notifications
   - idx_notifications_role_dedup for legacy role broadcasts
"""
import sqlite3

VERSION = 3
NAME = "security_and_notification_isolation"


def apply(conn: sqlite3.Connection) -> None:
    """Applies Migration 003 schema changes and indexes."""
    cursor = conn.cursor()

    # 1. Independent per-user notification read receipts table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS user_notification_reads (
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        notification_id TEXT NOT NULL REFERENCES notifications(id) ON DELETE CASCADE,
        read_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (user_id, notification_id)
    );
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_user_notif_reads_user ON user_notification_reads(user_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_user_notif_reads_notif ON user_notification_reads(notification_id);")

    # 2. Safe, non-fabricated backfill of direct notifications where recipient_id IS NOT NULL and read = 1
    cursor.execute("""
    INSERT OR IGNORE INTO user_notification_reads (user_id, notification_id, read_at)
    SELECT recipient_id, id, CURRENT_TIMESTAMP
    FROM notifications
    WHERE recipient_id IS NOT NULL AND read = 1;
    """)

    # 3. Drop global dedup_key unique index if present
    cursor.execute("DROP INDEX IF EXISTS idx_notifications_dedup_key;")

    # 4. Install recipient-scoped partial unique indexes
    cursor.execute("""
    CREATE UNIQUE INDEX IF NOT EXISTS idx_notifications_recipient_dedup
    ON notifications(recipient_id, dedup_key)
    WHERE recipient_id IS NOT NULL AND dedup_key IS NOT NULL;
    """)

    cursor.execute("""
    CREATE UNIQUE INDEX IF NOT EXISTS idx_notifications_role_dedup
    ON notifications(role, dedup_key)
    WHERE recipient_id IS NULL AND dedup_key IS NOT NULL;
    """)
