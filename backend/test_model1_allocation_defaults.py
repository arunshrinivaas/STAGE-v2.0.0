"""Regression Tests for Model 1 Allocation Defaults, Legacy Protection, and Municipal Validation."""
import atexit
import os
import shutil
import tempfile
import unittest

_fd, _tmp_db = tempfile.mkstemp(prefix="stage_m1_alloc_", suffix=".db")
os.close(_fd)
_src_db = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stage.db")
shutil.copyfile(_src_db, _tmp_db)
os.environ["DATABASE_PATH"] = _tmp_db
os.environ["KAFKA_ENABLED"] = "false"
atexit.register(lambda: os.path.exists(_tmp_db) and os.remove(_tmp_db))

from fastapi.testclient import TestClient
from app.main import app
from app.database import get_db, init_db
from app.services.auth import create_user_session
from app.services.event_metadata import embed_event_metadata

client = TestClient(app)


class TestModel1AllocationDefaults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        with get_db() as conn:
            for uid, name, email, role in [
                ("usr-m1-org", "M1 Organiser", "org@m1test.local", "organiser"),
                ("usr-m1-aud", "M1 Audience", "aud@m1test.local", "audience"),
            ]:
                conn.execute(
                    "INSERT OR IGNORE INTO users (id, name, email, role, password_hash, bio) VALUES (?, ?, ?, ?, 'hash', 'test');",
                    (uid, name, email, role),
                )
        cls.tok_org = create_user_session("usr-m1-org", "organiser")
        cls.tok_aud = create_user_session("usr-m1-aud", "audience")

    def test_01_new_model1_gets_automatic_70_15_15_and_preserves_on_edit(self):
        # Create Model 1 event without specifying percentages
        res = client.post(
            "/api/events",
            headers={"Authorization": f"Bearer {self.tok_org}"},
            json={
                "title": "Auto 70/15/15 Showcase",
                "artForm": "Music",
                "date": "2027-12-22",
                "time": "19:00",
                "venueId": "venue-01",
                "venueName": "The Vault Amphitheater",
                "city": "Kolkata",
                "totalSeats": 40,
                "eventModel": "model_1_commercial",
                "ticketingType": "paid_pass",
                "causeId": "cause-01",
                "ticketPrice": 500,
                "attendanceMode": "standing",
            },
        )
        self.assertEqual(res.status_code, 201, res.text)
        ev = res.json()
        self.assertEqual(ev["causePercentage"], 70.0)
        self.assertEqual(ev["performerPercentage"], 15.0)
        self.assertEqual(ev["venuePercentage"], 15.0)
        self.assertTrue(ev["allocationComplete"])

        # Edit title only -> allocation preserved untouched
        upd = client.put(
            f"/api/events/{ev['id']}",
            headers={"Authorization": f"Bearer {self.tok_org}"},
            json={"title": "Auto 70/15/15 Showcase Updated"},
        )
        self.assertEqual(upd.status_code, 200, upd.text)
        ev2 = upd.json()
        self.assertEqual(ev2["causePercentage"], 70.0)
        self.assertEqual(ev2["performerPercentage"], 15.0)
        self.assertEqual(ev2["venuePercentage"], 15.0)

        # Municipal draft reads authoritative 70/15/15
        muni = client.post(
            "/api/civic/intimation-letters/generate",
            headers={"Authorization": f"Bearer {self.tok_org}"},
            json={
                "eventId": ev["id"],
                "recipient": {
                    "authorityName": "Kolkata Municipal Corp",
                    "department": "Cultural Cell",
                    "address": "5 S.N. Banerjee Road, Kolkata",
                },
            },
        )
        self.assertEqual(muni.status_code, 201, muni.text)
        fa = muni.json()["structuredData"]["financial_transparency"]
        self.assertEqual(fa["cause_percentage"], 70.0)
        self.assertEqual(fa["performer_percentage"], 15.0)
        self.assertEqual(fa["venue_percentage"], 15.0)

        # Booking + settlement uses 70/15/15 snapshot
        bk = client.post(
            "/api/bookings",
            headers={"Authorization": f"Bearer {self.tok_aud}"},
            json={
                "eventId": ev["id"],
                "ticketCount": 2,
                "attendeeName": "M1 Audience",
                "attendeeEmail": "aud@m1test.local",
                "paymentMethod": "upi",
                "paymentAmount": 1000,
                "idempotencyKey": "m1-auto-bk-1",
            },
        )
        self.assertEqual(bk.status_code, 201, bk.text)
        stls = client.get("/api/settlements", headers={"Authorization": f"Bearer {self.tok_org}"}).json()
        stl = next(s for s in stls if s["event_id"] == ev["id"])
        self.assertEqual(stl["cause_share"], "700.00")
        self.assertEqual(stl["performer_share"], "150.00")
        self.assertEqual(stl["venue_share"], "150.00")

    def test_02_incomplete_legacy_not_silently_converted_and_explicit_correction(self):
        # Seed an unpublished incomplete legacy 80% event with 0 bookings/settlements
        ev_id = "evt-legacy-unpub-80"
        desc = embed_event_metadata("Legacy event", {"event_model": "model_1_commercial", "opportunity_status": "unpublished"})
        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO events (
                    id, title, performer_id, performer_name, performer_handle,
                    art_form, sub_genre, date, time, date_time_iso, venue_id, venue_name, neighborhood, city,
                    is_indoor, total_seats, available_seats, price_label, seat_status,
                    image_url, description, cause_id, cause_name, cause_percentage,
                    organiser_id, event_model, ticketing_type, status
                ) VALUES (
                    ?, 'Legacy 80% Unpublished', 'usr-m1-org', 'Legacy Perf', '@leg',
                    'Music', 'Classical', '2027-12-25', '19:00', '2027-12-25T19:00:00', 'venue-01', 'The Vault Amphitheater', 'Park St', 'Kolkata',
                    1, 50, 50, '₹500', 'available',
                    'https://example.com/a.jpg', ?, 'cause-01', 'Cause', 80.0,
                    'usr-m1-org', 'model_1_commercial', 'paid_pass', 'scheduled'
                );
                """,
                (ev_id, desc),
            )

        # Normal GET / PUT must NOT silently convert 80% -> 70/15/15
        ev_get = client.get(f"/api/events/{ev_id}").json()
        self.assertEqual(ev_get["causePercentage"], 80.0)
        self.assertFalse(ev_get["allocationComplete"])

        ev_put = client.put(
            f"/api/events/{ev_id}",
            headers={"Authorization": f"Bearer {self.tok_org}"},
            json={"title": "Legacy 80% Still Incomplete"},
        )
        self.assertEqual(ev_put.status_code, 200)
        self.assertEqual(ev_put.json()["causePercentage"], 80.0)
        self.assertFalse(ev_put.json()["allocationComplete"])

        # Explicit apply-standard-allocation converts unpublished 0-booking legacy event to 70/15/15 + history
        fix = client.post(
            f"/api/events/{ev_id}/apply-standard-allocation",
            headers={"Authorization": f"Bearer {self.tok_org}"},
        )
        self.assertEqual(fix.status_code, 200, fix.text)
        fixed = fix.json()
        self.assertEqual(fixed["causePercentage"], 70.0)
        self.assertEqual(fixed["performerPercentage"], 15.0)
        self.assertEqual(fixed["venuePercentage"], 15.0)
        self.assertTrue(fixed["allocationComplete"])

        # Repeating on already-complete event is rejected (400)
        fix_again = client.post(
            f"/api/events/{ev_id}/apply-standard-allocation",
            headers={"Authorization": f"Bearer {self.tok_org}"},
        )
        self.assertEqual(fix_again.status_code, 400)


if __name__ == "__main__":
    unittest.main()
