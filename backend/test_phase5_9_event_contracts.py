"""Phase 5.9 Tests: Event Contracts (settlement.reversed, Telemetry), Consumer Group Isolation & DLQ Replay."""
import atexit
import os
import shutil
import tempfile
import unittest
import uuid

_fd, _tmp_db = tempfile.mkstemp(prefix="stage_p59_test_", suffix=".db")
os.close(_fd)
_src_db = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stage.db")
shutil.copyfile(_src_db, _tmp_db)
os.environ["DATABASE_PATH"] = _tmp_db
os.environ["KAFKA_ENABLED"] = "false"
atexit.register(lambda: os.path.exists(_tmp_db) and os.remove(_tmp_db))

from fastapi.testclient import TestClient
from app.main import app
from app.config import get_kafka_consumer_groups
from app.database import get_db, init_db
from app.services.auth import create_user_session
from app.services.kafka_consumers import (
    process_notification_event,
    process_analytics_event,
    resolve_consumer_dead_letter_event,
)

client = TestClient(app)


class TestPhase59EventContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        with get_db() as conn:
            cur = conn.cursor()
            for uid, name, email, role in [
                ("usr-p59-org", "P59 Organiser", "org@p59.test", "organiser"),
                ("usr-p59-aud", "P59 Audience", "aud@p59.test", "audience"),
                ("usr-p59-admin", "P59 Admin", "admin@p59.test", "admin"),
            ]:
                cur.execute(
                    "INSERT OR IGNORE INTO users (id, name, email, role, password_hash, bio) VALUES (?, ?, ?, ?, 'hash', 'test');",
                    (uid, name, email, role),
                )
        cls.tok_org = create_user_session("usr-p59-org", "organiser")
        cls.tok_aud = create_user_session("usr-p59-aud", "audience")

        ev = client.post(
            "/api/events",
            headers={"Authorization": f"Bearer {cls.tok_org}"},
            json={
                "title": "P59 Contract Event",
                "artForm": "Music",
                "date": "2027-12-15",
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
                "attendeeName": "P59 Audience",
                "attendeeEmail": "aud@p59.test",
                "paymentMethod": "upi",
                "paymentAmount": 500,
                "idempotencyKey": "p59-bk-1",
            },
        )
        assert bk.status_code == 201, bk.text
        cls.booking_id = bk.json()["id"]
        with get_db() as conn:
            cls.settlement_id = conn.execute(
                "SELECT id FROM financial_settlements WHERE event_id = ? LIMIT 1;",
                (cls.event_id,),
            ).fetchone()["id"]

    def test_01_settlement_reversed_contract_and_idempotency(self):
        ev_id = str(uuid.uuid4())
        event = {
            "event_id": ev_id,
            "event_type": "settlement.reversed",
            "aggregate_type": "financial_settlement",
            "aggregate_id": self.settlement_id,
            "payload": {
                "settlement_id": self.settlement_id,
                "status": "reversed",
                "reversed_amount": "500.00",
                "reason": "Attendee cancellation",
            },
        }
        with get_db() as conn:
            self.assertTrue(process_notification_event(conn, event))
            self.assertTrue(process_notification_event(conn, event))
            rev_notifs = conn.execute(
                "SELECT title, message FROM notifications WHERE recipient_id = 'usr-p59-org' AND source_entity_id = ? AND title = 'Settlement Reversed';",
                (self.settlement_id,),
            ).fetchall()
            self.assertEqual(len(rev_notifs), 1)
            self.assertIn("reversed", rev_notifs[0]["message"].lower())
            # Must never emit misleading completed/settled notification
            bad_notifs = conn.execute(
                "SELECT COUNT(*) FROM notifications WHERE recipient_id = 'usr-p59-org' AND source_entity_id = ? AND title = 'Financial Settlement Update';",
                (self.settlement_id,),
            ).fetchone()[0]
            self.assertEqual(bad_notifs, 0)

            # Malformed payload -> DLQ invalid_payload
            bad_id = str(uuid.uuid4())
            self.assertFalse(
                process_notification_event(
                    conn,
                    {"event_id": bad_id, "event_type": "settlement.reversed", "aggregate_id": "", "payload": {}},
                )
            )
            cat = conn.execute(
                "SELECT failure_category FROM consumer_dead_letter_events WHERE event_id = ?;",
                (bad_id,),
            ).fetchone()["failure_category"]
            self.assertEqual(cat, "invalid_payload")

    def test_02_payment_and_donation_telemetry_routing(self):
        with get_db() as conn:
            before_notifs = conn.execute("SELECT COUNT(*) FROM notifications;").fetchone()[0]
            for et, payload in [
                ("payment.simulated_transaction", {"transaction_ref": "SIM-1", "amount": 500, "booking_id": self.booking_id}),
                ("payment.refund_simulated", {"booking_id": self.booking_id, "amount": 500, "refund_id": "REF-1"}),
                ("donation.simulated_transaction", {"cause_id": "cause-01", "amount": 250, "transaction_ref": "SIM-DON-1"}),
            ]:
                ev_id = str(uuid.uuid4())
                ev = {
                    "event_id": ev_id,
                    "event_type": et,
                    "aggregate_type": "telemetry",
                    "aggregate_id": ev_id,
                    "payload": payload,
                }
                self.assertTrue(process_notification_event(conn, ev))
                self.assertTrue(process_analytics_event(conn, ev))
                ea_cnt = conn.execute("SELECT COUNT(*) FROM event_analytics WHERE event_id = ?;", (ev_id,)).fetchone()[0]
                self.assertEqual(ea_cnt, 1)

            after_notifs = conn.execute("SELECT COUNT(*) FROM notifications;").fetchone()[0]
            self.assertEqual(before_notifs, after_notifs)

            # Malformed telemetry -> DLQ invalid_payload
            bad_tel_id = str(uuid.uuid4())
            self.assertFalse(
                process_notification_event(
                    conn,
                    {"event_id": bad_tel_id, "event_type": "payment.simulated_transaction", "aggregate_id": "x", "payload": {}},
                )
            )
            cat = conn.execute(
                "SELECT failure_category FROM consumer_dead_letter_events WHERE event_id = ?;",
                (bad_tel_id,),
            ).fetchone()["failure_category"]
            self.assertEqual(cat, "invalid_payload")

    def test_03_consumer_group_environment_isolation(self):
        orig_env = os.environ.get("STAGE_ENV")
        orig_n = os.environ.get("KAFKA_NOTIFICATIONS_GROUP_ID")
        orig_a = os.environ.get("KAFKA_ANALYTICS_GROUP_ID")
        try:
            os.environ.pop("KAFKA_NOTIFICATIONS_GROUP_ID", None)
            os.environ.pop("KAFKA_ANALYTICS_GROUP_ID", None)

            os.environ.pop("STAGE_ENV", None)
            self.assertEqual(get_kafka_consumer_groups(), ("stage-notifications", "stage-analytics"))

            os.environ["STAGE_ENV"] = "qa"
            self.assertEqual(get_kafka_consumer_groups(), ("stage-notifications-qa", "stage-analytics-qa"))

            os.environ["STAGE_ENV"] = "prod"
            self.assertEqual(get_kafka_consumer_groups(), ("stage-notifications-prod", "stage-analytics-prod"))

            os.environ["KAFKA_NOTIFICATIONS_GROUP_ID"] = "same-group"
            os.environ["KAFKA_ANALYTICS_GROUP_ID"] = "same-group"
            with self.assertRaises(ValueError):
                get_kafka_consumer_groups()
        finally:
            for k, v in [("STAGE_ENV", orig_env), ("KAFKA_NOTIFICATIONS_GROUP_ID", orig_n), ("KAFKA_ANALYTICS_GROUP_ID", orig_a)]:
                if v is not None:
                    os.environ[k] = v
                else:
                    os.environ.pop(k, None)

    def test_04_explicit_dlq_replay_and_audit(self):
        ev_id = str(uuid.uuid4())
        event = {
            "event_id": ev_id,
            "event_type": "settlement.pending",
            "aggregate_type": "financial_settlement",
            "aggregate_id": self.settlement_id,
            "payload": {"settlement_id": self.settlement_id, "status": "pending"},
        }
        with get_db() as conn:
            # Simulate pre-fix DLQ record without deleting it
            conn.execute(
                """
                INSERT INTO consumer_dead_letter_events (
                    id, consumer_group, event_id, event_type, aggregate_type, aggregate_id,
                    failure_category, error_message, payload, attempts, status
                ) VALUES ('cdl-p59-replay', 'stage-notifications', ?, 'settlement.pending', 'financial_settlement', ?, 'unknown_event_type', 'Simulated pre-5.8 DLQ', '{}', 1, 'unresolved');
                """,
                (ev_id, self.settlement_id),
            )
            # Explicit replay using original event_id (twice -> idempotent)
            self.assertTrue(process_notification_event(conn, event))
            self.assertTrue(process_notification_event(conn, event))
            cnt = conn.execute(
                "SELECT COUNT(*) FROM notifications WHERE recipient_id = 'usr-p59-org' AND source_entity_id = ? AND title = 'Settlement Pending Escrow';",
                (self.settlement_id,),
            ).fetchone()[0]
            self.assertEqual(cnt, 1)

            # Auditably resolve DLQ record without deleting it
            res = resolve_consumer_dead_letter_event(
                conn=conn,
                failure_id="cdl-p59-replay",
                resolved_by="usr-p59-admin",
                action="resolved",
                note="Explicitly replayed after Phase 5.8 settlement.pending support",
            )
            self.assertEqual(res["status"], "resolved")
            row = conn.execute("SELECT status, resolved_by FROM consumer_dead_letter_events WHERE id = 'cdl-p59-replay';").fetchone()
            self.assertEqual(row["status"], "resolved")
            self.assertEqual(row["resolved_by"], "usr-p59-admin")


if __name__ == "__main__":
    unittest.main()
