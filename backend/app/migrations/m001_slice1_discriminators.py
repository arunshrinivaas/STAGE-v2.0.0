"""
Migration 001: Slice 1 Event Discriminators and Combinations Enforcement.
Adds event_model and ticketing_type columns to events, executes explicit backfill,
and installs combination-enforcing triggers matching the restored canonical matrix.
"""
import json
import re
import sqlite3

VERSION = 1
NAME = "slice1_discriminators"


def apply(conn: sqlite3.Connection) -> None:
    """Applies Slice 1 schema changes and triggers to the events table."""
    cursor = conn.cursor()

    # 1. Inspect table_info to safely add columns if not already present
    cursor.execute("PRAGMA table_info(events);")
    existing_cols = {col["name"] for col in cursor.fetchall()}

    # 2. Add nullable columns with domain CHECK constraints
    if "event_model" not in existing_cols:
        cursor.execute("""
        ALTER TABLE events ADD COLUMN event_model TEXT CHECK(event_model IN ('model_1_commercial', 'model_2_open_talent', 'model_3_cause_driven'));
        """)
    if "ticketing_type" not in existing_cols:
        cursor.execute("""
        ALTER TABLE events ADD COLUMN ticketing_type TEXT CHECK(ticketing_type IN ('paid_pass', 'free_rsvp', 'open_walkin'));
        """)

    # 3. Explicit deterministic backfill for existing curated events if present
    backfills = [
        ("evt-01", "model_1_commercial", "paid_pass"),
        ("evt-02", "model_1_commercial", "paid_pass"),
        ("evt-03", "model_1_commercial", "paid_pass"),
        ("evt-04", "model_2_open_talent", "free_rsvp"),
        ("evt-05", "model_3_cause_driven", "open_walkin"),
        ("evt-06", "model_1_commercial", "paid_pass"),
        ("evt-test-1795524995", "model_1_commercial", "paid_pass"),
        ("evt-test-1795525278", "model_1_commercial", "paid_pass"),
    ]
    for eid, m, t in backfills:
        cursor.execute(
            "UPDATE events SET event_model = ?, ticketing_type = ? WHERE id = ? AND (event_model IS NULL OR ticketing_type IS NULL);",
            (m, t, eid),
        )

    # Backfill any remaining unclassified events
    cursor.execute("SELECT id, description, price_label FROM events WHERE event_model IS NULL OR ticketing_type IS NULL;")
    for row in cursor.fetchall():
        eid, desc, pl = row[0], str(row[1] or ""), str(row[2] or "").lower()
        m_match = re.search(r"<!--\s*STAGE_MODEL:\s*(\{.*?\})\s*-->", desc, re.DOTALL)
        if m_match:
            try:
                data = json.loads(m_match.group(1))
                cursor.execute(
                    "UPDATE events SET event_model = ?, ticketing_type = ? WHERE id = ?;",
                    (data.get("event_model", "model_1_commercial"), data.get("ticketing_type", "paid_pass"), eid),
                )
                continue
            except Exception:
                pass
        if "free" in pl or "rsvp" in pl or "open" in pl:
            cursor.execute("UPDATE events SET event_model = 'model_2_open_talent', ticketing_type = 'free_rsvp' WHERE id = ?;", (eid,))
        else:
            cursor.execute("UPDATE events SET event_model = 'model_1_commercial', ticketing_type = 'paid_pass' WHERE id = ?;", (eid,))

    # 4. Install triggers enforcing restored canonical matrix:
    # Model 1 -> paid_pass
    # Model 2 -> free_rsvp, open_walkin
    # Model 3 -> free_rsvp, open_walkin, paid_pass
    cursor.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_events_enforce_discriminators_insert
    BEFORE INSERT ON events
    FOR EACH ROW
    BEGIN
        SELECT CASE
            WHEN NEW.event_model IS NULL OR NEW.ticketing_type IS NULL THEN
                RAISE(ABORT, 'Integrity Error: event_model and ticketing_type must both be explicitly specified (non-NULL).')
            WHEN NOT (
                (NEW.event_model = 'model_1_commercial' AND NEW.ticketing_type = 'paid_pass') OR
                (NEW.event_model = 'model_2_open_talent' AND NEW.ticketing_type IN ('free_rsvp', 'open_walkin')) OR
                (NEW.event_model = 'model_3_cause_driven' AND NEW.ticketing_type IN ('free_rsvp', 'open_walkin', 'paid_pass'))
            ) THEN
                RAISE(ABORT, 'Integrity Error: Invalid (event_model, ticketing_type) combination. Permitted: Model 1 -> paid_pass; Model 2 -> free_rsvp/open_walkin; Model 3 -> free_rsvp/open_walkin/paid_pass.')
        END;
    END;
    """)

    cursor.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_events_enforce_discriminators_update
    BEFORE UPDATE OF event_model, ticketing_type ON events
    FOR EACH ROW
    BEGIN
        SELECT CASE
            WHEN NEW.event_model IS NULL OR NEW.ticketing_type IS NULL THEN
                RAISE(ABORT, 'Integrity Error: event_model and ticketing_type cannot be set to NULL.')
            WHEN NOT (
                (NEW.event_model = 'model_1_commercial' AND NEW.ticketing_type = 'paid_pass') OR
                (NEW.event_model = 'model_2_open_talent' AND NEW.ticketing_type IN ('free_rsvp', 'open_walkin')) OR
                (NEW.event_model = 'model_3_cause_driven' AND NEW.ticketing_type IN ('free_rsvp', 'open_walkin', 'paid_pass'))
            ) THEN
                RAISE(ABORT, 'Integrity Error: Invalid (event_model, ticketing_type) combination. Permitted: Model 1 -> paid_pass; Model 2 -> free_rsvp/open_walkin; Model 3 -> free_rsvp/open_walkin/paid_pass.')
        END;
    END;
    """)
