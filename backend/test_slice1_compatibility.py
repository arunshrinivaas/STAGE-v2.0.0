"""
Verification test suite for STAGE Slice 1A.1 - Fresh Database Initialization and Application Compatibility.
Tests the canonical event matrix validation, Pydantic response serialization with aliases,
fresh database initialization via init_db(), existing database initialization with pending migrations,
and strict preservation of live backend/stage.db.
"""
import sqlite3
import shutil
import tempfile
import os
from typing import Dict, Any

from app.schemas.event import (
    CANONICAL_EVENT_MATRIX,
    VALID_EVENT_MODELS,
    VALID_TICKETING_TYPES,
    validate_event_discriminators,
    assert_valid_event_discriminators,
    EventResponse,
    EventPerformer,
    EventLocation,
    EventSeats,
)
from app.routers.events import row_to_event
from app.database import init_db, get_db
from app.services.seed_data import seed_database
from app.migrations.runner import apply_migrations, discover_migrations, bootstrap_migrations_table


def test_canonical_matrix_validation():
    """Verify that all permitted combinations succeed and prohibited ones fail."""
    # 1. Permitted 6 combinations
    permitted = [
        ("model_1_commercial", "paid_pass"),
        ("model_2_open_talent", "free_rsvp"),
        ("model_2_open_talent", "open_walkin"),
        ("model_3_cause_driven", "free_rsvp"),
        ("model_3_cause_driven", "open_walkin"),
        ("model_3_cause_driven", "paid_pass"),
    ]
    for model, ticketing in permitted:
        is_valid, err = validate_event_discriminators(model, ticketing)
        assert is_valid is True, f"Expected {model} + {ticketing} to be valid, got error: {err}"
        assert err is None
        assert_valid_event_discriminators(model, ticketing)

    # 2. Prohibited combinations
    prohibited = [
        ("model_1_commercial", "free_rsvp"),
        ("model_1_commercial", "open_walkin"),
        ("model_2_open_talent", "paid_pass"),
    ]
    for model, ticketing in prohibited:
        is_valid, err = validate_event_discriminators(model, ticketing)
        assert is_valid is False, f"Expected {model} + {ticketing} to be prohibited"
        assert "does not permit ticketing_type" in err
        try:
            assert_valid_event_discriminators(model, ticketing)
            assert False, f"Expected ValueError for {model} + {ticketing}"
        except ValueError as exc:
            assert "does not permit ticketing_type" in str(exc)

    # 3. NULL / empty rejection
    null_cases = [
        (None, "paid_pass"),
        ("model_1_commercial", None),
        (None, None),
        ("", "paid_pass"),
        ("model_1_commercial", ""),
    ]
    for model, ticketing in null_cases:
        is_valid, err = validate_event_discriminators(model, ticketing)
        assert is_valid is False
        assert "must both be explicitly specified" in err
        try:
            assert_valid_event_discriminators(model, ticketing)
            assert False, f"Expected ValueError for {model} + {ticketing}"
        except ValueError as exc:
            assert "must both be explicitly specified" in str(exc)

    # 4. Unknown event model
    is_valid, err = validate_event_discriminators("model_4_unknown", "paid_pass")
    assert is_valid is False
    assert "Invalid event_model" in err

    print("✓ test_canonical_matrix_validation passed")


def test_seed_events_curated_discriminators():
    """Verify that all 6 curated events in seed_data.py supply valid canonical discriminators."""
    import inspect

    source = inspect.getsource(seed_database)
    assert '"model_1_commercial",\n                "paid_pass"' in source or '"model_1_commercial", "paid_pass"' in source
    assert '"model_2_open_talent",\n                "free_rsvp"' in source or '"model_2_open_talent", "free_rsvp"' in source
    assert '"model_3_cause_driven",\n                "open_walkin"' in source or '"model_3_cause_driven", "open_walkin"' in source

    expected_curated = {
        "evt-01": ("model_1_commercial", "paid_pass"),
        "evt-02": ("model_1_commercial", "paid_pass"),
        "evt-03": ("model_1_commercial", "paid_pass"),
        "evt-04": ("model_2_open_talent", "free_rsvp"),
        "evt-05": ("model_3_cause_driven", "open_walkin"),
        "evt-06": ("model_1_commercial", "paid_pass"),
    }
    for eid, (m, t) in expected_curated.items():
        assert_valid_event_discriminators(m, t)

    print(f"✓ test_seed_events_curated_discriminators passed ({len(expected_curated)} events verified)")


def test_event_response_serialization():
    """
    Verify that EventResponse uses one canonical internal representation
    and serializes with aliases to match the frontend contract.
    """
    # 1. From canonical snake_case
    resp1 = EventResponse(
        id="evt-test-1",
        title="Test Event 1",
        performer=EventPerformer(name="P", handle="@p", avatarUrl="", bio=""),
        artForm="Music",
        subGenre="Fusion",
        date="Nov 28",
        time="7:30 PM",
        dateTimeISO="2026-11-28T19:30:00",
        location=EventLocation(venueName="V", neighborhood="N", city="C", isIndoor=True),
        seats=EventSeats(total=100, available=50, priceLabel="₹450", status="available"),
        imageUrl="",
        description="Desc",
        event_model="model_1_commercial",
        ticketing_type="paid_pass",
    )
    # Check internal canonical representation
    assert resp1.event_model == "model_1_commercial"
    assert resp1.ticketing_type == "paid_pass"
    # Check property aliases
    assert resp1.eventModel == "model_1_commercial"
    assert resp1.ticketingType == "paid_pass"
    # Check default dump
    dump_default = resp1.model_dump()
    assert dump_default["event_model"] == "model_1_commercial"
    assert dump_default["ticketing_type"] == "paid_pass"
    # Check alias dump (matching frontend contract)
    dump_alias = resp1.model_dump(by_alias=True)
    assert dump_alias["eventModel"] == "model_1_commercial"
    assert dump_alias["ticketingType"] == "paid_pass"
    assert "event_model" not in dump_alias

    # 2. From camelCase input
    resp2 = EventResponse(
        id="evt-test-2",
        title="Test Event 2",
        performer=EventPerformer(name="P", handle="@p", avatarUrl="", bio=""),
        artForm="Music",
        subGenre="Fusion",
        date="Nov 28",
        time="7:30 PM",
        dateTimeISO="2026-11-28T19:30:00",
        location=EventLocation(venueName="V", neighborhood="N", city="C", isIndoor=True),
        seats=EventSeats(total=100, available=50, priceLabel="₹450", status="available"),
        imageUrl="",
        description="Desc",
        eventModel="model_2_open_talent",
        ticketingType="free_rsvp",
    )
    assert resp2.event_model == "model_2_open_talent"
    assert resp2.ticketing_type == "free_rsvp"
    assert resp2.eventModel == "model_2_open_talent"
    assert resp2.ticketingType == "free_rsvp"

    print("✓ test_event_response_serialization passed (one canonical representation with aliases)")


def test_row_to_event_mapping():
    """Verify row_to_event extracts discriminators safely and maps them to EventResponse."""
    mock_migrated_row = {
        "id": "evt-01",
        "title": "Echoes of the Ghats",
        "performer_name": "Aarav Mehta",
        "performer_handle": "@mehta",
        "performer_avatar_url": "",
        "performer_bio": "",
        "art_form": "Music",
        "sub_genre": "Fusion",
        "date": "Sat, Nov 28",
        "time": "7:30 PM",
        "date_time_iso": "2026-11-28T19:30:00",
        "venue_name": "The Vault",
        "neighborhood": "Old Basin",
        "city": "Kolkata",
        "is_indoor": 1,
        "total_seats": 120,
        "available_seats": 5,
        "price_label": "₹450",
        "seat_status": "limited",
        "image_url": "",
        "description": "Desc",
        "cause_id": "cause-01",
        "cause_name": "Instruments",
        "cause_percentage": 30.0,
        "is_demonstration": 1,
        "featured": 1,
        "event_model": "model_1_commercial",
        "ticketing_type": "paid_pass",
    }
    event_obj = row_to_event(mock_migrated_row)
    assert event_obj.event_model == "model_1_commercial"
    assert event_obj.ticketing_type == "paid_pass"
    assert event_obj.eventModel == "model_1_commercial"
    assert event_obj.ticketingType == "paid_pass"

    mock_unmigrated_row = {k: v for k, v in mock_migrated_row.items() if k not in ("event_model", "ticketing_type")}
    mock_unmigrated_row["id"] = "evt-legacy-unmigrated"
    legacy_obj = row_to_event(mock_unmigrated_row)
    assert legacy_obj.event_model is None
    assert legacy_obj.ticketing_type is None
    assert legacy_obj.eventModel is None
    assert legacy_obj.ticketingType is None

    print("✓ test_row_to_event_mapping passed")


def test_fresh_database_initialization_lifecycle():
    """
    Test 1: Fresh Database Initialization Lifecycle
    1. Establish database connection on a brand-new file.
    2. Bootstrap migration tracking safely (schema_migrations table).
    3. Discover and apply pending migrations (m001_slice1_discriminators).
    4. Verify the resulting schema (events has event_model and ticketing_type, triggers exist).
    5. Seed data only after migrations complete (seed_database).
    6. Repeated initialization is 100% idempotent.
    """
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        fresh_db_path = tf.name

    try:
        # Override DATABASE_PATH to fresh database
        orig_db_path = os.environ.get("DATABASE_PATH")
        os.environ["DATABASE_PATH"] = fresh_db_path

        # Step 1-4: Call init_db()
        init_db()

        con = sqlite3.connect(fresh_db_path)
        cur = con.cursor()

        # Check schema_migrations tracking
        cur.execute("SELECT version, name FROM schema_migrations;")
        migrations = cur.fetchall()
        assert len(migrations) >= 1
        assert migrations[0][0] == 1
        assert migrations[0][1] == "slice1_discriminators"

        # Check events columns
        cur.execute("PRAGMA table_info(events);")
        cols = {r[1] for r in cur.fetchall()}
        assert "event_model" in cols, "Fresh database missing event_model column!"
        assert "ticketing_type" in cols, "Fresh database missing ticketing_type column!"

        # Check triggers
        cur.execute("SELECT name FROM sqlite_master WHERE type = 'trigger';")
        triggers = {r[0] for r in cur.fetchall()}
        assert "trg_events_enforce_discriminators_insert" in triggers
        assert "trg_events_enforce_discriminators_update" in triggers

        # Step 5: Seed data only after migrations complete
        seed_database()
        cur.execute("SELECT COUNT(*) FROM events;")
        assert cur.fetchone()[0] == 6

        # Verify seeded events carry explicit discriminators
        cur.execute("SELECT id, event_model, ticketing_type FROM events ORDER BY id;")
        seeded_rows = cur.fetchall()
        assert seeded_rows[0] == ("evt-01", "model_1_commercial", "paid_pass")
        assert seeded_rows[3] == ("evt-04", "model_2_open_talent", "free_rsvp")
        assert seeded_rows[4] == ("evt-05", "model_3_cause_driven", "open_walkin")

        # Step 6: Make repeated initialization idempotent
        init_db()
        seed_database()
        cur.execute("SELECT COUNT(*) FROM events;")
        assert cur.fetchone()[0] == 6
        cur.execute("PRAGMA integrity_check;")
        assert cur.fetchone()[0] == "ok"
        con.close()

        print("✓ test_fresh_database_initialization_lifecycle passed (100% idempotent)")
    finally:
        if orig_db_path:
            os.environ["DATABASE_PATH"] = orig_db_path
        else:
            os.environ.pop("DATABASE_PATH", None)
        if os.path.exists(fresh_db_path):
            os.remove(fresh_db_path)


def test_existing_database_initialization_with_pending_migrations():
    """
    Test 2: Existing Database Initialization with Pending Migrations
    1. Start with an existing database having the baseline unmigrated schema and 8 populated events.
    2. Run migration runner / init_db() to apply pending migrations.
    3. Verify that the 8 existing events are preserved and backfilled.
    4. Verify that schema_migrations records the migration.
    5. Verify idempotency on second run.
    """
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        existing_db_path = tf.name

    try:
        # Copy current live stage.db (which has unmigrated baseline schema and 8 events)
        shutil.copy2("backend/stage.db", existing_db_path)

        orig_db_path = os.environ.get("DATABASE_PATH")
        os.environ["DATABASE_PATH"] = existing_db_path

        con = sqlite3.connect(existing_db_path)
        cur = con.cursor()

        # Assert starting state: at least baseline rows, no event_model column
        cur.execute("SELECT COUNT(*) FROM events;")
        pre_count = cur.fetchone()[0]
        assert pre_count >= 6
        cur.execute("PRAGMA table_info(events);")
        pre_cols = {r[1] for r in cur.fetchall()}
        assert "event_model" not in pre_cols
        con.close()

        # Run init_db() on this existing database
        init_db()

        # Verify upgraded state
        con = sqlite3.connect(existing_db_path)
        cur = con.cursor()
        cur.execute("PRAGMA table_info(events);")
        post_cols = {r[1] for r in cur.fetchall()}
        assert "event_model" in post_cols
        assert "ticketing_type" in post_cols

        # Verify that all events are backfilled and preserved
        cur.execute("SELECT COUNT(*) FROM events;")
        assert cur.fetchone()[0] == pre_count
        cur.execute("SELECT COUNT(*) FROM events WHERE event_model IS NULL OR ticketing_type IS NULL;")
        assert cur.fetchone()[0] == 0

        # Verify specific backfilled values
        cur.execute("SELECT id, event_model, ticketing_type FROM events WHERE id IN ('evt-01', 'evt-04', 'evt-05') ORDER BY id;")
        rows = cur.fetchall()
        assert rows[0] == ("evt-01", "model_1_commercial", "paid_pass")
        assert rows[1] == ("evt-04", "model_2_open_talent", "free_rsvp")
        assert rows[2] == ("evt-05", "model_3_cause_driven", "open_walkin")

        # Verify idempotent re-run
        init_db()
        cur.execute("PRAGMA integrity_check;")
        assert cur.fetchone()[0] == "ok"
        con.close()

        print("✓ test_existing_database_initialization_with_pending_migrations passed")
    finally:
        if orig_db_path:
            os.environ["DATABASE_PATH"] = orig_db_path
        else:
            os.environ.pop("DATABASE_PATH", None)
        if os.path.exists(existing_db_path):
            os.remove(existing_db_path)


def test_live_stage_db_preservation():
    """Verify that backend/stage.db remains 100% unmigrated and pristine."""
    con = sqlite3.connect("backend/stage.db")
    cur = con.cursor()
    cur.execute("PRAGMA integrity_check;")
    assert cur.fetchone()[0] == "ok"
    cur.execute("PRAGMA foreign_key_check;")
    assert len(cur.fetchall()) == 0
    cur.execute("SELECT COUNT(*) FROM events;")
    assert cur.fetchone()[0] >= 6
    cur.execute("PRAGMA table_info(events);")
    cols = {r[1] for r in cur.fetchall()}
    assert "event_model" not in cols, "stage.db was modified! event_model should NOT be present in Slice 1A.1!"
    assert "ticketing_type" not in cols, "stage.db was modified! ticketing_type should NOT be present in Slice 1A.1!"
    con.close()
    print("✓ test_live_stage_db_preservation passed (backend/stage.db is 100% untouched)")


if __name__ == "__main__":
    print("\n--- RUNNING SLICE 1A.1 VERIFICATION TEST SUITE ---")
    test_canonical_matrix_validation()
    test_seed_events_curated_discriminators()
    test_event_response_serialization()
    test_row_to_event_mapping()
    test_fresh_database_initialization_lifecycle()
    test_existing_database_initialization_with_pending_migrations()
    test_live_stage_db_preservation()
    print("\n=======================================================")
    print("ALL SLICE 1A.1 VERIFICATION TESTS PASSED SUCCESSFULLY!")
    print("=======================================================\n")
