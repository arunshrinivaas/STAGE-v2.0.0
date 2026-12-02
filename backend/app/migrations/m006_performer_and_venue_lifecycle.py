"""
Migration 006: Performer & Venue Provider Lifecycle Management Foundation.
Introduces:
1. Adds is_published, status, status_reason, status_history, updated_at columns to stage_venues table.
2. Adds withdrawn_at, withdrawal_reason columns to performance_requests table.
3. Installs performer_talent_applications table for dedicated Open Talent performer applications.
4. Installs performance indexes on stage_venues and performer_talent_applications.
"""
import sqlite3

VERSION = 6
NAME = "performer_and_venue_lifecycle"


def apply(conn: sqlite3.Connection) -> None:
    """Applies Migration 006 schema changes and tables."""
    cursor = conn.cursor()

    # 1. Update stage_venues with publishing and status tracking columns
    cursor.execute("PRAGMA table_info(stage_venues);")
    venue_cols = {col[1] for col in cursor.fetchall()}

    if "is_published" not in venue_cols:
        cursor.execute("ALTER TABLE stage_venues ADD COLUMN is_published INTEGER DEFAULT 1;")
    if "status" not in venue_cols:
        cursor.execute("ALTER TABLE stage_venues ADD COLUMN status TEXT DEFAULT 'published';")
    if "status_reason" not in venue_cols:
        cursor.execute("ALTER TABLE stage_venues ADD COLUMN status_reason TEXT;")
    if "status_history" not in venue_cols:
        cursor.execute("ALTER TABLE stage_venues ADD COLUMN status_history TEXT DEFAULT '[]';")
    if "updated_at" not in venue_cols:
        cursor.execute("ALTER TABLE stage_venues ADD COLUMN updated_at TIMESTAMP;")

    # 2. Update performance_requests with withdrawal details
    cursor.execute("PRAGMA table_info(performance_requests);")
    req_cols = {col[1] for col in cursor.fetchall()}

    if "withdrawn_at" not in req_cols:
        cursor.execute("ALTER TABLE performance_requests ADD COLUMN withdrawn_at TIMESTAMP;")
    if "withdrawal_reason" not in req_cols:
        cursor.execute("ALTER TABLE performance_requests ADD COLUMN withdrawal_reason TEXT;")

    # 3. Create performer_talent_applications table for Open Talent showcases
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS performer_talent_applications (
        id TEXT PRIMARY KEY,
        event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
        performer_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        performer_name TEXT NOT NULL,
        performer_handle TEXT,
        art_form TEXT NOT NULL,
        sample_work_url TEXT,
        statement TEXT,
        technical_requirements TEXT,
        status TEXT NOT NULL DEFAULT 'submitted' CHECK(status IN ('submitted', 'under_review', 'accepted', 'rejected', 'withdrawn')),
        status_reason TEXT,
        applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP,
        withdrawn_at TIMESTAMP,
        UNIQUE(event_id, performer_id)
    );
    """)

    # 4. Indexes
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_talent_apps_event ON performer_talent_applications(event_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_talent_apps_performer ON performer_talent_applications(performer_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_stage_venues_provider ON stage_venues(provider_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_stage_venues_published ON stage_venues(is_published, status);")
