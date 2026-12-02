"""
Simulated Payment Selection & Order Confirmation Workflow Test Suite:
Covers Model 1 payment methods, success/failure/cancellation, idempotency,
server amount validation, Model 2 bypass, Model 3 free entry vs voluntary donation,
and single digital pass issuance.
"""
import os
import sys
import sqlite3
import tempfile
import uuid

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

test_db_dir = tempfile.mkdtemp(prefix="stage_payment_test_")
test_db_path = os.path.join(test_db_dir, f"test_payment_{uuid.uuid4().hex[:8]}.db")
os.environ["DATABASE_PATH"] = test_db_path

from fastapi.testclient import TestClient
from app.main import app
from app.database import init_db
from app.services.seed_data import seed_database


def _counts(db_path: str) -> dict:
    con = sqlite3.connect(db_path)
    cur = con.cursor()
    res = {
        "bookings": cur.execute("SELECT COUNT(*) FROM bookings;").fetchone()[0],
        "digital_passes": cur.execute("SELECT COUNT(*) FROM digital_passes;").fetchone()[0],
        "contributions": cur.execute("SELECT COUNT(*) FROM contributions;").fetchone()[0],
        "financial_settlements": cur.execute("SELECT COUNT(*) FROM financial_settlements;").fetchone()[0],
        "settlement_ledger": cur.execute("SELECT COUNT(*) FROM settlement_ledger;").fetchone()[0],
        "cause_01_amount": cur.execute("SELECT current_amount FROM causes WHERE id = 'cause-01';").fetchone()[0],
    }
    con.close()
    return res


def run_payment_workflow_tests():
    print("=" * 72)
    print("RUNNING SIMULATED PAYMENT WORKFLOW TEST SUITE")
    print("=" * 72)

    init_db()
    seed_database()
    client = TestClient(app)

    headers_org = {"X-STAGE-Role": "organiser"}
    headers_aud = {"X-STAGE-Role": "audience"}

    # Create a valid Model 1 event (₹500, 50/30/20)
    m1_ev = client.post(
        "/api/events",
        json={
            "title": "Payment Workflow Concert",
            "artForm": "Music",
            "date": "2026-12-30",
            "time": "7:30 PM",
            "totalSeats": 50,
            "priceLabel": "₹500",
            "description": "Paid Model 1 concert",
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

    base_payload = {
        "eventId": m1_ev["id"],
        "ticketCount": 2,
        "attendeeName": "Pooja Sen",
        "attendeeEmail": "pooja@example.com",
        "purchaserPhone": "+91 98765 43210",
        "attendees": [{"fullName": "Pooja Sen", "age": 28}, {"fullName": "Riya Sen", "age": 25}],
    }

    # 1. Unauthenticated payment request (no Bearer token, no X-STAGE-Role) -> HTTP 401, zero side effects
    before_unauth = _counts(test_db_path)
    res_unauth = client.post(
        "/api/bookings",
        json={
            **base_payload,
            "paymentMethod": "credit_card",
            "paymentStatus": "successful",
            "paymentAmount": 1000.0,
            "simulatedOutcome": "successful",
            "idempotencyKey": "idem-unauth-1",
        },
    )
    assert res_unauth.status_code == 401
    assert "Authentication required" in res_unauth.text
    assert _counts(test_db_path) == before_unauth
    print("✓ Unauthenticated payment request rejected (401) with zero side effects")

    # 1b. Wrong-role Bearer token (performer) -> HTTP 403, zero side effects
    perf_login = client.post("/api/auth/demo-login", json={"role": "performer"}).json()
    res_wrong_role = client.post(
        "/api/bookings",
        json={
            **base_payload,
            "paymentMethod": "credit_card",
            "paymentStatus": "successful",
            "paymentAmount": 1000.0,
            "simulatedOutcome": "successful",
            "idempotencyKey": "idem-wrong-role-1",
        },
        headers={"Authorization": f"Bearer {perf_login['token']}"},
    )
    assert res_wrong_role.status_code == 403
    assert _counts(test_db_path) == before_unauth
    print("✓ Non-audience Bearer token rejected (403) with zero side effects")

    # 1c. Valid Audience Bearer token via /api/auth/demo-login -> HTTP 201, retry blocked (409)
    aud_login = client.post("/api/auth/demo-login", json={"role": "audience"}).json()
    aud_bearer_headers = {"Authorization": f"Bearer {aud_login['token']}"}
    res_bearer_ok = client.post(
        "/api/bookings",
        json={
            **base_payload,
            "paymentMethod": "credit_card",
            "paymentStatus": "successful",
            "paymentAmount": 1000.0,
            "simulatedOutcome": "successful",
            "idempotencyKey": "idem-bearer-1",
        },
        headers=aud_bearer_headers,
    )
    assert res_bearer_ok.status_code == 201, res_bearer_ok.text
    assert res_bearer_ok.json()["paymentStatus"] == "successful"
    assert res_bearer_ok.json()["paymentMethod"] == "credit_card"
    after_bearer = _counts(test_db_path)
    assert after_bearer["bookings"] == before_unauth["bookings"] + 1
    assert after_bearer["digital_passes"] == before_unauth["digital_passes"] + 1

    res_bearer_retry = client.post(
        "/api/bookings",
        json={
            **base_payload,
            "paymentMethod": "credit_card",
            "paymentStatus": "successful",
            "paymentAmount": 1000.0,
            "simulatedOutcome": "successful",
            "idempotencyKey": "idem-bearer-1",
        },
        headers=aud_bearer_headers,
    )
    assert res_bearer_retry.status_code == 409
    assert _counts(test_db_path) == after_bearer
    print("✓ Valid Audience Bearer token confirmed payment (201) & retry blocked (409)")

    # 1d. Pending (unconfirmed) payment must NOT issue a pass
    res_pending = client.post(
        "/api/bookings",
        json={**base_payload, "paymentMethod": "upi", "paymentStatus": "pending", "paymentAmount": 1000.0},
        headers=headers_aud,
    )
    assert res_pending.status_code == 400

    # 2. Failed payment -> HTTP 402, ZERO bookings/passes/settlements
    before_fail = _counts(test_db_path)
    res_fail = client.post(
        "/api/bookings",
        json={
            **base_payload,
            "paymentMethod": "credit_card",
            "paymentStatus": "successful",
            "paymentAmount": 1000.0,
            "simulatedOutcome": "failed",
            "idempotencyKey": "idem-fail-1",
        },
        headers=headers_aud,
    )
    assert res_fail.status_code == 402
    assert _counts(test_db_path) == before_fail
    print("✓ Failed simulated payment rejected (402) with zero passes/settlements")

    # 3. Cancelled payment -> HTTP 400, ZERO bookings/passes/settlements
    res_cancel = client.post(
        "/api/bookings",
        json={
            **base_payload,
            "paymentMethod": "debit_card",
            "paymentStatus": "successful",
            "paymentAmount": 1000.0,
            "simulatedOutcome": "cancelled",
            "idempotencyKey": "idem-cancel-1",
        },
        headers=headers_aud,
    )
    assert res_cancel.status_code == 400
    assert _counts(test_db_path) == before_fail
    print("✓ Cancelled simulated payment rejected (400) with zero passes/settlements")

    # 4. Amount tampering check against server-calculated ₹1000
    res_tamper = client.post(
        "/api/bookings",
        json={
            **base_payload,
            "paymentMethod": "net_banking",
            "paymentStatus": "successful",
            "paymentAmount": 1.0,
            "simulatedOutcome": "successful",
        },
        headers=headers_aud,
    )
    assert res_tamper.status_code == 400
    print("✓ Payment amount mismatch rejected (400)")

    # 5. Successful payment + duplicate idempotency protection + exact 1 pass issued
    res_ok = client.post(
        "/api/bookings",
        json={
            **base_payload,
            "paymentMethod": "digital_wallet",
            "paymentStatus": "successful",
            "paymentAmount": 1000.0,
            "simulatedOutcome": "successful",
            "idempotencyKey": "idem-success-1",
        },
        headers=headers_aud,
    )
    assert res_ok.status_code == 201, res_ok.text
    ok_data = res_ok.json()
    assert ok_data["paymentStatus"] == "successful"
    assert ok_data["paymentMethod"] == "digital_wallet"
    assert ok_data["transactionRef"].startswith("SIM-TXN-")
    assert ok_data["totalPaid"] == 1000.0

    after_ok = _counts(test_db_path)
    assert after_ok["bookings"] == before_fail["bookings"] + 1
    assert after_ok["digital_passes"] == before_fail["digital_passes"] + 1

    # Duplicate submission with same idempotencyKey -> HTTP 409, no second pass
    res_dup = client.post(
        "/api/bookings",
        json={
            **base_payload,
            "paymentMethod": "digital_wallet",
            "paymentStatus": "successful",
            "paymentAmount": 1000.0,
            "simulatedOutcome": "successful",
            "idempotencyKey": "idem-success-1",
        },
        headers=headers_aud,
    )
    assert res_dup.status_code == 409
    assert _counts(test_db_path)["digital_passes"] == after_ok["digital_passes"]
    print("✓ Successful payment issued 1 pass; duplicate idempotency key blocked (409)")

    # 6. Model 2 free RSVP bypasses payment
    res_m2 = client.post(
        "/api/bookings",
        json={
            "eventId": "evt-04",
            "ticketCount": 1,
            "attendeeName": "M2 Guest",
            "attendeeEmail": "m2paytest@example.com",
        },
        headers=headers_aud,
    )
    assert res_m2.status_code == 201
    assert res_m2.json()["totalPaid"] == 0.0
    assert res_m2.json()["paymentStatus"] == "not_required"
    print("✓ Model 2 free RSVP bypassed payment step")

    # 7. Model 3 free admission + separate voluntary donation confirmation
    res_m3_free = client.post(
        "/api/bookings",
        json={
            "eventId": "evt-05",
            "ticketCount": 1,
            "attendeeName": "M3 Guest",
            "attendeeEmail": "m3paytest@example.com",
        },
        headers=headers_aud,
    )
    assert res_m3_free.status_code == 201
    assert res_m3_free.json()["totalPaid"] == 0.0
    assert res_m3_free.json()["paymentStatus"] == "not_required"

    cause_before = _counts(test_db_path)["cause_01_amount"]
    res_don_fail = client.post(
        "/api/causes/cause-01/contribute",
        json={
            "amount": 500.0,
            "donorName": "M3 Guest",
            "donorEmail": "m3paytest@example.com",
            "eventId": "evt-05",
            "paymentMethod": "upi",
            "paymentAmount": 500.0,
            "simulatedOutcome": "failed",
        },
        headers=headers_aud,
    )
    assert res_don_fail.status_code == 402
    assert _counts(test_db_path)["cause_01_amount"] == cause_before

    res_don_ok = client.post(
        "/api/causes/cause-01/contribute",
        json={
            "amount": 500.0,
            "donorName": "M3 Guest",
            "donorEmail": "m3paytest@example.com",
            "eventId": "evt-05",
            "paymentMethod": "upi",
            "paymentAmount": 500.0,
            "simulatedOutcome": "successful",
            "idempotencyKey": "don-idem-1",
        },
        headers=headers_aud,
    )
    assert res_don_ok.status_code == 201
    assert res_don_ok.json()["impactAmount"] == 500.0
    assert res_don_ok.json()["transactionRef"].startswith("SIM-DON-")
    assert _counts(test_db_path)["cause_01_amount"] == cause_before + 500.0
    print("✓ Model 3 free admission & separate 100% voluntary donation confirmation verified")

    print("\n" + "=" * 72)
    print("ALL SIMULATED PAYMENT WORKFLOW TESTS PASSED (100%)!")
    print("=" * 72)


if __name__ == "__main__":
    run_payment_workflow_tests()
