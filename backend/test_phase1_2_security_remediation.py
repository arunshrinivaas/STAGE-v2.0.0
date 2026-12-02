#!/usr/bin/env python3
"""
STAGE — Phase 1.2: Security Remediation Verification Suite
Tests all remediated vulnerabilities from Phase 1.1:
1. Notification authentication and recipient isolation.
2. Independent per-user read receipts across direct and role broadcast notifications.
3. Recipient-scoped deduplication key enforcement.
4. Elimination of partial/substring name and email domain heuristics in venue/event ownership.
5. Admin Bearer session authorization and recovery of NULL-owner legacy resources.
"""
import os
import sys
import shutil
import tempfile
import sqlite3

# Ensure backend directory is in sys.path
backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

# Create isolated temporary database
temp_dir = tempfile.mkdtemp(prefix="stage_sec_remediation_")
temp_db_path = os.path.join(temp_dir, "test_sec_remediation.db")

# Copy schema and initial data from live stage.db without modifying live database
live_db_path = os.path.join(backend_dir, "stage.db")
shutil.copyfile(live_db_path, temp_db_path)

# Point environment to temporary database
os.environ["DATABASE_PATH"] = temp_db_path

from fastapi.testclient import TestClient
from app.main import app
from app.database import get_db, init_db
from app.services.auth import create_user_session, ADMIN_DEV_SECRET

client = TestClient(app)


def setup_security_test_fixtures():
    """Seed test personas, venues, events, and notifications in the isolated database."""
    init_db()
    with get_db() as conn:
        cursor = conn.cursor()

        # 1. Test Users
        cursor.execute("INSERT OR IGNORE INTO users (id, name, email, role) VALUES ('usr-org-alice', 'Alice Organiser', 'alice@sec-test.org', 'organiser');")
        cursor.execute("INSERT OR IGNORE INTO users (id, name, email, role) VALUES ('usr-org-bob', 'Bob Organiser', 'bob@sec-test.org', 'organiser');")
        cursor.execute("INSERT OR IGNORE INTO users (id, name, email, role) VALUES ('usr-prov-charlie', 'Charlie Provider', 'charlie@sec-test.live', 'provider');")
        cursor.execute("INSERT OR IGNORE INTO users (id, name, email, role) VALUES ('usr-perf-divya', 'Divya Performer', 'divya@sec-test.live', 'performer');")
        cursor.execute("INSERT OR IGNORE INTO users (id, name, email, role) VALUES ('usr-aud-rhea', 'Rhea Patron', 'rhea@sec-test.live', 'audience');")

        # 2. Attacker Users
        cursor.execute("INSERT OR IGNORE INTO users (id, name, email, role) VALUES ('usr-prov-art', 'Art', 'art@sec-test.com', 'provider');")
        cursor.execute("INSERT OR IGNORE INTO users (id, name, email, role) VALUES ('usr-prov-spoof', 'Spoofer Provider', 'scammer@heritage-fake.com', 'provider');")
        cursor.execute("INSERT OR IGNORE INTO users (id, name, email, role) VALUES ('usr-org-arts', 'Arts', 'arts@sec-test.com', 'organiser');")

        # 3. Explicit ownership fixtures
        cursor.execute("UPDATE events SET organiser_id = 'usr-org-alice' WHERE id = 'evt-01';")
        cursor.execute("UPDATE stage_venues SET provider_id = 'usr-heritage' WHERE id = 'venue-02';")

        # 4. Test notifications
        cursor.execute("""
        INSERT INTO notifications (id, role, recipient_id, title, message, timestamp, read, type, dedup_key)
        VALUES ('notif-alice-priv', 'organiser', 'usr-org-alice', 'Private Alice', 'Confidential to Alice', '2026-11-27T10:00:00', 0, 'alert', 'dedup-alice-01');
        """)
        cursor.execute("""
        INSERT INTO notifications (id, role, recipient_id, title, message, timestamp, read, type, dedup_key)
        VALUES ('notif-bob-priv', 'organiser', 'usr-org-bob', 'Private Bob', 'Confidential to Bob', '2026-11-27T10:00:00', 0, 'alert', 'dedup-bob-01');
        """)
        cursor.execute("""
        INSERT INTO notifications (id, role, recipient_id, title, message, timestamp, read, type)
        VALUES ('notif-org-broadcast', 'organiser', NULL, 'Broadcast to Organisers', 'Attention all organisers', '2026-11-27T10:00:00', 0, 'system');
        """)


def test_notification_security():
    print("\n--- 1. Testing Notification Authentication & Isolation ---")
    tok_alice = create_user_session("usr-org-alice", "organiser")
    tok_bob = create_user_session("usr-org-bob", "organiser")

    # 1. Unauthenticated GET returns 401
    res = client.get("/api/notifications")
    assert res.status_code == 401, f"Expected 401 for unauthenticated GET /api/notifications, got {res.status_code}"
    print("✓ 1. Unauthenticated GET /api/notifications correctly rejected with HTTP 401")

    # 2. Supplying another user's userId parameter cannot retrieve their notifications
    res = client.get(f"/api/notifications?userId=usr-org-alice", headers={"Authorization": f"Bearer {tok_bob}"})
    assert res.status_code == 200
    bob_notifs = [n["id"] for n in res.json()]
    assert "notif-alice-priv" not in bob_notifs, "Bob must NOT see Alice's private notification even when passing userId=usr-org-alice"
    assert "notif-bob-priv" in bob_notifs
    print("✓ 2. URL parameter userId spoofing ignored; notifications strictly scoped to token recipient")

    # 3. Unauthenticated mark-read returns 401
    res = client.patch("/api/notifications/notif-alice-priv/read")
    assert res.status_code == 401, f"Expected 401 for unauthenticated mark-read, got {res.status_code}"
    print("✓ 3. Unauthenticated PATCH /api/notifications/{id}/read rejected with HTTP 401")

    # 4. User Bob cannot mark User Alice's private notification as read (403)
    res = client.patch("/api/notifications/notif-alice-priv/read", headers={"Authorization": f"Bearer {tok_bob}"})
    assert res.status_code == 403, f"Expected 403 for cross-user mark-read, got {res.status_code}"
    print("✓ 4. Cross-user notification mark-read rejected with HTTP 403 Forbidden")

    # 5. User Alice marking a role broadcast read does not mark it read for User Bob (independent read state)
    res_alice_read_bc = client.patch("/api/notifications/notif-org-broadcast/read", headers={"Authorization": f"Bearer {tok_alice}"})
    assert res_alice_read_bc.status_code == 200

    # Alice should see broadcast as read
    res_alice_notifs = client.get("/api/notifications", headers={"Authorization": f"Bearer {tok_alice}"})
    alice_bc = next(n for n in res_alice_notifs.json() if n["id"] == "notif-org-broadcast")
    assert alice_bc["read"] is True, "Alice must see broadcast as read after marking it read"

    # Bob should STILL see broadcast as UNREAD
    res_bob_notifs = client.get("/api/notifications", headers={"Authorization": f"Bearer {tok_bob}"})
    bob_bc = next(n for n in res_bob_notifs.json() if n["id"] == "notif-org-broadcast")
    assert bob_bc["read"] is False, "Bob must still see broadcast as UNREAD (independent per-user read state)"
    print("✓ 5. Role broadcasts have verified independent per-user read state")

    # 6. User Alice's mark-all-read does not affect User Bob
    res_alice_all = client.post("/api/notifications/mark-all-read", headers={"Authorization": f"Bearer {tok_alice}"})
    assert res_alice_all.status_code == 200

    # Bob's private notification and broadcast must still be unread for Bob
    res_bob_after = client.get("/api/notifications", headers={"Authorization": f"Bearer {tok_bob}"})
    bob_priv = next(n for n in res_bob_after.json() if n["id"] == "notif-bob-priv")
    assert bob_priv["read"] is False, "Bob's private notification must remain unread"
    print("✓ 6. POST /mark-all-read strictly scoped to authenticated user; no platform-wide leakage")

    # 7. Two different recipients can receive the same dedup key
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        INSERT INTO notifications (id, role, recipient_id, title, message, timestamp, read, type, dedup_key)
        VALUES ('notif-alice-shared-dedup', 'organiser', 'usr-org-alice', 'Event Reminder', 'Shared reminder', '2026-11-27T11:00:00', 0, 'alert', 'evt-shared-reminder-01');
        """)
        cursor.execute("""
        INSERT INTO notifications (id, role, recipient_id, title, message, timestamp, read, type, dedup_key)
        VALUES ('notif-bob-shared-dedup', 'organiser', 'usr-org-bob', 'Event Reminder', 'Shared reminder', '2026-11-27T11:00:00', 0, 'alert', 'evt-shared-reminder-01');
        """)
    print("✓ 7. Deduplication key is recipient-scoped; multiple distinct users can receive the same dedup key")

    # 8. One recipient cannot receive duplicate notifications with the same dedup key
    duplicate_rejected = False
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO notifications (id, role, recipient_id, title, message, timestamp, read, type, dedup_key)
            VALUES ('notif-alice-duplicate', 'organiser', 'usr-org-alice', 'Duplicate Reminder', 'Duplicate', '2026-11-27T11:01:00', 0, 'alert', 'evt-shared-reminder-01');
            """)
    except sqlite3.IntegrityError:
        duplicate_rejected = True
    assert duplicate_rejected, "Inserting duplicate notification with identical dedup_key for same recipient must be rejected"
    print("✓ 8. Duplicate notifications for the same recipient are strictly rejected by recipient-scoped unique constraint")


def test_ownership_security():
    print("\n--- 2. Testing Ownership Authorization & Heuristic Elimination ---")
    tok_alice = create_user_session("usr-org-alice", "organiser")
    tok_bob = create_user_session("usr-org-bob", "organiser")
    tok_priya = create_user_session("usr-heritage", "provider")
    tok_charlie = create_user_session("usr-prov-charlie", "provider")
    tok_art = create_user_session("usr-prov-art", "provider")
    tok_spoof = create_user_session("usr-prov-spoof", "provider")
    tok_arts = create_user_session("usr-org-arts", "organiser")
    tok_admin = create_user_session("usr-org-alice", "admin")  # Admin session

    # 1. Legitimate owner can update their resource
    v2_payload = {
        "name": "The Heritage Mill Loft (Updated by Priya)",
        "venueType": "Industrial Loft",
        "location": {"address": "Compound 10", "neighborhood": "Mills District", "city": "Mumbai"},
        "capacity": {"seated": 90, "standing": 150, "formatted": "90 seated"},
        "host": {"name": "Priya Sanghavi", "role": "Curator", "policy": "Standard"},
        "amenities": ["Sprung Floor"],
        "suitableCategories": ["Dance"]
    }
    res = client.put("/api/venues/venue-02", json=v2_payload, headers={"Authorization": f"Bearer {tok_priya}"})
    assert res.status_code == 200, f"Expected 200 for venue owner, got {res.status_code}: {res.text}"
    print("✓ 1. Legitimate owner successfully modifies their own resource (HTTP 200 OK)")

    # 2. Different user with the same role receives 403
    res = client.put("/api/venues/venue-02", json=v2_payload, headers={"Authorization": f"Bearer {tok_charlie}"})
    assert res.status_code == 403, f"Expected 403 for non-owner provider, got {res.status_code}"
    print("✓ 2. Different user with the same role rejected with HTTP 403 Forbidden")

    # 3. Partial name match cannot grant ownership (Provider "Art" editing "Heritage Arts Trust" venue-01)
    v1_payload = {
        "name": "The Vault Amphitheater (Hijacked by Art)",
        "venueType": "Historic Brick",
        "location": {"address": "14 River Heritage Way", "neighborhood": "South Waterfront", "city": "Kolkata"},
        "capacity": {"seated": 140, "standing": 200, "formatted": "140 seated"},
        "host": {"name": "Heritage Arts Trust", "role": "Trustee", "policy": "Standard"},
        "amenities": ["PA Soundboard"],
        "suitableCategories": ["Music"]
    }
    res_art = client.put("/api/venues/venue-01", json=v1_payload, headers={"Authorization": f"Bearer {tok_art}"})
    assert res_art.status_code == 403, f"Attacker named 'Art' must be rejected with 403, got {res_art.status_code}"

    # Organiser "Arts" editing event linked to "Compassion Arts Collective" (evt-03)
    e3_payload = {
        "title": "The Unspoken Monologues (Hijacked by Arts)",
        "art_form": "Theatre",
        "sub_genre": "Drama",
        "date": "2026-11-28",
        "time": "19:00",
        "venue_id": "venue-01",
        "venue_name": "The Vault Amphitheater",
        "city": "Mumbai",
        "total_seats": 100,
        "price_label": "₹450",
        "description": "Exploit test",
        "event_model": "model_1_commercial",
        "ticketing_type": "paid_pass"
    }
    res_arts = client.put("/api/events/evt-03", json=e3_payload, headers={"Authorization": f"Bearer {tok_arts}"})
    assert res_arts.status_code == 403, f"Attacker named 'Arts' must be rejected with 403, got {res_arts.status_code}"
    print("✓ 3. Substring & partial name heuristics eliminated; name resemblance attacks strictly rejected (HTTP 403)")

    # 4. Spoofed email domains cannot grant ownership
    res_spoof = client.put("/api/venues/venue-01", json=v1_payload, headers={"Authorization": f"Bearer {tok_spoof}"})
    assert res_spoof.status_code == 403, f"Email spoofing attacker must be rejected with 403, got {res_spoof.status_code}"
    print("✓ 4. Unanchored email domain heuristics eliminated; spoofed email rejected (HTTP 403)")

    # 5. NULL-owner legacy records remain protected
    v3_payload = {
        "name": "The Sunken Garden Pavilion (Unauthorized)",
        "venueType": "Garden Pavilion",
        "location": {"address": "Park Rd", "neighborhood": "Bandra", "city": "Mumbai"},
        "capacity": {"seated": 120, "standing": 180, "formatted": "120 seated"},
        "host": {"name": "Civic Green Arts Board", "role": "Trustee", "policy": "Standard"},
        "amenities": ["Acoustics"],
        "suitableCategories": ["Music"]
    }
    res_v3_unauth = client.put("/api/venues/venue-03", json=v3_payload, headers={"Authorization": f"Bearer {tok_charlie}"})
    assert res_v3_unauth.status_code == 403
    print("✓ 5. NULL-owner legacy records remain strictly protected against arbitrary users (HTTP 403)")

    # 6. Explicitly authorized admin can recover permitted resources via Bearer token
    v3_payload["name"] = "The Sunken Garden Pavilion (Admin Recovered)"
    res_v3_admin = client.put("/api/venues/venue-03", json=v3_payload, headers={"Authorization": f"Bearer {tok_admin}"})
    assert res_v3_admin.status_code == 200, f"Admin Bearer session must be able to update venue, got {res_v3_admin.status_code}: {res_v3_admin.text}"
    assert "Admin Recovered" in res_v3_admin.json()["name"]

    e2_payload = {
        "title": "Shadows in Concrete (Admin Recovered)",
        "art_form": "Dance",
        "sub_genre": "Kathak",
        "date": "2026-11-28",
        "time": "19:00",
        "venue_id": "venue-01",
        "venue_name": "The Vault Amphitheater",
        "city": "Mumbai",
        "total_seats": 100,
        "price_label": "₹450",
        "description": "Admin recovered description",
        "event_model": "model_1_commercial",
        "ticketing_type": "paid_pass"
    }
    res_e2_admin = client.put("/api/events/evt-02", json=e2_payload, headers={"Authorization": f"Bearer {tok_admin}"})
    assert res_e2_admin.status_code == 200, f"Admin Bearer session must be able to update event, got {res_e2_admin.status_code}: {res_e2_admin.text}"
    assert "Admin Recovered" in res_e2_admin.json()["title"]
    print("✓ 6. Explicit Admin Bearer sessions resolve session_role and successfully recover resources (HTTP 200 OK)")

    # 7. Unauthenticated mutation requests return 401
    res_unauth_venue = client.put("/api/venues/venue-02", json=v2_payload)
    assert res_unauth_venue.status_code == 401
    res_unauth_event = client.put("/api/events/evt-01", json=e3_payload)
    assert res_unauth_event.status_code == 401
    print("✓ 7. Unauthenticated mutation requests strictly rejected with HTTP 401 Unauthorized")


def run_all_security_tests():
    print("========================================================================")
    print("STAGE — Phase 1.2: Security Remediation & Isolation Automated Test Suite")
    print("========================================================================")
    setup_security_test_fixtures()
    test_notification_security()
    test_ownership_security()
    print("\n========================================================================")
    print("ALL PHASE 1.2 SECURITY REMEDIATION TESTS PASSED PERFECTLY! (100% SUCCESS)")
    print("========================================================================")


if __name__ == "__main__":
    run_all_security_tests()
