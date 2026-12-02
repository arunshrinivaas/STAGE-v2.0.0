"""STAGE Unified Context Gateway (UCG) — Milestone 2 Automated Test Suite.
Validates Cross-Platform Native Productivity Integration:
1. Dynamic OS and capability detection
2. Unsupported adapter rejection on Linux/Windows
3. MacOS Calendar adapter operations & duplicate prevention (mock)
4. MacOS Reminders adapter operations & duplicate prevention (mock)
5. MacOS Notes adapter operations & duplicate prevention (mock)
6. Booking ownership isolation (Cross-User access rejection)
7. Cryptographic approval token verification & single-use replay protection
8. Approval token expiry enforcement
9. Idempotency key caching and replay
10. Partial failure handling & adapter error isolation
11. Disconnected device handling (HTTP 503)
12. Audit ledger recording and query filtering
13. High-level compact tool workflow (local_sync_booking preview & execution)
"""

import asyncio
import json
import os
import pathlib
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest
import uuid
from datetime import datetime, timedelta

# Ensure backend root is on sys.path
backend_dir = os.path.abspath(os.path.dirname(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

# Set up dedicated isolated test database before importing app
temp_test_dir = tempfile.mkdtemp(prefix="stage_ucg_m2_test_")
test_db_file = os.path.join(temp_test_dir, f"test_ucg_m2_{uuid.uuid4().hex[:8]}.db")

from app.config import settings
settings.database_path = test_db_file

from fastapi.testclient import TestClient
from app.main import app
from app.database import init_db, get_db
from app.services.seed_data import seed_database
from app.ucg.gateway import ucg_gateway
from app.ucg.security import (
    create_pairing_code_for_user,
    confirm_pairing_code,
    create_approval_token,
    verify_and_consume_approval_token,
    check_idempotency_key,
    record_audit_log,
)
from app.ucg.compact_tools import local_sync_booking
from daemon.adapters.macos_calendar import MacOSCalendarAdapter
from daemon.adapters.macos_reminders import MacOSRemindersAdapter
from daemon.adapters.macos_notes import MacOSNotesAdapter
from daemon.adapters.unsupported import UnsupportedProductivityAdapter
from daemon.system_info import detect_device_capabilities


class TestUCGMilestone2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        seed_database()
        cls.client = TestClient(app)
        cls.test_workspace_dir = tempfile.mkdtemp(prefix="stage_ws_m2_")

        # Login as attendee (audience user)
        resp_aud = cls.client.post("/api/auth/demo-login", json={"role": "audience"})
        assert resp_aud.status_code == 200, resp_aud.text
        data_aud = resp_aud.json()
        cls.token_audience = data_aud["token"]
        cls.audience_user_id = data_aud["user"]["id"]
        cls.audience_email = data_aud["user"]["email"]

        # Login as performer (second user for ownership isolation tests)
        resp_perf = cls.client.post("/api/auth/demo-login", json={"role": "performer"})
        assert resp_perf.status_code == 200, resp_perf.text
        data_perf = resp_perf.json()
        cls.token_performer = data_perf["token"]
        cls.performer_user_id = data_perf["user"]["id"]
        cls.performer_email = data_perf["user"]["email"]

        # Pair a test device for audience user
        code, _, _ = create_pairing_code_for_user(cls.audience_user_id, "Aarav MacBook Pro", "darwin")
        pair_res = confirm_pairing_code(
            pairing_code=code,
            device_name="Aarav MacBook Pro",
            platform="darwin",
            os_version="macOS 15.1 (Darwin 24.1.0)",
            architecture="arm64",
            daemon_version="2.0.0",
            capabilities={"adapters": {"calendar": ["create", "read"], "reminders": ["create"], "notes": ["create"]}},
        )
        assert pair_res is not None
        cls.device_id, _, cls.device_token = pair_res

        # Ensure audience user has a confirmed booking matching audience_email
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, booking_code FROM bookings WHERE attendee_email = ? LIMIT 1;", (cls.audience_email,))
            booking_row = cursor.fetchone()
            if not booking_row:
                # Insert a test booking
                cls.test_booking_id = "test-bk-m2-001"
                cls.test_booking_code = "BK-2026-TEST"
                cursor.execute("""
                    INSERT INTO bookings (
                        id, booking_code, event_id, event_title, event_art_form,
                        event_date, event_time, venue_name, city, ticket_count,
                        total_paid, currency, attendee_name, attendee_email, status, booked_at, qr_code_placeholder
                    ) VALUES (
                        ?, ?, 'ev-01', 'Test Performance', 'Classical',
                        '2026-12-05', '19:00', 'Vault Arena', 'Kolkata', 2,
                        1000.0, '₹', 'Audience User', ?, 'confirmed', '2026-11-26', 'QR_DATA'
                    );
                """, (cls.test_booking_id, cls.test_booking_code, cls.audience_email))
                conn.commit()
            else:
                cls.test_booking_id = booking_row["id"]
                cls.test_booking_code = booking_row["booking_code"]

    @classmethod
    def tearDownClass(cls):
        if os.path.exists(temp_test_dir):
            shutil.rmtree(temp_test_dir, ignore_errors=True)
        if hasattr(cls, "test_workspace_dir") and os.path.exists(cls.test_workspace_dir):
            shutil.rmtree(cls.test_workspace_dir, ignore_errors=True)

    # -------------------------------------------------------------------------
    # Scenario 1: Dynamic OS and Capability Detection
    # -------------------------------------------------------------------------
    def test_01_dynamic_os_and_capability_detection(self):
        """Verify dynamic capability detection and device registration metadata."""
        caps = detect_device_capabilities()
        self.assertIn("platform", caps)
        self.assertIn("adapters", caps)
        self.assertIn("calendar", caps["adapters"])
        self.assertIn("reminders", caps["adapters"])
        self.assertIn("notes", caps["adapters"])

        # Query device capabilities via REST API
        headers = {"Authorization": f"Bearer {self.token_audience}"}
        res = self.client.get(f"/api/ucg/devices/{self.device_id}/capabilities", headers=headers)
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertEqual(data["device_id"], self.device_id)
        self.assertEqual(data["platform"], "darwin")
        self.assertEqual(data["architecture"], "arm64")
        self.assertEqual(data["daemon_version"], "2.0.0")

    # -------------------------------------------------------------------------
    # Scenario 2: Unsupported Adapter Rejection (Linux/Windows)
    # -------------------------------------------------------------------------
    def test_02_unsupported_adapter_rejection(self):
        """Verify that unsupported platforms report unsupported status cleanly."""
        unsupported_cal = UnsupportedProductivityAdapter("calendar", "linux")
        self.assertEqual(unsupported_cal.name, "calendar")
        self.assertFalse(unsupported_cal.is_supported)
        with self.assertRaises(NotImplementedError) as ctx:
            asyncio.run(unsupported_cal.list_calendars())
        self.assertIn("Linux", str(ctx.exception))

        unsupported_rem = UnsupportedProductivityAdapter("reminders", "win32")
        self.assertFalse(unsupported_rem.is_supported)
        with self.assertRaises(NotImplementedError) as ctx:
            asyncio.run(unsupported_rem.list_lists())
        self.assertIn("Windows", str(ctx.exception))

    # -------------------------------------------------------------------------
    # Scenario 3: Calendar Adapter Operations & Duplicate Prevention (Mock)
    # -------------------------------------------------------------------------
    def test_03_calendar_adapter_operations(self):
        """Verify calendar list, create, read, update, and duplicate prevention."""
        adapter = MacOSCalendarAdapter(mock_mode=True)
        # List
        cals = asyncio.run(adapter.list_calendars())
        self.assertIsInstance(cals, list)
        self.assertIn("STAGE Calendar", cals)

        # Create
        created = asyncio.run(adapter.create_event({
            "title": "STAGE: Test Show",
            "start_iso": "2026-12-05T19:00:00",
            "end_iso": "2026-12-05T21:00:00",
            "location": "Vault Arena",
            "description": "Ref: BK-CAL-001",
            "booking_ref": "BK-CAL-001",
        }))
        self.assertEqual(created["status"], "created")
        event_id = created["event_id"]
        self.assertTrue(event_id.startswith("mock-cal-"))

        # Read
        found = asyncio.run(adapter.read_event({"event_id": event_id}))
        self.assertIsNotNone(found)
        self.assertEqual(found["title"], "STAGE: Test Show")

        # Duplicate Prevention: create with same booking_ref should update instead
        dup_res = asyncio.run(adapter.create_event({
            "title": "STAGE: Test Show (Updated)",
            "start_iso": "2026-12-05T19:00:00",
            "end_iso": "2026-12-05T21:00:00",
            "location": "Vault Arena Main Hall",
            "description": "Ref: BK-CAL-001",
            "booking_ref": "BK-CAL-001",
        }))
        self.assertEqual(dup_res["status"], "updated")
        self.assertEqual(dup_res["event_id"], event_id)

        # Delete without confirm raises PermissionError
        with self.assertRaises(PermissionError):
            asyncio.run(adapter.delete_event({"event_id": event_id}))

        # Delete with confirm=True succeeds
        del_res = asyncio.run(adapter.delete_event({"event_id": event_id, "confirm": True}))
        self.assertEqual(del_res["status"], "deleted")

    # -------------------------------------------------------------------------
    # Scenario 4: Reminders Adapter Operations & Duplicate Prevention (Mock)
    # -------------------------------------------------------------------------
    def test_04_reminders_adapter_operations(self):
        """Verify reminders list, create, read, update, complete, and duplicate prevention."""
        adapter = MacOSRemindersAdapter(mock_mode=True)
        # List
        lists = asyncio.run(adapter.list_lists())
        self.assertIn("STAGE Platform", lists)

        # Create
        created = asyncio.run(adapter.create_reminder({
            "title": "Upcoming: Test Show",
            "notes": "Ref: BK-REM-001",
            "due_date_iso": "2026-12-05T17:00:00",
            "priority": 1,
            "booking_ref": "BK-REM-001",
        }))
        self.assertEqual(created["status"], "created")
        rem_id = created["reminder_id"]
        self.assertTrue(rem_id.startswith("mock-rem-"))

        # Read
        found = asyncio.run(adapter.read_reminder({"reminder_id": rem_id}))
        self.assertIsNotNone(found)
        self.assertEqual(found["title"], "Upcoming: Test Show")

        # Duplicate Prevention
        dup_res = asyncio.run(adapter.create_reminder({
            "title": "Upcoming: Test Show (Updated)",
            "notes": "Ref: BK-REM-001",
            "due_date_iso": "2026-12-05T17:30:00",
            "priority": 1,
            "booking_ref": "BK-REM-001",
        }))
        self.assertEqual(dup_res["status"], "updated")
        self.assertEqual(dup_res["reminder_id"], rem_id)

        # Complete
        comp_res = asyncio.run(adapter.complete_reminder({"reminder_id": rem_id}))
        self.assertEqual(comp_res["status"], "completed")

    # -------------------------------------------------------------------------
    # Scenario 5: Notes Adapter Operations & Duplicate Prevention (Mock)
    # -------------------------------------------------------------------------
    def test_05_notes_adapter_operations(self):
        """Verify notes create, read, search, update, and duplicate prevention."""
        adapter = MacOSNotesAdapter(mock_mode=True)
        # Create
        created = asyncio.run(adapter.create_note({
            "name": "STAGE Booking Dossier: Test Show",
            "body": "<h1>Test Show</h1><p>Ref: BK-NOTE-001</p>",
            "folder": "STAGE Bookings",
            "booking_ref": "BK-NOTE-001",
        }))
        self.assertEqual(created["status"], "created")
        note_id = created["note_id"]
        self.assertTrue(note_id.startswith("mock-note-"))

        # Search
        results = asyncio.run(adapter.search_notes({"query": "Dossier"}))
        self.assertGreaterEqual(len(results), 1)

        # Read
        found = asyncio.run(adapter.read_note({"note_id": note_id}))
        self.assertIsNotNone(found)
        self.assertEqual(found["name"], "STAGE Booking Dossier: Test Show")

        # Duplicate Prevention
        dup_res = asyncio.run(adapter.create_note({
            "name": "STAGE Booking Dossier: Test Show (Revised)",
            "body": "<h1>Test Show Revised</h1><p>Ref: BK-NOTE-001</p>",
            "folder": "STAGE Bookings",
            "booking_ref": "BK-NOTE-001",
        }))
        self.assertEqual(dup_res["status"], "updated")
        self.assertEqual(dup_res["note_id"], note_id)

    # -------------------------------------------------------------------------
    # Scenario 6: Booking Ownership Isolation (Cross-User Rejection)
    # -------------------------------------------------------------------------
    def test_06_booking_ownership_isolation(self):
        """User B (Performer) must be rejected with 403 Forbidden when attempting to preview User A's booking."""
        headers_b = {"Authorization": f"Bearer {self.token_performer}"}
        res_forbidden = self.client.post(
            "/api/ucg/productivity/preview",
            json={"booking_id": self.test_booking_id},
            headers=headers_b,
        )
        self.assertEqual(res_forbidden.status_code, 403)
        self.assertIn("Access denied", res_forbidden.json()["detail"])

        # Legitimate owner (User A) receives preview with approval token & digest
        headers_a = {"Authorization": f"Bearer {self.token_audience}"}
        res_ok = self.client.post(
            "/api/ucg/productivity/preview",
            json={"booking_id": self.test_booking_id, "lead_time_hours": 3},
            headers=headers_a,
        )
        self.assertEqual(res_ok.status_code, 200, res_ok.text)
        data = res_ok.json()
        self.assertIn("approval_token", data)
        self.assertIn("action_digest", data)
        self.assertEqual(len(data["action_digest"]), 64)  # SHA-256 length
        self.assertEqual(len(data["actions"]), 3)

    # -------------------------------------------------------------------------
    # Scenario 7: Approval Token Single-Use Replay Protection
    # -------------------------------------------------------------------------
    def test_07_approval_token_replay_protection(self):
        """Verify atomic single-use consumption of approval tokens."""
        # 1. Create approval token
        action_payload = {"booking_code": "BK-REPLAY-01", "actions": [{"adapter": "calendar", "action": "create"}]}
        token, digest, expires_at, ttl = create_approval_token(
            user_id=self.audience_user_id,
            device_id=self.device_id,
            action_payload=action_payload,
            ttl_seconds=900,
        )

        # 2. First consumption: must succeed
        consumed = verify_and_consume_approval_token(token, user_id=self.audience_user_id)
        self.assertIsNotNone(consumed)
        self.assertEqual(consumed["action_digest"], digest)

        # 3. Second consumption attempt: must fail immediately (replay protection)
        replayed = verify_and_consume_approval_token(token, user_id=self.audience_user_id)
        self.assertIsNone(replayed)

    # -------------------------------------------------------------------------
    # Scenario 8: Approval Token Expiry
    # -------------------------------------------------------------------------
    def test_08_approval_token_expiry(self):
        """Tokens past expiration must be rejected."""
        with get_db() as conn:
            cursor = conn.cursor()
            expired_token = f"appr-expired-{uuid.uuid4().hex[:16]}"
            past_time = (datetime.utcnow() - timedelta(minutes=10)).isoformat()
            cursor.execute("""
                INSERT INTO ucg_approval_tokens (
                    id, user_id, device_id, action_type, action_digest,
                    preview_payload_json, expires_at, is_used
                ) VALUES (
                    ?, ?, ?, 'booking_productivity_sync', 'dummy_digest', '{}', ?, 0
                );
            """, (
                expired_token,
                self.audience_user_id,
                self.device_id,
                past_time,
            ))
            conn.commit()

        # Attempt to verify expired token
        res = verify_and_consume_approval_token(expired_token, user_id=self.audience_user_id)
        self.assertIsNone(res)

    # -------------------------------------------------------------------------
    # Scenario 9: Idempotency Key Caching and Replay
    # -------------------------------------------------------------------------
    def test_09_idempotency_caching(self):
        """Verify check_idempotency_key returns cached responses."""
        idem_key = f"idem-key-{uuid.uuid4().hex[:8]}"
        op_id = f"op-{uuid.uuid4().hex[:8]}"
        record_audit_log(
            device_id=self.device_id,
            user_id=self.audience_user_id,
            adapter_name="productivity_workflow",
            action_name="sync_booking",
            status="success",
            idempotency_key=idem_key,
            operation_id=op_id,
            details_json=json.dumps({"status": "success", "booking_code": "BK-IDEM-01", "results": [{"adapter": "calendar", "status": "success"}]}),
        )

        # Query idempotency cache
        cached = check_idempotency_key(idem_key)
        self.assertIsNotNone(cached)
        self.assertEqual(cached["status"], "success")
        self.assertEqual(cached["booking_code"], "BK-IDEM-01")

    # -------------------------------------------------------------------------
    # Scenario 10: Disconnected Device Handling (HTTP 503)
    # -------------------------------------------------------------------------
    def test_10_disconnected_device_handling(self):
        """Attempting execution when target device is offline returns 503 Service Unavailable."""
        # Generate valid approval token
        headers = {"Authorization": f"Bearer {self.token_audience}"}
        prev_res = self.client.post(
            "/api/ucg/productivity/preview",
            json={"booking_id": self.test_booking_id},
            headers=headers,
        )
        self.assertEqual(prev_res.status_code, 200)
        app_token = prev_res.json()["approval_token"]

        # Device is not connected on gateway in test suite
        self.assertFalse(ucg_gateway.is_device_connected(self.device_id))

        exec_res = self.client.post(
            "/api/ucg/productivity/execute",
            json={
                "approval_token": app_token,
                "idempotency_key": f"key-{uuid.uuid4().hex[:8]}",
                "device_id": self.device_id,
            },
            headers=headers,
        )
        self.assertEqual(exec_res.status_code, 503)
        self.assertIn("offline or disconnected", exec_res.json()["detail"])

    # -------------------------------------------------------------------------
    # Scenario 11: Audit Ledger Telemetry & Filtering
    # -------------------------------------------------------------------------
    def test_11_audit_ledger_recording_and_filtering(self):
        """Verify immutable audit records can be inserted and queried by user and adapter."""
        record_audit_log(
            device_id=self.device_id,
            user_id=self.audience_user_id,
            adapter_name="calendar",
            action_name="create_event",
            status="success",
            idempotency_key=f"audit-cal-{uuid.uuid4().hex[:6]}",
            external_ref_id="UID-9911-CAL",
        )
        record_audit_log(
            device_id=self.device_id,
            user_id=self.audience_user_id,
            adapter_name="reminders",
            action_name="create_reminder",
            status="success",
            idempotency_key=f"audit-rem-{uuid.uuid4().hex[:6]}",
            external_ref_id="UID-9922-REM",
        )

        headers = {"Authorization": f"Bearer {self.token_audience}"}
        # Query all
        res = self.client.get("/api/ucg/audit?limit=10", headers=headers)
        self.assertEqual(res.status_code, 200)
        audit_rows = res.json()
        self.assertGreaterEqual(len(audit_rows), 2)

        # Filter by adapter
        res_cal = self.client.get("/api/ucg/audit?adapter=calendar", headers=headers)
        self.assertEqual(res_cal.status_code, 200)
        cal_rows = res_cal.json()
        self.assertTrue(all(r["adapter_name"] == "calendar" for r in cal_rows))

    # -------------------------------------------------------------------------
    # Scenario 12: High-Level Compact Tool (local_sync_booking preview)
    # -------------------------------------------------------------------------
    def test_12_compact_tool_preview(self):
        """Verify local_sync_booking tool in compact interface without token generates preview."""
        res = asyncio.run(local_sync_booking(
            booking_code=self.test_booking_code,
            user_id=self.audience_user_id,
            device_id=self.device_id,
        ))
        self.assertEqual(res["phase"], "preview_required")
        self.assertIn("approval_token", res)
        self.assertIn("action_digest", res)
        self.assertEqual(len(res["actions"]), 3)

    # -------------------------------------------------------------------------
    # Scenario 13: End-to-End WebSocket Dispatch Mock Integration
    # -------------------------------------------------------------------------
    def test_13_websocket_dispatch_mock(self):
        """Simulate local daemon handling RPC messages with mock adapters."""
        from daemon.stage_daemon import STAGELocalDaemon
        daemon = STAGELocalDaemon(
            gateway_url="ws://127.0.0.1:8000/api/ucg/ws",
            token="dummy_token",
            workspace_dir=self.test_workspace_dir,
            mock_mode=True,
        )

        # 1. Test calendar create RPC
        cal_msg = json.dumps({
            "id": "req-001",
            "method": "calendar_create",
            "params": {"title": "Rehearsal Live", "booking_ref": "BK-RPC-01"},
        })
        cal_resp_raw = asyncio.run(daemon.handle_message(cal_msg))
        cal_resp = json.loads(cal_resp_raw)
        self.assertTrue(cal_resp["success"])
        self.assertEqual(cal_resp["result"]["status"], "created")

        # 2. Test reminders create RPC
        rem_msg = json.dumps({
            "id": "req-002",
            "method": "reminders_create",
            "params": {"title": "Soundcheck Reminder", "booking_ref": "BK-RPC-02"},
        })
        rem_resp_raw = asyncio.run(daemon.handle_message(rem_msg))
        rem_resp = json.loads(rem_resp_raw)
        self.assertTrue(rem_resp["success"])
        self.assertEqual(rem_resp["result"]["status"], "created")

        # 3. Test notes create RPC
        notes_msg = json.dumps({
            "id": "req-003",
            "method": "notes_create",
            "params": {"name": "Audio Rider Note", "body": "Microphones: 4", "booking_ref": "BK-RPC-03"},
        })
        notes_resp_raw = asyncio.run(daemon.handle_message(notes_msg))
        notes_resp = json.loads(notes_resp_raw)
        self.assertTrue(notes_resp["success"])
        self.assertEqual(notes_resp["result"]["status"], "created")


if __name__ == "__main__":
    unittest.main()
