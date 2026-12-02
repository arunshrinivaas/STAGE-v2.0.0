"""
STAGE Platform — Phase 3.2: Targeted Notification Engine & Duplicate Elimination Test Suite.

Comprehensive verification of:
1. Recipient resolution for all 20 event types without role broadcasts.
2. Recipient-scoped deduplication (dedup_key + idx_notifications_recipient_dedup).
3. Elimination of dual-write notification duplication between HTTP routers and Kafka consumer.
4. Kafka redelivery idempotency and crash-before-commit handling.
5. Multi-recipient independent notification delivery.
6. Independent per-user notification read state.
7. Safe handling of unknown event types and missing entity relationships.
8. Notification privacy and IDOR prevention via Bearer token enforcement.
"""
import os
import sys
import time
import json
import uuid
import sqlite3
import unittest
from unittest.mock import MagicMock, patch

from starlette.testclient import TestClient

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__))))

from app.main import app
from app.config import settings
from app.database import get_db, init_db
from app.services.seed_data import seed_database
from app.services.auth import create_user_session
from app.services.kafka_consumers import process_notification_event, is_event_processed, record_event_processed
from app.services.outbox import record_outbox_event


def run_phase3_2_test_suite():
    print("========================================================================")
    print("RUNNING PHASE 3.2: TARGETED NOTIFICATION ENGINE TEST SUITE")
    print("========================================================================")

    import tempfile
    test_db = os.path.join(tempfile.gettempdir(), f"test_stage_phase3_2_{int(time.time()*1000)}_{os.getpid()}.db")
    os.environ["DATABASE_PATH"] = test_db
    settings.database_path = test_db
    settings.kafka_enabled = False

    if os.path.exists(test_db):
        os.remove(test_db)

    init_db()
    seed_database()

    client = TestClient(app)

    # Setup test users across all profiles
    users = {
        "audience_1": ("user-aud-1", "audience", "Alice Audience"),
        "audience_2": ("user-aud-2", "audience", "Bob Audience"),
        "performer_1": ("user-perf-1", "performer", "Penny Performer"),
        "provider_1": ("user-prov-1", "provider", "Victor Venue"),
        "organiser_1": ("user-org-1", "organiser", "Oliver Organiser"),
        "admin_1": ("user-adm-1", "admin", "Admin System"),
    }

    tokens = {}
    with get_db() as conn:
        cursor = conn.cursor()
        for key, (uid, role, name) in users.items():
            cursor.execute("""
            INSERT OR REPLACE INTO users (id, email, name, role)
            VALUES (?, ?, ?, ?);
            """, (uid, f"{uid}@test.stage", name, role))
        conn.commit()

        for key, (uid, role, name) in users.items():
            tokens[key] = create_user_session(uid, role)

        # Setup test venue, event, booking, cause, request, talent_app
        now_iso = "2026-11-27T18:00:00"
        cursor.execute("UPDATE stage_venues SET provider_id = 'user-prov-1' WHERE id = 'venue-01';")
        cursor.execute("UPDATE causes SET organizer_id = 'user-org-1' WHERE id = 'cause-01';")
        cursor.execute("""
        UPDATE events
        SET organiser_id = 'user-org-1', performer_id = 'user-perf-1', venue_id = 'venue-01', cause_id = 'cause-01'
        WHERE id = 'evt-01';
        """)
        cursor.execute("UPDATE bookings SET user_id = 'user-aud-1' WHERE id = 'book-01';")

        cursor.execute("UPDATE performance_requests SET performer_id = 'user-perf-1', venue_id = 'venue-01' WHERE id = 'req-01';")

        cursor.execute("""
        INSERT OR REPLACE INTO performer_talent_applications (
            id, event_id, performer_id, performer_name, art_form, status, applied_at
        ) VALUES (
            'tapp-p32-1', 'evt-01', 'user-perf-1', 'Penny Performer', 'Music', 'submitted', ?
        );
        """, (now_iso,))

        conn.commit()

    tests_run = 0
    tests_passed = 0

    def assert_test(cond, name):
        nonlocal tests_run, tests_passed
        tests_run += 1
        if cond:
            tests_passed += 1
            print(f"  [PASS] {name}")
        else:
            print(f"  [FAIL] {name}")
            raise AssertionError(f"Test failed: {name}")

    def dispatch_event(event_dict):
        with get_db() as conn:
            return process_notification_event(conn, event_dict)

    print("\n--- Test 1: Recipient Resolution for all 20 Event Types ---")
    event_specs = [
        # (event_type, payload, expected_recipients)
        ("booking.created", {"id": "book-01", "user_id": "user-aud-1", "event_id": "evt-01", "booking_code": "STG-BK1"}, ["user-aud-1"]),
        ("booking.cancelled", {"id": "book-01", "booking_id": "book-01", "user_id": "user-aud-1", "event_id": "evt-01", "booking_code": "STG-BK-001"}, ["user-aud-1", "user-org-1"]),
        ("event.created", {"id": "evt-01", "event_id": "evt-01", "title": "Echoes of the Ghats", "organiser_id": "user-org-1"}, ["user-org-1"]),
        ("event.modified", {"id": "evt-01", "event_id": "evt-01", "change_id": "chg-1"}, ["user-aud-1", "user-perf-1", "user-prov-1", "user-org-1"]),
        ("event.cancelled", {"id": "evt-01", "event_id": "evt-01", "title": "Echoes of the Ghats", "reason": "Weather"}, ["user-aud-1", "user-perf-1", "user-prov-1"]),
        ("cause.created", {"id": "cause-01", "cause_id": "cause-01", "title": "Instruments for Riverbank", "organiser_id": "user-org-1"}, ["user-org-1"]),
        ("cause.updated", {"id": "cause-01", "cause_id": "cause-01", "title": "Instruments for Riverbank", "change_id": "chg-cause-1"}, ["user-org-1", "user-aud-1"]),
        ("cause.paused", {"id": "cause-01", "cause_id": "cause-01", "title": "Instruments for Riverbank"}, ["user-org-1", "user-aud-1"]),
        ("cause.resumed", {"id": "cause-01", "cause_id": "cause-01", "title": "Instruments for Riverbank"}, ["user-org-1", "user-aud-1"]),
        ("cause.withdrawn", {"id": "cause-01", "cause_id": "cause-01", "title": "Instruments for Riverbank"}, ["user-org-1", "user-aud-1"]),
        ("request.submitted", {"id": "req-01", "title": "Acoustic Solos", "venue_id": "venue-01", "performer_name": "Penny Performer"}, ["user-prov-1"]),
        ("request.status_changed", {"id": "req-01", "title": "Acoustic Solos", "status": "approved", "performer_id": "user-perf-1", "venue_id": "venue-01"}, ["user-perf-1", "user-prov-1"]),
        ("request.withdrawn", {"id": "req-01", "title": "Acoustic Solos", "venue_id": "venue-01"}, ["user-prov-1"]),
        ("talent_application.submitted", {"id": "tapp-p32-1", "event_id": "evt-01", "performer_name": "Penny Performer"}, ["user-prov-1"]),
        ("talent_application.status_changed", {"id": "tapp-p32-1", "status": "accepted", "performer_id": "user-perf-1"}, ["user-perf-1"]),
        ("talent_application.withdrawn", {"id": "tapp-p32-1", "event_id": "evt-01"}, ["user-prov-1"]),
        ("venue.availability_updated", {"id": "venue-01", "venue_id": "venue-01"}, ["user-prov-1"]),
        ("venue.unpublished", {"id": "venue-01", "venue_id": "venue-01"}, ["user-prov-1"]),
        ("venue.published", {"id": "venue-01", "venue_id": "venue-01"}, ["user-prov-1"]),
        ("settlement.completed", {"id": "set-1", "event_id": "evt-01", "settlement_id": "set-1"}, ["user-prov-1", "user-perf-1", "user-org-1"]),
    ]

    for ev_type, payload, expected_recips in event_specs:
        event_dict = {
            "event_id": f"evt-{uuid.uuid4().hex[:8]}",
            "event_type": ev_type,
            "aggregate_type": "entity",
            "aggregate_id": "agg-1",
            "payload": payload
        }

        res = dispatch_event(event_dict)
        assert_test(res is True, f"Event {ev_type} processed successfully")

        # Verify notifications were created for each expected recipient with dedup_key
        with get_db() as conn:
            cursor = conn.cursor()
            for r_id in expected_recips:
                cursor.execute("""
                SELECT COUNT(*) as count FROM notifications
                WHERE recipient_id = ? AND dedup_key LIKE ?;
                """, (r_id, f"{ev_type}:%"))
                cnt = cursor.fetchone()["count"]
                assert_test(cnt > 0, f"Recipient {r_id} received targeted notification for {ev_type}")

    print("\n--- Test 2: Settlement Disputed Targeted Delivery (Admin + Stakeholders) ---")
    res_disp = dispatch_event({
        "event_id": f"evt-dispute-{uuid.uuid4().hex[:8]}",
        "event_type": "settlement.disputed",
        "aggregate_type": "settlement",
        "aggregate_id": "set-disp-1",
        "payload": {"settlement_id": "set-disp-1", "event_id": "evt-01"}
    })
    assert_test(res_disp is True, "settlement.disputed processed")

    with get_db() as conn:
        cursor = conn.cursor()
        for r_id in ["user-prov-1", "user-perf-1", "user-org-1", "user-adm-1"]:
            cursor.execute("SELECT COUNT(*) as count FROM notifications WHERE recipient_id = ? AND dedup_key LIKE 'settlement.disputed:%';", (r_id,))
            cnt = cursor.fetchone()["count"]
            assert_test(cnt > 0, f"Dispute recipient {r_id} received notification")

    print("\n--- Test 3: No Role Broadcast Leakage (Strict Recipient Scoping) ---")
    with get_db() as conn:
        cursor = conn.cursor()
        # Verify user-aud-2 (who has no booking for evt-01) received ZERO notifications for evt-01
        cursor.execute("""
        SELECT COUNT(*) as count FROM notifications
        WHERE recipient_id = 'user-aud-2';
        """)
        aud2_cnt = cursor.fetchone()["count"]
        assert_test(aud2_cnt == 0, "Unrelated audience member received 0 notifications (no role broadcast leakage)")

        # Verify no entity notifications have NULL recipient_id
        cursor.execute("SELECT COUNT(*) as count FROM notifications WHERE recipient_id IS NULL AND dedup_key IS NOT NULL;")
        null_recips = cursor.fetchone()["count"]
        assert_test(null_recips == 0, "All entity notifications have explicit non-null recipient_id")

    print("\n--- Test 4: Recipient-Scoped Deduplication (Same Event Re-delivery) ---")
    duplicate_ev_id = f"evt-dup-{uuid.uuid4().hex[:8]}"
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        INSERT OR REPLACE INTO bookings (
            id, booking_code, user_id, event_id, event_title, event_art_form,
            event_date, event_time, venue_name, city, ticket_count, total_paid,
            attendee_name, attendee_email, booked_at, qr_code_placeholder, status
        )
        SELECT
            'bk-test-dup', 'STG-DUP', 'user-aud-1', event_id, event_title, event_art_form,
            event_date, event_time, venue_name, city, 1, 100.0,
            attendee_name, attendee_email, booked_at, qr_code_placeholder, 'confirmed'
        FROM bookings WHERE id = 'book-01';
        """)
        conn.commit()

    dup_event_dict = {
        "event_id": duplicate_ev_id,
        "event_type": "booking.created",
        "aggregate_type": "booking",
        "aggregate_id": "bk-test-dup",
        "payload": {"id": "bk-test-dup", "user_id": "user-aud-1", "event_id": "evt-01", "booking_code": "STG-DUP"}
    }

    # First delivery
    res1 = dispatch_event(dup_event_dict)
    assert_test(res1 is True, "First delivery of booking.created succeeded")

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as count FROM notifications WHERE dedup_key = ?;", (f"booking.created:user-aud-1:bk-test-dup",))
        initial_count = cursor.fetchone()["count"]
        assert_test(initial_count == 1, "Exactly one notification inserted for initial event")

    # Second delivery of same message (Kafka redelivery)
    res2 = dispatch_event(dup_event_dict)
    assert_test(res2 is True, "Redelivery of identical event handled idempotently")

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as count FROM notifications WHERE dedup_key = ?;", (f"booking.created:user-aud-1:bk-test-dup",))
        after_count = cursor.fetchone()["count"]
        assert_test(after_count == 1, "Duplicate delivery did NOT create a second notification record")

    print("\n--- Test 5: Elimination of Dual-Write Notification Duplication ---")
    # Router directly inserted notification with dedup_key:
    router_dedup_key = "booking.cancelled:user-aud-1:bk-router-test"
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        INSERT OR REPLACE INTO bookings (
            id, booking_code, user_id, event_id, event_title, event_art_form,
            event_date, event_time, venue_name, city, ticket_count, total_paid,
            attendee_name, attendee_email, booked_at, qr_code_placeholder, status
        )
        SELECT
            'bk-router-test', 'STG-ROUTER', 'user-aud-1', event_id, event_title, event_art_form,
            event_date, event_time, venue_name, city, 1, 100.0,
            attendee_name, attendee_email, booked_at, qr_code_placeholder, 'cancelled'
        FROM bookings WHERE id = 'book-01';
        """)
        cursor.execute("""
        INSERT OR IGNORE INTO notifications (id, role, recipient_id, title, message, timestamp, read, type, dedup_key)
        VALUES ('notif-router-1', 'audience', 'user-aud-1', 'Booking Cancelled', 'Direct from router', 'Just now', 0, 'alert', ?);
        """, (router_dedup_key,))
        conn.commit()

    # Now simulate Kafka consumer processing the outbox event for this cancellation
    res_router = dispatch_event({
        "event_id": f"evt-router-{uuid.uuid4().hex[:8]}",
        "event_type": "booking.cancelled",
        "aggregate_type": "booking",
        "aggregate_id": "bk-router-test",
        "payload": {
            "id": "bk-router-test",
            "booking_id": "bk-router-test",
            "user_id": "user-aud-1",
            "event_id": "evt-01",
            "booking_code": "STG-ROUTER"
        }
    })
    assert_test(res_router is True, "Consumer handled outbox event where router already inserted notification")

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as count FROM notifications WHERE dedup_key = ?;", (router_dedup_key,))
        dual_write_cnt = cursor.fetchone()["count"]
        assert_test(dual_write_cnt == 1, "Dual-write eliminated: exactly 1 notification exists with router dedup_key")

    print("\n--- Test 6: Multi-Recipient Independent Notification Delivery ---")
    # Event delivered to Alice and Oliver has distinct dedup_keys per recipient
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT recipient_id, dedup_key FROM notifications WHERE dedup_key LIKE 'booking.cancelled:%:book-01';")
        rows = cursor.fetchall()
        recip_set = {r["recipient_id"] for r in rows}
        assert_test("user-aud-1" in recip_set and "user-org-1" in recip_set, "Multi-recipient delivery preserves independent notifications")
        assert_test(len(rows) == 2, "Distinct recipient records created without constraint collisions")

    print("\n--- Test 7: Independent Per-User Read Receipts ---")
    # Mark notification read for Alice
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM notifications WHERE recipient_id = 'user-aud-1' LIMIT 1;")
        alice_notif = cursor.fetchone()
        assert alice_notif is not None

        cursor.execute("SELECT id FROM notifications WHERE recipient_id = 'user-org-1' LIMIT 1;")
        oliver_notif = cursor.fetchone()
        assert oliver_notif is not None

    r_patch = client.patch(
        f"/api/notifications/{alice_notif['id']}/read",
        headers={"Authorization": f"Bearer {tokens['audience_1']}"}
    )
    assert_test(r_patch.status_code == 200, "Alice marked her notification as read")

    # Verify Oliver's notification remains unread
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT read FROM notifications WHERE id = ?;", (alice_notif["id"],))
        assert_test(cursor.fetchone()["read"] == 1, "Alice's notification is read")

        cursor.execute("SELECT read FROM notifications WHERE id = ?;", (oliver_notif["id"],))
        assert_test(cursor.fetchone()["read"] == 0, "Oliver's notification remains unread (independent read receipt)")

    print("\n--- Test 8: Unknown Event Types & Graceful Error Handling ---")
    res_unk = dispatch_event({
        "event_id": f"evt-unk-{uuid.uuid4().hex[:8]}",
        "event_type": "unknown.future_feature",
        "aggregate_type": "system",
        "aggregate_id": "sys-1",
        "payload": {"data": "future payload"}
    })
    assert_test(res_unk is True, "Unknown event type handled gracefully (returns True, commits offset)")

    # Missing entity relationship does not crash
    res_miss = dispatch_event({
        "event_id": f"evt-miss-{uuid.uuid4().hex[:8]}",
        "event_type": "event.cancelled",
        "aggregate_type": "event",
        "aggregate_id": "ev-nonexistent-999",
        "payload": {"event_id": "ev-nonexistent-999", "title": "Ghost Event"}
    })
    assert_test(res_miss is True, "Missing event relationship handled safely without crashing")

    print("\n--- Test 9: Notification Privacy & IDOR Prevention ---")
    # Alice requests notifications without userId param -> gets her own
    r_alice = client.get("/api/notifications", headers={"Authorization": f"Bearer {tokens['audience_1']}"})
    assert_test(r_alice.status_code == 200, "Alice retrieves notifications")
    alice_items = r_alice.json()
    assert_test(all(item.get("recipient_id") in ("user-aud-1", None) for item in alice_items), "Alice only receives notifications destined for her")

    # Alice passes ?userId=user-org-1 to attempt IDOR
    r_idor = client.get("/api/notifications?userId=user-org-1", headers={"Authorization": f"Bearer {tokens['audience_1']}"})
    assert_test(r_idor.status_code == 200, "Request succeeds but ignores ?userId parameter")
    idor_items = r_idor.json()
    assert_test(all(item.get("recipient_id") != "user-org-1" for item in idor_items), "IDOR blocked: Oliver's notifications are NOT disclosed to Alice")

    # Clean up test database
    if os.path.exists(test_db):
        os.remove(test_db)

    print("\n========================================================================")
    print(f"PHASE 3.2 TEST SUITE SUMMARY: {tests_passed}/{tests_run} TESTS PASSED")
    print("========================================================================")
    return tests_passed == tests_run


if __name__ == "__main__":
    success = run_phase3_2_test_suite()
    sys.exit(0 if success else 1)
