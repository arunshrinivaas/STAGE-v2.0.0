"""STAGE Platform — Phase 1 Database Foundation & Authorization Hardening Test Suite.
Verifies:
1. Monotonic schema migrations (Version 1 and Version 2) on isolated temporary databases.
2. Verified deterministic cause and venue ownership backfill without fabricating ownership.
3. Strict server-side ownership authorization for events and venues (no hardcoded fallbacks).
4. Persistent user saved events API with foreign key and uniqueness integrity.
5. Targeted recipient notifications with legacy broadcast compatibility and independent read state.
"""
import os
import sys
import uuid
import tempfile
import sqlite3
from fastapi.testclient import TestClient

# Ensure backend directory is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__))))

def setup_isolated_test_db():
    temp_dir = tempfile.mkdtemp()
    test_db_path = os.path.join(temp_dir, f"test_phase1_{uuid.uuid4().hex[:8]}.db")
    os.environ["DATABASE_PATH"] = test_db_path
    os.environ["KAFKA_ENABLED"] = "false"

    from app.database import init_db
    from app.services.seed_data import seed_database
    from app.migrations.runner import apply_migrations

    # 1. Initialize schema
    init_db(apply_migrations_flag=False)

    # 2. Seed baseline data (simulating pre-migration database)
    seed_database()

    # 3. Apply migrations 001 and 002
    applied = apply_migrations(database_path=test_db_path, force_live=True)

    return test_db_path, applied

def test_migration_execution_and_integrity():
    test_db_path, applied = setup_isolated_test_db()
    conn = sqlite3.connect(test_db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Check migration records
    cur.execute("SELECT version, name, checksum FROM schema_migrations ORDER BY version ASC;")
    migs = cur.fetchall()
    assert len(migs) >= 2, f"Expected at least 2 migrations applied, found {len(migs)}"
    assert migs[0]["version"] == 1
    assert migs[0]["name"] == "slice1_discriminators"
    assert migs[1]["version"] == 2
    assert migs[1]["name"] == "unified_listing_foundation"

    # Verify PRAGMA integrity check
    cur.execute("PRAGMA integrity_check;")
    res = cur.fetchone()[0]
    assert res == "ok", f"Integrity check failed: {res}"

    # Verify causes columns
    cur.execute("PRAGMA table_info(causes);")
    causes_cols = {col["name"] for col in cur.fetchall()}
    assert "organizer_id" in causes_cols
    assert "status" in causes_cols

    # Verify venues columns
    cur.execute("PRAGMA table_info(stage_venues);")
    venues_cols = {col["name"] for col in cur.fetchall()}
    assert "provider_id" in venues_cols

    # Verify events columns
    cur.execute("PRAGMA table_info(events);")
    events_cols = {col["name"] for col in cur.fetchall()}
    assert "organiser_id" in events_cols
    assert "status" in events_cols

    # Verify notifications columns
    cur.execute("PRAGMA table_info(notifications);")
    notif_cols = {col["name"] for col in cur.fetchall()}
    assert "recipient_id" in notif_cols
    assert "source_entity_id" in notif_cols
    assert "dedup_key" in notif_cols

    # Verify user_saved_events table exists
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='user_saved_events';")
    assert cur.fetchone() is not None, "user_saved_events table was not created"

    conn.close()
    print("✓ Migration execution & PRAGMA integrity check verified.")

def test_cause_and_venue_backfill_integrity():
    test_db_path, _ = setup_isolated_test_db()
    conn = sqlite3.connect(test_db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # 1. Delta Melody Foundation should be mapped to usr-delta
    cur.execute("SELECT organizer_id, organizer_name FROM causes WHERE id = 'cause-01';")
    c1 = cur.fetchone()
    assert c1 is not None
    assert c1["organizer_id"] == "usr-delta", f"cause-01 expected usr-delta, got {c1['organizer_id']}"

    # 2. Unknown historical organizers MUST remain NULL
    cur.execute("SELECT id, organizer_id, organizer_name FROM causes WHERE id != 'cause-01';")
    other_causes = cur.fetchall()
    for c in other_causes:
        if c["organizer_name"] != "Delta Melody Foundation":
            assert c["organizer_id"] is None, f"Cause {c['id']} with unknown organizer '{c['organizer_name']}' was incorrectly assigned to {c['organizer_id']}"

    # 3. Priya Sanghavi venue should be mapped to usr-heritage
    cur.execute("SELECT provider_id, host_name FROM stage_venues WHERE id = 'venue-02';")
    v2 = cur.fetchone()
    assert v2 is not None
    assert v2["provider_id"] == "usr-heritage", f"venue-02 expected usr-heritage, got {v2['provider_id']}"

    # 4. Venues with other hosts remain NULL
    cur.execute("SELECT id, provider_id, host_name FROM stage_venues WHERE host_name != 'Priya Sanghavi';")
    for v in cur.fetchall():
        assert v["provider_id"] is None, f"Venue {v['id']} with host '{v['host_name']}' was incorrectly assigned to {v['provider_id']}"

    conn.close()
    print("✓ Verified deterministic cause and venue ownership backfill (no fabricated identities).")

def test_server_side_authorization():
    test_db_path, _ = setup_isolated_test_db()
    from app.main import app
    from app.services.auth import create_user_session
    client = TestClient(app)

    # Prepare sessions for different roles
    token_delta = create_user_session("usr-delta", "organiser")
    token_heritage = create_user_session("usr-heritage", "provider")
    token_aarav = create_user_session("usr-aarav", "performer")
    token_rhea = create_user_session("usr-rhea", "audience")
    token_admin = create_user_session("usr-admin", "admin")

    # Another organiser who doesn't own cause-01
    with sqlite3.connect(test_db_path) as conn:
        conn.execute("INSERT OR IGNORE INTO users (id, name, email, role) VALUES ('usr-other-org', 'Other Foundation', 'other@org.live', 'organiser');")
    token_other_org = create_user_session("usr-other-org", "organiser")

    # Another provider who doesn't own venue-02
    with sqlite3.connect(test_db_path) as conn:
        conn.execute("INSERT OR IGNORE INTO users (id, name, email, role) VALUES ('usr-other-prov', 'Other Host', 'other@host.live', 'provider');")
    token_other_prov = create_user_session("usr-other-prov", "provider")

    # --- 1. Venue Authorization ---
    venue_payload = {
        "name": "The Heritage Mill Loft - Renovation",
        "venueType": "Loft",
        "location": {"address": "12 Mill Lane", "neighborhood": "Textile District", "city": "Mumbai"},
        "capacity": {"seated": 120, "standing": 80, "formatted": "120 seated"},
        "suitableCategories": ["Music", "Theatre"],
        "amenities": ["Acoustic monitors"],
        "availabilityNotice": "Weekend evenings",
        "availabilityStatus": "open_slots",
        "host": {"name": "Priya Sanghavi", "role": "Curator", "policy": "Strict acoustic compliance"},
        "imageUrl": "https://images.unsplash.com/photo-1519750157634-b6d493a0f77c",
    }

    # A. Unauthenticated PUT /venues/venue-02 must be 401
    r = client.put("/api/venues/venue-02", json=venue_payload)
    assert r.status_code == 401, f"Expected 401 without auth, got {r.status_code}"

    # B. Unauthorized role (Performer) must be 403
    r = client.put("/api/venues/venue-02", json=venue_payload, headers={"Authorization": f"Bearer {token_aarav}"})
    assert r.status_code == 403, f"Expected 403 for performer, got {r.status_code}"

    # C. Non-owning provider must be 403
    r = client.put("/api/venues/venue-02", json=venue_payload, headers={"Authorization": f"Bearer {token_other_prov}"})
    assert r.status_code == 403, f"Expected 403 for non-owning provider, got {r.status_code}"

    # D. Legitimate owner (usr-heritage) must succeed (200)
    r = client.put("/api/venues/venue-02", json=venue_payload, headers={"Authorization": f"Bearer {token_heritage}"})
    assert r.status_code == 200, f"Expected 200 for owner, got {r.status_code}: {r.text}"
    assert r.json()["name"] == "The Heritage Mill Loft - Renovation"

    # E. Admin must succeed (200)
    venue_payload["name"] = "The Heritage Mill Loft - Admin Override"
    r = client.put("/api/venues/venue-02", json=venue_payload, headers={"Authorization": f"Bearer {token_admin}"})
    assert r.status_code == 200, f"Expected 200 for admin, got {r.status_code}: {r.text}"

    # --- 2. Event Authorization ---
    event_payload = {
        "title": "Echoes of the Ghats - Updated Title",
        "date": "2026-11-29",
        "time": "7:30 PM",
        "venue_name": "The Vault Amphitheater",
        "total_seats": 120,
        "price_label": "₹450 per pass",
    }

    # A. Unauthenticated PUT /events/evt-01 must be 401
    r = client.put("/api/events/evt-01", json=event_payload)
    assert r.status_code == 401, f"Expected 401 without auth, got {r.status_code}"

    # B. Non-organiser role (Performer Aarav who plays at the event) must be 403
    r = client.put("/api/events/evt-01", json=event_payload, headers={"Authorization": f"Bearer {token_aarav}"})
    assert r.status_code == 403, f"Expected 403 for performer, got {r.status_code}"

    # C. Non-owning organiser must be 403
    r = client.put("/api/events/evt-01", json=event_payload, headers={"Authorization": f"Bearer {token_other_org}"})
    assert r.status_code == 403, f"Expected 403 for non-owning organiser, got {r.status_code}"

    # D. Legitimate organiser (usr-delta who owns cause-01) must succeed (200)
    r = client.put("/api/events/evt-01", json=event_payload, headers={"Authorization": f"Bearer {token_delta}"})
    assert r.status_code == 200, f"Expected 200 for owner, got {r.status_code}: {r.text}"
    assert r.json()["title"] == "Echoes of the Ghats - Updated Title"

    # E. Admin must succeed (200)
    event_payload["title"] = "Echoes of the Ghats - Admin Approved Title"
    r = client.put("/api/events/evt-01", json=event_payload, headers={"Authorization": f"Bearer {token_admin}"})
    assert r.status_code == 200, f"Expected 200 for admin, got {r.status_code}"

    print("✓ Strict server-side resource ownership authorization verified.")

def test_persistent_saved_events():
    test_db_path, _ = setup_isolated_test_db()
    from app.main import app
    from app.services.auth import create_user_session
    client = TestClient(app)

    token_rhea = create_user_session("usr-rhea", "audience")
    token_aarav = create_user_session("usr-aarav", "performer")

    # A. Unauthenticated access must be 401
    r = client.get("/api/users/me/saved-events")
    assert r.status_code == 401, f"Expected 401, got {r.status_code}"

    r = client.post("/api/users/me/saved-events/evt-01")
    assert r.status_code == 401, f"Expected 401, got {r.status_code}"

    # B. Saving a non-existent event must return 404
    r = client.post("/api/users/me/saved-events/non-existent-event-999", headers={"Authorization": f"Bearer {token_rhea}"})
    assert r.status_code == 404, f"Expected 404 for non-existent event, got {r.status_code}"

    # C. Save event evt-01 for Rhea Sen
    r = client.post("/api/users/me/saved-events/evt-01", headers={"Authorization": f"Bearer {token_rhea}"})
    assert r.status_code == 201, f"Expected 201, got {r.status_code}"
    assert r.json()["status"] == "saved"
    assert r.json()["eventId"] == "evt-01"

    # D. Duplicate save is idempotent (no error, remains saved)
    r = client.post("/api/users/me/saved-events/evt-01", headers={"Authorization": f"Bearer {token_rhea}"})
    assert r.status_code in (200, 201)

    # E. Save another event evt-02
    r = client.post("/api/users/me/saved-events/evt-02", headers={"Authorization": f"Bearer {token_rhea}"})
    assert r.status_code == 201

    # F. Retrieve saved events for Rhea
    r = client.get("/api/users/me/saved-events", headers={"Authorization": f"Bearer {token_rhea}"})
    assert r.status_code == 200
    saved_ids = r.json()["savedEventIds"]
    assert "evt-01" in saved_ids
    assert "evt-02" in saved_ids
    assert len(saved_ids) == 2

    # G. Another user (Aarav) has an independent empty saved list
    r = client.get("/api/users/me/saved-events", headers={"Authorization": f"Bearer {token_aarav}"})
    assert r.status_code == 200
    assert r.json()["savedEventIds"] == []

    # H. Remove saved event evt-01 for Rhea
    r = client.delete("/api/users/me/saved-events/evt-01", headers={"Authorization": f"Bearer {token_rhea}"})
    assert r.status_code == 200
    assert r.json()["status"] == "removed"

    # I. Verify evt-01 removed, evt-02 preserved
    r = client.get("/api/users/me/saved-events", headers={"Authorization": f"Bearer {token_rhea}"})
    assert r.status_code == 200
    assert "evt-01" not in r.json()["savedEventIds"]
    assert "evt-02" in r.json()["savedEventIds"]

    print("✓ Persistent user saved events API verified.")

def test_targeted_notifications_and_read_state():
    test_db_path, _ = setup_isolated_test_db()
    from app.main import app
    from app.services.auth import create_user_session
    client = TestClient(app)

    token_rhea = create_user_session("usr-rhea", "audience")
    token_aarav = create_user_session("usr-aarav", "performer")

    # Insert a targeted notification for Rhea and a legacy role broadcast
    with sqlite3.connect(test_db_path) as conn:
        conn.execute("""
        INSERT INTO notifications (id, role, title, message, timestamp, read, type, recipient_id)
        VALUES ('notif-target-rhea', 'audience', 'Pass Confirmed for Rhea', 'Your personal pass is active', 'Just now', 0, 'booking', 'usr-rhea');
        """)
        conn.execute("""
        INSERT INTO notifications (id, role, title, message, timestamp, read, type, recipient_id)
        VALUES ('notif-target-aarav', 'performer', 'Sound Check Alert for Aarav', 'Rider approved', 'Just now', 0, 'approval', 'usr-aarav');
        """)
        conn.execute("""
        INSERT INTO notifications (id, role, title, message, timestamp, read, type, recipient_id)
        VALUES ('notif-legacy-broadcast', 'audience', 'Platform Notice', 'Welcome all audience members', '1 day ago', 0, 'system', NULL);
        """)

    # 1. Rhea retrieves notifications
    r = client.get("/api/notifications", headers={"Authorization": f"Bearer {token_rhea}"})
    assert r.status_code == 200
    notif_ids = [n["id"] for n in r.json()]
    assert "notif-target-rhea" in notif_ids
    assert "notif-legacy-broadcast" in notif_ids
    assert "notif-target-aarav" not in notif_ids, "Rhea must not see Aarav's targeted notification"

    # 2. Aarav retrieves notifications
    r = client.get("/api/notifications", headers={"Authorization": f"Bearer {token_aarav}"})
    assert r.status_code == 200
    aarav_notif_ids = [n["id"] for n in r.json()]
    assert "notif-target-aarav" in aarav_notif_ids
    assert "notif-target-rhea" not in aarav_notif_ids, "Aarav must not see Rhea's targeted notification"

    # 3. Mark individual notification read
    r = client.patch("/api/notifications/notif-target-rhea/read", headers={"Authorization": f"Bearer {token_rhea}"})
    assert r.status_code == 200
    assert r.json()["read"] is True

    # Check that only notif-target-rhea was marked read
    r = client.get("/api/notifications", headers={"Authorization": f"Bearer {token_rhea}"})
    rhea_items = {n["id"]: n["read"] for n in r.json()}
    assert rhea_items["notif-target-rhea"] is True
    assert rhea_items["notif-legacy-broadcast"] is False

    print("✓ Targeted notifications and independent read state verified.")

if __name__ == "__main__":
    print("========================================================================")
    print("RUNNING PHASE 1 DATABASE FOUNDATION & AUTHORIZATION TEST SUITE")
    print("========================================================================")
    test_migration_execution_and_integrity()
    test_cause_and_venue_backfill_integrity()
    test_server_side_authorization()
    test_persistent_saved_events()
    test_targeted_notifications_and_read_state()
    print("========================================================================")
    print("ALL PHASE 1 TESTS PASSED PERFECTLY (100%)!")
    print("========================================================================")
