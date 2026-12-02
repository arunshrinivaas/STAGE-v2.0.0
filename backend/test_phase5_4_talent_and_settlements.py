"""Phase 5.4 Backend Tests: Provider Open Talent Ownership RBAC & Settlement List/Detail Hydration."""
import os
import shutil
import sqlite3
import tempfile
import unittest

# Configure isolated temporary database before importing app modules
_tmp_fd, _tmp_db = tempfile.mkstemp(prefix="stage_p54_test_", suffix=".db")
os.close(_tmp_fd)
shutil.copyfile("backend/stage.db", _tmp_db)
os.environ["DATABASE_PATH"] = _tmp_db
os.environ["KAFKA_ENABLED"] = "false"

from fastapi.testclient import TestClient
from app.main import app
from app.database import get_db, init_db
from app.services.auth import create_user_session
from app.services.financial_settlement import reconcile_settlement_ledger

client = TestClient(app)


class TestPhase54TalentAndSettlements(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        with get_db() as conn:
            cur = conn.cursor()
            for uid, name, email, role in [
                ("usr-p54-prov1", "Provider One", "prov1@p54.test", "provider"),
                ("usr-p54-prov2", "Provider Two", "prov2@p54.test", "provider"),
                ("usr-p54-perf", "Performer One", "perf1@p54.test", "performer"),
                ("usr-p54-org", "Organiser One", "org1@p54.test", "organiser"),
                ("usr-p54-aud", "Audience One", "aud1@p54.test", "audience"),
                ("usr-p54-admin", "Admin One", "admin1@p54.test", "admin"),
            ]:
                cur.execute(
                    """
                    INSERT OR IGNORE INTO users (id, name, email, role, password_hash, bio)
                    VALUES (?, ?, ?, ?, 'hash', 'test');
                    """,
                    (uid, name, email, role),
                )
            cur.execute(
                """
                INSERT OR IGNORE INTO stage_venues (
                    id, name, venue_type, address, neighborhood, city,
                    seated_capacity, standing_capacity, formatted_capacity,
                    suitable_categories, amenities, availability_notice,
                    host_name, host_role, host_policy, image_url,
                    provider_id, is_published, status
                )
                VALUES (
                    'venue-p54-1', 'Provider One Loft', 'Acoustic Loft', '12 Park St', 'Park Street', 'Kolkata',
                    60, 80, '60 seated / 80 standing',
                    '["Music"]', '["PA System"]', 'Open slots',
                    'Provider One', 'Venue Host', 'Community policy', 'https://example.com/v1.jpg',
                    'usr-p54-prov1', 1, 'published'
                );
                """
            )
            cur.execute(
                """
                INSERT OR IGNORE INTO stage_venues (
                    id, name, venue_type, address, neighborhood, city,
                    seated_capacity, standing_capacity, formatted_capacity,
                    suitable_categories, amenities, availability_notice,
                    host_name, host_role, host_policy, image_url,
                    provider_id, is_published, status
                )
                VALUES (
                    'venue-p54-2', 'Provider Two Hall', 'Hall', '45 Ballygunge', 'Ballygunge', 'Kolkata',
                    80, 100, '80 seated / 100 standing',
                    '["Music"]', '["Lighting"]', 'Open slots',
                    'Provider Two', 'Venue Host', 'Community policy', 'https://example.com/v2.jpg',
                    'usr-p54-prov2', 1, 'published'
                );
                """
            )

        cls.tok_prov1 = create_user_session("usr-p54-prov1", "provider")
        cls.tok_prov2 = create_user_session("usr-p54-prov2", "provider")
        cls.tok_perf = create_user_session("usr-p54-perf", "performer")
        cls.tok_org = create_user_session("usr-p54-org", "organiser")
        cls.tok_aud = create_user_session("usr-p54-aud", "audience")
        cls.tok_admin = create_user_session("usr-p54-admin", "admin")

    @classmethod
    def tearDownClass(cls):
        if os.path.exists(_tmp_db):
            os.remove(_tmp_db)

    def test_provider_open_talent_ownership_rbac(self):
        # 1. Provider cannot create Model 1 commercial event
        bad_m1 = client.post(
            "/api/events",
            headers={"Authorization": f"Bearer {self.tok_prov1}"},
            json={
                "title": "Blocked Provider Model 1",
                "artForm": "Music",
                "date": "2027-07-01",
                "time": "19:00",
                "venueId": "venue-p54-1",
                "venueName": "Provider One Loft",
                "city": "Kolkata",
                "totalSeats": 50,
                "eventModel": "model_1_commercial",
                "ticketingType": "paid_pass",
                "causePercentage": 70,
                "performerPercentage": 15,
                "venuePercentage": 15,
            },
        )
        self.assertEqual(bad_m1.status_code, 403)

        # 2. Provider 1 cannot create Open Talent opportunity at Provider 2's venue
        bad_venue = client.post(
            "/api/events",
            headers={"Authorization": f"Bearer {self.tok_prov1}"},
            json={
                "title": "Cross Venue Opportunity",
                "artForm": "Music",
                "date": "2027-07-01",
                "time": "19:00",
                "venueId": "venue-p54-2",
                "venueName": "Provider Two Hall",
                "city": "Kolkata",
                "totalSeats": 50,
                "eventModel": "model_2_open_talent",
                "ticketingType": "free_rsvp",
            },
        )
        self.assertEqual(bad_venue.status_code, 403)

        # 3. Provider 1 creates Model 2 Open Talent opportunity at their own venue
        create_res = client.post(
            "/api/events",
            headers={"Authorization": f"Bearer {self.tok_prov1}"},
            json={
                "title": "Provider 1 Acoustic Open Stage",
                "artForm": "Music",
                "date": "2027-07-02",
                "time": "18:30",
                "venueId": "venue-p54-1",
                "venueName": "Provider One Loft",
                "city": "Kolkata",
                "totalSeats": 40,
                "eventModel": "model_2_open_talent",
                "ticketingType": "free_rsvp",
            },
        )
        self.assertEqual(create_res.status_code, 201)
        opp_id = create_res.json()["id"]

        # 4. Performer applies -> 201
        apply_res = client.post(
            f"/api/talent/opportunities/{opp_id}/apply",
            headers={"Authorization": f"Bearer {self.tok_perf}"},
            json={"artForm": "Music", "statement": "Solo acoustic set"},
        )
        self.assertEqual(apply_res.status_code, 201)
        app_id = apply_res.json()["id"]

        # 5. Non-owner Provider 2 cannot view applications, update status, edit, or close opportunity
        self.assertEqual(
            client.get(f"/api/talent/opportunities/{opp_id}/applications", headers={"Authorization": f"Bearer {self.tok_prov2}"}).status_code,
            403,
        )
        self.assertEqual(
            client.patch(
                f"/api/talent/applications/{app_id}/status",
                headers={"Authorization": f"Bearer {self.tok_prov2}"},
                json={"status": "accepted"},
            ).status_code,
            403,
        )
        self.assertEqual(
            client.put(
                f"/api/events/{opp_id}",
                headers={"Authorization": f"Bearer {self.tok_prov2}"},
                json={"title": "Hijacked"},
            ).status_code,
            403,
        )
        self.assertEqual(
            client.post(
                f"/api/events/{opp_id}/cancel",
                headers={"Authorization": f"Bearer {self.tok_prov2}"},
                json={"reason": "Hijacked"},
            ).status_code,
            403,
        )

        # 6. Owner Provider 1 CAN view incoming apps, edit, unpublish/republish, and accept application
        inc = client.get("/api/talent/applications/incoming", headers={"Authorization": f"Bearer {self.tok_prov1}"})
        self.assertEqual(inc.status_code, 200)
        self.assertTrue(any(a["id"] == app_id for a in inc.json()))

        acc = client.patch(
            f"/api/talent/applications/{app_id}/status",
            headers={"Authorization": f"Bearer {self.tok_prov1}"},
            json={"status": "accepted", "reason": "Confirmed by venue host"},
        )
        self.assertEqual(acc.status_code, 200)
        self.assertEqual(acc.json()["status"], "accepted")

        # Unpublish hides from public /api/talent/opportunities, republish restores
        unpub = client.put(
            f"/api/events/{opp_id}",
            headers={"Authorization": f"Bearer {self.tok_prov1}"},
            json={"status": "unpublished", "reason": "Lineup full"},
        )
        self.assertEqual(unpub.status_code, 200)
        self.assertEqual(unpub.json()["status"], "unpublished")
        pub_ids = {o["id"] for o in client.get("/api/talent/opportunities").json()}
        self.assertNotIn(opp_id, pub_ids)

        repub = client.put(
            f"/api/events/{opp_id}",
            headers={"Authorization": f"Bearer {self.tok_prov1}"},
            json={"status": "scheduled", "reason": "Reopened"},
        )
        self.assertEqual(repub.status_code, 200)
        pub_ids_after = {o["id"] for o in client.get("/api/talent/opportunities").json()}
        self.assertIn(opp_id, pub_ids_after)

        # Close opportunity via cancel endpoint
        close_res = client.post(
            f"/api/events/{opp_id}/cancel",
            headers={"Authorization": f"Bearer {self.tok_prov1}"},
            json={"reason": "Showcase concluded"},
        )
        self.assertEqual(close_res.status_code, 200)
        self.assertEqual(close_res.json()["status"], "cancelled")

    def test_settlement_list_and_detail_hydration_consistency(self):
        # Create a Model 1 70/15/15 event & booking -> settled settlement
        ev_res = client.post(
            "/api/events",
            headers={"Authorization": f"Bearer {self.tok_org}"},
            json={
                "title": "Settlement Hydration Check",
                "artForm": "Music",
                "date": "2027-08-01",
                "time": "19:00",
                "venueId": "venue-01",
                "venueName": "The Vault Amphitheater",
                "city": "Kolkata",
                "totalSeats": 50,
                "eventModel": "model_1_commercial",
                "ticketingType": "paid_pass",
                "causeId": "cause-01",
                "ticketPrice": 500,
                "causePercentage": 70,
                "performerPercentage": 15,
                "venuePercentage": 15,
            },
        )
        self.assertEqual(ev_res.status_code, 201)
        ev_id = ev_res.json()["id"]

        b_res = client.post(
            "/api/bookings",
            headers={"Authorization": f"Bearer {self.tok_aud}"},
            json={
                "eventId": ev_id,
                "ticketCount": 2,
                "attendeeName": "Audience One",
                "attendeeEmail": "aud1@p54.test",
                "paymentMethod": "upi",
                "paymentAmount": 1000,
                "idempotencyKey": "p54-stl-1",
            },
        )
        self.assertEqual(b_res.status_code, 201)

        # List settlements & find the new settled record
        stl_list = client.get("/api/settlements", headers={"Authorization": f"Bearer {self.tok_org}"}).json()
        settled_row = next((s for s in stl_list if s["event_id"] == ev_id), None)
        self.assertIsNotNone(settled_row)
        self.assertEqual(settled_row["venue_share"], "150.00")
        self.assertEqual(settled_row["cause_share"], "700.00")
        self.assertEqual(settled_row["performer_share"], "150.00")

        # Detail endpoint matches reconciliation
        detail = client.get(f"/api/settlements/{settled_row['id']}", headers={"Authorization": f"Bearer {self.tok_org}"}).json()
        self.assertEqual(detail["settlement"]["venue_share"], detail["reconciliation"]["venue_share"])
        self.assertEqual(detail["settlement"]["cause_share"], detail["reconciliation"]["cause_share"])
        self.assertEqual(detail["settlement"]["performer_share"], detail["reconciliation"]["performer_share"])

        # Cancel booking -> reversed record still matches reconciliation
        b_id = b_res.json()["id"]
        c_res = client.post(f"/api/bookings/{b_id}/cancel", headers={"Authorization": f"Bearer {self.tok_aud}"})
        self.assertEqual(c_res.status_code, 200)
        rev_detail = client.get(f"/api/settlements/{settled_row['id']}", headers={"Authorization": f"Bearer {self.tok_org}"}).json()
        self.assertEqual(rev_detail["settlement"]["status"], "reversed")
        self.assertEqual(rev_detail["settlement"]["venue_share"], rev_detail["reconciliation"]["venue_share"])

        # Legacy v1.0 record: shares preserved untouched, venue_share '0.00' without altering cause/performer/platform_fee
        legacy = next((s for s in stl_list if s.get("calculation_version") == "v1.0"), None)
        self.assertIsNotNone(legacy)
        leg_detail = client.get(f"/api/settlements/{legacy['id']}", headers={"Authorization": f"Bearer {self.tok_org}"}).json()
        self.assertEqual(leg_detail["settlement"]["venue_share"], leg_detail["reconciliation"]["venue_share"])
        self.assertEqual(leg_detail["settlement"]["cause_share"], leg_detail["reconciliation"]["cause_share"])
        self.assertEqual(leg_detail["settlement"]["performer_share"], leg_detail["reconciliation"]["performer_share"])


if __name__ == "__main__":
    unittest.main()
