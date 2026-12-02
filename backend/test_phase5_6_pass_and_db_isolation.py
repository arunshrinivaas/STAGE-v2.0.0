"""Phase 5.6 Remediation Tests: DB Isolation Guardrails & One Digital Pass Per Attendee."""
import atexit
import os
import shutil
import tempfile
import unittest

_fd, _tmp_db = tempfile.mkstemp(prefix="stage_p56_test_", suffix=".db")
os.close(_fd)
_src_db = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stage.db")
shutil.copyfile(_src_db, _tmp_db)
os.environ["DATABASE_PATH"] = _tmp_db
os.environ["KAFKA_ENABLED"] = "false"
atexit.register(lambda: os.path.exists(_tmp_db) and os.remove(_tmp_db))

from fastapi.testclient import TestClient
from app.main import app
from app.database import get_db, get_db_path, init_db
from app.services.auth import create_user_session
from app.services.pass_service import issue_digital_passes_for_booking, verify_pass_details

client = TestClient(app)


class TestPhase56PassAndDbIsolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        with get_db() as conn:
            cur = conn.cursor()
            for uid, name, email, role in [
                ("usr-p56-org", "P56 Organiser", "org@p56.test", "organiser"),
                ("usr-p56-aud", "P56 Audience", "aud@p56.test", "audience"),
            ]:
                cur.execute(
                    """
                    INSERT OR IGNORE INTO users (id, name, email, role, password_hash, bio)
                    VALUES (?, ?, ?, ?, 'hash', 'test');
                    """,
                    (uid, name, email, role),
                )
        cls.tok_org = create_user_session("usr-p56-org", "organiser")
        cls.tok_aud = create_user_session("usr-p56-aud", "audience")

        # Create a paid Model 1 event (₹500/ticket) and a free Model 3 event
        ev1 = client.post(
            "/api/events",
            headers={"Authorization": f"Bearer {cls.tok_org}"},
            json={
                "title": "P56 Paid Event",
                "artForm": "Music",
                "date": "2027-10-01",
                "time": "19:00",
                "venueId": "venue-01",
                "venueName": "The Vault Amphitheater",
                "city": "Kolkata",
                "totalSeats": 100,
                "eventModel": "model_1_commercial",
                "ticketingType": "paid_pass",
                "causeId": "cause-01",
                "ticketPrice": 500,
                "causePercentage": 70,
                "performerPercentage": 15,
                "venuePercentage": 15,
                "attendanceMode": "standing",
            },
        )
        assert ev1.status_code == 201, ev1.text
        cls.paid_event_id = ev1.json()["id"]

        ev3 = client.post(
            "/api/events",
            headers={"Authorization": f"Bearer {cls.tok_org}"},
            json={
                "title": "P56 Free Community Event",
                "artForm": "Folk",
                "date": "2027-10-02",
                "time": "17:00",
                "venueId": "venue-01",
                "venueName": "The Vault Amphitheater",
                "city": "Kolkata",
                "totalSeats": 50,
                "eventModel": "model_3_cause_driven",
                "ticketingType": "free_rsvp",
                "causeId": "cause-01",
                "attendanceMode": "standing",
            },
        )
        assert ev3.status_code == 201, ev3.text
        cls.free_event_id = ev3.json()["id"]

    def test_01_missing_database_path_fails_safely(self):
        orig = os.environ.get("DATABASE_PATH")
        try:
            os.environ.pop("DATABASE_PATH", None)
            with self.assertRaises(RuntimeError) as ctx:
                get_db_path()
            self.assertIn("requires an explicit isolated DATABASE_PATH", str(ctx.exception))
        finally:
            if orig is not None:
                os.environ["DATABASE_PATH"] = orig

    def test_02_explicit_original_stage_db_blocked(self):
        orig = os.environ.get("DATABASE_PATH")
        try:
            os.environ["DATABASE_PATH"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stage.db")
            with self.assertRaises(RuntimeError) as ctx:
                get_db_path()
            self.assertIn("Blocked", str(ctx.exception))
        finally:
            if orig is not None:
                os.environ["DATABASE_PATH"] = orig

    def test_03_one_attendee_issues_one_pass(self):
        res = client.post(
            "/api/bookings",
            headers={"Authorization": f"Bearer {self.tok_aud}"},
            json={
                "eventId": self.paid_event_id,
                "ticketCount": 1,
                "attendeeName": "Solo Attendee",
                "attendeeEmail": "aud@p56.test",
                "paymentMethod": "upi",
                "paymentAmount": 500,
                "idempotencyKey": "p56-1",
                "attendees": [{"fullName": "Solo Attendee", "age": 26}],
            },
        )
        self.assertEqual(res.status_code, 201)
        bid = res.json()["id"]
        p_res = client.get(f"/api/passes/booking/{bid}", headers={"Authorization": f"Bearer {self.tok_aud}"})
        self.assertEqual(p_res.status_code, 200)
        passes = p_res.json()["passes"]
        self.assertEqual(len(passes), 1)
        self.assertEqual(passes[0]["attendee_name"], "Solo Attendee")

    def test_04_two_attendees_issue_two_unique_passes(self):
        res = client.post(
            "/api/bookings",
            headers={"Authorization": f"Bearer {self.tok_aud}"},
            json={
                "eventId": self.paid_event_id,
                "ticketCount": 2,
                "attendeeName": "Alice One",
                "attendeeEmail": "aud@p56.test",
                "paymentMethod": "upi",
                "paymentAmount": 1000,
                "idempotencyKey": "p56-2",
                "attendees": [{"fullName": "Alice One", "age": 28}, {"fullName": "Bob Two", "age": 30}],
            },
        )
        self.assertEqual(res.status_code, 201)
        bid = res.json()["id"]
        passes = client.get(f"/api/passes/booking/{bid}", headers={"Authorization": f"Bearer {self.tok_aud}"}).json()["passes"]
        self.assertEqual(len(passes), 2)
        self.assertEqual([p["attendee_name"] for p in passes], ["Alice One", "Bob Two"])
        self.assertEqual(len({p["verification_token"] for p in passes}), 2)

        # Duplicate issuance call creates zero extra passes
        dup = issue_digital_passes_for_booking(
            booking_id=bid,
            event_id=self.paid_event_id,
            user_id="usr-p56-aud",
            booking_code=res.json()["bookingCode"],
            ticket_count=2,
            attendee_name="Alice One",
            attendee_email="aud@p56.test",
            attendees=[{"fullName": "Alice One", "age": 28}, {"fullName": "Bob Two", "age": 30}],
        )
        self.assertEqual(len(dup), 2)
        self.assertEqual({p["id"] for p in dup}, {p["id"] for p in passes})

    def test_05_five_attendees_and_cancellation_cascade(self):
        names = ["Person 1", "Person 2", "Person 3", "Person 4", "Person 5"]
        res = client.post(
            "/api/bookings",
            headers={"Authorization": f"Bearer {self.tok_aud}"},
            json={
                "eventId": self.paid_event_id,
                "ticketCount": 5,
                "attendeeName": "Person 1",
                "attendeeEmail": "aud@p56.test",
                "paymentMethod": "upi",
                "paymentAmount": 2500,
                "idempotencyKey": "p56-5",
                "attendees": [{"fullName": n, "age": 20 + i} for i, n in enumerate(names)],
            },
        )
        self.assertEqual(res.status_code, 201)
        bid = res.json()["id"]
        passes = client.get(f"/api/passes/booking/{bid}", headers={"Authorization": f"Bearer {self.tok_aud}"}).json()["passes"]
        self.assertEqual(len(passes), 5)
        self.assertEqual([p["attendee_name"] for p in passes], names)
        self.assertEqual(len({p["verification_token"] for p in passes}), 5)

        # Verify individual pass verification endpoint reflects attendee name
        ok, _, details = verify_pass_details(passes[3]["verification_token"])
        self.assertTrue(ok)
        self.assertEqual(details["attendeeName"], "Person 4")

        # Cancel booking -> all 5 passes marked cancelled
        c_res = client.post(f"/api/bookings/{bid}/cancel", headers={"Authorization": f"Bearer {self.tok_aud}"}, json={})
        self.assertEqual(c_res.status_code, 200)
        passes_after = client.get(f"/api/passes/booking/{bid}", headers={"Authorization": f"Bearer {self.tok_aud}"}).json()["passes"]
        self.assertEqual(len(passes_after), 5)
        self.assertTrue(all(p["status"] == "cancelled" for p in passes_after))

    def test_06_payment_failure_issues_zero_paid_passes(self):
        with get_db() as conn:
            before_count = conn.execute("SELECT COUNT(*) FROM digital_passes WHERE event_id = ?;", (self.paid_event_id,)).fetchone()[0]
        bad = client.post(
            "/api/bookings",
            headers={"Authorization": f"Bearer {self.tok_aud}"},
            json={
                "eventId": self.paid_event_id,
                "ticketCount": 2,
                "attendeeName": "Fail Pay",
                "attendeeEmail": "aud@p56.test",
                "paymentMethod": "upi",
                "paymentAmount": 100,  # Wrong amount for 2 * 500
                "idempotencyKey": "p56-fail",
            },
        )
        self.assertIn(bad.status_code, (400, 402))
        with get_db() as conn:
            after_count = conn.execute("SELECT COUNT(*) FROM digital_passes WHERE event_id = ?;", (self.paid_event_id,)).fetchone()[0]
        self.assertEqual(before_count, after_count)

    def test_07_free_event_issues_correct_pass_quantity(self):
        res = client.post(
            "/api/bookings",
            headers={"Authorization": f"Bearer {self.tok_aud}"},
            json={
                "eventId": self.free_event_id,
                "ticketCount": 3,
                "attendeeName": "Free Guest 1",
                "attendeeEmail": "aud@p56.test",
                "attendees": [
                    {"fullName": "Free Guest 1", "age": 22},
                    {"fullName": "Free Guest 2", "age": 23},
                    {"fullName": "Free Guest 3", "age": 24},
                ],
            },
        )
        self.assertEqual(res.status_code, 201)
        bid = res.json()["id"]
        passes = client.get(f"/api/passes/booking/{bid}", headers={"Authorization": f"Bearer {self.tok_aud}"}).json()["passes"]
        self.assertEqual(len(passes), 3)
        self.assertEqual([p["attendee_name"] for p in passes], ["Free Guest 1", "Free Guest 2", "Free Guest 3"])


if __name__ == "__main__":
    unittest.main()
