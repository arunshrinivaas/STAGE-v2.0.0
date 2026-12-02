"""Phase 5.8 Hardening Tests: settlement.pending Consumer & FRONTEND_URL Configuration."""
import atexit
import os
import shutil
import tempfile
import unittest
import uuid

_fd, _tmp_db = tempfile.mkstemp(prefix="stage_p58_test_", suffix=".db")
os.close(_fd)
_src_db = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stage.db")
shutil.copyfile(_src_db, _tmp_db)
os.environ["DATABASE_PATH"] = _tmp_db
os.environ["KAFKA_ENABLED"] = "false"
atexit.register(lambda: os.path.exists(_tmp_db) and os.remove(_tmp_db))

from fastapi.testclient import TestClient
from app.main import app
from app.config import get_frontend_url
from app.database import get_db, init_db
from app.services.auth import create_user_session
from app.services.kafka_consumers import process_notification_event

client = TestClient(app)


class TestPhase58Hardening(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        with get_db() as conn:
            cur = conn.cursor()
            for uid, name, email, role in [
                ("usr-p58-org", "P58 Organiser", "org@p58.test", "organiser"),
                ("usr-p58-aud", "P58 Audience", "aud@p58.test", "audience"),
            ]:
                cur.execute(
                    "INSERT OR IGNORE INTO users (id, name, email, role, password_hash, bio) VALUES (?, ?, ?, ?, 'hash', 'test');",
                    (uid, name, email, role),
                )
        cls.tok_org = create_user_session("usr-p58-org", "organiser")
        cls.tok_aud = create_user_session("usr-p58-aud", "audience")

        ev = client.post(
            "/api/events",
            headers={"Authorization": f"Bearer {cls.tok_org}"},
            json={
                "title": "P58 Settlement Event",
                "artForm": "Music",
                "date": "2027-12-01",
                "time": "19:00",
                "venueId": "venue-01",
                "venueName": "The Vault Amphitheater",
                "city": "Kolkata",
                "totalSeats": 30,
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
        assert ev.status_code == 201, ev.text
        cls.event_id = ev.json()["id"]

        bk = client.post(
            "/api/bookings",
            headers={"Authorization": f"Bearer {cls.tok_aud}"},
            json={
                "eventId": cls.event_id,
                "ticketCount": 1,
                "attendeeName": "P58 Audience",
                "attendeeEmail": "aud@p58.test",
                "paymentMethod": "upi",
                "paymentAmount": 500,
                "idempotencyKey": "p58-bk-1",
            },
        )
        assert bk.status_code == 201, bk.text
        cls.booking_id = bk.json()["id"]

        with get_db() as conn:
            row = conn.execute(
                "SELECT id FROM financial_settlements WHERE event_id = ? LIMIT 1;",
                (cls.event_id,),
            ).fetchone()
            cls.settlement_id = row["id"]

    def test_01_settlement_pending_valid_and_idempotent(self):
        ev_id = str(uuid.uuid4())
        event = {
            "event_id": ev_id,
            "event_type": "settlement.pending",
            "aggregate_type": "financial_settlement",
            "aggregate_id": self.settlement_id,
            "payload": {"settlement_id": self.settlement_id, "status": "pending"},
        }
        with get_db() as conn:
            ok1 = process_notification_event(conn, event)
            ok2 = process_notification_event(conn, event)
            self.assertTrue(ok1)
            self.assertTrue(ok2)
            cnt = conn.execute(
                "SELECT COUNT(*) FROM notifications WHERE recipient_id = 'usr-p58-org' AND source_entity_id = ? AND title = 'Settlement Pending Escrow';",
                (self.settlement_id,),
            ).fetchone()[0]
            self.assertEqual(cnt, 1)

    def test_02_settlement_pending_malformed_and_missing_entity_dlq(self):
        with get_db() as conn:
            bad_ev_id = str(uuid.uuid4())
            ok_bad = process_notification_event(
                conn,
                {
                    "event_id": bad_ev_id,
                    "event_type": "settlement.pending",
                    "aggregate_type": "financial_settlement",
                    "aggregate_id": "",
                    "payload": {},
                },
            )
            self.assertFalse(ok_bad)
            dlq_bad = conn.execute(
                "SELECT failure_category FROM consumer_dead_letter_events WHERE event_id = ?;",
                (bad_ev_id,),
            ).fetchone()
            self.assertIsNotNone(dlq_bad)
            self.assertEqual(dlq_bad["failure_category"], "invalid_payload")

            miss_ev_id = str(uuid.uuid4())
            ok_miss = process_notification_event(
                conn,
                {
                    "event_id": miss_ev_id,
                    "event_type": "settlement.pending",
                    "aggregate_type": "financial_settlement",
                    "aggregate_id": "stl-nonexistent-999",
                    "payload": {"settlement_id": "stl-nonexistent-999"},
                },
            )
            self.assertFalse(ok_miss)
            dlq_miss = conn.execute(
                "SELECT failure_category FROM consumer_dead_letter_events WHERE event_id = ?;",
                (miss_ev_id,),
            ).fetchone()
            self.assertIsNotNone(dlq_miss)
            self.assertEqual(dlq_miss["failure_category"], "missing_entity_reference")

    def test_03_frontend_url_config_and_pass_links(self):
        orig = os.environ.get("FRONTEND_URL")
        try:
            os.environ.pop("FRONTEND_URL", None)
            self.assertEqual(get_frontend_url(), "http://localhost:3000")

            os.environ["FRONTEND_URL"] = "https://qa.stage.example/"
            self.assertEqual(get_frontend_url(), "https://qa.stage.example")
            res = client.get(f"/api/passes/booking/{self.booking_id}", headers={"Authorization": f"Bearer {self.tok_aud}"})
            self.assertEqual(res.status_code, 200)
            self.assertTrue(res.json()["verification_url"].startswith("https://qa.stage.example/verify-pass?token="))

            os.environ["FRONTEND_URL"] = "ftp://invalid.example"
            with self.assertRaises(ValueError):
                get_frontend_url()
        finally:
            if orig is not None:
                os.environ["FRONTEND_URL"] = orig
            else:
                os.environ.pop("FRONTEND_URL", None)


if __name__ == "__main__":
    unittest.main()
