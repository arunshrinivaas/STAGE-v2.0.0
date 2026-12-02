"""
Frontend Behaviour & User Workflow Verification Suite for STAGE.
Simulates and asserts the exact 6 Frontend Workflows from Check 4:
  1. Organiser creates a Model 1 fundraising event.
  2. Performer discovers and applies for a Model 2 slot.
  3. Venue provider approves the application.
  4. Audience RSVPs for free.
  5. Organiser or performer creates a Model 3 cause-driven event.
  6. Audience sees the correct contribution eligibility and status.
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
test_db_dir = tempfile.mkdtemp(prefix="stage_fe_workflow_")
test_db_path = os.path.join(test_db_dir, f"test_fe_{uuid.uuid4().hex[:8]}.db")
os.environ["DATABASE_PATH"] = test_db_path

from fastapi.testclient import TestClient
from app.main import app
from app.database import init_db
from app.services.seed_data import seed_database


def run_frontend_workflow_tests():
    print("=================================================================")
    print("STARTING FRONTEND WORKFLOW VERIFICATION SUITE (CHECK 4)")
    print("=================================================================")
    init_db()
    seed_database()
    client = TestClient(app)

    headers_organiser = {"X-STAGE-Role": "organiser"}
    headers_performer = {"X-STAGE-Role": "performer"}
    headers_provider = {"X-STAGE-Role": "provider"}
    headers_audience = {"X-STAGE-Role": "audience"}

    # -------------------------------------------------------------------------
    # WORKFLOW 1: Organiser creates a Model 1 fundraising event
    # -------------------------------------------------------------------------
    print("\n--- Workflow 1: Organiser creates a Model 1 fundraising event ---")
    # Mirrors CreateEventModal.tsx handleSubmit for Model 1
    m1_event_payload = {
        "title": "Chamber Rhythms for Delta Classrooms",
        "artForm": "Music",
        "subGenre": "Sitar & Cello Improvisation",
        "date": "2026-12-25",
        "time": "7:00 PM",
        "venueId": "venue-01",
        "venueName": "The Vault Amphitheater",
        "city": "Kolkata",
        "totalSeats": 120,
        "priceLabel": "₹600",
        "ticketPrice": 600.0,
        "description": "High-impact acoustic chamber performance.",
        "eventModel": "model_1_commercial",
        "ticketingType": "paid_pass",
        "performerId": "perf-mehta",
        "performerName": "Aarav Mehta & Clara Dubois",
        "performerHandle": "@mehta.dubois",
        "causeId": "cause-01",
        "causeName": "Instruments for Riverbank Classrooms",
        "causePercentage": 45.0,
        "performerPercentage": 35.0,
        "venuePercentage": 20.0,
    }
    res_w1 = client.post("/api/events", json=m1_event_payload, headers=headers_organiser)
    assert res_w1.status_code == 201, f"Failed W1: {res_w1.text}"
    w1_event = res_w1.json()
    assert w1_event["title"] == "Chamber Rhythms for Delta Classrooms"
    assert w1_event["eventModel"] == "model_1_commercial"
    assert w1_event["ticketingType"] == "paid_pass"
    assert "Cause: 45%" in w1_event["allocationSummary"]
    assert "Performers Pool" in w1_event["allocationSummary"]
    assert "Venues Pool" in w1_event["allocationSummary"]
    print("✓ Workflow 1 Passed: Model 1 Fundraising Event successfully created and verified.")

    # -------------------------------------------------------------------------
    # WORKFLOW 2: Performer discovers and applies for a Model 2 slot
    # -------------------------------------------------------------------------
    print("\n--- Workflow 2: Performer discovers and applies for a Model 2 slot ---")
    # Mirrors ReservationModal.tsx handleSubmit (payload.type === 'venue') / CreateRequestModal.tsx
    rider_pitch_payload = {
        "title": "Dusk Sitar Recital & Open Talent Jam",
        "artForm": "Music",
        "preferredLocation": "Kolkata Waterfront",
        "venueId": "venue-01",
        "venueName": "The Vault Amphitheater",
        "date": "2026-12-28",
        "time": "6:00 PM",
        "expectedAudienceSize": 80,
        "budget": 0,
        "currency": "₹",
        "description": "2 vocal mics, DI box for acoustic cello, warm spotlight.",
        "performerId": "perf-mehta",
        "performerName": "Aarav Mehta",
        "performerHandle": "@mehta",
    }
    res_w2 = client.post("/api/requests", json=rider_pitch_payload, headers=headers_performer)
    assert res_w2.status_code == 201, f"Failed W2: {res_w2.text}"
    w2_pitch = res_w2.json()
    assert w2_pitch["title"] == "Dusk Sitar Recital & Open Talent Jam"
    assert w2_pitch["status"] == "pending"
    print("✓ Workflow 2 Passed: Stage Rider Pitch successfully submitted to venue provider.")

    # -------------------------------------------------------------------------
    # WORKFLOW 3: Venue provider approves the application
    # -------------------------------------------------------------------------
    print("\n--- Workflow 3: Venue provider approves the application ---")
    # Mirrors StageProviderDashboardPage handleApprove
    res_w3 = client.patch(
        f"/api/requests/{w2_pitch['id']}/status",
        json={"status": "approved", "reviewNote": "Host approved: Stage rider confirmed with house sound engineer."},
        headers=headers_provider,
    )
    assert res_w3.status_code == 200, f"Failed W3: {res_w3.text}"
    w3_approved = res_w3.json()
    assert w3_approved["status"] == "approved"

    # Verify auto-scheduled Model 2 event in catalog
    res_all_events = client.get("/api/events")
    assert res_all_events.status_code == 200
    events_list = res_all_events.json()
    m2_auto_event = next((e for e in events_list if e["id"] == f"evt-req-{w2_pitch['id']}"), None)
    assert m2_auto_event is not None, "Model 2 event was not automatically scheduled upon approval!"
    assert m2_auto_event["eventModel"] == "model_2_open_talent"
    assert m2_auto_event["ticketingType"] == "free_rsvp"
    assert "Free entry" in m2_auto_event["seats"]["priceLabel"]
    print("✓ Workflow 3 Passed: Application approved and Model 2 Event automatically listed in live catalog.")

    # -------------------------------------------------------------------------
    # WORKFLOW 4: Audience RSVPs for free
    # -------------------------------------------------------------------------
    print("\n--- Workflow 4: Audience RSVPs for free ---")
    # Mirrors ReservationModal.tsx handleSubmit for Model 2 / Free RSVP
    rsvp_payload = {
        "eventId": m2_auto_event["id"],
        "ticketCount": 2,
        "attendeeName": "Pooja Sen",
        "attendeeEmail": "pooja.sen@example.com",
    }
    res_w4 = client.post("/api/bookings", json=rsvp_payload, headers=headers_audience)
    assert res_w4.status_code == 201, f"Failed W4: {res_w4.text}"
    w4_booking = res_w4.json()
    assert w4_booking["totalPaid"] == 0.0, "Free RSVP must have totalPaid = 0.0!"
    assert w4_booking["bookingType"] == "free_rsvp"
    assert w4_booking["causeContributionAmount"] == 0.0

    # Ensure zero financial settlement created
    with sqlite3.connect(test_db_path) as conn:
        cur = conn.cursor()
        cur.execute("SELECT count(*) FROM financial_settlements WHERE event_id = ?;", (m2_auto_event["id"],))
        assert cur.fetchone()[0] == 0, "No financial settlement must be created for a free RSVP!"
    print("✓ Workflow 4 Passed: Audience Free RSVP pass issued; zero charge and zero financial settlement verified.")

    # -------------------------------------------------------------------------
    # WORKFLOW 5: Organiser or performer creates a Model 3 cause-driven event
    # -------------------------------------------------------------------------
    print("\n--- Workflow 5: Organiser or performer creates a Model 3 cause-driven event ---")
    # Mirrors CreateEventModal.tsx handleSubmit for Model 3
    m3_event_payload = {
        "title": "Acoustic Bridges: Community Street Ensemble",
        "artForm": "Street Performance",
        "subGenre": "Acoustic Folk",
        "date": "2026-12-30",
        "time": "5:30 PM",
        "venueId": "venue-01",
        "venueName": "Public Riverbank Amphitheater",
        "city": "Kolkata",
        "totalSeats": 150,
        "priceLabel": "Free entry · Voluntary contributions",
        "description": "Open public performance raising voluntary endowments for verified school music supplies.",
        "eventModel": "model_3_cause_driven",
        "ticketingType": "free_rsvp",
        "causeId": "cause-01",
        "causeName": "Instruments for Riverbank Classrooms",
        "beneficiaryName": "Delta Melody Foundation",
        "verificationTier": "verified_ngo_led",
    }
    res_w5 = client.post("/api/events", json=m3_event_payload, headers=headers_performer)
    assert res_w5.status_code == 201, f"Failed W5: {res_w5.text}"
    w5_event = res_w5.json()
    assert w5_event["title"] == "Acoustic Bridges: Community Street Ensemble"
    assert w5_event["eventModel"] == "model_3_cause_driven"
    assert w5_event["ticketingType"] == "free_rsvp"
    assert w5_event["verificationTier"] == "verified_ngo_led"
    print("✓ Workflow 5 Passed: Model 3 Cause-Driven Community Event created with verified NGO tier.")

    # -------------------------------------------------------------------------
    # WORKFLOW 6: Audience sees correct contribution eligibility and status
    # -------------------------------------------------------------------------
    print("\n--- Workflow 6: Audience sees correct contribution eligibility and status ---")
    # 6a: Voluntary donation to verified cause succeeds with 100% endowment credit
    voluntary_payload = {
        "amount": 850.0,
        "donorName": "Pooja Sen",
        "donorEmail": "pooja.sen@example.com",
        "eventId": w5_event["id"],
    }
    res_w6_ok = client.post("/api/causes/cause-01/contribute", json=voluntary_payload, headers=headers_audience)
    assert res_w6_ok.status_code == 201, f"Failed W6 verified: {res_w6_ok.text}"
    w6_contrib = res_w6_ok.json()
    assert w6_contrib["impactAmount"] == 850.0
    assert w6_contrib["isSimulated"] is True
    assert w6_contrib["verificationStatus"] == "verified"
    assert w6_contrib["contributionType"] == "voluntary_donation"

    # 6b: Verification gate check on an unverified cause
    with sqlite3.connect(test_db_path) as conn:
        conn.execute("""
        INSERT INTO causes (
            id, title, tagline, description, target_amount, current_amount,
            currency, linked_performances_count, organizer_name, organizer_type,
            organizer_verified, focus_area, image_url, is_demonstration
        ) VALUES ('cause-test-unverified', 'Pending Verification Campaign', 'Audit in progress', '', 20000, 0, '₹', 0, 'Lead', 'Community', 0, 'Art', '', 1);
        """)
        conn.commit()

    res_w6_blocked = client.post(
        "/api/causes/cause-test-unverified/contribute",
        json={"amount": 400.0, "donorName": "Anonymous"},
        headers=headers_audience,
    )
    assert res_w6_blocked.status_code == 400
    assert "not platform-vetted" in res_w6_blocked.text

    # 6c: Verify accounting has zero deductions
    with sqlite3.connect(test_db_path) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT * FROM financial_settlements WHERE contribution_id = ?;", (w6_contrib["id"],))
        stl_row = cur.fetchone()
        assert stl_row is not None
        assert Decimal(stl_row["gross_amount"]) == Decimal("850.00")
        assert Decimal(stl_row["cause_share"]) == Decimal("850.00")
        assert Decimal(stl_row["performer_share"]) == Decimal("0.00")
        assert Decimal(stl_row["platform_fee"]) == Decimal("0.00")
        assert stl_row["is_simulated"] == 1

    print("✓ Workflow 6 Passed: Contribution eligibility enforced, unverified blocked with 400, verified credited 100% to cause.")

    print("\n=================================================================")
    print("ALL 6 FRONTEND WORKFLOWS COMPLETED AND FULLY VERIFIED (100% PASS)")
    print("=================================================================\n")


if __name__ == "__main__":
    run_frontend_workflow_tests()
