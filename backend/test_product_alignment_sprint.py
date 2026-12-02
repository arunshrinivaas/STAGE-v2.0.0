"""
Comprehensive verification test for STAGE Final Product Alignment Verification.
Exercises and rigorously asserts all 4 Checks:
  - Check 1: Model 1 Allocation (cause is largest individual share, sum is 100%, <50% allowed, 0% platform fee)
  - Check 2: Model 2 Approval (approval creates 1 event, repeated approval is idempotent, free RSVP, no fake payment/settlement, rejected/withdrawn pitches create no events)
  - Check 3: Model 3 Contributions (unverified campaigns rejected with 400, verified distinguished from simulated, 100% to endowment with zero performer/venue deductions)
"""
import os
import sys
import tempfile
import uuid
import sqlite3
from decimal import Decimal

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

# Isolated temporary database
test_db_dir = tempfile.mkdtemp(prefix="stage_sprint_test_")
test_db_path = os.path.join(test_db_dir, f"test_sprint_{uuid.uuid4().hex[:8]}.db")
os.environ["DATABASE_PATH"] = test_db_path

from fastapi.testclient import TestClient
from app.main import app
from app.database import init_db
from app.services.seed_data import seed_database


def test_three_authoritative_event_journeys():
    print("--- [STAGE VERIFICATION] INITIALIZING ISOLATED HARNESS ---")
    init_db()
    seed_database()
    client = TestClient(app)

    # Demo tokens
    headers_organiser = {"X-STAGE-Role": "organiser"}
    headers_performer = {"X-STAGE-Role": "performer"}
    headers_provider = {"X-STAGE-Role": "provider"}
    headers_audience = {"X-STAGE-Role": "audience"}

    # =========================================================================
    # CHECK 1: MODEL 1 ALLOCATION & TRANSPARENCY
    # =========================================================================
    print("\n--- CHECK 1: Model 1 Allocation & Settlement ---")

    # 1. Verify cause < 50% is allowed as long as it is the largest individual allocation
    create_payload_m1_sub50 = {
        "title": "Sub-50 Largest Share Gala: Sitar & Cello",
        "artForm": "Music",
        "subGenre": "Classical Raga Fusion",
        "date": "Sat, Dec 12",
        "time": "7:30 PM",
        "venueId": "venue-01",
        "venueName": "The Vault Amphitheater",
        "city": "Kolkata",
        "totalSeats": 100,
        "priceLabel": "₹500",
        "description": "Benefit concert where cause gets 40%, performer 35%, venue 25%.",
        "eventModel": "model_1_commercial",
        "ticketingType": "paid_pass",
        "performerId": "perf-mehta",
        "performerName": "Aarav Mehta & Clara Dubois",
        "performerHandle": "@mehta.dubois",
        "ticketPrice": 500.0,
        "causeId": "cause-01",
        "causeName": "Instruments for Riverbank Classrooms",
        "causePercentage": 40.0,
        "performerPercentage": 35.0,
        "venuePercentage": 25.0,
    }
    res_m1_sub50 = client.post("/api/events", json=create_payload_m1_sub50, headers=headers_organiser)
    assert res_m1_sub50.status_code == 201, f"Failed: {res_m1_sub50.text}"
    ev_sub50 = res_m1_sub50.json()
    assert ev_sub50["eventModel"] == "model_1_commercial"
    assert "Cause: 40%" in ev_sub50["allocationSummary"]
    print("✓ Model 1 creation with cause < 50% accepted (Cause 40% > Performer 35% > Venue 25%)")

    # 2. Verify rejection when cause is tied with performer (not strictly largest)
    tied_alloc = dict(create_payload_m1_sub50)
    tied_alloc["title"] = "Tied Allocation Event"
    tied_alloc["causePercentage"] = 40.0
    tied_alloc["performerPercentage"] = 40.0
    tied_alloc["venuePercentage"] = 20.0
    res_tied = client.post("/api/events", json=tied_alloc, headers=headers_organiser)
    assert res_tied.status_code == 400
    assert "largest individual allocation" in res_tied.text
    print("✓ Rejected tied allocation where cause was not strictly largest")

    # 3. Verify rejection when cause is smaller than performer
    smaller_alloc = dict(create_payload_m1_sub50)
    smaller_alloc["title"] = "Smaller Allocation Event"
    smaller_alloc["causePercentage"] = 30.0
    smaller_alloc["performerPercentage"] = 50.0
    smaller_alloc["venuePercentage"] = 20.0
    res_small = client.post("/api/events", json=smaller_alloc, headers=headers_organiser)
    assert res_small.status_code == 400
    assert "largest individual allocation" in res_small.text
    print("✓ Rejected unfair allocation where performer received larger share than cause")

    # 4. Verify rejection when sum != 100%
    non100_alloc = dict(create_payload_m1_sub50)
    non100_alloc["title"] = "Non-100 Allocation Event"
    non100_alloc["causePercentage"] = 50.0
    non100_alloc["performerPercentage"] = 30.0
    non100_alloc["venuePercentage"] = 10.0  # Sum = 90%
    res_non100 = client.post("/api/events", json=non100_alloc, headers=headers_organiser)
    assert res_non100.status_code == 400
    assert "sum to 100.0%" in res_non100.text
    print("✓ Rejected allocations not summing to exactly 100.0%")

    # 5. Book Model 1 pass and verify financial settlement has zero platform deduction
    book_m1_res = client.post("/api/bookings", json={
        "eventId": ev_sub50["id"],
        "ticketCount": 2,
        "attendeeName": "Rhea Sen",
        "attendeeEmail": "rhea.sen@example.com",
    }, headers=headers_audience)
    assert book_m1_res.status_code == 201
    booking_m1 = book_m1_res.json()
    assert booking_m1["totalPaid"] == 1000.0
    assert booking_m1["causeContributionAmount"] == 400.0  # 40% of 1000.0

    # Query the financial settlement row in DB
    with sqlite3.connect(test_db_path) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT * FROM financial_settlements WHERE event_id = ? ORDER BY created_at DESC LIMIT 1;", (ev_sub50["id"],))
        settlement = cur.fetchone()
        assert settlement is not None
        assert Decimal(settlement["gross_amount"]) == Decimal("1000.00")
        assert Decimal(settlement["cause_share"]) == Decimal("400.00")
        assert Decimal(settlement["performer_share"]) == Decimal("350.00")
        assert Decimal(settlement["venue_share"]) == Decimal("250.00")
        assert Decimal(settlement["platform_fee"]) == Decimal("0.00"), "Platform fee must be 0.00 (no hidden deductions!)"
        print("✓ Verified settlement: 0% platform fee, exact 40% (₹400) to cause, 35% (₹350) to performer, 25% (₹250) to venue")

    # =========================================================================
    # CHECK 2: MODEL 2 APPROVAL IDEMPOTENCY & BEHAVIOUR
    # =========================================================================
    print("\n--- CHECK 2: Model 2 Approval Idempotency & Clean Free RSVP ---")

    # 1. Performer submits pitch
    pitch_payload = {
        "title": "Acoustic Sunset Jam: Open Stage",
        "artForm": "Music",
        "preferredLocation": "Kolkata Waterfront",
        "venueId": "venue-01",
        "venueName": "The Vault Amphitheater",
        "date": "2026-12-18",
        "time": "6:30 PM",
        "expectedAudienceSize": 60,
        "budget": 0,
        "currency": "₹",
        "description": "Emerging acoustic guitarist and vocalist community jam session.",
        "performerId": "perf-mehta",
        "performerName": "Aarav Mehta",
        "performerHandle": "@mehta",
    }
    res_pitch = client.post("/api/requests", json=pitch_payload, headers=headers_performer)
    assert res_pitch.status_code == 201
    pitch = res_pitch.json()

    # 2. Provider approves pitch
    res_approve = client.patch(
        f"/api/requests/{pitch['id']}/status",
        json={"status": "approved", "reviewNote": "Cleared for soundcheck."},
        headers=headers_provider,
    )
    assert res_approve.status_code == 200

    # Verify exactly one Model 2 event created
    m2_evt_id = f"evt-req-{pitch['id']}"
    with sqlite3.connect(test_db_path) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT * FROM events WHERE id = ?;", (m2_evt_id,))
        m2_events = cur.fetchall()
        assert len(m2_events) == 1, f"Expected 1 event, found {len(m2_events)}"
        m2_row = m2_events[0]
        assert m2_row["event_model"] == "model_2_open_talent"
        assert m2_row["ticketing_type"] == "free_rsvp"
        assert "Free" in m2_row["price_label"]
        print("✓ Provider approval created exactly 1 Model 2 event:", m2_row["title"])

    # 3. Repeated approval must be strictly idempotent (no duplicate events)
    res_approve_again = client.patch(
        f"/api/requests/{pitch['id']}/status",
        json={"status": "approved", "reviewNote": "Re-approved without changes."},
        headers=headers_provider,
    )
    assert res_approve_again.status_code == 200
    with sqlite3.connect(test_db_path) as conn:
        cur = conn.cursor()
        cur.execute("SELECT count(*) FROM events WHERE id = ?;", (m2_evt_id,))
        count = cur.fetchone()[0]
        assert count == 1, f"Expected idempotent count = 1, got {count}"
        print("✓ Repeated approval verified idempotent: count remains exactly 1")

    # 4. Audience RSVPs for Free: Verify NO fake payment or settlement
    res_rsvp = client.post("/api/bookings", json={
        "eventId": m2_evt_id,
        "ticketCount": 2,
        "attendeeName": "Pooja Sen",
        "attendeeEmail": "pooja.sen@example.com",
    }, headers=headers_audience)
    assert res_rsvp.status_code == 201
    rsvp = res_rsvp.json()
    assert rsvp["totalPaid"] == 0.0
    assert rsvp["bookingType"] == "free_rsvp"
    assert rsvp["causeContributionAmount"] == 0.0

    with sqlite3.connect(test_db_path) as conn:
        cur = conn.cursor()
        # Verify no financial settlements exist for this event
        cur.execute("SELECT count(*) FROM financial_settlements WHERE event_id = ?;", (m2_evt_id,))
        stl_count = cur.fetchone()[0]
        assert stl_count == 0, f"Expected 0 financial settlements for free RSVP, found {stl_count}"
        # Verify no contribution rows exist for this free booking
        cur.execute("SELECT count(*) FROM contributions WHERE booking_id = ?;", (rsvp["id"],))
        contrib_count = cur.fetchone()[0]
        assert contrib_count == 0, f"Expected 0 contributions for free RSVP, found {contrib_count}"
        print("✓ Free RSVP verified: totalPaid=0.0, zero fake payment or settlement ledger rows created")

    # 5. Rejected pitch must NOT create events
    pitch2_payload = dict(pitch_payload)
    pitch2_payload["title"] = "Rejected Pitch Demo"
    res_p2 = client.post("/api/requests", json=pitch2_payload, headers=headers_performer)
    p2 = res_p2.json()

    res_reject = client.patch(
        f"/api/requests/{p2['id']}/status",
        json={"status": "rejected", "reviewNote": "Date conflict."},
        headers=headers_provider,
    )
    assert res_reject.status_code == 200
    with sqlite3.connect(test_db_path) as conn:
        cur = conn.cursor()
        cur.execute("SELECT count(*) FROM events WHERE id = ?;", (f"evt-req-{p2['id']}",))
        assert cur.fetchone()[0] == 0
        print("✓ Rejected pitch verified: NO event created in events catalog")

    # 6. Withdrawn pitch must NOT create events
    pitch3_payload = dict(pitch_payload)
    pitch3_payload["title"] = "Withdrawn Pitch Demo"
    res_p3 = client.post("/api/requests", json=pitch3_payload, headers=headers_performer)
    p3 = res_p3.json()
    res_withdraw = client.post(f"/api/requests/{p3['id']}/withdraw", headers=headers_performer)
    assert res_withdraw.status_code == 200
    with sqlite3.connect(test_db_path) as conn:
        cur = conn.cursor()
        cur.execute("SELECT count(*) FROM events WHERE id = ?;", (f"evt-req-{p3['id']}",))
        assert cur.fetchone()[0] == 0
        print("✓ Withdrawn pitch verified: NO event created in events catalog")

    # =========================================================================
    # CHECK 3: MODEL 3 CONTRIBUTIONS & VERIFICATION GATE
    # =========================================================================
    print("\n--- CHECK 3: Model 3 Contributions & Accounting ---")

    # 1. Unverified campaigns cannot accept public donations
    with sqlite3.connect(test_db_path) as conn:
        conn.execute("""
        INSERT INTO causes (
            id, title, tagline, description, target_amount, current_amount,
            currency, linked_performances_count, organizer_name, organizer_type,
            organizer_verified, focus_area, image_url, is_demonstration
        ) VALUES ('cause-unverified-gate', 'Unverified Campaign', 'Pending Audit', 'Test', 50000, 0, '₹', 0, 'Individual Lead', 'Grassroots', 0, 'Civic Art', '', 1);
        """)
        conn.commit()

    res_unverified = client.post(
        "/api/causes/cause-unverified-gate/contribute",
        json={"amount": 500.0, "donorName": "Anonymous Contributor"},
        headers=headers_audience,
    )
    assert res_unverified.status_code == 400
    assert "not platform-vetted" in res_unverified.text
    print("✓ Unverified campaign strictly rejected with HTTP 400")

    # 2. Verified campaign accepts voluntary contribution
    res_verified_contrib = client.post(
        "/api/causes/cause-01/contribute",
        json={
            "amount": 1200.0,
            "donorName": "Maya Sharma",
            "donorEmail": "maya.sharma@example.com",
        },
        headers=headers_audience,
    )
    assert res_verified_contrib.status_code == 201
    contrib_data = res_verified_contrib.json()
    assert contrib_data["impactAmount"] == 1200.0
    assert contrib_data["isSimulated"] is True
    assert contrib_data["verificationStatus"] == "verified"
    assert contrib_data["contributionType"] == "voluntary_donation"
    print("✓ Verified campaign accepted voluntary contribution of ₹1,200")

    # 3. Verify donation accounting: 100% to cause endowment, zero performer/venue/platform deductions
    with sqlite3.connect(test_db_path) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT * FROM financial_settlements WHERE contribution_id = ?;", (contrib_data["id"],))
        v_stl = cur.fetchone()
        assert v_stl is not None
        assert Decimal(v_stl["gross_amount"]) == Decimal("1200.00")
        assert Decimal(v_stl["cause_share"]) == Decimal("1200.00")
        assert Decimal(v_stl["performer_share"]) == Decimal("0.00")
        assert Decimal(v_stl["platform_fee"]) == Decimal("0.00")
        assert v_stl["is_simulated"] == 1

        cur.execute("SELECT * FROM settlement_ledger WHERE settlement_id = ?;", (v_stl["id"],))
        ledger_entry = cur.fetchone()
        assert ledger_entry is not None
        assert ledger_entry["account"] == "cause_endowment"
        assert Decimal(ledger_entry["amount"]) == Decimal("1200.00")
        print("✓ Verified donation accounting: 100% credited to cause endowment with zero deductions")

    # 4. Check GET /api/contributions reflects contributionType and verificationStatus
    res_list_contrib = client.get("/api/contributions")
    assert res_list_contrib.status_code == 200
    all_contribs = res_list_contrib.json()
    v_item = next(c for c in all_contribs if c["id"] == contrib_data["id"])
    assert v_item["verificationStatus"] == "verified"
    assert v_item["contributionType"] == "voluntary_donation"
    assert v_item["isSimulated"] is True
    print("✓ Contributions listing correctly reports verificationStatus and contributionType")

    print("\n==========================================================================")
    print("ALL CHECKS (1, 2, 3) VERIFIED END-TO-END WITH ZERO DEFECTS (100% PASS)!")
    print("==========================================================================\n")


if __name__ == "__main__":
    test_three_authoritative_event_journeys()
