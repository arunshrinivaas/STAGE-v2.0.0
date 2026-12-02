"""
Migration 004: Booking Ownership & Cancellation Workflow Foundation.
Introduces:
1. Adds user_id, cancellation_reason, cancelled_at, refund_status, and refund_amount columns to bookings table.
2. Backfills user_id on existing bookings deterministically from digital_passes.user_id without fabricating user records.
3. Installs performance indexes on bookings(user_id) and bookings(event_id, status).
"""
import sqlite3

VERSION = 4
NAME = "booking_ownership_and_cancellation"


def apply(conn: sqlite3.Connection) -> None:
    """Applies Migration 004 schema changes, backfill, and indexes."""
    cursor = conn.cursor()

    # 1. Inspect existing columns
    cursor.execute("PRAGMA table_info(bookings);")
    existing_cols = {col[1] for col in cursor.fetchall()}

    # 2. Add missing ownership and cancellation audit columns
    if "user_id" not in existing_cols:
        cursor.execute("ALTER TABLE bookings ADD COLUMN user_id TEXT REFERENCES users(id) ON DELETE SET NULL;")
    if "cancelled_at" not in existing_cols:
        cursor.execute("ALTER TABLE bookings ADD COLUMN cancelled_at TIMESTAMP;")
    if "cancellation_reason" not in existing_cols:
        cursor.execute("ALTER TABLE bookings ADD COLUMN cancellation_reason TEXT;")
    if "refund_status" not in existing_cols:
        cursor.execute("ALTER TABLE bookings ADD COLUMN refund_status TEXT DEFAULT 'none';")
    if "refund_amount" not in existing_cols:
        cursor.execute("ALTER TABLE bookings ADD COLUMN refund_amount REAL DEFAULT 0.0;")

    # 3. Deterministic backfill from digital_passes without fabricating identities
    cursor.execute("""
    UPDATE bookings
    SET user_id = (
        SELECT dp.user_id FROM digital_passes dp
        WHERE dp.booking_id = bookings.id
        LIMIT 1
    )
    WHERE user_id IS NULL;
    """)

    # 4. Performance & scoping indexes
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_bookings_user_id ON bookings(user_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_bookings_event_status ON bookings(event_id, status);")
