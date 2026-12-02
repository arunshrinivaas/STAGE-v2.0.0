"""STAGE Unified Context Gateway (UCG) Connection Registry & Dispatcher.
Manages persistent WebSocket connections, async request correlation, timeouts, and heartbeat lifecycle.
"""
import asyncio
import json
import logging
import time
import uuid
from typing import Dict, Any, Optional, Tuple, Set, List
from fastapi import WebSocket, WebSocketDisconnect

from app.ucg.models import UCGRequest, UCGResponse

logger = logging.getLogger("ucg_gateway")

DEFAULT_REQUEST_TIMEOUT_SECONDS = 10.0
MAX_CONCURRENT_REQUESTS_PER_DEVICE = 10
HEARTBEAT_INTERVAL_SECONDS = 15.0

class DeviceConnection:
    """Encapsulates a live, authenticated WebSocket session with a local device."""
    def __init__(
        self,
        device_id: str,
        user_id: str,
        device_name: str,
        platform: str,
        websocket: WebSocket,
    ):
        self.device_id = device_id
        self.user_id = user_id
        self.device_name = device_name
        self.platform = platform
        self.websocket = websocket
        self.connected_at = time.time()
        self.last_seen_at = time.time()
        self.in_flight_count = 0
        self.lock = asyncio.Lock()

    def touch(self) -> None:
        self.last_seen_at = time.time()

class UCGGateway:
    """Singleton gateway routing agent requests down to authenticated local devices."""

    def __init__(self):
        # Maps device_id -> DeviceConnection
        self._devices: Dict[str, DeviceConnection] = {}
        # Maps user_id -> Set[device_id]
        self._user_devices: Dict[str, Set[str]] = {}
        # Maps req_id -> (Future, loop, start_time, device_id)
        self._pending_requests: Dict[str, Tuple[asyncio.Future, asyncio.AbstractEventLoop, float, str]] = {}
        self._registry_lock = asyncio.Lock()
        self._heartbeat_task: Optional[asyncio.Task] = None

    async def register_device(
        self,
        device_id: str,
        user_id: str,
        device_name: str,
        platform: str,
        websocket: WebSocket,
    ) -> DeviceConnection:
        """Register a newly authenticated device WebSocket session."""
        async with self._registry_lock:
            # If previous connection exists for this device ID, close it cleanly
            if device_id in self._devices:
                old_conn = self._devices[device_id]
                logger.info(f"Replacing existing connection for device {device_id}")
                try:
                    await old_conn.websocket.close(code=1000, reason="Replaced by new connection")
                except Exception:
                    pass

            conn = DeviceConnection(
                device_id=device_id,
                user_id=user_id,
                device_name=device_name,
                platform=platform,
                websocket=websocket,
            )
            self._devices[device_id] = conn

            if user_id not in self._user_devices:
                self._user_devices[user_id] = set()
            self._user_devices[user_id].add(device_id)

            logger.info(f"UCG device registered: {device_id} ({device_name}) for user {user_id}")
            return conn

    async def unregister_device(self, device_id: str, reason: str = "Disconnected") -> None:
        """Cleanly unregister a device and fail any in-flight requests."""
        async with self._registry_lock:
            conn = self._devices.pop(device_id, None)
            if conn:
                user_id = conn.user_id
                if user_id in self._user_devices:
                    self._user_devices[user_id].discard(device_id)
                    if not self._user_devices[user_id]:
                        del self._user_devices[user_id]

            # Fail any pending futures waiting on this device
            to_fail = [
                req_id for req_id, (_, _, _, dev_id) in self._pending_requests.items()
                if dev_id == device_id
            ]
            for req_id in to_fail:
                future, loop, _, _ = self._pending_requests.pop(req_id)
                def _fail(fut):
                    if not fut.done():
                        fut.set_exception(RuntimeError(f"Device disconnected while awaiting response: {reason}"))
                loop.call_soon_threadsafe(_fail, future)

            logger.info(f"UCG device unregistered: {device_id} ({reason})")

    def handle_incoming_response(self, raw_message: str) -> None:
        """Process inbound JSON-RPC response from local daemon."""
        try:
            data = json.loads(raw_message)
        except Exception as e:
            logger.warning(f"Malformed JSON from device: {e}")
            return

        # Check for ping/pong heartbeat
        if data.get("method") == "pong" or data.get("type") == "pong":
            device_id = data.get("device_id")
            if device_id and device_id in self._devices:
                self._devices[device_id].touch()
            return

        req_id = data.get("id")
        if not req_id:
            return

        entry = self._pending_requests.pop(req_id, None)
        if not entry:
            logger.warning(f"Received response for unknown or timed-out request ID: {req_id}")
            return

        future, loop, start_time, dev_id = entry
        dev = self._devices.get(dev_id)
        if dev:
            dev.touch()
            dev.in_flight_count = max(0, dev.in_flight_count - 1)

        def _safe_set_result(fut, val):
            if not fut.done():
                fut.set_result(val)

        def _safe_set_exception(fut, exc):
            if not fut.done():
                fut.set_exception(exc)

        success = data.get("success", False)
        if success:
            loop.call_soon_threadsafe(_safe_set_result, future, data.get("result"))
        else:
            err = data.get("error", "Unknown device adapter error")
            loop.call_soon_threadsafe(_safe_set_exception, future, RuntimeError(f"Device adapter error: {err}"))

    async def dispatch(
        self,
        device_id: str,
        method: str,
        params: Dict[str, Any],
        timeout_seconds: float = DEFAULT_REQUEST_TIMEOUT_SECONDS,
    ) -> Any:
        """Dispatch a command to a connected device and await correlated response."""
        conn = self._devices.get(device_id)
        if not conn:
            raise RuntimeError(f"Device '{device_id}' is not currently connected to UCG Gateway.")

        if conn.in_flight_count >= MAX_CONCURRENT_REQUESTS_PER_DEVICE:
            raise RuntimeError(
                f"Device '{device_id}' has reached maximum concurrent requests ({MAX_CONCURRENT_REQUESTS_PER_DEVICE})."
            )

        req_id = f"ucg-{uuid.uuid4().hex[:12]}"
        req_payload = UCGRequest(id=req_id, method=method, params=params)
        wire_json = req_payload.model_dump_json()

        loop = asyncio.get_running_loop()
        future = loop.create_future()
        self._pending_requests[req_id] = (future, loop, time.time(), device_id)
        conn.in_flight_count += 1

        try:
            async with conn.lock:
                await conn.websocket.send_text(wire_json)

            # Await response with bounded timeout
            result = await asyncio.wait_for(future, timeout=timeout_seconds)
            return result
        except asyncio.TimeoutError:
            self._pending_requests.pop(req_id, None)
            conn.in_flight_count = max(0, conn.in_flight_count - 1)
            raise TimeoutError(
                f"Device '{device_id}' timed out after {timeout_seconds}s executing method '{method}'."
            )
        except Exception as e:
            self._pending_requests.pop(req_id, None)
            conn.in_flight_count = max(0, conn.in_flight_count - 1)
            raise

    def get_connection(self, device_id: str) -> Optional[DeviceConnection]:
        """Retrieve active connection for device ID."""
        return self._devices.get(device_id)

    def is_device_connected(self, device_id: str) -> bool:
        """Check if device has an open WebSocket."""
        return device_id in self._devices

    def get_user_connected_devices(self, user_id: str) -> List[DeviceConnection]:
        """Return all active device connections for a user."""
        dev_ids = self._user_devices.get(user_id, set())
        return [self._devices[did] for did in dev_ids if did in self._devices]

    def get_first_active_device_for_user(self, user_id: str) -> Optional[DeviceConnection]:
        """Return the primary active device for a user."""
        conns = self.get_user_connected_devices(user_id)
        return conns[0] if conns else None

    async def broadcast_ping(self) -> None:
        """Send heartbeat pings to detect stale connections."""
        now = time.time()
        stale_devices = []

        for dev_id, conn in list(self._devices.items()):
            # If no activity in 45s, mark stale
            if now - conn.last_seen_at > 45.0:
                stale_devices.append(dev_id)
                continue

            try:
                ping_msg = json.dumps({"method": "ping", "timestamp": now})
                async with conn.lock:
                    await conn.websocket.send_text(ping_msg)
            except Exception:
                stale_devices.append(dev_id)

        for dev_id in stale_devices:
            logger.warning(f"Cleaning up stale UCG connection for device {dev_id}")
            await self.unregister_device(dev_id, reason="Heartbeat timeout")

    async def shutdown(self) -> None:
        """Gracefully terminate all device connections on server shutdown."""
        async with self._registry_lock:
            for dev_id, conn in list(self._devices.items()):
                try:
                    await conn.websocket.close(code=1001, reason="Gateway server shutting down")
                except Exception:
                    pass
            self._devices.clear()
            self._user_devices.clear()
            for req_id, (future, loop, _, _) in list(self._pending_requests.items()):
                def _fail(fut):
                    if not fut.done():
                        fut.set_exception(RuntimeError("Gateway shutdown"))
                loop.call_soon_threadsafe(_fail, future)
            self._pending_requests.clear()
            logger.info("UCG Gateway shutdown completed cleanly.")

# Global singleton instance
ucg_gateway = UCGGateway()
