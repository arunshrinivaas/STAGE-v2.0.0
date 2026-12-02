"""
Migration 008: Kafka Consumer Observability, Failure Dead-Letter Queue & Analytics Idempotency.
Introduces:
1. consumer_dead_letter_events table for tracking:
   - unknown_event_type
   - invalid_payload
   - missing_entity
   - recipient_resolution_failure
   - processing_exception
   - repeated delivery attempts
2. Unique index on consumer_dead_letter_events(consumer_group, event_id, failure_category) to track attempt counts cleanly.
3. Unique index on event_analytics(event_id) to guarantee analytics ingestion idempotency across restarts.
4. Operational tracking fields: status, resolved_by, resolved_at, resolution_note.
"""
import sqlite3

VERSION = 8
NAME = "consumer_observability_and_analytics"


def apply(conn: sqlite3.Connection) -> None:
    """Applies Migration 008 schema changes and indexes."""
    cursor = conn.cursor()

    # 1. Create consumer_dead_letter_events table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS consumer_dead_letter_events (
        id TEXT PRIMARY KEY,
        consumer_group TEXT NOT NULL,
        event_id TEXT NOT NULL,
        event_type TEXT,
        aggregate_type TEXT,
        aggregate_id TEXT,
        failure_category TEXT NOT NULL,
        error_message TEXT NOT NULL,
        payload TEXT,
        attempts INTEGER DEFAULT 1,
        first_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        last_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        status TEXT NOT NULL DEFAULT 'unresolved',
        resolved_by TEXT,
        resolved_at TIMESTAMP,
        resolution_note TEXT
    );
    """)

    # 2. Indexes for consumer_dead_letter_events
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_consumer_dlq_group ON consumer_dead_letter_events(consumer_group);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_consumer_dlq_category ON consumer_dead_letter_events(failure_category);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_consumer_dlq_status ON consumer_dead_letter_events(status);")
    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_consumer_dlq_event ON consumer_dead_letter_events(consumer_group, event_id, failure_category);")

    # 3. Analytics table idempotency index
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS event_analytics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_id TEXT NOT NULL,
        event_type TEXT NOT NULL,
        aggregate_type TEXT NOT NULL,
        aggregate_id TEXT NOT NULL,
        payload TEXT NOT NULL,
        recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)
    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_event_analytics_event_id ON event_analytics(event_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_analytics_event_type ON event_analytics(event_type);")
