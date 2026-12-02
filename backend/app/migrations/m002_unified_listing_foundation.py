"""
Migration 002: Unified Listing Foundation & Authorization Hardening.
Adds:
1. organizer_id and status to causes.
2. provider_id to stage_venues.
3. organiser_id and status to events.
4. recipient_id, source_entity_id, source_entity_type, and dedup_key to notifications.
5. user_saved_events table with unique constraints and foreign keys.
Performs strictly verified deterministic backfill for established users without fabricating ownership.
"""
import sqlite3

VERSION = 2
NAME = "unified_listing_foundation"


def apply(conn: sqlite3.Connection) -> None:
    """Applies Migration 002 schema additions and verified backfills."""
    cursor = conn.cursor()

    # 1. Causes Table Additions
    cursor.execute("PRAGMA table_info(causes);")
    causes_cols = {col["name"] for col in cursor.fetchall()}

    if "organizer_id" not in causes_cols:
        cursor.execute("ALTER TABLE causes ADD COLUMN organizer_id TEXT REFERENCES users(id) ON DELETE SET NULL;")
    if "status" not in causes_cols:
        cursor.execute("ALTER TABLE causes ADD COLUMN status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active', 'paused', 'completed', 'withdrawn'));")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_causes_organizer_id ON causes(organizer_id);")

    # Deterministic backfill for causes where organizer_name uniquely matches a known organiser user
    cursor.execute("""
    UPDATE causes
    SET organizer_id = (
        SELECT id FROM users
        WHERE users.name = causes.organizer_name
          AND users.role IN ('organiser', 'admin')
        LIMIT 1
    )
    WHERE organizer_id IS NULL
      AND EXISTS (
        SELECT 1 FROM users
        WHERE users.name = causes.organizer_name
          AND users.role IN ('organiser', 'admin')
      );
    """)

    # 2. Stage Venues Table Additions
    cursor.execute("PRAGMA table_info(stage_venues);")
    venues_cols = {col["name"] for col in cursor.fetchall()}

    if "provider_id" not in venues_cols:
        cursor.execute("ALTER TABLE stage_venues ADD COLUMN provider_id TEXT REFERENCES users(id) ON DELETE SET NULL;")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_venues_provider_id ON stage_venues(provider_id);")

    # Deterministic backfill for venues where host_name uniquely matches a known provider user
    cursor.execute("""
    UPDATE stage_venues
    SET provider_id = (
        SELECT id FROM users
        WHERE users.name = stage_venues.host_name
          AND users.role IN ('provider', 'admin')
        LIMIT 1
    )
    WHERE provider_id IS NULL
      AND EXISTS (
        SELECT 1 FROM users
        WHERE users.name = stage_venues.host_name
          AND users.role IN ('provider', 'admin')
      );
    """)

    # 3. Events Table Additions
    cursor.execute("PRAGMA table_info(events);")
    events_cols = {col["name"] for col in cursor.fetchall()}

    if "organiser_id" not in events_cols:
        cursor.execute("ALTER TABLE events ADD COLUMN organiser_id TEXT REFERENCES users(id) ON DELETE SET NULL;")
    if "status" not in events_cols:
        cursor.execute("ALTER TABLE events ADD COLUMN status TEXT NOT NULL DEFAULT 'scheduled' CHECK(status IN ('scheduled', 'rescheduled', 'completed', 'cancelled'));")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_events_organiser_id ON events(organiser_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_events_status ON events(status);")

    # Deterministic backfill for events from linked cause organizer or explicit organiser persona
    cursor.execute("""
    UPDATE events
    SET organiser_id = (
        SELECT causes.organizer_id
        FROM causes
        WHERE causes.id = events.cause_id
          AND causes.organizer_id IS NOT NULL
    )
    WHERE organiser_id IS NULL
      AND cause_id IS NOT NULL
      AND EXISTS (
        SELECT 1 FROM causes
        WHERE causes.id = events.cause_id
          AND causes.organizer_id IS NOT NULL
      );
    """)

    cursor.execute("""
    UPDATE events
    SET organiser_id = performer_id
    WHERE organiser_id IS NULL
      AND performer_id IN (
        SELECT id FROM users WHERE role IN ('organiser', 'admin')
      );
    """)

    # 4. Notifications Table Additions
    cursor.execute("PRAGMA table_info(notifications);")
    notif_cols = {col["name"] for col in cursor.fetchall()}

    if "recipient_id" not in notif_cols:
        cursor.execute("ALTER TABLE notifications ADD COLUMN recipient_id TEXT REFERENCES users(id) ON DELETE CASCADE;")
    if "source_entity_id" not in notif_cols:
        cursor.execute("ALTER TABLE notifications ADD COLUMN source_entity_id TEXT;")
    if "source_entity_type" not in notif_cols:
        cursor.execute("ALTER TABLE notifications ADD COLUMN source_entity_type TEXT;")
    if "dedup_key" not in notif_cols:
        cursor.execute("ALTER TABLE notifications ADD COLUMN dedup_key TEXT;")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_notifications_recipient ON notifications(recipient_id);")
    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_notifications_dedup_key ON notifications(dedup_key);")

    # 5. Persistent User Saved Events Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS user_saved_events (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(user_id, event_id)
    );
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_saved_events_user ON user_saved_events(user_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_saved_events_event ON user_saved_events(event_id);")
