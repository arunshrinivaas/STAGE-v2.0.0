"""
Phase 1.1 Regression Test Suite:
- Legacy event classification & Test 1 80% preservation (no fabricated splits)
- Model 1 allocation consistency & incomplete-allocation settlement guard
- Model 2 duplicate RSVP protection (normalized email, HTTP 409, concurrency)
- Internal STAGE_MODEL metadata sanitization across all paths
"""
import os
import sys
import shutil
import sqlite3
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

test_db_dir = tempfile.mkdtemp(prefix="stage_phase1_1_test_")
test_db_path = os.path.join(test_db_dir, f"test_p1_1_{uuid.uuid4().hex[:8]}.db")
os.environ["DATABASE_PATH"] = test_db_path

from fastapi.testclient import TestClient
from app.main import app
from app.database import init_db
from app.services.seed_data import seed_database
from app.services.event_metadata import (
    extract_and_sanitize_event_metadata,
    embed_event_metadata,
    sanitize_event_description,
)
from app.services.pass_service import verify_pass_details


def run_phase1_1_regressions():
    print("=" * 72)
    print("RUNNING PHASE 1.1 REGRESSION TEST SUITE")
    print("=" * 72)

    init_db()
    seed_database()
    client = TestClient(app)

    headers_org = {"X-STAGE-Role": "organiser"}
    headers_aud = {"X-STAGE-Role": "audience"}
    headers_prov = {"X-STAGE-Role": "provider"}
    headers_perf = {"X-STAGE-Role": "performer"}

    # -------------------------------------------------------------------------
    # 1. Event classification & Test 1 preservation (isolated copy of stage.db)
    # -------------------------------------------------------------------------
    print("\n[1] Legacy Event Classification & Test 1 Allocation Consistency...")
    copy_db = os.path.join(test_db_dir, "stage_copy.db")
    shutil.copy2("backend/stage.db", copy_db)
    os.environ["DATABASE_PATH"] = copy_db
    try:
        evs = client.get("/api/events").json()
        by_id = {e["id"]: e for e in evs}

        # Baseline curated seed events
        assert by_id["evt-01"]["eventModel"] == "model_1_commercial"
        assert by_id["evt-04"]["eventModel"] == "model_2_open_talent"
        assert by_id["evt-05"]["eventModel"] == "model_3_cause_driven"

        # evt-01 has causePercentage=30 without performer/venue -> must be incomplete, NOT 30/42/28
        assert by_id["evt-01"]["allocationComplete"] is False
        assert by_id["evt-01"]["causePercentage"] == 30.0
        assert by_id["evt-01"]["performerPercentage"] is None
        assert by_id["evt-01"]["venuePercentage"] is None
        assert "Incomplete" in by_id["evt-01"]["allocationSummary"]

        # Test 1 (evt-1795713029705) -> unclassified, 80% cause preserved, no 50/30/20
        t1 = by_id["evt-1795713029705"]
        assert t1["eventModel"] is None
        assert t1["ticketingType"] is None
        assert t1["allocationComplete"] is False
        assert t1["causePercentage"] == 80.0
        assert t1["performerPercentage"] is None
        assert t1["venuePercentage"] is None
        assert "Cause: 80% (existing stored value)" in t1["allocationSummary"]
        assert "Performer: Not configured" in t1["allocationSummary"]
        assert "Venue: Not configured" in t1["allocationSummary"]
        assert "50%" not in t1["allocationSummary"]

        # Booking an incomplete allocation must be rejected with HTTP 400 and create zero side effects
        con = sqlite3.connect(copy_db)
        cur = con.cursor()
        cur.execute("SELECT COUNT(*) FROM financial_settlements;")
        stl_before = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM bookings;")
        bk_before = cur.fetchone()[0]
        con.close()

        b_res = client.post(
            "/api/bookings",
            json={
                "eventId": "evt-1795713029705",
                "ticketCount": 1,
                "attendeeName": "Tester",
                "attendeeEmail": "tester@example.com",
            },
            headers=headers_aud,
        )
        assert b_res.status_code == 400
        assert "allocation is incomplete" in b_res.text
        con = sqlite3.connect(copy_db)
        cur = con.cursor()
        cur.execute("SELECT COUNT(*) FROM financial_settlements;")
        stl_after = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM bookings;")
        bk_after = cur.fetchone()[0]
        con.close()
        assert stl_after == stl_before, "Incomplete allocation must not create settlement rows!"
        assert bk_after == bk_before, "Rejected booking must not create booking rows!"
    finally:
        os.environ["DATABASE_PATH"] = test_db_path

    print("✓ Test 1 (80% cause) & incomplete legacy events verified with zero fabricated splits")

    # -------------------------------------------------------------------------
    # 2. Metadata sanitization & HTML comment preservation
    # -------------------------------------------------------------------------
    print("\n[2] Metadata Sanitization & Unrelated Comment Preservation...")
    raw_with_comments = (
        "Human description line. <!-- user editorial note -->\n"
        '<!-- STAGE_MODEL: {"event_model": "model_1_commercial", "ticketing_type": "paid_pass"} -->'
    )
    meta, clean = extract_and_sanitize_event_metadata(raw_with_comments)
    assert meta["event_model"] == "model_1_commercial"
    assert "STAGE_MODEL" not in clean
    assert "<!-- user editorial note -->" in clean
    assert "Human description line." in clean

    # Re-embedding must not duplicate STAGE_MODEL
    re_embedded = embed_event_metadata(raw_with_comments, {"event_model": "model_2_open_talent"})
    assert re_embedded.count("STAGE_MODEL") == 1
    assert "<!-- user editorial note -->" in re_embedded

    # Malformed STAGE_MODEL must not crash and must be stripped
    malformed_raw = 'Safe text <!-- STAGE_MODEL: {bad json -->'
    m_meta, m_clean = extract_and_sanitize_event_metadata(malformed_raw)
    assert m_meta == {}
    assert m_clean == "Safe text"
    assert "STAGE_MODEL" not in sanitize_event_description(malformed_raw)

    # Create event with unrelated HTML comment via API and verify pass_service + GET /api/events
    ev_res = client.post(
        "/api/events",
        json={
            "title": "Sanitization Test Concert",
            "artForm": "Music",
            "date": "2026-12-28",
            "time": "7:00 PM",
            "totalSeats": 30,
            "priceLabel": "₹500",
            "description": "Public story <!-- keep-me -->",
            "eventModel": "model_1_commercial",
            "ticketingType": "paid_pass",
            "causeId": "cause-01",
            "causeName": "Instruments for Riverbank Classrooms",
            "causePercentage": 60.0,
            "performerPercentage": 25.0,
            "venuePercentage": 15.0,
        },
        headers=headers_org,
    )
    assert ev_res.status_code == 201
    ev_data = ev_res.json()
    assert "STAGE_MODEL" not in ev_data["description"]
    assert "<!-- keep-me -->" in ev_data["description"]
    assert ev_data["allocationComplete"] is True
    assert ev_data["revenueBase"] == "net_distributable_revenue"

    # Book and verify pass details do not expose STAGE_MODEL
    bk_res = client.post(
        "/api/bookings",
        json={
            "eventId": ev_data["id"],
            "ticketCount": 1,
            "attendeeName": "Pass Holder",
            "attendeeEmail": "passholder@example.com",
        },
        headers=headers_aud,
    )
    assert bk_res.status_code == 201
    bk_id = bk_res.json()["id"]

    con = sqlite3.connect(test_db_path)
    cur = con.cursor()
    cur.execute("SELECT verification_token FROM digital_passes WHERE booking_id = ?;", (bk_id,))
    tok = cur.fetchone()[0]
    con.close()

    ok, _, pass_details = verify_pass_details(tok)
    assert ok is True
    assert "STAGE_MODEL" not in pass_details["eventDescription"]
    assert "<!-- keep-me -->" in pass_details["eventDescription"]
    print("✓ Metadata sanitization verified across API, embed/re-embed, malformed tags, and pass verification")

    # -------------------------------------------------------------------------
    # 3. Model 2 Duplicate RSVP Protection (Sequential + Concurrent + Capacity)
    # -------------------------------------------------------------------------
    print("\n[3] Model 2 Duplicate RSVP Protection & Concurrency...")
    m2_ev1 = client.post(
        "/api/events",
        json={
            "title": "Model 2 Open Stage A",
            "artForm": "Spoken Word",
            "date": "2026-12-29",
            "time": "6:00 PM",
            "totalSeats": 5,
            "description": "Open stage A",
            "eventModel": "model_2_open_talent",
            "ticketingType": "free_rsvp",
        },
        headers=headers_org,
    ).json()

    m2_ev2 = client.post(
        "/api/events",
        json={
            "title": "Model 2 Open Stage B",
            "artForm": "Music",
            "date": "2026-12-30",
            "time": "6:00 PM",
            "totalSeats": 5,
            "description": "Open stage B",
            "eventModel": "model_2_open_talent",
            "ticketingType": "free_rsvp",
        },
        headers=headers_org,
    ).json()

    # First RSVP succeeds
    r1 = client.post(
        "/api/bookings",
        json={
            "eventId": m2_ev1["id"],
            "ticketCount": 1,
            "attendeeName": "Pooja Sen",
            "attendeeEmail": "pooja.rsvp@example.com",
        },
        headers=headers_aud,
    )
    assert r1.status_code == 201

    # Duplicate RSVP with different casing + whitespace returns 409
    r_dup = client.post(
        "/api/bookings",
        json={
            "eventId": m2_ev1["id"],
            "ticketCount": 1,
            "attendeeName": "Pooja Sen",
            "attendeeEmail": "  POOJA.RSVP@EXAMPLE.COM  ",
        },
        headers=headers_aud,
    )
    assert r_dup.status_code == 409, f"Expected 409, got {r_dup.status_code}: {r_dup.text}"

    # Same email can RSVP to another Model 2 event
    r_other = client.post(
        "/api/bookings",
        json={
            "eventId": m2_ev2["id"],
            "ticketCount": 1,
            "attendeeName": "Pooja Sen",
            "attendeeEmail": "pooja.rsvp@example.com",
        },
        headers=headers_aud,
    )
    assert r_other.status_code == 201

    # Concurrent duplicate RSVP race test
    def _concurrent_rsvp(_idx):
        return client.post(
            "/api/bookings",
            json={
                "eventId": m2_ev1["id"],
                "ticketCount": 1,
                "attendeeName": "Race User",
                "attendeeEmail": "race.user@example.com",
            },
            headers=headers_aud,
        ).status_code

    with ThreadPoolExecutor(max_workers=5) as pool:
        statuses = list(pool.map(_concurrent_rsvp, range(5)))

    assert statuses.count(201) == 1, f"Expected exactly one 201 under concurrency, got {statuses}"
    assert statuses.count(409) == 4, f"Expected four 409s under concurrency, got {statuses}"

    # Capacity check (3 seats left on m2_ev1 -> requesting 4 must return 400)
    r_cap = client.post(
        "/api/bookings",
        json={
            "eventId": m2_ev1["id"],
            "ticketCount": 4,
            "attendeeName": "Group User",
            "attendeeEmail": "group@example.com",
        },
        headers=headers_aud,
    )
    assert r_cap.status_code == 400
    print("✓ Model 2 duplicate RSVP (409), normalized email, cross-event RSVP, concurrency, and capacity verified")

    print("\n" + "=" * 72)
    print("ALL PHASE 1.1 REGRESSION TESTS PASSED (100%)!")
    print("=" * 72)


if __name__ == "__main__":
    run_phase1_1_regressions()
