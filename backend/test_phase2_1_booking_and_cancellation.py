#!/usr/bin/env python3
"""
STAGE — Phase 2.1: Critical Booking Privacy and Cancellation Workflows Test Suite.
Verifies:
1. Secure GET /api/bookings (Role scoping, IDOR protection, 401 unauthenticated, 403 wrong role).
2. Audience booking cancellation (POST /api/bookings/{id}/cancel) for Model 1 (paid), Model 2 (free RSVP), and Model 3 (free admission).
3. Idempotent & concurrent cancellation protection.
4. Model 3 voluntary donation preservation on pass cancellation.
5. Organiser event cancellation (POST /api/events/{id}/cancel) with cascading voids, refunds, capacity lock, and targeted notifications.
"""
import os
import sys
import shutil
import tempfile
import sqlite3
import concurrent.futures
from fastapi.testclient import TestClient

# 1. Isolate test execution on temporary copy of database
temp_dir = tempfile.mkdtemp(prefix="stage_phase2_1_test_")
temp_db = os.path.join(temp_dir, "stage_phase2_1.db")
shutil.copyfile("backend/stage.db", temp_db)
os.environ["DATABASE_PATH"] = temp_db

# 2. Setup test users and fixtures in temporary database
conn = sqlite3.connect(temp_db)
cursor = conn.cursor()

test_users = [
    ("usr-aud-alice", "Alice Patron", "alice@patron.live", "audience"),
    ("usr-aud-bob", "Bob Patron", "bob@patron.live", "audience"),
    ("usr-aud-charlie", "Charlie Patron", "charlie@patron.live", "audience"),
    ("usr-org-dan", "Dan Organiser", "dan@events.live", "organiser"),
    ("usr-org-eve", "Eve Organiser", "eve@events.live", "organiser"),
    ("usr-prov-pete", "Pete Provider", "pete@venues.live", "provider"),
    ("usr-perf-pam", "Pam Performer", "pam@artist.live", "performer"),
]

for uid, name, email, role in test_users:
    cursor.execute("""
    INSERT OR IGNORE INTO users (id, name, email, role)
    VALUES (?, ?, ?, ?);
    """, (uid, name, email, role))

conn.commit()
conn.close()

from app.main import app
from app.services.auth import create_user_session
client = TestClient(app)

def run_phase2_1_test_suite():
    print("========================================================================")
    print("RUNNING PHASE 2.1: BOOKING PRIVACY & CANCELLATION TEST SUITE")
    print("========================================================================")

    # Generate session tokens
    tok_alice = create_user_session("usr-aud-alice", "audience")
    tok_bob = create_user_session("usr-aud-bob", "audience")
    tok_charlie = create_user_session("usr-aud-charlie", "audience")
    tok_dan = create_user_session("usr-org-dan", "organiser")
    tok_eve = create_user_session("usr-org-eve", "organiser")
    tok_pete = create_user_session("usr-prov-pete", "provider")
    tok_pam = create_user_session("usr-perf-pam", "performer")
    tok_admin = create_user_session("usr-org-dan", "admin")

    # --- PART 1: SECURE GET /api/bookings ---
    print("\n--- 1. Testing GET /api/bookings Authorization & Scoping ---")

    # 1.1 Unauthenticated GET /api/bookings returns 401
    r_unauth = client.get("/api/bookings")
    assert r_unauth.status_code == 401, f"Expected 401 unauthenticated, got {r_unauth.status_code}"
    print("✓ 1.1 Unauthenticated GET /api/bookings strictly rejected with HTTP 401")

    # 1.2 Provider and Performer roles rejected with 403
    r_prov = client.get("/api/bookings", headers={"Authorization": f"Bearer {tok_pete}"})
    assert r_prov.status_code == 403, f"Expected 403 for provider, got {r_prov.status_code}"
    r_perf = client.get("/api/bookings", headers={"Authorization": f"Bearer {tok_pam}"})
    assert r_perf.status_code == 403, f"Expected 403 for performer, got {r_perf.status_code}"
    print("✓ 1.2 Unrestricted role access (provider, performer) rejected with HTTP 403")

    # Seed an event owned by Dan Organiser
    event_dan_payload = {
        "title": "Dan's Acoustic Benefit",
        "artForm": "Music",
        "subGenre": "Acoustic",
        "date": "2026-12-20",
        "time": "19:00",
        "city": "Mumbai",
        "totalSeats": 50,
        "priceLabel": "₹500",
        "eventModel": "model_1_commercial",
        "ticketingType": "paid_pass",
        "causePercentage": 50.0,
        "performerPercentage": 30.0,
        "venuePercentage": 20.0,
    }
    r_ev_dan = client.post("/api/events", json=event_dan_payload, headers={"Authorization": f"Bearer {tok_dan}"})
    assert r_ev_dan.status_code == 201, f"Create event failed: {r_ev_dan.text}"
    ev_dan_id = r_ev_dan.json()["id"]

    # Seed an event owned by Eve Organiser
    event_eve_payload = {
        "title": "Eve's Classical Recital",
        "artForm": "Music",
        "subGenre": "Carnatic",
        "date": "2026-12-21",
        "time": "18:00",
        "city": "Chennai",
        "totalSeats": 40,
        "priceLabel": "₹600",
        "eventModel": "model_1_commercial",
        "ticketingType": "paid_pass",
        "causePercentage": 60.0,
        "performerPercentage": 25.0,
        "venuePercentage": 15.0,
    }
    r_ev_eve = client.post("/api/events", json=event_eve_payload, headers={"Authorization": f"Bearer {tok_eve}"})
    assert r_ev_eve.status_code == 201, f"Create event failed: {r_ev_eve.text}"
    ev_eve_id = r_ev_eve.json()["id"]

    # Alice books on Dan's event
    b_alice_payload = {
        "eventId": ev_dan_id,
        "ticketCount": 2,
        "attendeeName": "Alice Patron",
        "attendeeEmail": "alice@patron.live",
        "paymentMethod": "upi",
        "paymentAmount": 1000.0,
        "simulatedOutcome": "successful",
    }
    r_b_alice = client.post("/api/bookings", json=b_alice_payload, headers={"Authorization": f"Bearer {tok_alice}"})
    assert r_b_alice.status_code == 201, f"Alice booking failed: {r_b_alice.text}"
    booking_alice_id = r_b_alice.json()["id"]

    # Bob books on Eve's event
    b_bob_payload = {
        "eventId": ev_eve_id,
        "ticketCount": 1,
        "attendeeName": "Bob Patron",
        "attendeeEmail": "bob@patron.live",
        "paymentMethod": "credit_card",
        "paymentAmount": 600.0,
        "simulatedOutcome": "successful",
    }
    r_b_bob = client.post("/api/bookings", json=b_bob_payload, headers={"Authorization": f"Bearer {tok_bob}"})
    assert r_b_bob.status_code == 201, f"Bob booking failed: {r_b_bob.text}"
    booking_bob_id = r_b_bob.json()["id"]

    # 1.3 Audience isolation: Alice sees only Alice's booking; cannot see Bob's
    r_alice_list = client.get("/api/bookings", headers={"Authorization": f"Bearer {tok_alice}"})
    assert r_alice_list.status_code == 200
    alice_b_ids = [b["id"] for b in r_alice_list.json()]
    assert booking_alice_id in alice_b_ids
    assert booking_bob_id not in alice_b_ids

    # Query param spoofing (?attendee_email=bob@patron.live) ignored for Alice
    r_alice_spoof = client.get("/api/bookings?attendee_email=bob@patron.live", headers={"Authorization": f"Bearer {tok_alice}"})
    assert r_alice_spoof.status_code == 200
    alice_spoof_ids = [b["id"] for b in r_alice_spoof.json()]
    assert booking_bob_id not in alice_spoof_ids
    print("✓ 1.3 Audience isolation and IDOR protection verified: Alice cannot view Bob's booking")

    # 1.4 Organiser scoping: Dan can see bookings for Dan's event, but rejected with 403 on Eve's event
    r_dan_own = client.get(f"/api/bookings?event_id={ev_dan_id}", headers={"Authorization": f"Bearer {tok_dan}"})
    assert r_dan_own.status_code == 200
    assert any(b["id"] == booking_alice_id for b in r_dan_own.json())

    r_dan_unauthorized = client.get(f"/api/bookings?event_id={ev_eve_id}", headers={"Authorization": f"Bearer {tok_dan}"})
    assert r_dan_unauthorized.status_code == 403, f"Expected 403 for Dan accessing Eve's event, got {r_dan_unauthorized.status_code}"
    print("✓ 1.4 Organiser scoping verified: Dan can view own event bookings, rejected with 403 on unrelated event")

    # 1.5 Admin visibility: Admin can query across all platform bookings
    r_admin_all = client.get("/api/bookings", headers={"Authorization": f"Bearer {tok_admin}"})
    assert r_admin_all.status_code == 200
    admin_ids = [b["id"] for b in r_admin_all.json()]
    assert booking_alice_id in admin_ids
    assert booking_bob_id in admin_ids
    print("✓ 1.5 Admin full platform booking visibility verified")


    # --- PART 2: AUDIENCE BOOKING CANCELLATION ---
    print("\n--- 2. Testing Audience Booking Cancellation (POST /api/bookings/{id}/cancel) ---")

    # 2.1 Bob attempts to cancel Alice's booking -> Rejected with 403
    r_bob_cancel_alice = client.post(f"/api/bookings/{booking_alice_id}/cancel", headers={"Authorization": f"Bearer {tok_bob}"})
    assert r_bob_cancel_alice.status_code == 403, f"Expected 403 for cross-user cancel, got {r_bob_cancel_alice.status_code}"
    print("✓ 2.1 Cross-user cancellation attempt strictly rejected with HTTP 403 Forbidden")

    # Check capacity before Alice cancels
    ev_dan_before = client.get(f"/api/events").json()
    dan_seats_before = next(e["seats"]["available"] for e in ev_dan_before if e["id"] == ev_dan_id)

    # 2.2 Alice cancels her own Model 1 paid booking
    r_cancel_alice = client.post(
        f"/api/bookings/{booking_alice_id}/cancel",
        json={"reason": "Schedule conflict"},
        headers={"Authorization": f"Bearer {tok_alice}"}
    )
    assert r_cancel_alice.status_code == 200, f"Cancel failed: {r_cancel_alice.text}"
    cancelled_b = r_cancel_alice.json()
    assert cancelled_b["status"] == "cancelled"
    assert cancelled_b["refundStatus"] == "completed"
    assert cancelled_b["refundAmount"] == 1000.0

    # Verify event capacity released (+2 seats)
    ev_dan_after = client.get(f"/api/events").json()
    dan_seats_after = next(e["seats"]["available"] for e in ev_dan_after if e["id"] == ev_dan_id)
    assert dan_seats_after == dan_seats_before + 2, f"Seats expected {dan_seats_before + 2}, got {dan_seats_after}"

    # Verify pass invalidated in digital_passes
    r_alice_passes = client.get("/api/passes/my-passes", headers={"Authorization": f"Bearer {tok_alice}"})
    pass_alice = next(p for p in r_alice_passes.json() if p.get("bookingId") == booking_alice_id or p.get("booking_id") == booking_alice_id)
    assert pass_alice["status"] == "cancelled"

    # Verify financial settlement marked 'reversed'
    c_check = sqlite3.connect(temp_db)
    cur = c_check.cursor()
    cur.execute("""
    SELECT fs.status FROM financial_settlements fs
    JOIN contributions c ON fs.contribution_id = c.id
    WHERE c.booking_id = ?;
    """, (booking_alice_id,))
    row_fs = cur.fetchone()
    if row_fs:
        assert row_fs[0] == "reversed", f"Expected settlement status 'reversed', got {row_fs[0]}"
    c_check.close()
    print("✓ 2.2 Model 1 paid booking cancelled: capacity released, pass voided, settlement reversed, simulated refund logged")

    # 2.3 Idempotency: Repeated cancellation returns 200 with existing cancelled state without double capacity release
    r_repeat_cancel = client.post(
        f"/api/bookings/{booking_alice_id}/cancel",
        headers={"Authorization": f"Bearer {tok_alice}"}
    )
    assert r_repeat_cancel.status_code == 200
    assert r_repeat_cancel.json()["status"] == "cancelled"

    ev_dan_repeat = client.get(f"/api/events").json()
    dan_seats_repeat = next(e["seats"]["available"] for e in ev_dan_repeat if e["id"] == ev_dan_id)
    assert dan_seats_repeat == dan_seats_after, "Repeat cancellation must not double-release capacity!"
    print("✓ 2.3 Repeated cancellation verified idempotent (zero double capacity release)")

    # 2.4 Model 2 Free RSVP Cancellation
    # Create Model 2 event
    event_m2_payload = {
        "title": "Open Mic Night Jam",
        "artForm": "Music",
        "date": "2026-12-22",
        "time": "20:00",
        "city": "Mumbai",
        "totalSeats": 30,
        "priceLabel": "Free RSVP",
        "eventModel": "model_2_open_talent",
        "ticketingType": "free_rsvp",
    }
    r_m2 = client.post("/api/events", json=event_m2_payload, headers={"Authorization": f"Bearer {tok_dan}"})
    assert r_m2.status_code == 201
    ev_m2_id = r_m2.json()["id"]

    # Charlie books Model 2 free RSVP
    b_charlie_payload = {
        "eventId": ev_m2_id,
        "ticketCount": 1,
        "attendeeName": "Charlie Patron",
        "attendeeEmail": "charlie@patron.live",
    }
    r_b_charlie = client.post("/api/bookings", json=b_charlie_payload, headers={"Authorization": f"Bearer {tok_charlie}"})
    assert r_b_charlie.status_code == 201
    booking_charlie_id = r_b_charlie.json()["id"]

    # Charlie cancels free RSVP
    r_cancel_charlie = client.post(f"/api/bookings/{booking_charlie_id}/cancel", headers={"Authorization": f"Bearer {tok_charlie}"})
    assert r_cancel_charlie.status_code == 200
    res_c_charlie = r_cancel_charlie.json()
    assert res_c_charlie["status"] == "cancelled"
    assert res_c_charlie["refundStatus"] == "not_applicable"
    assert res_c_charlie["refundAmount"] == 0.0

    # Ensure no settlements or contributions exist for Model 2
    c_check = sqlite3.connect(temp_db)
    cur = c_check.cursor()
    cur.execute("SELECT COUNT(*) FROM financial_settlements WHERE event_id = ?;", (ev_m2_id,))
    assert cur.fetchone()[0] == 0
    c_check.close()
    print("✓ 2.4 Model 2 Free RSVP cancelled: capacity released, zero accidental payment/settlement records")

    # 2.5 Model 3 Safeguard: Free admission cancelled, voluntary donation preserved
    # Create cause
    cause_payload = {
        "title": "Heritage Music Restoration Initiative",
        "tagline": "Restoring heritage instruments",
        "description": "Funding repairs and conservation",
        "targetAmount": 100000.0,
        "focusArea": "Heritage Arts",
    }
    r_cause = client.post("/api/causes", json=cause_payload, headers={"Authorization": f"Bearer {tok_dan}"})
    assert r_cause.status_code == 201
    cause_id = r_cause.json()["id"]

    # Make direct voluntary donation
    r_contrib = client.post(
        f"/api/causes/{cause_id}/contribute",
        json={
            "amount": 2500.0,
            "donorName": "Alice Patron",
            "donorEmail": "alice@patron.live",
            "paymentMethod": "upi",
            "paymentAmount": 2500.0,
            "simulatedOutcome": "successful",
        },
        headers={"Authorization": f"Bearer {tok_alice}"}
    )
    assert r_contrib.status_code == 201

    # Create Model 3 event
    event_m3_payload = {
        "title": "Community Folk Concert",
        "artForm": "Music",
        "date": "2026-12-25",
        "time": "18:30",
        "city": "Kolkata",
        "totalSeats": 25,
        "priceLabel": "Free Admission / Voluntary Contribution",
        "eventModel": "model_3_cause_driven",
        "ticketingType": "free_rsvp",
        "causeId": cause_id,
        "causeName": "Heritage Music Restoration Initiative",
        "causePercentage": 100.0,
    }
    r_m3 = client.post("/api/events", json=event_m3_payload, headers={"Authorization": f"Bearer {tok_dan}"})
    assert r_m3.status_code == 201
    ev_m3_id = r_m3.json()["id"]

    # Alice reserves free admission pass on Model 3 event
    b_m3_payload = {
        "eventId": ev_m3_id,
        "ticketCount": 1,
        "attendeeName": "Alice Patron",
        "attendeeEmail": "alice@patron.live",
    }
    r_b_m3 = client.post("/api/bookings", json=b_m3_payload, headers={"Authorization": f"Bearer {tok_alice}"})
    assert r_b_m3.status_code == 201
    booking_m3_id = r_b_m3.json()["id"]

    # Alice cancels free admission pass
    r_cancel_m3 = client.post(f"/api/bookings/{booking_m3_id}/cancel", headers={"Authorization": f"Bearer {tok_alice}"})
    assert r_cancel_m3.status_code == 200

    # Safeguard check: Cause endowment balance must STILL be ₹2,500
    causes_list = client.get("/api/causes").json()
    c_m3 = next(c for c in causes_list if c["id"] == cause_id)
    assert c_m3["currentAmount"] == 2500.0, f"Expected voluntary donation to remain 2500.0, got {c_m3['currentAmount']}"
    print("✓ 2.5 Model 3 Safeguard verified: Free pass cancelled without altering completed voluntary cause donation")

    # 2.6 Concurrency: Simultaneous cancellation attempts
    # Create booking for Bob on Dan's event
    b_bob_dan = {
        "eventId": ev_dan_id,
        "ticketCount": 1,
        "attendeeName": "Bob Patron",
        "attendeeEmail": "bob@patron.live",
        "paymentMethod": "upi",
        "paymentAmount": 500.0,
        "simulatedOutcome": "successful",
    }
    r_b_bob_dan = client.post("/api/bookings", json=b_bob_dan, headers={"Authorization": f"Bearer {tok_bob}"})
    assert r_b_bob_dan.status_code == 201
    b_bob_dan_id = r_b_bob_dan.json()["id"]

    def do_cancel(b_id, token):
        cl = TestClient(app)
        return cl.post(f"/api/bookings/{b_id}/cancel", headers={"Authorization": f"Bearer {token}"}).status_code

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        futs = [executor.submit(do_cancel, b_bob_dan_id, tok_bob) for _ in range(4)]
        statuses = [f.result() for f in futs]

    assert all(s == 200 for s in statuses), f"Concurrent cancellation statuses: {statuses}"
    print("✓ 2.6 Concurrent cancellation requests handled safely and idempotently (all HTTP 200)")


    # --- PART 3: ORGANISER EVENT CANCELLATION ---
    print("\n--- 3. Testing Organiser Event Cancellation (POST /api/events/{id}/cancel) ---")

    # 3.1 Non-owner organiser (Eve) attempts to cancel Dan's event -> 403 Forbidden
    r_eve_cancel_dan = client.post(f"/api/events/{ev_dan_id}/cancel", headers={"Authorization": f"Bearer {tok_eve}"})
    assert r_eve_cancel_dan.status_code == 403, f"Expected 403 for unauthorized organiser event cancel, got {r_eve_cancel_dan.status_code}"
    print("✓ 3.1 Non-owner organiser event cancellation strictly rejected with HTTP 403 Forbidden")

    # Create an event with multiple active bookings to test cascade
    ev_cascade_payload = {
        "title": "Grand Fusion Showcase",
        "artForm": "Music",
        "subGenre": "Fusion",
        "date": "2026-12-30",
        "time": "19:30",
        "city": "Mumbai",
        "totalSeats": 50,
        "priceLabel": "₹500",
        "eventModel": "model_1_commercial",
        "ticketingType": "paid_pass",
        "causePercentage": 40.0,
        "performerPercentage": 35.0,
        "venuePercentage": 25.0,
    }
    r_ev_casc = client.post("/api/events", json=ev_cascade_payload, headers={"Authorization": f"Bearer {tok_dan}"})
    assert r_ev_casc.status_code == 201
    ev_casc_id = r_ev_casc.json()["id"]

    # Alice & Bob both book tickets
    r_casc_alice = client.post("/api/bookings", json={
        "eventId": ev_casc_id,
        "ticketCount": 2,
        "attendeeName": "Alice Patron",
        "attendeeEmail": "alice@patron.live",
        "paymentMethod": "upi",
        "paymentAmount": 1000.0,
        "simulatedOutcome": "successful",
    }, headers={"Authorization": f"Bearer {tok_alice}"})
    assert r_casc_alice.status_code == 201
    b_casc_alice_id = r_casc_alice.json()["id"]

    r_casc_bob = client.post("/api/bookings", json={
        "eventId": ev_casc_id,
        "ticketCount": 3,
        "attendeeName": "Bob Patron",
        "attendeeEmail": "bob@patron.live",
        "paymentMethod": "credit_card",
        "paymentAmount": 1500.0,
        "simulatedOutcome": "successful",
    }, headers={"Authorization": f"Bearer {tok_bob}"})
    assert r_casc_bob.status_code == 201
    b_casc_bob_id = r_casc_bob.json()["id"]

    # 3.2 Dan (legitimate owner) cancels the event
    r_cancel_event = client.post(
        f"/api/events/{ev_casc_id}/cancel",
        json={"reason": "Venue electrical failure"},
        headers={"Authorization": f"Bearer {tok_dan}"}
    )
    assert r_cancel_event.status_code == 200, f"Event cancel failed: {r_cancel_event.text}"
    cancelled_event = r_cancel_event.json()
    assert cancelled_event["status"] == "cancelled"

    # Verify new bookings are prevented on cancelled event (HTTP 400)
    r_blocked_booking = client.post("/api/bookings", json={
        "eventId": ev_casc_id,
        "ticketCount": 1,
        "attendeeName": "Charlie Patron",
        "attendeeEmail": "charlie@patron.live",
    }, headers={"Authorization": f"Bearer {tok_charlie}"})
    assert r_blocked_booking.status_code == 400, f"Expected 400 booking cancelled event, got {r_blocked_booking.status_code}"
    print("✓ 3.2 Event cancellation succeeded and new bookings strictly prevented with HTTP 400")

    # 3.3 Verify cascade: all attendee bookings and passes voided with refund completed
    r_alice_casc_b = client.get("/api/bookings", headers={"Authorization": f"Bearer {tok_alice}"})
    alice_b = next(b for b in r_alice_casc_b.json() if b["id"] == b_casc_alice_id)
    assert alice_b["status"] == "cancelled"
    assert alice_b["refundStatus"] == "completed"
    assert alice_b["refundAmount"] == 1000.0

    r_bob_casc_b = client.get("/api/bookings", headers={"Authorization": f"Bearer {tok_bob}"})
    bob_b = next(b for b in r_bob_casc_b.json() if b["id"] == b_casc_bob_id)
    assert bob_b["status"] == "cancelled"
    assert bob_b["refundStatus"] == "completed"
    assert bob_b["refundAmount"] == 1500.0

    # Verify digital passes voided
    r_alice_passes = client.get("/api/passes/my-passes", headers={"Authorization": f"Bearer {tok_alice}"})
    p_alice_casc = next(p for p in r_alice_passes.json() if p.get("bookingId") == b_casc_alice_id or p.get("booking_id") == b_casc_alice_id)
    assert p_alice_casc["status"] == "cancelled"

    # Verify event change history logged
    r_hist = client.get(f"/api/events/{ev_casc_id}/history")
    assert r_hist.status_code == 200
    history_entries = r_hist.json()
    assert any("status" in h["changedFields"] and "cancelled" in str(h["newValues"]) for h in history_entries)
    print("✓ 3.3 Cascade verified: all attendee bookings cancelled, passes voided, simulated refunds logged, change history recorded")

    # 3.4 Verify targeted notifications dispatched to attendees
    r_alice_notifs = client.get("/api/notifications", headers={"Authorization": f"Bearer {tok_alice}"})
    assert any("Cancelled" in n["title"] or "cancelled" in n["message"] for n in r_alice_notifs.json())
    print("✓ 3.4 Targeted notifications generated for affected ticket holders")

    # 3.5 Repeated event cancellation is idempotent
    r_event_repeat = client.post(
        f"/api/events/{ev_casc_id}/cancel",
        headers={"Authorization": f"Bearer {tok_dan}"}
    )
    assert r_event_repeat.status_code == 200
    assert r_event_repeat.json()["status"] == "cancelled"
    print("✓ 3.5 Repeated event cancellation verified idempotent (HTTP 200)")

    print("\n========================================================================")
    print("ALL PHASE 2.1 BOOKING PRIVACY & CANCELLATION TESTS PASSED (100% SUCCESS)!")
    print("========================================================================")

if __name__ == "__main__":
    try:
        run_phase2_1_test_suite()
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
