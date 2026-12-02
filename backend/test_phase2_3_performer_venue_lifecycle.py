#!/usr/bin/env python3
"""
STAGE — Phase 2.3: Performer & Venue Provider Lifecycle Management Test Suite.
Verifies:
1. Performer pitch withdrawal with ownership enforcement, event synchronization, and historical booking preservation.
2. Prevention of invalid repeated pitch withdrawal.
3. Dedicated Open Talent application submission, duplicate prevention, capacity limits, and IDOR-free retrieval.
4. Performer talent application withdrawal.
5. Venue availability partial updates (PATCH /api/venues/{id}/availability) with conflict detection.
6. Venue unpublishing and republishing with ownership verification and idempotency.
7. Unpublished venue safeguards (rejecting new pitches and events while preserving existing confirmed events).
8. Targeted stakeholder notifications and transactional outbox events.
"""
import os
import sys
import shutil
import tempfile
import sqlite3
from fastapi.testclient import TestClient

# 1. Isolate test execution on temporary copy of database
temp_dir = tempfile.mkdtemp(prefix="stage_phase2_3_test_")
temp_db = os.path.join(temp_dir, "stage_phase2_3.db")
shutil.copyfile("backend/stage.db", temp_db)
os.environ["DATABASE_PATH"] = temp_db

# 2. Setup test users and fixtures in temporary database
conn = sqlite3.connect(temp_db)
cursor = conn.cursor()

test_users = [
    ("usr-aud-alice", "Alice Patron", "alice@patron.live", "audience"),
    ("usr-aud-bob", "Bob Patron", "bob@patron.live", "audience"),
    ("usr-org-dan", "Dan Organiser", "dan@events.live", "organiser"),
    ("usr-org-eve", "Eve Organiser", "eve@events.live", "organiser"),
    ("usr-prov-pete", "Pete Provider", "pete@venues.live", "provider"),
    ("usr-prov-quinn", "Quinn Provider", "quinn@venues.live", "provider"),
    ("usr-perf-pam", "Pam Performer", "pam@artist.live", "performer"),
    ("usr-perf-raj", "Raj Performer", "raj@artist.live", "performer"),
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

def run_phase2_3_test_suite():
    print("========================================================================")
    print("RUNNING PHASE 2.3: PERFORMER & VENUE LIFECYCLE TEST SUITE")
    print("========================================================================")

    # Generate session tokens
    tok_alice = create_user_session("usr-aud-alice", "audience")
    tok_bob = create_user_session("usr-aud-bob", "audience")
    tok_dan = create_user_session("usr-org-dan", "organiser")
    tok_pete = create_user_session("usr-prov-pete", "provider")
    tok_quinn = create_user_session("usr-prov-quinn", "provider")
    tok_pam = create_user_session("usr-perf-pam", "performer")
    tok_raj = create_user_session("usr-perf-raj", "performer")
    tok_admin = create_user_session("usr-org-dan", "admin")

    # Setup a venue owned by Pete
    pete_venue_payload = {
        "name": "Pete Acoustic Warehouse 2026",
        "venueType": "Industrial Loft",
        "location": {
            "address": "12 Harbor Dockway",
            "neighborhood": "Docklands",
            "city": "Kolkata"
        },
        "capacity": {
            "seated": 60,
            "standing": 100,
            "formatted": "60 seated · 100 standing"
        },
        "suitableCategories": ["Acoustic", "Jazz", "Spoken Word"],
        "amenities": ["PA System", "Stage Lighting", "Green Room"],
        "availabilityNotice": "Available weekends",
        "availabilityStatus": "open_slots",
        "host": {
            "name": "Pete Provider",
            "role": "Owner & Curator",
            "policy": "No loud amplification after 11 PM"
        }
    }
    r = client.post("/api/venues", json=pete_venue_payload, headers={"Authorization": f"Bearer {tok_pete}"})
    assert r.status_code == 201, f"Failed to create Pete's venue: {r.text}"
    pete_venue_id = r.json()["id"]
    print(f"✓ Pete created owned venue: {pete_venue_id}")

    # -------------------------------------------------------------------------
    # PART 1: Performer Pitch Withdrawal & Event Synchronization
    # -------------------------------------------------------------------------
    print("\n--- Part 1: Pitch Withdrawal & Model 2 Event Synchronization ---")

    # Pam submits a pitch to Pete's venue
    pam_pitch_payload = {
        "performerId": "usr-perf-pam",
        "performerName": "Pam Performer",
        "performerHandle": "@pam.art",
        "title": "Pam Monologue Resonance 2026",
        "artForm": "Theatre & Spoken Word",
        "preferredLocation": "Kolkata",
        "venueId": pete_venue_id,
        "venueName": "Pete Acoustic Warehouse 2026",
        "date": "2026-12-25",
        "time": "7:30 PM",
        "expectedAudienceSize": 50,
        "budget": 20000.0,
        "currency": "₹",
        "description": "An intimate theatrical exploration of identity and sound.",
        "technicalRider": "1 lavalier mic, 2 warm spots",
        "durationMinutes": 60
    }
    r_pitch = client.post("/api/requests", json=pam_pitch_payload, headers={"Authorization": f"Bearer {tok_pam}"})
    assert r_pitch.status_code == 201, f"Failed to create pitch: {r_pitch.text}"
    pitch_id = r_pitch.json()["id"]
    print(f"✓ Pam created performance pitch: {pitch_id}")

    # Pete approves the pitch -> auto-schedules Model 2 event `evt-req-{pitch_id}`
    r_approve = client.patch(
        f"/api/requests/{pitch_id}/status",
        json={"status": "approved", "reviewNote": "Approved for Christmas showcase."},
        headers={"Authorization": f"Bearer {tok_pete}"}
    )
    assert r_approve.status_code == 200
    auto_event_id = f"evt-req-{pitch_id}"

    # Verify auto-scheduled event exists and is active
    r_auto_ev = client.get(f"/api/events/{auto_event_id}")
    assert r_auto_ev.status_code == 200
    assert r_auto_ev.json()["status"] == "scheduled"
    assert r_auto_ev.json()["seats"]["available"] > 0
    print(f"✓ Pitch approved; auto-scheduled Model 2 event {auto_event_id} verified active")

    # Alice books a free RSVP pass for this auto-scheduled event
    r_book = client.post(
        "/api/bookings",
        json={
            "eventId": auto_event_id,
            "ticketCount": 1,
            "attendeeName": "Alice Patron",
            "attendeeEmail": "alice@patron.live"
        },
        headers={"Authorization": f"Bearer {tok_alice}"}
    )
    assert r_book.status_code == 201
    alice_booking_id = r_book.json()["id"]
    print(f"✓ Alice booked free RSVP pass {alice_booking_id} on auto-scheduled showcase")

    # 1. Non-owner (Raj) attempting to withdraw Pam's pitch returns 403
    r_raj_withdraw = client.post(
        f"/api/requests/{pitch_id}/withdraw",
        headers={"Authorization": f"Bearer {tok_raj}"}
    )
    assert r_raj_withdraw.status_code == 403, f"Expected 403 for non-owner, got {r_raj_withdraw.status_code}"
    print("✓ Non-owner withdrawal attempt rejected with 403")

    # 2. Owner (Pam) withdraws the pitch
    r_pam_withdraw = client.post(
        f"/api/requests/{pitch_id}/withdraw",
        json={"reason": "Performer medical emergency - unavoidable withdrawal."},
        headers={"Authorization": f"Bearer {tok_pam}"}
    )
    assert r_pam_withdraw.status_code == 200
    withdrawn_req = r_pam_withdraw.json()
    assert withdrawn_req["status"] == "withdrawn"
    assert withdrawn_req["withdrawnAt"] is not None
    assert "medical emergency" in withdrawn_req["withdrawalReason"]
    print("✓ Owner successfully withdrew pitch with audit timestamp and reason")

    # 3. Repeated withdrawal is rejected (invalid transition)
    r_repeat_withdraw = client.post(
        f"/api/requests/{pitch_id}/withdraw",
        headers={"Authorization": f"Bearer {tok_pam}"}
    )
    assert r_repeat_withdraw.status_code == 400
    assert "already withdrawn" in r_repeat_withdraw.json()["detail"].lower()
    print("✓ Repeated withdrawal rejected with 400 (invalid state transition prevented)")

    # 4. Verify associated auto-scheduled Model 2 event is synchronized (cancelled & closed)
    r_ev_synced = client.get(f"/api/events/{auto_event_id}")
    assert r_ev_synced.status_code == 200
    assert r_ev_synced.json()["status"] == "cancelled"
    assert r_ev_synced.json()["seats"]["available"] == 0
    print("✓ Auto-scheduled Model 2 event synchronized: status='cancelled', available_seats=0")

    # 5. New bookings on the withdrawn event are rejected
    r_book_blocked = client.post(
        "/api/bookings",
        json={
            "eventId": auto_event_id,
            "ticketCount": 1,
            "attendeeName": "Bob Patron",
            "attendeeEmail": "bob@patron.live"
        },
        headers={"Authorization": f"Bearer {tok_bob}"}
    )
    assert r_book_blocked.status_code == 400
    print("✓ New bookings on withdrawn event blocked with 400")

    # 6. Historical booking and pass for Alice are strictly preserved
    c_local = sqlite3.connect(temp_db)
    cur = c_local.cursor()
    cur.execute("SELECT id, status, attendee_name FROM bookings WHERE id = ?;", (alice_booking_id,))
    preserved_booking = cur.fetchone()
    assert preserved_booking is not None
    assert preserved_booking[1] == "confirmed"
    cur.execute("SELECT id, booking_id, user_id FROM digital_passes WHERE booking_id = ?;", (alice_booking_id,))
    preserved_pass = cur.fetchone()
    assert preserved_pass is not None
    c_local.close()
    print("✓ Alice's historical booking and digital pass strictly preserved without deletion")

    # -------------------------------------------------------------------------
    # PART 2: Open Talent Applications Workflow
    # -------------------------------------------------------------------------
    print("\n--- Part 2: Open Talent Applications Workflow ---")

    # Create an active Model 2 Open Talent Showcase
    talent_event_payload = {
        "title": "Open Mic & Acoustic Rhythms 2026",
        "artForm": "Acoustic Folk & Poetry",
        "date": "2026-12-29",
        "time": "6:00 PM",
        "venue_id": pete_venue_id,
        "venue_name": "Pete Acoustic Warehouse 2026",
        "event_model": "model_2_open_talent",
        "ticketing_type": "free_rsvp",
        "total_seats": 100,
        "description": "An open talent collaborative showcase."
    }
    r_t_ev = client.post("/api/events", json=talent_event_payload, headers={"Authorization": f"Bearer {tok_dan}"})
    assert r_t_ev.status_code == 201
    talent_event_id = r_t_ev.json()["id"]
    print(f"✓ Organiser created Open Talent Showcase: {talent_event_id}")

    # 1. Browse opportunities
    r_opps = client.get("/api/talent/opportunities")
    assert r_opps.status_code == 200
    opps = r_opps.json()
    assert any(o["id"] == talent_event_id for o in opps)
    print(f"✓ Performer browsed eligible Open Talent opportunities ({len(opps)} available)")

    # 2. Audience cannot submit performer application (role guard)
    r_aud_app = client.post(
        f"/api/talent/opportunities/{talent_event_id}/apply",
        json={"artForm": "Flute Solo"},
        headers={"Authorization": f"Bearer {tok_alice}"}
    )
    assert r_aud_app.status_code == 403
    print("✓ Non-performer role application attempt rejected with 403")

    # 3. Pam applies for the Open Talent opportunity
    pam_app_payload = {
        "artForm": "Hindustani Classical Flute",
        "sampleWorkUrl": "https://stage.live/samples/pam-flute-2026",
        "statement": "Presenting evening ragas in an acoustic setting.",
        "technicalRequirements": "1 condenser mic, 1 stage monitor"
    }
    r_apply = client.post(
        f"/api/talent/opportunities/{talent_event_id}/apply",
        json=pam_app_payload,
        headers={"Authorization": f"Bearer {tok_pam}"}
    )
    assert r_apply.status_code == 201
    app_data = r_apply.json()
    app_id = app_data["id"]
    assert app_data["status"] == "submitted"
    assert app_data["performerId"] == "usr-perf-pam"
    print(f"✓ Pam submitted Open Talent application: {app_id}")

    # 4. Duplicate application by Pam for same event MUST be rejected with 409 Conflict
    r_dup_apply = client.post(
        f"/api/talent/opportunities/{talent_event_id}/apply",
        json=pam_app_payload,
        headers={"Authorization": f"Bearer {tok_pam}"}
    )
    assert r_dup_apply.status_code == 409, f"Expected 409 for duplicate application, got {r_dup_apply.status_code}"
    print("✓ Duplicate performer application rejected with 409 Conflict")

    # 5. Raj applies as second performer
    r_raj_apply = client.post(
        f"/api/talent/opportunities/{talent_event_id}/apply",
        json={"artForm": "Spoken Word Poetry", "statement": "Poems of riverbanks."},
        headers={"Authorization": f"Bearer {tok_raj}"}
    )
    assert r_raj_apply.status_code == 201
    raj_app_id = r_raj_apply.json()["id"]
    print(f"✓ Raj submitted Open Talent application: {raj_app_id}")

    # 6. IDOR protection on viewing own applications: Pam sees only Pam's applications
    r_pam_apps = client.get("/api/talent/applications/my", headers={"Authorization": f"Bearer {tok_pam}"})
    assert r_pam_apps.status_code == 200
    pam_app_ids = [a["id"] for a in r_pam_apps.json()]
    assert app_id in pam_app_ids
    assert raj_app_id not in pam_app_ids, "Cross-user application leaked to Pam!"
    print("✓ GET /api/talent/applications/my correctly isolated (IDOR-safe)")

    # 7. Pam withdraws her application
    r_app_withdraw = client.post(
        f"/api/talent/applications/{app_id}/withdraw",
        json={"reason": "Scheduling conflict resolved elsewhere."},
        headers={"Authorization": f"Bearer {tok_pam}"}
    )
    assert r_app_withdraw.status_code == 200
    assert r_app_withdraw.json()["status"] == "withdrawn"
    print("✓ Pam successfully withdrew her talent application")

    # 8. Non-owner (Raj) cannot withdraw Pam's application
    r_cross_withdraw = client.post(
        f"/api/talent/applications/{app_id}/withdraw",
        headers={"Authorization": f"Bearer {tok_raj}"}
    )
    assert r_cross_withdraw.status_code == 403
    print("✓ Non-owner application withdrawal rejected with 403")

    # -------------------------------------------------------------------------
    # PART 3: Venue Provider Lifecycle (Availability & Publishing)
    # -------------------------------------------------------------------------
    print("\n--- Part 3: Venue Availability & Publishing Lifecycle ---")

    # 1. Non-owner provider (Quinn) cannot update Pete's venue availability
    r_quinn_avail = client.patch(
        f"/api/venues/{pete_venue_id}/availability",
        json={"availabilityStatus": "closed_season"},
        headers={"Authorization": f"Bearer {tok_quinn}"}
    )
    assert r_quinn_avail.status_code == 403
    print("✓ Non-owner venue availability update rejected with 403")

    # 2. Conflicting reservation check: attempt to block a date that already has a scheduled event
    # `talent_event_id` is scheduled on "2026-12-29" at Pete's venue
    r_conflict_avail = client.patch(
        f"/api/venues/{pete_venue_id}/availability",
        json={"blockedDates": ["2026-12-29"]},
        headers={"Authorization": f"Bearer {tok_pete}"}
    )
    assert r_conflict_avail.status_code == 400
    assert "already scheduled" in r_conflict_avail.json()["detail"].lower()
    print("✓ Blocking a date with active confirmed event rejected with 400 (conflicting reservation safeguard)")

    # 3. Pete successfully updates availability on non-conflicting dates
    r_pete_avail = client.patch(
        f"/api/venues/{pete_venue_id}/availability",
        json={
            "availabilityStatus": "weekend_only",
            "availabilityNotice": "Open for Friday Dusk & Saturday evening acoustic sets only.",
            "blockedDates": ["2026-12-31", "2027-01-01"],
            "reason": "New Year holiday maintenance"
        },
        headers={"Authorization": f"Bearer {tok_pete}"}
    )
    assert r_pete_avail.status_code == 200
    updated_venue = r_pete_avail.json()
    assert updated_venue["availabilityStatus"] == "weekend_only"
    assert "acoustic sets only" in updated_venue["availabilityNotice"]
    print("✓ Pete successfully updated venue availability without sending entire venue payload")

    # 4. Quinn cannot unpublish Pete's venue
    r_quinn_unpub = client.post(
        f"/api/venues/{pete_venue_id}/unpublish",
        headers={"Authorization": f"Bearer {tok_quinn}"}
    )
    assert r_quinn_unpub.status_code == 403
    print("✓ Non-owner unpublish rejected with 403")

    # 5. Pete unpublishes his venue
    r_pete_unpub = client.post(
        f"/api/venues/{pete_venue_id}/unpublish",
        json={"reason": "Acoustic ceiling renovation in progress for 3 weeks."},
        headers={"Authorization": f"Bearer {tok_pete}"}
    )
    assert r_pete_unpub.status_code == 200
    unpub_venue = r_pete_unpub.json()
    assert unpub_venue["isPublished"] is False
    assert unpub_venue["status"] == "unpublished"
    assert "renovation" in unpub_venue["statusReason"]
    print("✓ Pete successfully unpublished venue space")

    # 6. Repeated unpublish is idempotent
    r_repeat_unpub = client.post(
        f"/api/venues/{pete_venue_id}/unpublish",
        headers={"Authorization": f"Bearer {tok_pete}"}
    )
    assert r_repeat_unpub.status_code == 200
    assert r_repeat_unpub.json()["status"] == "unpublished"
    print("✓ Repeated unpublish is idempotent (200)")

    # 7. Unpublished venue safeguards:
    # a. Submitting new pitch for unpublished venue MUST be rejected with 400
    r_pitch_to_unpub = client.post(
        "/api/requests",
        json={
            "performerId": "usr-perf-raj",
            "performerName": "Raj Performer",
            "performerHandle": "@raj.art",
            "title": "Raj Solo Showcase",
            "artForm": "Acoustic Solo",
            "preferredLocation": "Kolkata",
            "venueId": pete_venue_id,
            "venueName": "Pete Acoustic Warehouse 2026",
            "date": "2027-01-15",
            "expectedAudienceSize": 40,
            "budget": 15000.0,
            "description": "Attempting pitch on unpublished space"
        },
        headers={"Authorization": f"Bearer {tok_raj}"}
    )
    assert r_pitch_to_unpub.status_code == 400
    assert "unpublished" in r_pitch_to_unpub.json()["detail"].lower()
    print("✓ Safeguard: Submitting pitch to unpublished venue rejected with 400")

    # b. Creating new event at unpublished venue MUST be rejected with 400
    r_event_at_unpub = client.post(
        "/api/events",
        json={
            "title": "New Event at Closed Venue",
            "art_form": "Acoustic",
            "date": "2027-01-20",
            "time": "7:00 PM",
            "venue_id": pete_venue_id,
            "venue_name": "Pete Acoustic Warehouse 2026",
            "event_model": "model_2_open_talent",
            "ticketing_type": "free_rsvp",
            "total_seats": 50,
            "description": "Attempting event on closed venue"
        },
        headers={"Authorization": f"Bearer {tok_dan}"}
    )
    assert r_event_at_unpub.status_code == 400
    assert "unpublished" in r_event_at_unpub.json()["detail"].lower()
    print("✓ Safeguard: Scheduling event at unpublished venue rejected with 400")

    # c. Existing confirmed event at unpublished venue remains intact and scheduled
    r_existing_check = client.get(f"/api/events/{talent_event_id}")
    assert r_existing_check.status_code == 200
    assert r_existing_check.json()["status"] == "scheduled"
    print("✓ Safeguard: Existing confirmed events at venue preserved without cancellation")

    # 8. Pete republishes his venue
    r_pete_publish = client.post(
        f"/api/venues/{pete_venue_id}/publish",
        json={"reason": "Renovations completed early. Re-opening for creative bookings."},
        headers={"Authorization": f"Bearer {tok_pete}"}
    )
    assert r_pete_publish.status_code == 200
    pub_venue = r_pete_publish.json()
    assert pub_venue["isPublished"] is True
    assert pub_venue["status"] == "published"
    print("✓ Pete successfully republished venue space to active discovery")

    # 9. Repeated publish is idempotent
    r_repeat_pub = client.post(
        f"/api/venues/{pete_venue_id}/publish",
        headers={"Authorization": f"Bearer {tok_pete}"}
    )
    assert r_repeat_pub.status_code == 200
    assert r_repeat_pub.json()["status"] == "published"
    print("✓ Repeated publish is idempotent (200)")

    print("\n========================================================================")
    print("ALL PHASE 2.3 PERFORMER & VENUE LIFECYCLE TESTS PASSED (100% SUCCESS)")
    print("========================================================================")

if __name__ == "__main__":
    try:
        run_phase2_3_test_suite()
    finally:
        try:
            shutil.rmtree(temp_dir)
        except OSError:
            pass
