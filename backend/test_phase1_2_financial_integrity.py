"""
Phase 1.2 Financial Integrity Verification Suite:
1. Incomplete Model 1 / legacy paid bookings rejected with HTTP 400 and ZERO persistent side effects
   (sequential, repeated, and concurrent requests).
2. evt-03 classified as model_1_commercial / paid_pass with 40% cause preserved and incomplete allocation.
3. Valid Model 1, Model 2 free RSVP, Model 3 free entry + optional voluntary contribution continue working.
"""
import os
import sys
import shutil
import sqlite3
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

test_db_dir = tempfile.mkdtemp(prefix="stage_phase1_2_test_")
copy_db_path = os.path.join(test_db_dir, f"stage_copy_{uuid.uuid4().hex[:8]}.db")
shutil.copy2("backend/stage.db", copy_db_path)
os.environ["DATABASE_PATH"] = copy_db_path

from fastapi.testclient import TestClient
from app.main import app


def _snapshot_counts(db_path: str) -> dict:
    con = sqlite3.connect(db_path)
    cur = con.cursor()
    counts = {
        "bookings": cur.execute("SELECT COUNT(*) FROM bookings;").fetchone()[0],
        "digital_passes": cur.execute("SELECT COUNT(*) FROM digital_passes;").fetchone()[0],
        "contributions": cur.execute("SELECT COUNT(*) FROM contributions;").fetchone()[0],
        "financial_settlements": cur.execute("SELECT COUNT(*) FROM financial_settlements;").fetchone()[0],
        "settlement_ledger": cur.execute("SELECT COUNT(*) FROM settlement_ledger;").fetchone()[0],
        "event_outbox": cur.execute("SELECT COUNT(*) FROM event_outbox;").fetchone()[0],
        "cause_01_amount": cur.execute("SELECT current_amount FROM causes WHERE id = 'cause-01';").fetchone()[0],
        "cause_02_amount": cur.execute("SELECT current_amount FROM causes WHERE id = 'cause-02';").fetchone()[0],
    }
    con.close()
    return counts


def run_phase1_2_tests():
    print("=" * 72)
    print("RUNNING PHASE 1.2 FINANCIAL INTEGRITY TEST SUITE")
    print("=" * 72)

    client = TestClient(app)
    headers_org = {"X-STAGE-Role": "organiser"}
    headers_aud = {"X-STAGE-Role": "audience"}

    # -------------------------------------------------------------------------
    # 1. Verify evt-03 authoritative classification & incomplete allocation
    # -------------------------------------------------------------------------
    evs = client.get("/api/events").json()
    by_id = {e["id"]: e for e in evs}
    evt03 = by_id["evt-03"]
    assert evt03["eventModel"] == "model_1_commercial", f"Expected model_1_commercial, got {evt03['eventModel']}"
    assert evt03["ticketingType"] == "paid_pass"
    assert evt03["causePercentage"] == 40.0
    assert evt03["performerPercentage"] is None
    assert evt03["venuePercentage"] is None
    assert evt03["allocationComplete"] is False
    print("✓ evt-03 classified as model_1_commercial / paid_pass with 40% cause & incomplete allocation")

    # -------------------------------------------------------------------------
    # 2. Test 1 (80% cause, missing performer/venue) rejected with zero side effects
    # -------------------------------------------------------------------------
    before = _snapshot_counts(copy_db_path)

    for attempt in range(3):
        res = client.post(
            "/api/bookings",
            json={
                "eventId": "evt-1795713029705",
                "ticketCount": 1,
                "attendeeName": "Integrity Tester",
                "attendeeEmail": f"tester{attempt}@example.com",
            },
            headers=headers_aud,
        )
        assert res.status_code == 400, f"Expected 400, got {res.status_code}: {res.text}"
        assert "allocation is incomplete" in res.text

    # Also verify evt-03 incomplete allocation rejects paid booking
    res_03 = client.post(
        "/api/bookings",
        json={
            "eventId": "evt-03",
            "ticketCount": 1,
            "attendeeName": "Integrity Tester",
            "attendeeEmail": "tester03@example.com",
        },
        headers=headers_aud,
    )
    assert res_03.status_code == 400

    # Concurrent rejection test on Test 1
    def _try_book(idx: int) -> int:
        return client.post(
            "/api/bookings",
            json={
                "eventId": "evt-1795713029705",
                "ticketCount": 1,
                "attendeeName": "Concurrent Tester",
                "attendeeEmail": f"race{idx}@example.com",
            },
            headers=headers_aud,
        ).status_code

    with ThreadPoolExecutor(max_workers=5) as pool:
        statuses = list(pool.map(_try_book, range(5)))
    assert all(s == 400 for s in statuses), f"Expected all 400s, got {statuses}"

    after = _snapshot_counts(copy_db_path)
    assert after == before, f"Side effects detected! before={before}, after={after}"
    print("✓ Test 1 & evt-03 rejected (HTTP 400) repeatedly & concurrently with ZERO side effects")

    # -------------------------------------------------------------------------
    # 3. Valid Model 1, Model 2, and Model 3 workflows still succeed
    # -------------------------------------------------------------------------
    # Valid Model 1
    m1_ev = client.post(
        "/api/events",
        json={
            "title": "Valid Model 1 Integrity Show",
            "artForm": "Music",
            "date": "2026-12-30",
            "time": "7:30 PM",
            "totalSeats": 40,
            "priceLabel": "₹500",
            "description": "Complete split concert",
            "eventModel": "model_1_commercial",
            "ticketingType": "paid_pass",
            "causeId": "cause-01",
            "causeName": "Instruments for Riverbank Classrooms",
            "causePercentage": 50.0,
            "performerPercentage": 30.0,
            "venuePercentage": 20.0,
        },
        headers=headers_org,
    ).json()
    m1_bk = client.post(
        "/api/bookings",
        json={
            "eventId": m1_ev["id"],
            "ticketCount": 1,
            "attendeeName": "Valid Buyer",
            "attendeeEmail": "validbuyer@example.com",
        },
        headers=headers_aud,
    )
    assert m1_bk.status_code == 201
    assert m1_bk.json()["totalPaid"] == 500.0
    print("✓ Valid Model 1 complete-allocation paid booking succeeded")

    # Model 2 Free RSVP
    m2_bk = client.post(
        "/api/bookings",
        json={
            "eventId": "evt-04",
            "ticketCount": 1,
            "attendeeName": "RSVP Guest",
            "attendeeEmail": "rsvpguest_p12@example.com",
        },
        headers=headers_aud,
    )
    assert m2_bk.status_code == 201
    assert m2_bk.json()["totalPaid"] == 0.0
    print("✓ Model 2 free RSVP succeeded")

    # Model 3 Free Entry + Voluntary Contribution
    m3_bk = client.post(
        "/api/bookings",
        json={
            "eventId": "evt-05",
            "ticketCount": 1,
            "attendeeName": "Community Guest",
            "attendeeEmail": "commguest_p12@example.com",
        },
        headers=headers_aud,
    )
    assert m3_bk.status_code == 201
    assert m3_bk.json()["totalPaid"] == 0.0

    m3_contrib = client.post(
        "/api/causes/cause-01/contribute",
        json={"amount": 250.0, "donorName": "Community Guest", "donorEmail": "commguest_p12@example.com", "eventId": "evt-05"},
        headers=headers_aud,
    )
    assert m3_contrib.status_code == 201
    assert m3_contrib.json()["impactAmount"] == 250.0
    print("✓ Model 3 free admission + voluntary contribution succeeded")

    print("\n" + "=" * 72)
    print("ALL PHASE 1.2 FINANCIAL INTEGRITY TESTS PASSED (100%)!")
    print("=" * 72)


if __name__ == "__main__":
    run_phase1_2_tests()
