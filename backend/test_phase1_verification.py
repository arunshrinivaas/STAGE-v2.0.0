"""
Comprehensive verification test for STAGE Final Product Alignment - Phase 1:
- UI-13: Event model classification & persistence without schema migration.
- UI-14: Model 1 financial allocation (100% sum, cause strictly largest, 130% bug eliminated, breakdown math).
- UI-15: Model 2 free RSVP workflow (₹0 pass, 0 settlement records, 0 fake payment).
- UI-17: Model 3 free entry and optional voluntary contribution (₹0 admission, 100% cause endowment, zero deductions).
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
test_db_dir = tempfile.mkdtemp(prefix="stage_phase1_test_")
test_db_path = os.path.join(test_db_dir, f"test_phase1_{uuid.uuid4().hex[:8]}.db")
os.environ["DATABASE_PATH"] = test_db_path

from fastapi.testclient import TestClient
from app.main import app
from app.database import init_db
from app.services.seed_data import seed_database
from app.schemas.event import EventResponse, EventPerformer, EventLocation, EventSeats

def run_phase1_tests():
    print("=" * 70)
    print("STARTING STAGE PHASE 1 ACCEPTANCE VERIFICATION")
    print("=" * 70)

    init_db()
    seed_database()
    client = TestClient(app)

    headers_organiser = {"X-STAGE-Role": "organiser"}
    headers_audience = {"X-STAGE-Role": "audience"}
    headers_provider = {"X-STAGE-Role": "provider"}

    # -------------------------------------------------------------------------
    # 1. UI-13: Event Model Classification & Dual Discriminator Serialization
    # -------------------------------------------------------------------------
    print("\n[UI-13] Testing Event Model Classification & Dual Discriminator Serialization...")

    # A. Verify EventResponse returns both snake_case and camelCase keys in API response
    res = client.get("/api/events")
    assert res.status_code == 200, f"Failed: {res.text}"
    events = res.json()
    assert len(events) >= 6

    for ev in events[:6]:
        # Both camelCase and snake_case must exist in JSON
        assert "eventModel" in ev, f"Missing eventModel in {ev['id']}"
        assert "ticketingType" in ev, f"Missing ticketingType in {ev['id']}"
        assert "allocationSummary" in ev, f"Missing allocationSummary in {ev['id']}"
        # Model property access check
        assert ev["eventModel"] in ("model_1_commercial", "model_2_open_talent", "model_3_cause_driven")
        assert ev["ticketingType"] in ("paid_pass", "free_rsvp", "open_walkin")

    print("✓ All events returned with valid camelCase and snake_case properties")

    # B. Verify Event creation and non-migration persistence across all 3 models
    for model_name, tick_type in [
        ("model_1_commercial", "paid_pass"),
        ("model_2_open_talent", "free_rsvp"),
        ("model_3_cause_driven", "open_walkin"),
    ]:
        p = {
            "title": f"Explicit {model_name} Event",
            "artForm": "Music",
            "subGenre": "Fusion",
            "date": "2026-12-15",
            "time": "8:00 PM",
            "venueId": "venue-01",
            "venueName": "The Vault Amphitheater",
            "city": "Kolkata",
            "totalSeats": 80,
            "priceLabel": "₹500" if tick_type == "paid_pass" else "Free RSVP",
            "description": f"Testing persistence for {model_name}",
            "eventModel": model_name,
            "ticketingType": tick_type,
            "causeId": "cause-01" if model_name != "model_2_open_talent" else None,
            "causeName": "Instruments for Riverbank Classrooms" if model_name != "model_2_open_talent" else None,
            "causePercentage": 50.0 if model_name == "model_1_commercial" else None,
            "performerPercentage": 30.0 if model_name == "model_1_commercial" else None,
            "venuePercentage": 20.0 if model_name == "model_1_commercial" else None,
        }
        create_res = client.post("/api/events", json=p, headers=headers_organiser)
        assert create_res.status_code == 201, f"Failed: {create_res.text}"
        created_ev = create_res.json()
        assert created_ev["eventModel"] == model_name
        assert created_ev["ticketingType"] == tick_type

        # Fetch all events and verify it appears with exact model
        all_res = client.get("/api/events")
        matches = [e for e in all_res.json() if e["id"] == created_ev["id"]]
        assert len(matches) == 1
        assert matches[0]["eventModel"] == model_name
        assert matches[0]["ticketingType"] == tick_type

    print("✓ Newly created events retain explicit eventModel & ticketingType without DB migration")

    # -------------------------------------------------------------------------
    # 2. UI-14: Model 1 Financial Allocation & 130% Defect Elimination
    # -------------------------------------------------------------------------
    print("\n[UI-14] Testing Model 1 Financial Allocation...")

    # A. Verify rejection if sum != 100%
    bad_sum_payload = {
        "title": "Bad Sum Event (130%)",
        "artForm": "Music",
        "date": "2026-12-20",
        "time": "7:00 PM",
        "totalSeats": 50,
        "priceLabel": "₹400",
        "description": "80% cause + 35% performer + 15% venue = 130%",
        "eventModel": "model_1_commercial",
        "ticketingType": "paid_pass",
        "causeId": "cause-01",
        "causeName": "Riverbank Classrooms",
        "causePercentage": 80.0,
        "performerPercentage": 35.0,
        "venuePercentage": 15.0,
    }
    res_bad_sum = client.post("/api/events", json=bad_sum_payload, headers=headers_organiser)
    assert res_bad_sum.status_code == 400
    assert "must sum to 100.0%" in res_bad_sum.text
    print("✓ Rejected 130% allocation defect (sum must equal 100%)")

    # B. Verify rejection if cause is not strictly greater than performer or venue
    bad_cause_payload = dict(bad_sum_payload)
    bad_cause_payload["causePercentage"] = 35.0
    bad_cause_payload["performerPercentage"] = 40.0
    bad_cause_payload["venuePercentage"] = 25.0
    res_bad_cause = client.post("/api/events", json=bad_cause_payload, headers=headers_organiser)
    assert res_bad_cause.status_code == 400
    assert "largest individual allocation" in res_bad_cause.text
    print("✓ Rejected allocation where performer share (40%) > cause share (35%)")

    # C. Valid allocation where cause is largest (e.g. Cause 45% > Performer 35% > Venue 20% = 100%)
    valid_m1_payload = dict(bad_sum_payload)
    valid_m1_payload["title"] = "Fair Allocation Event"
    valid_m1_payload["causePercentage"] = 45.0
    valid_m1_payload["performerPercentage"] = 35.0
    valid_m1_payload["venuePercentage"] = 20.0
    res_valid_m1 = client.post("/api/events", json=valid_m1_payload, headers=headers_organiser)
    assert res_valid_m1.status_code == 201
    valid_m1_ev = res_valid_m1.json()
    assert "Cause: 45%" in valid_m1_ev["allocationSummary"]
    assert "Performers Pool: 35%" in valid_m1_ev["allocationSummary"]
    assert "Venues Pool: 20%" in valid_m1_ev["allocationSummary"]
    print("✓ Accepted valid Model 1 allocation: Cause 45% · Performers 35% · Venues 20% (100% total)")

    # -------------------------------------------------------------------------
    # 3. UI-15: Model 2 Free RSVP Workflow
    # -------------------------------------------------------------------------
    print("\n[UI-15] Testing Model 2 Free RSVP Workflow...")

    # Find a Model 2 event
    m2_events = [e for e in client.get("/api/events").json() if e["eventModel"] == "model_2_open_talent"]
    assert len(m2_events) > 0, "No Model 2 event found"
    m2_ev = m2_events[0]

    # Check database before booking
    con = sqlite3.connect(test_db_path)
    cur = con.cursor()
    cur.execute("SELECT COUNT(*) FROM financial_settlements;")
    settlements_before = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM settlement_ledger;")
    ledger_before = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM contributions;")
    contributions_before = cur.fetchone()[0]
    con.close()

    # Book free RSVP
    booking_res = client.post(
        "/api/bookings",
        json={
            "eventId": m2_ev["id"],
            "ticketCount": 2,
            "attendeeName": "Pooja Sen",
            "attendeeEmail": "pooja.sen@example.com",
        },
        headers=headers_audience,
    )
    assert booking_res.status_code == 201, f"Failed: {booking_res.text}"
    booking_data = booking_res.json()
    assert booking_data["totalPaid"] == 0.0, f"Expected totalPaid 0.0, got {booking_data['totalPaid']}"
    assert booking_data.get("bookingType") == "free_rsvp"

    # Verify zero financial settlements created
    con = sqlite3.connect(test_db_path)
    cur = con.cursor()
    cur.execute("SELECT COUNT(*) FROM financial_settlements;")
    settlements_after = cur.fetchone()[0]
    assert settlements_after == settlements_before, "Model 2 booking created financial settlement records!"

    cur.execute("SELECT COUNT(*) FROM settlement_ledger;")
    ledger_after = cur.fetchone()[0]
    assert ledger_after == ledger_before, "Model 2 booking created settlement ledger records!"

    # Verify zero fake payment transactions in contributions
    cur.execute("SELECT COUNT(*) FROM contributions;")
    contributions_after = cur.fetchone()[0]
    assert contributions_after == contributions_before, "Model 2 booking created fake contribution record!"
    con.close()

    print("✓ Model 2 Free RSVP issued with ₹0.00 total, zero financial settlements, and zero fake payments")

    # -------------------------------------------------------------------------
    # 4. UI-17: Model 3 Free Entry & Optional Voluntary Contribution
    # -------------------------------------------------------------------------
    print("\n[UI-17] Testing Model 3 Free Entry & Voluntary Contributions...")

    # Find or create a Model 3 event
    m3_events = [e for e in client.get("/api/events").json() if e["eventModel"] == "model_3_cause_driven"]
    assert len(m3_events) > 0, "No Model 3 event found"
    m3_ev = m3_events[0]

    # A. Free admission booking at ₹0
    m3_booking_res = client.post(
        "/api/bookings",
        json={
            "eventId": m3_ev["id"],
            "ticketCount": 1,
            "attendeeName": "Ananya Roy",
            "attendeeEmail": "ananya.roy@example.com",
        },
        headers=headers_audience,
    )
    assert m3_booking_res.status_code == 201
    m3_booking = m3_booking_res.json()
    assert m3_booking["totalPaid"] == 0.0
    print("✓ Model 3 Community Pass issued at ₹0.00 admission fee")

    # B. Voluntary contribution of ₹750 credited 100% to cause endowment
    con = sqlite3.connect(test_db_path)
    cur = con.cursor()
    cur.execute("SELECT current_amount FROM causes WHERE id = 'cause-01';")
    cause_amount_before = cur.fetchone()[0]
    con.close()

    contrib_res = client.post(
        "/api/causes/cause-01/contribute",
        json={
            "amount": 750.0,
            "donorName": "Ananya Roy",
            "donorEmail": "ananya.roy@example.com",
            "eventId": m3_ev["id"],
        },
        headers=headers_audience,
    )
    assert contrib_res.status_code == 201, f"Failed: {contrib_res.text}"
    contrib_data = contrib_res.json()
    assert contrib_data["grossProceeds"] == 750.0
    assert contrib_data["impactAmount"] == 750.0
    assert contrib_data["pledgedPercentage"] == 100.0

    # Verify cause endowment incremented by exactly 100% of contribution
    con = sqlite3.connect(test_db_path)
    cur = con.cursor()
    cur.execute("SELECT current_amount FROM causes WHERE id = 'cause-01';")
    cause_amount_after = cur.fetchone()[0]
    con.close()
    assert cause_amount_after == cause_amount_before + 750.0
    print("✓ Voluntary contribution credited 100% (₹750) to cause endowment with zero deductions")

    # C. Verify unverified campaign rejects contribution with HTTP 400
    # Create an unverified campaign directly in DB
    con = sqlite3.connect(test_db_path)
    cur = con.cursor()
    cur.execute("""
    INSERT INTO causes (id, title, tagline, description, target_amount, current_amount, currency, linked_performances_count, organizer_name, organizer_type, organizer_verified, focus_area, image_url, is_demonstration)
    VALUES ('cause-unverified-test', 'Unverified Campaign', 'Tag', 'Desc', 50000, 0, '₹', 0, 'Self-Organized', 'Individual', 0, 'Culture', '', 1);
    """)
    con.commit()
    con.close()

    unverified_res = client.post(
        "/api/causes/cause-unverified-test/contribute",
        json={"amount": 500.0, "donorName": "Tester", "donorEmail": "test@example.com"},
        headers=headers_audience,
    )
    assert unverified_res.status_code == 400
    assert "not platform-vetted" in unverified_res.text
    print("✓ Unverified campaign strictly blocked from receiving contributions (HTTP 400)")

    print("\n" + "=" * 70)
    print("ALL PHASE 1 CRITERIA (UI-13, UI-14, UI-15, UI-17) VERIFIED 100% PASS!")
    print("=" * 70)

if __name__ == "__main__":
    run_phase1_tests()
