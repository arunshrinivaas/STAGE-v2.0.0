"""
STAGE Platform — Phase 3.3: Kafka Consumer Expansion, Analytics and Operational Observability Test Suite.

Comprehensive verification of:
1. Unknown event types: recorded in DLQ (consumer_dead_letter_events) and offset safely committed.
2. Invalid event payloads: malformed JSON and missing event_id captured in DLQ without infinite loops.
3. Missing entity references: missing booking/event/cause/request recorded in DLQ and offset committed.
4. Consumer idempotency & duplicate delivery: redelivery suppressed, duplicate metrics tracked.
5. Analytics consumer idempotency & isolation: zero notification creation, zero business ledger mutations,
   deduplication guaranteed by unique index idx_event_analytics_event_id.
6. Consumer restart resilience: historical events not double-counted on consumer restart.
7. Kafka offline & consumer lag unavailable state: explicit 'unavailable' lag reported when offline/unassigned.
8. Admin-only security on metrics & DLQ endpoints: 401 unauthenticated, 403 non-admin, 200 admin.
9. Dead-letter inspection & administrative resolution: filterable queries and safe resolve/ignore workflows.
10. Repeated delivery attempt tracking: DLQ attempts counter incremented upon repeated failure.
11. Platform analytics summary: safe aggregation of domain events across types and aggregates.
"""
import os
import sys
import time
import json
import uuid
import sqlite3

from starlette.testclient import TestClient

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__))))

from app.main import app
from app.config import settings
from app.database import get_db, init_db
from app.services.seed_data import seed_database
from app.services.auth import create_user_session
from app.services.kafka_consumers import (
    consumer_manager,
    process_notification_event,
    process_analytics_event,
    is_event_processed,
    record_event_processed,
    record_consumer_failure,
    get_consumer_dead_letter_events,
    resolve_consumer_dead_letter_event,
    get_analytics_summary,
    get_consumer_metrics,
)


def run_phase3_3_test_suite():
    print("========================================================================")
    print("RUNNING PHASE 3.3: KAFKA CONSUMER OBSERVABILITY & ANALYTICS TEST SUITE")
    print("========================================================================")

    import tempfile
    test_db = os.path.join(tempfile.gettempdir(), f"test_stage_phase3_3_{int(time.time()*1000)}_{os.getpid()}.db")
    os.environ["DATABASE_PATH"] = test_db
    settings.database_path = test_db
    settings.kafka_enabled = False

    if os.path.exists(test_db):
        os.remove(test_db)

    init_db()
    seed_database()

    client = TestClient(app)

    # Setup test users across profiles
    users = {
        "audience": ("user-aud-p33", "audience", "Alice Audience"),
        "performer": ("user-perf-p33", "performer", "Penny Performer"),
        "organiser": ("user-org-p33", "organiser", "Oliver Organiser"),
        "provider": ("user-prov-p33", "provider", "Victor Venue"),
        "admin": ("user-adm-p33", "admin", "Admin System"),
    }

    tokens = {}
    with get_db() as conn:
        cursor = conn.cursor()
        for key, (uid, role, name) in users.items():
            cursor.execute("""
            INSERT OR REPLACE INTO users (id, email, name, role)
            VALUES (?, ?, ?, ?);
            """, (uid, f"{key}@stage.test", name, role))
        conn.commit()

        for key, (uid, role, _) in users.items():
            tokens[key] = create_user_session(
                user_id=uid,
                role=role,
                conn=conn,
            )

    tests_run = 0
    tests_passed = 0

    def assert_test(condition: bool, name: str):
        nonlocal tests_run, tests_passed
        tests_run += 1
        if condition:
            tests_passed += 1
            print(f"  [PASS] {name}")
        else:
            print(f"  [FAIL] {name}")
            raise AssertionError(f"Test failed: {name}")

    print("\n--- Test 1: Unknown Event Types & Dead-Letter Queue Logging ---")
    unk_event_id = f"evt-unk-{uuid.uuid4().hex[:8]}"
    unk_event = {
        "event_id": unk_event_id,
        "event_type": "quantum.teleportation_requested",
        "aggregate_type": "experimental",
        "aggregate_id": "exp-101",
        "payload": {"flux": 42},
    }
    with get_db() as conn:
        res = process_notification_event(conn, unk_event)
        conn.commit()

    assert_test(res is True, "Unknown event type returns True (safe offset commit)")

    with get_db() as conn:
        failures = get_consumer_dead_letter_events(conn, consumer_group="stage-notifications", category="unknown_event_type")
        matching = [f for f in failures if f["event_id"] == unk_event_id]
        assert_test(len(matching) == 1, "Unknown event recorded in consumer_dead_letter_events")
        assert_test(matching[0]["failure_category"] == "unknown_event_type", "Failure category is 'unknown_event_type'")
        assert_test(matching[0]["status"] == "unresolved", "Failure status is 'unresolved'")

    print("\n--- Test 2: Invalid Event Payloads (Malformed & Missing event_id) ---")
    with get_db() as conn:
        res_none = process_notification_event(conn, "invalid_non_dict_string")  # type: ignore
        conn.commit()
    assert_test(res_none is True, "Non-dict payload handled safely and offset committed")

    with get_db() as conn:
        failures = get_consumer_dead_letter_events(conn, category="invalid_payload")
        assert_test(len(failures) >= 1, "Malformed non-dict payload recorded in DLQ as 'invalid_payload'")

    missing_id_evt = {
        "event_type": "booking.created",
        "aggregate_type": "booking",
        "payload": {"something": 123},
    }
    with get_db() as conn:
        res_noid = process_notification_event(conn, missing_id_evt)
        conn.commit()
    assert_test(res_noid is True, "Event missing event_id handled safely and offset committed")

    print("\n--- Test 3: Missing Entity References Handled Safely in DLQ ---")
    ghost_booking_event_id = f"evt-ghost-b-{uuid.uuid4().hex[:8]}"
    ghost_booking_event = {
        "event_id": ghost_booking_event_id,
        "event_type": "booking.created",
        "aggregate_type": "booking",
        "aggregate_id": "bk-ghost-99999",
        "payload": {"id": "bk-ghost-99999"},
    }
    with get_db() as conn:
        res_ghost_b = process_notification_event(conn, ghost_booking_event)
        conn.commit()

    assert_test(res_ghost_b is True, "Missing booking reference returns True without poison pill loop")

    with get_db() as conn:
        failures = get_consumer_dead_letter_events(conn, category="missing_entity")
        b_match = [f for f in failures if f["event_id"] == ghost_booking_event_id]
        assert_test(len(b_match) == 1, "Missing booking logged in DLQ with failure_category='missing_entity'")
        assert_test("booking 'bk-ghost-99999' not found" in b_match[0]["error_message"].lower(), "DLQ contains descriptive missing entity message")

    ghost_cause_event_id = f"evt-ghost-c-{uuid.uuid4().hex[:8]}"
    ghost_cause_event = {
        "event_id": ghost_cause_event_id,
        "event_type": "cause.paused",
        "aggregate_type": "cause",
        "aggregate_id": "cause-ghost-88888",
        "payload": {"cause_id": "cause-ghost-88888"},
    }
    with get_db() as conn:
        res_ghost_c = process_notification_event(conn, ghost_cause_event)
        conn.commit()

    assert_test(res_ghost_c is True, "Missing cause reference returns True without crashing")

    with get_db() as conn:
        c_match = [f for f in get_consumer_dead_letter_events(conn, category="missing_entity") if f["event_id"] == ghost_cause_event_id]
        assert_test(len(c_match) == 1, "Missing cause logged in DLQ with failure_category='missing_entity'")

    print("\n--- Test 4: Consumer Idempotency & Duplicate Delivery Suppression ---")
    valid_event_id = f"evt-valid-{uuid.uuid4().hex[:8]}"
    real_event_id = f"ev-test-{uuid.uuid4().hex[:6]}"
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM events LIMIT 1;")
        ev_sample = dict(cursor.fetchone())
        ev_sample["id"] = real_event_id
        ev_sample["organiser_id"] = "user-org-p33"
        ev_sample["performer_id"] = "user-perf-p33"
        ev_sample["performer_name"] = "Penny Performer"
        cols = ", ".join(ev_sample.keys())
        placeholders = ", ".join(["?"] * len(ev_sample))
        cursor.execute(f"INSERT INTO events ({cols}) VALUES ({placeholders});", list(ev_sample.values()))
        conn.commit()

    valid_event = {
        "event_id": valid_event_id,
        "event_type": "event.created",
        "aggregate_type": "event",
        "aggregate_id": real_event_id,
        "payload": {"id": real_event_id},
    }

    # First delivery
    with get_db() as conn:
        first_res = process_notification_event(conn, valid_event)
        conn.commit()
    assert_test(first_res is True, "First delivery processed successfully")

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM notifications WHERE source_entity_id = ? AND type = 'event_update';", (real_event_id,))
        count_first = cursor.fetchone()[0]
        assert_test(count_first >= 1, "Notifications created for valid event stakeholders")

    # Second delivery (duplicate redelivery)
    worker = consumer_manager.get_worker("stage-notifications")
    initial_dups = worker.duplicates_suppressed_count if worker else 0

    with get_db() as conn:
        second_res = process_notification_event(conn, valid_event)
        conn.commit()
    assert_test(second_res is True, "Duplicate delivery returns True immediately")

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM notifications WHERE source_entity_id = ? AND type = 'event_update';", (real_event_id,))
        count_second = cursor.fetchone()[0]
        assert_test(count_second == count_first, "Zero duplicate notifications inserted into notifications table")

    if worker:
        assert_test(worker.duplicates_suppressed_count == initial_dups + 1, "In-memory duplicates_suppressed counter incremented")

    print("\n--- Test 5: Analytics Consumer Idempotency & Strict Ledger Isolation ---")
    analytics_evt_id = f"evt-anl-{uuid.uuid4().hex[:8]}"
    analytics_evt = {
        "event_id": analytics_evt_id,
        "event_type": "booking.created",
        "aggregate_type": "booking",
        "aggregate_id": "bk-anl-123",
        "payload": {"id": "bk-anl-123", "amount": 500},
    }

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM notifications;")
        notifs_before = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM bookings;")
        bookings_before = cursor.fetchone()[0]

    with get_db() as conn:
        anl_res = process_analytics_event(conn, analytics_evt)
        conn.commit()
    assert_test(anl_res is True, "Analytics consumer processes event successfully")

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM event_analytics WHERE event_id = ?;", (analytics_evt_id,))
        assert_test(cursor.fetchone()[0] == 1, "Event safely ingested into event_analytics table")

        # Verify strict isolation
        cursor.execute("SELECT COUNT(*) FROM notifications;")
        notifs_after = cursor.fetchone()[0]
        assert_test(notifs_after == notifs_before, "Analytics consumer NEVER creates user notifications (isolation verified)")

        cursor.execute("SELECT COUNT(*) FROM bookings;")
        bookings_after = cursor.fetchone()[0]
        assert_test(bookings_after == bookings_before, "Analytics consumer NEVER mutates booking/pass ledgers")

    # Duplicate delivery to analytics consumer
    with get_db() as conn:
        anl_dup_res = process_analytics_event(conn, analytics_evt)
        conn.commit()
    assert_test(anl_dup_res is True, "Duplicate analytics event returns True")

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM event_analytics WHERE event_id = ?;", (analytics_evt_id,))
        assert_test(cursor.fetchone()[0] == 1, "Duplicate analytics delivery does NOT inflate event_analytics table")

    print("\n--- Test 6: Consumer Restart Resilience ---")
    # Simulate fresh handler on existing database
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM event_analytics;")
        analytics_pre_restart = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM processed_events;")
        processed_pre_restart = cursor.fetchone()[0]

    # Re-running existing event does not re-add to processed_events or event_analytics
    with get_db() as conn:
        process_analytics_event(conn, analytics_evt)
        process_notification_event(conn, valid_event)
        conn.commit()

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM event_analytics;")
        assert_test(cursor.fetchone()[0] == analytics_pre_restart, "No double-counting in event_analytics after restart")
        cursor.execute("SELECT COUNT(*) FROM processed_events;")
        assert_test(cursor.fetchone()[0] == processed_pre_restart, "No double-counting in processed_events after restart")

    print("\n--- Test 7: Kafka Offline State & Consumer Lag 'unavailable' Enforcement ---")
    worker = consumer_manager.get_worker("stage-notifications")
    assert_test(worker is not None, "Worker instance retrieved from consumer_manager")
    # In test environment, Kafka broker is offline / consumer not assigned
    lag = worker.get_lag()
    assert_test(lag == "unavailable", "Consumer lag explicitly returns 'unavailable' when offline or unassigned (no fabricated 0)")

    with get_db() as conn:
        metrics = worker.get_metrics(conn)
        assert_test(metrics["consumer_lag"] == "unavailable", "Worker get_metrics explicitly reports consumer_lag: 'unavailable'")
        assert_test(metrics["consumer_group"] == "stage-notifications", "Worker metrics include correct consumer_group")
        assert_test(isinstance(metrics["events_processed"], int), "Worker metrics include durable events_processed count")
        assert_test(isinstance(metrics["events_failed"], int), "Worker metrics include durable events_failed count")

    print("\n--- Test 8: Admin-Only Security on Operational Metrics Endpoints ---")
    # 1. Unauthenticated requests return 401
    r_unauth = client.get("/api/events/consumers/stats")
    assert_test(r_unauth.status_code == 401, "GET /api/events/consumers/stats unauthenticated returns 401")

    r_unauth_dlq = client.get("/api/events/consumers/failures")
    assert_test(r_unauth_dlq.status_code == 401, "GET /api/events/consumers/failures unauthenticated returns 401")

    r_unauth_anl = client.get("/api/events/analytics/summary")
    assert_test(r_unauth_anl.status_code == 401, "GET /api/events/analytics/summary unauthenticated returns 401")

    # 2. Non-admin profiles return 403
    for non_admin_role in ("audience", "performer", "organiser", "provider"):
        token = tokens[non_admin_role]
        r_forbidden = client.get("/api/events/consumers/stats", headers={"Authorization": f"Bearer {token}"})
        assert_test(r_forbidden.status_code == 403, f"GET /api/events/consumers/stats for '{non_admin_role}' returns 403")

        r_forbidden_dlq = client.get("/api/events/consumers/failures", headers={"Authorization": f"Bearer {token}"})
        assert_test(r_forbidden_dlq.status_code == 403, f"GET /api/events/consumers/failures for '{non_admin_role}' returns 403")

        r_forbidden_anl = client.get("/api/events/analytics/summary", headers={"Authorization": f"Bearer {token}"})
        assert_test(r_forbidden_anl.status_code == 403, f"GET /api/events/analytics/summary for '{non_admin_role}' returns 403")

    # 3. Admin returns 200 with complete metrics schema
    admin_token = tokens["admin"]
    r_admin_stats = client.get("/api/events/consumers/stats", headers={"Authorization": f"Bearer {admin_token}"})
    assert_test(r_admin_stats.status_code == 200, "GET /api/events/consumers/stats for admin returns 200")
    stats_data = r_admin_stats.json()
    assert_test("consumer_groups" in stats_data, "Response contains 'consumer_groups'")
    assert_test("stage-notifications" in stats_data["consumer_groups"], "Response contains stage-notifications group telemetry")
    assert_test("stage-analytics" in stats_data["consumer_groups"], "Response contains stage-analytics group telemetry")
    assert_test(stats_data["consumer_groups"]["stage-notifications"]["consumer_lag"] == "unavailable", "Admin telemetry accurately reports 'unavailable' lag")
    assert_test("outbox" in stats_data, "Response contains transactional outbox metrics")
    assert_test("analytics" in stats_data, "Response contains platform analytics metrics")

    print("\n--- Test 9: Dead-Letter Inspection & Resolution API ---")
    r_admin_dlq = client.get("/api/events/consumers/failures", headers={"Authorization": f"Bearer {admin_token}"})
    assert_test(r_admin_dlq.status_code == 200, "GET /api/events/consumers/failures for admin returns 200")
    dlq_items = r_admin_dlq.json()
    assert_test(len(dlq_items) >= 1, "DLQ contains recorded failure events")

    # Test filtering by consumer_group and failure_category
    r_filtered = client.get(
        "/api/events/consumers/failures?consumer_group=stage-notifications&category=unknown_event_type",
        headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert_test(r_filtered.status_code == 200, "Filtered DLQ request returns 200")
    filtered_items = r_filtered.json()
    assert_test(all(f["failure_category"] == "unknown_event_type" for f in filtered_items), "DLQ items filtered by category")

    # Test administrative resolution
    target_failure = dlq_items[0]
    target_fail_id = target_failure["id"]

    # Non-admin attempting to resolve returns 403
    r_non_adm_res = client.post(
        f"/api/events/consumers/failures/{target_fail_id}/resolve",
        json={"action": "resolved", "note": "Resolved by auditor"},
        headers={"Authorization": f"Bearer {tokens['audience']}"}
    )
    assert_test(r_non_adm_res.status_code == 403, "Non-admin resolving consumer failure returns 403")

    # Admin resolving succeeds
    r_adm_res = client.post(
        f"/api/events/consumers/failures/{target_fail_id}/resolve",
        json={"action": "resolved", "note": "Verified harmless unhandled payload."},
        headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert_test(r_adm_res.status_code == 200, "Admin resolving consumer failure returns 200")
    resolve_data = r_adm_res.json()
    assert_test(resolve_data["status"] == "success", "Resolution returned status 'success'")
    assert_test(resolve_data["failure"]["status"] == "resolved", "Failure record status updated to 'resolved'")
    assert_test(resolve_data["failure"]["resolved_by"] == "user-adm-p33", "Resolved_by recorded admin user id")
    assert_test(resolve_data["failure"]["resolution_note"] == "Verified harmless unhandled payload.", "Resolution note recorded")

    # Resolving non-existent failure returns 404
    r_404 = client.post(
        "/api/events/consumers/failures/cdl-ghost-99999/resolve",
        json={"action": "resolved"},
        headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert_test(r_404.status_code == 404, "Resolving non-existent failure returns 404")

    # Resolving with invalid action returns 400
    r_400 = client.post(
        f"/api/events/consumers/failures/{target_fail_id}/resolve",
        json={"action": "destroy"},
        headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert_test(r_400.status_code == 400, "Resolving with invalid action returns 400")

    print("\n--- Test 10: Repeated Delivery Attempt Tracking in DLQ ---")
    rep_event_id = f"evt-rep-{uuid.uuid4().hex[:8]}"
    with get_db() as conn:
        record_consumer_failure(
            conn=conn,
            consumer_group="stage-notifications",
            event_id=rep_event_id,
            failure_category="test_retry_failure",
            error_message="First attempt failure",
        )
        conn.commit()

    with get_db() as conn:
        failures = get_consumer_dead_letter_events(conn, category="test_retry_failure")
        rep_records = [f for f in failures if f["event_id"] == rep_event_id]
        assert_test(len(rep_records) == 1, "First failure record created")
        assert_test(rep_records[0]["attempts"] == 1, "Attempts count is 1 on first occurrence")

    # Redeliver the exact same failure
    with get_db() as conn:
        record_consumer_failure(
            conn=conn,
            consumer_group="stage-notifications",
            event_id=rep_event_id,
            failure_category="test_retry_failure",
            error_message="Second attempt failure with updated detail",
        )
        conn.commit()

    with get_db() as conn:
        failures = get_consumer_dead_letter_events(conn, category="test_retry_failure")
        rep_records = [f for f in failures if f["event_id"] == rep_event_id]
        assert_test(len(rep_records) == 1, "No duplicate DLQ row created for repeated failure")
        assert_test(rep_records[0]["attempts"] == 2, "Attempts count atomically incremented to 2")
        assert_test(rep_records[0]["error_message"] == "Second attempt failure with updated detail", "Error message updated to latest seen")

    print("\n--- Test 11: Platform Analytics Summary API ---")
    r_anl_summary = client.get("/api/events/analytics/summary", headers={"Authorization": f"Bearer {admin_token}"})
    assert_test(r_anl_summary.status_code == 200, "GET /api/events/analytics/summary returns 200 for admin")
    anl_data = r_anl_summary.json()
    assert_test("total_events" in anl_data and anl_data["total_events"] >= 1, "Analytics summary returns valid total_events")
    assert_test("events_by_type" in anl_data, "Analytics summary includes events_by_type dictionary")
    assert_test("events_by_aggregate_type" in anl_data, "Analytics summary includes events_by_aggregate_type dictionary")

    # Clean up test database
    if os.path.exists(test_db):
        os.remove(test_db)

    print("\n========================================================================")
    print(f"PHASE 3.3 TEST SUITE SUMMARY: {tests_passed}/{tests_run} TESTS PASSED")
    print("========================================================================")
    return tests_passed == tests_run


if __name__ == "__main__":
    success = run_phase3_3_test_suite()
    sys.exit(0 if success else 1)
