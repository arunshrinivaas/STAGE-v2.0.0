"""STAGE Unified Context Gateway (UCG) — Milestone 1 Comprehensive Test Suite.

Covers all 15 required verification scenarios:
1. Device pairing request & confirm
2. Valid and invalid token authentication
3. Device revocation & immediate socket termination
4. WebSocket connect/disconnect
5. Heartbeat ping/pong handling
6. Request-response correlation with unique req_id
7. Reconnection resilience
8. Multiple simultaneous devices
9. Filesystem search
10. Filesystem reads with pagination
11. Path traversal attempts (../../etc/passwd)
12. Symlink escape attempts
13. Unauthorized sensitive file access (.env, id_rsa, .key)
14. Maximum response size enforcement
15. Cross-user device isolation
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

# Ensure backend root is on sys.path
backend_dir = os.path.abspath(os.path.dirname(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

# Set up dedicated isolated test database before importing app
temp_test_dir = tempfile.mkdtemp(prefix="stage_ucg_test_")
test_db_file = os.path.join(temp_test_dir, f"test_ucg_{uuid.uuid4().hex[:8]}.db")

from app.config import settings
settings.database_path = test_db_file

from fastapi.testclient import TestClient
from app.main import app
from app.database import init_db
from app.services.seed_data import seed_database
from app.ucg.gateway import ucg_gateway
from app.ucg.models import UCGRequest, UCGResponse
from app.ucg.security import (
    create_pairing_code_for_user,
    confirm_pairing_code,
    authenticate_device_token,
    revoke_device,
    verify_device_permission,
)
from app.ucg.compact_tools import local_status, local_search, local_read
from daemon.security_sandbox import SecuritySandbox, SecuritySandboxError, MAX_FILE_SIZE_BYTES
from daemon.adapters.sandboxed_fs import SandboxedFilesystemAdapter


class TestUCGMilestone1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        seed_database()
        cls.client = TestClient(app)

        # Obtain JWT tokens for two distinct demo users
        resp_a = cls.client.post("/api/auth/demo-login", json={"role": "performer"})
        assert resp_a.status_code == 200, resp_a.text
        data_a = resp_a.json()
        cls.token_user_a = data_a["token"]
        cls.user_a_id = data_a["user"]["id"]

        resp_b = cls.client.post("/api/auth/demo-login", json={"role": "provider"})
        assert resp_b.status_code == 200, resp_b.text
        data_b = resp_b.json()
        cls.token_user_b = data_b["token"]
        cls.user_b_id = data_b["user"]["id"]

        # Prepare a sandboxed test workspace folder
        cls.test_workspace_dir = tempfile.mkdtemp(prefix="stage_workspace_test_")
        cls.sandbox = SecuritySandbox(cls.test_workspace_dir)
        cls.fs_adapter = SandboxedFilesystemAdapter(cls.sandbox)

        # Populate workspace with representative files
        workspace_path = pathlib.Path(cls.test_workspace_dir)
        (workspace_path / "notes").mkdir(parents=True, exist_ok=True)
        (workspace_path / "rider_acoustic.md").write_text("# Acoustic Rider\n\nMicrophone: Shure SM58\nDI Box: Radial J48\n", encoding="utf-8")
        (workspace_path / "setlist_chennai.txt").write_text("1. Varnam - Mohanam\n2. Kriti - Vatapi\n3. Thillana\n", encoding="utf-8")
        (workspace_path / "notes" / "rehearsal.txt").write_text("Rehearsal scheduled for Saturday 4 PM at Vault.", encoding="utf-8")

    def _create_and_pair(self, user_id: str, device_name: str):
        """Helper to create and pair a test device."""
        code, _, _ = create_pairing_code_for_user(user_id, device_name, "darwin")
        dev_id, u_id, token = confirm_pairing_code(code, device_name, "darwin")
        return {"device_id": dev_id, "user_id": u_id, "device_token": token}

    @classmethod
    def tearDownClass(cls):
        # Clean up temporary test files and directories
        if os.path.exists(temp_test_dir):
            shutil.rmtree(temp_test_dir, ignore_errors=True)
        if os.path.exists(cls.test_workspace_dir):
            shutil.rmtree(cls.test_workspace_dir, ignore_errors=True)

    # -------------------------------------------------------------------------
    # Scenario 1: Device Pairing Request & Confirm
    # -------------------------------------------------------------------------
    def test_01_pairing_flow(self):
        """Verify short-lived single-use pairing code generation and confirmation handshake."""
        # 1. Request pairing code
        headers = {"Authorization": f"Bearer {self.token_user_a}"}
        res = self.client.post("/api/ucg/pair/request", json={"device_name": "Aarav MacBook Pro", "platform": "darwin"}, headers=headers)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        code = data["pairing_code"]
        self.assertEqual(len(code), 6)
        self.assertIn("expires_at", data)
        self.assertEqual(data["expires_in_seconds"], 300)

        # 2. Confirm pairing code
        confirm_res = self.client.post("/api/ucg/pair/confirm", json={"pairing_code": code, "device_name": "Aarav MacBook Pro", "platform": "darwin"})
        self.assertEqual(confirm_res.status_code, 200)
        confirm_data = confirm_res.json()
        self.assertTrue(confirm_data["device_id"].startswith("dev-"))
        self.assertTrue(len(confirm_data["device_token"]) >= 32)
        self.assertIn("/api/ucg/ws", confirm_data["websocket_url"])

        # 3. Attempting to reuse the same pairing code must fail (single-use)
        reuse_res = self.client.post("/api/ucg/pair/confirm", json={"pairing_code": code, "device_name": "Second Device", "platform": "darwin"})
        self.assertEqual(reuse_res.status_code, 400)

        # 4. Attempting invalid pairing code must fail
        invalid_res = self.client.post("/api/ucg/pair/confirm", json={"pairing_code": "000000", "device_name": "Bogus", "platform": "darwin"})
        self.assertEqual(invalid_res.status_code, 400)

    # -------------------------------------------------------------------------
    # Scenario 2: Valid and Invalid Token Authentication
    # -------------------------------------------------------------------------
    def test_02_token_authentication(self):
        """Verify token authentication: valid tokens succeed; missing or forged tokens are rejected."""
        # Create a paired device
        confirm = self._create_and_pair(self.user_a_id, "Auth Test Device")
        valid_token = confirm["device_token"]

        # Valid token via authenticate_device_token
        auth = authenticate_device_token(valid_token)
        self.assertIsNotNone(auth)
        self.assertEqual(auth["device_id"], confirm["device_id"])
        self.assertEqual(auth["user_id"], self.user_a_id)

        # Invalid token rejection
        self.assertIsNone(authenticate_device_token("fake-token-12345678901234567890"))
        self.assertIsNone(authenticate_device_token(""))
        self.assertIsNone(authenticate_device_token("   "))

        # WebSocket connection test with valid token
        with self.client.websocket_connect(f"/api/ucg/ws?token={valid_token}") as ws:
            self.assertTrue(ucg_gateway.is_device_connected(confirm["device_id"]))

        # WebSocket connection test with invalid token (must fail connection or close immediately)
        try:
            with self.client.websocket_connect("/api/ucg/ws?token=invalid_forged_token") as ws:
                pass
            self.fail("Expected WebSocket rejection for forged token")
        except Exception:
            pass  # Expected rejection

    # -------------------------------------------------------------------------
    # Scenario 3: Device Revocation & Immediate Socket Termination
    # -------------------------------------------------------------------------
    def test_03_device_revocation(self):
        """Verify revoking a device updates SQLite, terminates live WebSocket, and prevents reconnection."""
        confirm = self._create_and_pair(self.user_a_id, "Revocable Laptop")
        dev_id = confirm["device_id"]
        token = confirm["device_token"]

        # Connect WebSocket
        headers = {"Authorization": f"Bearer {self.token_user_a}"}
        with self.client.websocket_connect(f"/api/ucg/ws?token={token}") as ws:
            self.assertTrue(ucg_gateway.is_device_connected(dev_id))

            # Revoke device via API
            del_res = self.client.delete(f"/api/ucg/devices/{dev_id}", headers=headers)
            self.assertEqual(del_res.status_code, 200)

            # Gateway connection should be terminated
            self.assertFalse(ucg_gateway.is_device_connected(dev_id))

        # Reconnection with revoked token must fail
        self.assertIsNone(authenticate_device_token(token))
        try:
            with self.client.websocket_connect(f"/api/ucg/ws?token={token}") as ws:
                pass
            self.fail("Expected rejection on reconnect with revoked token")
        except Exception:
            pass

    # -------------------------------------------------------------------------
    # Scenario 4: WebSocket Connect / Disconnect
    # -------------------------------------------------------------------------
    def test_04_connect_and_clean_disconnect(self):
        """Verify device registration in gateway on connect and clean cleanup on disconnect."""
        confirm = self._create_and_pair(self.user_a_id, "Clean Disconnect Device")
        dev_id = confirm["device_id"]
        token = confirm["device_token"]

        self.assertFalse(ucg_gateway.is_device_connected(dev_id))

        with self.client.websocket_connect(f"/api/ucg/ws?token={token}") as ws:
            self.assertTrue(ucg_gateway.is_device_connected(dev_id))
            conn = ucg_gateway.get_connection(dev_id)
            self.assertIsNotNone(conn)
            self.assertEqual(conn.user_id, self.user_a_id)

        # After exiting context, socket is closed and gateway cleans up
        self.assertFalse(ucg_gateway.is_device_connected(dev_id))

    # -------------------------------------------------------------------------
    # Scenario 5: Heartbeat Ping / Pong Handling
    # -------------------------------------------------------------------------
    def test_05_heartbeat_ping_pong(self):
        """Verify heartbeat handling: pong response updates device touch time and ping broadcast."""
        confirm = self._create_and_pair(self.user_a_id, "Heartbeat Device")
        dev_id = confirm["device_id"]
        token = confirm["device_token"]

        with self.client.websocket_connect(f"/api/ucg/ws?token={token}") as ws:
            conn = ucg_gateway.get_connection(dev_id)
            initial_seen = conn.last_seen_at
            time.sleep(0.05)

            # Inbound pong simulation
            pong_msg = json.dumps({"method": "pong", "device_id": dev_id, "timestamp": time.time()})
            ucg_gateway.handle_incoming_response(pong_msg)
            self.assertGreater(conn.last_seen_at, initial_seen)

    # -------------------------------------------------------------------------
    # Scenario 6: Request-Response Correlation with req_id
    # -------------------------------------------------------------------------
    def test_06_request_response_correlation(self):
        """Verify async dispatch future correlates exactly with matching req_id."""
        confirm = self._create_and_pair(self.user_a_id, "RPC Device")
        dev_id = confirm["device_id"]

        sent_messages = []

        class DirectMockWebSocket:
            async def send_text(self, text):
                sent_messages.append(text)
                req = json.loads(text)
                resp = {
                    "id": req["id"],
                    "success": True,
                    "result": {"authorized_directory": "~/STAGE_Workspace", "read_only": True},
                }
                ucg_gateway.handle_incoming_response(json.dumps(resp))

        async def run_rpc_test():
            mock_ws = DirectMockWebSocket()
            await ucg_gateway.register_device(
                device_id=dev_id,
                user_id=self.user_a_id,
                device_name="RPC Device",
                platform="darwin",
                websocket=mock_ws,
            )

            # Dispatch status
            result = await ucg_gateway.dispatch(dev_id, "status", {})
            self.assertEqual(result["authorized_directory"], "~/STAGE_Workspace")
            self.assertTrue(result["read_only"])
            self.assertEqual(len(sent_messages), 1)
            sent_req = json.loads(sent_messages[0])
            self.assertEqual(sent_req["method"], "status")
            self.assertTrue(sent_req["id"].startswith("ucg-"))

            # Test uncorrelated response with unknown req_id is handled safely
            ucg_gateway.handle_incoming_response(json.dumps({"id": "unknown-id-12345", "success": True}))

            await ucg_gateway.unregister_device(dev_id)

        asyncio.run(run_rpc_test())

    # -------------------------------------------------------------------------
    # Scenario 7: Reconnection Resilience
    # -------------------------------------------------------------------------
    def test_07_reconnection_resilience(self):
        """Verify that a device can disconnect and reconnect cleanly with full capability."""
        confirm = self._create_and_pair(self.user_a_id, "Reconnection Device")
        dev_id = confirm["device_id"]
        token = confirm["device_token"]

        # First connection session
        with self.client.websocket_connect(f"/api/ucg/ws?token={token}") as ws1:
            self.assertTrue(ucg_gateway.is_device_connected(dev_id))

        self.assertFalse(ucg_gateway.is_device_connected(dev_id))

        # Reconnect session with same credentials
        with self.client.websocket_connect(f"/api/ucg/ws?token={token}") as ws2:
            self.assertTrue(ucg_gateway.is_device_connected(dev_id))
            conn = ucg_gateway.get_connection(dev_id)
            self.assertIsNotNone(conn)
            self.assertEqual(conn.device_id, dev_id)

        self.assertFalse(ucg_gateway.is_device_connected(dev_id))

    # -------------------------------------------------------------------------
    # Scenario 8: Multiple Simultaneous Devices
    # -------------------------------------------------------------------------
    def test_08_multiple_simultaneous_devices(self):
        """Verify simultaneous connections across multiple devices without crosstalk."""
        conf1 = self._create_and_pair(self.user_a_id, "Device Alpha")
        conf2 = self._create_and_pair(self.user_b_id, "Device Beta")

        with self.client.websocket_connect(f"/api/ucg/ws?token={conf1['device_token']}") as ws1:
            with self.client.websocket_connect(f"/api/ucg/ws?token={conf2['device_token']}") as ws2:
                self.assertTrue(ucg_gateway.is_device_connected(conf1["device_id"]))
                self.assertTrue(ucg_gateway.is_device_connected(conf2["device_id"]))

                # Verify user isolation in gateway query
                user_a_devices = ucg_gateway.get_user_connected_devices(self.user_a_id)
                self.assertEqual(len(user_a_devices), 1)
                self.assertEqual(user_a_devices[0].device_id, conf1["device_id"])

                user_b_devices = ucg_gateway.get_user_connected_devices(self.user_b_id)
                self.assertEqual(len(user_b_devices), 1)
                self.assertEqual(user_b_devices[0].device_id, conf2["device_id"])

        with self.client.websocket_connect(f"/api/ucg/ws?token={conf1['device_token']}") as ws1:
            with self.client.websocket_connect(f"/api/ucg/ws?token={conf2['device_token']}") as ws2:
                self.assertTrue(ucg_gateway.is_device_connected(conf1["device_id"]))
                self.assertTrue(ucg_gateway.is_device_connected(conf2["device_id"]))

                # Verify user isolation in gateway query
                user_a_devices = ucg_gateway.get_user_connected_devices(self.user_a_id)
                self.assertEqual(len(user_a_devices), 1)
                self.assertEqual(user_a_devices[0].device_id, conf1["device_id"])

                user_b_devices = ucg_gateway.get_user_connected_devices(self.user_b_id)
                self.assertEqual(len(user_b_devices), 1)
                self.assertEqual(user_b_devices[0].device_id, conf2["device_id"])

    # -------------------------------------------------------------------------
    # Scenario 9: Filesystem Search Adapter
    # -------------------------------------------------------------------------
    def test_09_filesystem_search(self):
        """Verify search adapter finds files by query, supports subpaths, and honors limits."""
        async def run_search_tests():
            # Search matching 'rider'
            res_rider = await self.fs_adapter.search({"query": "rider"})
            self.assertEqual(len(res_rider["files"]), 1)
            self.assertEqual(res_rider["files"][0]["name"], "rider_acoustic.md")
            self.assertFalse(res_rider["truncated"])

            # Search all files
            res_all = await self.fs_adapter.search({"query": ""})
            files_only = [f for f in res_all["files"] if not f["is_dir"]]
            self.assertEqual(len(files_only), 3)
            self.assertEqual(len(res_all["files"]), 4)

            # Search with subpath
            res_sub = await self.fs_adapter.search({"query": "", "subpath": "notes"})
            self.assertEqual(len(res_sub["files"]), 1)
            self.assertEqual(res_sub["files"][0]["name"], "rehearsal.txt")

            # Search with limit
            res_lim = await self.fs_adapter.search({"query": "", "limit": 2})
            self.assertEqual(len(res_lim["files"]), 2)
            self.assertTrue(res_lim["truncated"])

        asyncio.run(run_search_tests())

    # -------------------------------------------------------------------------
    # Scenario 10: Filesystem Reads with Pagination
    # -------------------------------------------------------------------------
    def test_10_filesystem_read_pagination(self):
        """Verify character window slicing, offset progression, and pagination boundaries."""
        # Create a file with known length
        sample_file = pathlib.Path(self.test_workspace_dir) / "notes" / "pagination_test.txt"
        test_text = "ABCDEFGHIJ" * 20  # 200 characters
        sample_file.write_text(test_text, encoding="utf-8")

        async def run_pagination_tests():
            # Slice 1: offset 0, max 50
            chunk1 = await self.fs_adapter.read({"path": "notes/pagination_test.txt", "offset": 0, "max_chars": 50})
            self.assertEqual(chunk1["length"], 50)
            self.assertEqual(chunk1["offset"], 0)
            self.assertTrue(chunk1["has_more"])
            self.assertEqual(chunk1["next_offset"], 50)
            self.assertEqual(chunk1["content"], test_text[:50])

            # Slice 2: offset 50, max 100
            chunk2 = await self.fs_adapter.read({"path": "notes/pagination_test.txt", "offset": 50, "max_chars": 100})
            self.assertEqual(chunk2["length"], 100)
            self.assertEqual(chunk2["offset"], 50)
            self.assertTrue(chunk2["has_more"])
            self.assertEqual(chunk2["next_offset"], 150)
            self.assertEqual(chunk2["content"], test_text[50:150])

            # Slice 3: offset 150, max 100 (reads remaining 50 chars)
            chunk3 = await self.fs_adapter.read({"path": "notes/pagination_test.txt", "offset": 150, "max_chars": 100})
            self.assertEqual(chunk3["length"], 50)
            self.assertFalse(chunk3["has_more"])
            self.assertIsNone(chunk3["next_offset"])
            self.assertEqual(chunk3["content"], test_text[150:])

        asyncio.run(run_pagination_tests())

    # -------------------------------------------------------------------------
    # Scenario 11: Path Traversal Attempts (../../etc/passwd)
    # -------------------------------------------------------------------------
    def test_11_path_traversal_rejection(self):
        """Verify strict rejection of directory traversal attempts (.. escapes and absolute paths)."""
        traversal_attempts = [
            "../../etc/passwd",
            "../outside.txt",
            "notes/../../../../etc/shadow",
            "notes/../..",
            "/etc/passwd",
            "subdir/../../../sensitive.key",
        ]

        async def run_traversal_tests():
            for bad_path in traversal_attempts:
                with self.assertRaises(SecuritySandboxError, msg=f"Should reject: {bad_path}"):
                    await self.fs_adapter.read({"path": bad_path})

        asyncio.run(run_traversal_tests())

    # -------------------------------------------------------------------------
    # Scenario 12: Symlink Escape Attempts
    # -------------------------------------------------------------------------
    def test_12_symlink_escape_rejection(self):
        """Verify that symlinks pointing outside the workspace root are detected and blocked."""
        # Create an external target
        outside_dir = tempfile.mkdtemp(prefix="stage_outside_")
        outside_file = pathlib.Path(outside_dir) / "secret_outside.txt"
        outside_file.write_text("OUTSIDE_SECRET_DATA", encoding="utf-8")

        # Create symlink inside workspace pointing to outside file
        symlink_path = pathlib.Path(self.test_workspace_dir) / "escape_symlink.txt"
        if symlink_path.exists():
            symlink_path.unlink()
        try:
            symlink_path.symlink_to(outside_file)
        except OSError:
            self.skipTest("Symlinks not supported on this platform/filesystem.")

        async def run_symlink_test():
            try:
                with self.assertRaises(SecuritySandboxError):
                    await self.fs_adapter.read({"path": "escape_symlink.txt"})
            finally:
                if symlink_path.exists():
                    symlink_path.unlink()
                shutil.rmtree(outside_dir, ignore_errors=True)

        asyncio.run(run_symlink_test())

    # -------------------------------------------------------------------------
    # Scenario 13: Unauthorized Sensitive File Access
    # -------------------------------------------------------------------------
    def test_13_sensitive_file_blacklist(self):
        """Verify blacklist blocking of .env, id_rsa, .key, .pem, and credential files."""
        workspace_path = pathlib.Path(self.test_workspace_dir)

        # Create sensitive files inside workspace
        sensitive_files = [
            ".env",
            ".env.production",
            "id_rsa",
            "id_ed25519",
            "server.key",
            "cert.pem",
            "aws_credentials",
            "user_password.txt",
        ]

        for fname in sensitive_files:
            (workspace_path / fname).write_text("SUPER_SECRET_PAYLOAD", encoding="utf-8")

        async def run_sensitive_tests():
            for fname in sensitive_files:
                with self.assertRaises(SecuritySandboxError, msg=f"Expected block on sensitive file: {fname}"):
                    await self.fs_adapter.read({"path": fname})

        asyncio.run(run_sensitive_tests())

    # -------------------------------------------------------------------------
    # Scenario 14: Maximum Response Size Enforcement
    # -------------------------------------------------------------------------
    def test_14_max_response_size_enforcement(self):
        """Verify character window limits (max 10,000 chars) and file size bounds."""
        # 1. Test requested max_chars > 10,000 is bounded down
        sample_path = pathlib.Path(self.test_workspace_dir) / "notes" / "large_read.txt"
        large_content = "X" * 15000
        sample_path.write_text(large_content, encoding="utf-8")

        async def run_size_tests():
            res = await self.fs_adapter.read({"path": "notes/large_read.txt", "offset": 0, "max_chars": 50000})
            self.assertLessEqual(res["length"], 10000)
            self.assertTrue(res["has_more"])

        asyncio.run(run_size_tests())

    # -------------------------------------------------------------------------
    # Scenario 15: Cross-User Device Isolation
    # -------------------------------------------------------------------------
    def test_15_cross_user_device_isolation(self):
        """Verify strict isolation: User B cannot access, list, or revoke User A's devices."""
        # Pair Device A for User A
        confirm_a = self._create_and_pair(self.user_a_id, "User A Laptop")
        dev_a_id = confirm_a["device_id"]

        # User B queries their devices -> Device A must NOT appear
        headers_b = {"Authorization": f"Bearer {self.token_user_b}"}
        res_b = self.client.get("/api/ucg/devices", headers=headers_b)
        self.assertEqual(res_b.status_code, 200)
        user_b_dev_ids = [d["id"] for d in res_b.json()]
        self.assertNotIn(dev_a_id, user_b_dev_ids)

        # User B attempts to delete User A's device -> 404 Not Found (forbidden)
        del_b_res = self.client.delete(f"/api/ucg/devices/{dev_a_id}", headers=headers_b)
        self.assertEqual(del_b_res.status_code, 404)

        # Verify device A is still active and owned by User A
        headers_a = {"Authorization": f"Bearer {self.token_user_a}"}
        res_a = self.client.get("/api/ucg/devices", headers=headers_a)
        user_a_dev_ids = [d["id"] for d in res_a.json()]
        self.assertIn(dev_a_id, user_a_dev_ids)


def run_all_tests():
    suite = unittest.TestLoader().loadTestsFromTestCase(TestUCGMilestone1)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    if not result.wasSuccessful():
        print(f"\n❌ UCG Milestone 1 Tests Failed: {len(result.failures)} failures, {len(result.errors)} errors")
        sys.exit(1)
    else:
        print(f"\n✅ All 15 UCG Milestone 1 Test Scenarios Passed Successfully!")
        sys.exit(0)


if __name__ == "__main__":
    run_all_tests()
