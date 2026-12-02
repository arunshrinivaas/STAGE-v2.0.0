#!/usr/bin/env python3
"""STAGE Unified Context Gateway (UCG) — Local macOS Daemon.

Establishes a persistent, outbound, authenticated WebSocket connection to the
STAGE UCG Gateway, exposing strictly sandboxed, read-only filesystem capabilities
within ~/STAGE_Workspace.
"""

import argparse
import asyncio
import json
import logging
import os
import pathlib
import platform
import random
import signal
import socket
import subprocess
import sys
import time
from typing import Dict, Any, Optional

import websockets
import urllib.request
import urllib.error

# Ensure parent directory is on sys.path so daemon package imports work
current_dir = pathlib.Path(__file__).resolve().parent
parent_dir = current_dir.parent
if str(parent_dir) not in sys.path:
    sys.path.insert(0, str(parent_dir))

from daemon.security_sandbox import SecuritySandbox, SecuritySandboxError
from daemon.adapters.sandboxed_fs import SandboxedFilesystemAdapter
from daemon.adapters.macos_calendar import MacOSCalendarAdapter
from daemon.adapters.macos_reminders import MacOSRemindersAdapter
from daemon.adapters.macos_notes import MacOSNotesAdapter
from daemon.adapters.unsupported import UnsupportedProductivityAdapter
from daemon.system_info import detect_device_capabilities

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [STAGE_DAEMON] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("stage_daemon")

SERVICE_NAME = "STAGE_UCG"
ACCOUNT_NAME = "device_token"
FALLBACK_TOKEN_DIR = pathlib.Path.home() / ".stage"
FALLBACK_TOKEN_FILE = FALLBACK_TOKEN_DIR / "device_token"


def get_stored_token() -> Optional[str]:
    """Retrieve saved token from environment, macOS Keychain, or fallback secure file."""
    # 1. Environment variable override
    env_token = os.environ.get("STAGE_DEVICE_TOKEN")
    if env_token and env_token.strip():
        return env_token.strip()

    # 2. macOS Keychain
    if sys.platform == "darwin":
        try:
            res = subprocess.run(
                ["/usr/bin/security", "find-generic-password", "-s", SERVICE_NAME, "-a", ACCOUNT_NAME, "-w"],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip()
        except Exception:
            pass

    # 3. Secure file fallback (~/.stage/device_token)
    if FALLBACK_TOKEN_FILE.exists():
        try:
            content = FALLBACK_TOKEN_FILE.read_text(encoding="utf-8").strip()
            if content:
                return content
        except Exception as e:
            logger.warning(f"Could not read fallback token file: {e}")

    return None


def store_token(token: str) -> bool:
    """Store device token securely in macOS Keychain, falling back to chmod 0600 file."""
    clean_token = token.strip()
    stored = False

    # 1. macOS Keychain
    if sys.platform == "darwin":
        try:
            res = subprocess.run(
                ["/usr/bin/security", "add-generic-password", "-U", "-s", SERVICE_NAME, "-a", ACCOUNT_NAME, "-w", clean_token],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode == 0:
                logger.info("Successfully stored device token in macOS Keychain.")
                stored = True
        except Exception as e:
            logger.debug(f"Keychain storage attempt failed: {e}")

    # 2. File fallback
    try:
        FALLBACK_TOKEN_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
        FALLBACK_TOKEN_FILE.write_text(clean_token, encoding="utf-8")
        FALLBACK_TOKEN_FILE.chmod(0o600)
        logger.info(f"Stored device token in fallback file: {FALLBACK_TOKEN_FILE} (mode 0600)")
        stored = True
    except Exception as e:
        logger.error(f"Failed to write fallback token file: {e}")

    return stored


def delete_stored_token() -> None:
    """Remove stored device token from Keychain and fallback file."""
    if sys.platform == "darwin":
        try:
            subprocess.run(
                ["/usr/bin/security", "delete-generic-password", "-s", SERVICE_NAME, "-a", ACCOUNT_NAME],
                capture_output=True,
                check=False,
            )
        except Exception:
            pass

    if FALLBACK_TOKEN_FILE.exists():
        try:
            FALLBACK_TOKEN_FILE.unlink()
        except Exception:
            pass


def pair_device(
    api_base: str,
    pairing_code: str,
    device_name: str,
    platform_name: str = "darwin",
    mock_mode: bool = False,
) -> Dict[str, Any]:
    """Execute one-shot pairing handshake against STAGE UCG REST API with dynamic capabilities."""
    caps = detect_device_capabilities()
    url = f"{api_base.rstrip('/')}/api/ucg/pair/confirm"
    payload = json.dumps({
        "pairing_code": pairing_code.strip(),
        "device_name": device_name,
        "platform": platform_name,
        "os_version": caps["os_version"],
        "architecture": caps["architecture"],
        "daemon_version": caps["daemon_version"],
        "capabilities": caps["adapters"],
    }).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            logger.info(f"Pairing successful! Registered device ID: {data.get('device_id')}")
            return data
    except urllib.error.HTTPError as e:
        err_msg = e.read().decode("utf-8", errors="replace")
        logger.error(f"Pairing failed (HTTP {e.code}): {err_msg}")
        raise RuntimeError(f"Pairing failed: {err_msg}")
    except Exception as e:
        logger.error(f"Pairing request failed: {e}")
        raise


class STAGELocalDaemon:
    """Manages persistent connection to STAGE UCG Gateway and dispatches local adapter calls."""

    def __init__(
        self,
        gateway_url: str,
        token: str,
        workspace_dir: str = "~/STAGE_Workspace",
        device_name: Optional[str] = None,
        mock_mode: bool = False,
    ):
        self.gateway_url = gateway_url.rstrip("/")
        self.token = token
        self.device_name = device_name or socket.gethostname()
        self.mock_mode = mock_mode
        self.capabilities = detect_device_capabilities()
        self.sandbox = SecuritySandbox(workspace_dir)
        self.fs_adapter = SandboxedFilesystemAdapter(self.sandbox)

        # Productivity Adapters
        if sys.platform == "darwin" or mock_mode:
            self.calendar_adapter = MacOSCalendarAdapter(mock_mode=mock_mode)
            self.reminders_adapter = MacOSRemindersAdapter(mock_mode=mock_mode)
            self.notes_adapter = MacOSNotesAdapter(mock_mode=mock_mode)
        else:
            self.calendar_adapter = UnsupportedProductivityAdapter("calendar", sys.platform)
            self.reminders_adapter = UnsupportedProductivityAdapter("reminders", sys.platform)
            self.notes_adapter = UnsupportedProductivityAdapter("notes", sys.platform)

        self.running = False
        self.ws = None
        self.device_id: Optional[str] = None
        self._shutdown_event = asyncio.Event()

    async def handle_message(self, raw_message: str) -> Optional[str]:
        """Process inbound message from STAGE Gateway and generate response."""
        try:
            msg = json.loads(raw_message)
        except Exception as e:
            logger.warning(f"Failed to parse inbound JSON: {e}")
            return None

        method = msg.get("method")
        req_id = msg.get("id")
        params = msg.get("params", {})

        # 1. Heartbeat Ping
        if method == "ping" or msg.get("type") == "ping":
            return json.dumps({
                "method": "pong",
                "device_id": self.device_id,
                "timestamp": time.time(),
            })

        # 2. Ignore Pongs
        if method == "pong" or msg.get("type") == "pong":
            return None

        # 3. Dispatched RPC Method
        if not req_id:
            logger.warning(f"Inbound message missing request ID: {msg}")
            return None

        try:
            # Capability Inspection
            if method in ("capabilities", "get_capabilities"):
                result = self.capabilities
            # General Status
            elif method == "status":
                fs_status = await self.fs_adapter.status()
                result = {
                    **fs_status,
                    "device_name": self.device_name,
                    "platform": sys.platform,
                    "capabilities": self.capabilities,
                }
            # Filesystem Adapter
            elif method == "search":
                result = await self.fs_adapter.search(params)
            elif method == "read":
                result = await self.fs_adapter.read(params)
            # Calendar Adapter
            elif method in ("calendar_list", "calendar.list", "list_calendars"):
                result = await self.calendar_adapter.list_calendars()
            elif method in ("calendar_search", "calendar.search", "search_events"):
                result = await self.calendar_adapter.search_events(params)
            elif method in ("calendar_read", "calendar.read", "read_event"):
                result = await self.calendar_adapter.read_event(params)
            elif method in ("calendar_create", "calendar.create", "create_event"):
                result = await self.calendar_adapter.create_event(params)
            elif method in ("calendar_update", "calendar.update", "update_event"):
                result = await self.calendar_adapter.update_event(params)
            elif method in ("calendar_delete", "calendar.delete", "delete_event"):
                result = await self.calendar_adapter.delete_event(params)
            # Reminders Adapter
            elif method in ("reminders_list", "reminders.list", "list_lists"):
                result = await self.reminders_adapter.list_lists()
            elif method in ("reminders_search", "reminders.search", "search_reminders"):
                result = await self.reminders_adapter.search_reminders(params)
            elif method in ("reminders_read", "reminders.read", "read_reminder"):
                result = await self.reminders_adapter.read_reminder(params)
            elif method in ("reminders_create", "reminders.create", "create_reminder"):
                result = await self.reminders_adapter.create_reminder(params)
            elif method in ("reminders_update", "reminders.update", "update_reminder"):
                result = await self.reminders_adapter.update_reminder(params)
            elif method in ("reminders_complete", "reminders.complete", "complete_reminder"):
                result = await self.reminders_adapter.complete_reminder(params)
            elif method in ("reminders_delete", "reminders.delete", "delete_reminder"):
                result = await self.reminders_adapter.delete_reminder(params)
            # Notes Adapter
            elif method in ("notes_search", "notes.search", "search_notes"):
                result = await self.notes_adapter.search_notes(params)
            elif method in ("notes_read", "notes.read", "read_note"):
                result = await self.notes_adapter.read_note(params)
            elif method in ("notes_create", "notes.create", "create_note"):
                result = await self.notes_adapter.create_note(params)
            elif method in ("notes_update", "notes.update", "update_note"):
                result = await self.notes_adapter.update_note(params)
            elif method in ("notes_delete", "notes.delete", "delete_note"):
                result = await self.notes_adapter.delete_note(params)
            else:
                response_payload = {
                    "id": req_id,
                    "success": False,
                    "result": None,
                    "error": f"Unsupported adapter method '{method}'.",
                }
                return json.dumps(response_payload)

            response_payload = {
                "id": req_id,
                "success": True,
                "result": result,
                "error": None,
            }
        except SecuritySandboxError as sse:
            logger.warning(f"Security sandbox blocked request ({req_id}): {sse}")
            response_payload = {
                "id": req_id,
                "success": False,
                "result": None,
                "error": f"SecuritySandboxViolation: {str(sse)}",
            }
        except FileNotFoundError as fnf:
            logger.info(f"File not found for request ({req_id}): {fnf}")
            response_payload = {
                "id": req_id,
                "success": False,
                "result": None,
                "error": f"FileNotFound: {str(fnf)}",
            }
        except Exception as ex:
            logger.error(f"Error handling request ({req_id}) method '{method}': {ex}", exc_info=True)
            response_payload = {
                "id": req_id,
                "success": False,
                "result": None,
                "error": str(ex),
            }

        return json.dumps(response_payload)

    async def connect_and_listen(self, once: bool = False) -> None:
        """Maintain persistent connection with automatic exponential backoff."""
        self.running = True
        backoff_seconds = 1.0
        max_backoff = 30.0

        target_url = f"{self.gateway_url}?token={self.token}"
        headers = {"x-stage-device-token": self.token}

        logger.info(f"STAGE UCG Daemon starting. Target: {self.gateway_url}")
        logger.info(f"Authorized workspace root: {self.sandbox.workspace_root}")

        while self.running and not self._shutdown_event.is_set():
            try:
                logger.info(f"Attempting connection to {self.gateway_url}...")
                async with websockets.connect(
                    target_url,
                    additional_headers=headers,
                    open_timeout=10.0,
                    ping_interval=20.0,
                    ping_timeout=20.0,
                ) as ws:
                    self.ws = ws
                    backoff_seconds = 1.0  # Reset backoff on successful handshake
                    logger.info("Connected to STAGE UCG Gateway! Listening for agent commands...")

                    while self.running and not self._shutdown_event.is_set():
                        try:
                            raw_msg = await ws.recv()
                            resp_json = await self.handle_message(raw_msg)
                            if resp_json:
                                await ws.send(resp_json)
                        except websockets.ConnectionClosed as cc:
                            logger.info(f"WebSocket connection closed by gateway ({cc.code}: {cc.reason})")
                            break

                if once:
                    logger.info("Single-cycle run mode requested (--once); terminating.")
                    break

            except (websockets.InvalidStatusCode, websockets.NegotiationError) as ne:
                logger.error(f"Authentication or protocol rejection from gateway: {ne}")
                if once:
                    raise
            except Exception as e:
                logger.warning(f"Connection failure ({type(e).__name__}): {e}")
                if once:
                    raise

            if not self.running or self._shutdown_event.is_set() or once:
                break

            # Exponential backoff with jitter
            jitter = random.uniform(0.8, 1.2)
            sleep_time = min(backoff_seconds * jitter, max_backoff)
            logger.info(f"Reconnecting in {sleep_time:.1f}s...")
            try:
                await asyncio.wait_for(self._shutdown_event.wait(), timeout=sleep_time)
            except asyncio.TimeoutError:
                pass
            backoff_seconds = min(backoff_seconds * 2.0, max_backoff)

        logger.info("STAGE UCG Daemon loop stopped.")

    def stop(self) -> None:
        """Signal daemon to stop."""
        self.running = False
        self._shutdown_event.set()
        if hasattr(self, "ws") and self.ws:
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    loop.create_task(self.ws.close())
            except Exception:
                pass


def parse_args():
    parser = argparse.ArgumentParser(description="STAGE Unified Context Gateway Local Daemon")
    parser.add_argument("--pair", type=str, help="Short-lived 6-digit pairing code to register device")
    parser.add_argument("--token", type=str, help="Explicit device token (overrides keychain/file)")
    parser.add_argument("--name", type=str, default=None, help="Device display name")
    parser.add_argument("--gateway", type=str, default="ws://127.0.0.1:8000/api/ucg/ws", help="UCG WebSocket URL")
    parser.add_argument("--api-base", type=str, default="http://127.0.0.1:8000", help="STAGE REST API Base URL")
    parser.add_argument("--workspace", type=str, default="~/STAGE_Workspace", help="Authorized workspace folder")
    parser.add_argument("--mock", action="store_true", help="Run with in-memory mock productivity adapters")
    parser.add_argument("--once", action="store_true", help="Connect for a single session and exit (for testing)")
    return parser.parse_args()


async def main_async():
    args = parse_args()
    device_name = args.name or f"{platform.node()} (macOS)"

    # Handle pairing if requested
    if args.pair:
        logger.info(f"Initiating pairing with code: {args.pair} for device: {device_name}")
        pair_data = pair_device(
            api_base=args.api_base,
            pairing_code=args.pair,
            device_name=device_name,
            platform_name=sys.platform,
        )
        token = pair_data["device_token"]
        store_token(token)
        if args.once:
            print(json.dumps({"success": True, "device_id": pair_data["device_id"], "device_name": device_name}))
            return

    # Determine token
    token = args.token or get_stored_token()
    if not token:
        logger.error(
            "No device token found. Please run with --pair <6-digit-code> or provide --token <token>."
        )
        sys.exit(1)

    daemon = STAGELocalDaemon(
        gateway_url=args.gateway,
        token=token,
        workspace_dir=args.workspace,
        device_name=device_name,
        mock_mode=args.mock,
    )

    # Register clean shutdown signal handlers
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, daemon.stop)
        except NotImplementedError:
            pass  # Windows or non-main thread

    try:
        await daemon.connect_and_listen(once=args.once)
    except Exception as e:
        logger.error(f"Daemon fatal error: {e}")
        sys.exit(1)


def main():
    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        logger.info("Daemon interrupted by user. Exiting cleanly.")


if __name__ == "__main__":
    main()
