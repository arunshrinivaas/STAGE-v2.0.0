"""FastAPI router for STAGE Unified Context Gateway (UCG).
Provides authenticated WebSocket endpoint and device pairing lifecycle management.
"""
import json
import logging
from typing import List, Optional, Dict, Any
from fastapi import (
    APIRouter,
    WebSocket,
    WebSocketDisconnect,
    HTTPException,
    Depends,
    Query,
    status,
)
from app.services.auth import require_role
from app.database import get_db
from app.ucg.models import (
    PairingCodeRequest,
    PairingCodeResponse,
    PairingConfirmRequest,
    PairingConfirmResponse,
    UserDeviceResponse,
    LocalStatusParams,
    LocalStatusResult,
    LocalSearchParams,
    LocalSearchResult,
    LocalReadParams,
    LocalReadResult,
    BookingProductivityPreviewRequest,
    BookingProductivityPreviewResponse,
    BookingProductivityExecuteRequest,
    BookingProductivityExecuteResponse,
)
from app.ucg.security import (
    create_pairing_code_for_user,
    confirm_pairing_code,
    authenticate_device_token,
    revoke_device,
    get_device_info_for_user,
)
from app.ucg.gateway import ucg_gateway
from app.ucg.compact_tools import local_status, local_search, local_read
from app.services.booking_productivity import (
    preview_booking_productivity_sync,
    execute_booking_productivity_sync,
)

logger = logging.getLogger("ucg_router")

router = APIRouter(prefix="/api/ucg", tags=["Unified Context Gateway (UCG)"])

@router.websocket("/ws")
async def ucg_websocket_endpoint(
    websocket: WebSocket,
    token: Optional[str] = Query(None),
):
    """Authenticated duplex WebSocket channel connecting STAGE Gateway to local device daemon.

    The local daemon authenticates via the 'token' query param or 'X-STAGE-Device-Token' header.
    Tokens are verified strictly against SHA-256 hashes in SQLite.
    """
    raw_token = token
    if not raw_token:
        # Check headers
        raw_token = websocket.headers.get("x-stage-device-token")

    if not raw_token:
        logger.warning("Rejected UCG WebSocket connection: missing device token.")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Missing device token")
        return

    # Verify token
    device_auth = authenticate_device_token(raw_token)
    if not device_auth:
        logger.warning("Rejected UCG WebSocket connection: invalid or revoked device token.")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid device credentials")
        return

    device_id = device_auth["device_id"]
    user_id = device_auth["user_id"]
    device_name = device_auth["device_name"]
    platform = device_auth["platform"]

    await websocket.accept()

    conn = await ucg_gateway.register_device(
        device_id=device_id,
        user_id=user_id,
        device_name=device_name,
        platform=platform,
        websocket=websocket,
    )

    try:
        while True:
            raw_text = await websocket.receive_text()
            ucg_gateway.handle_incoming_response(raw_text)
    except WebSocketDisconnect:
        logger.info(f"UCG device WebSocket disconnected: {device_id}")
    except Exception as e:
        logger.warning(f"Error on UCG WebSocket for {device_id}: {e}")
    finally:
        await ucg_gateway.unregister_device(device_id, reason="Connection closed")

# --- Device Pairing & Management Endpoints ---

@router.post(
    "/pair/request",
    response_model=PairingCodeResponse,
    summary="Request short-lived 6-digit pairing code for new local device",
)
def request_device_pairing(
    payload: PairingCodeRequest,
    current_user: dict = Depends(require_role(["performer", "provider", "audience", "organiser", "admin"])),
):
    """Generate a single-use 6-digit pairing code (TTL: 5 minutes) bound to authenticated user."""
    code, expires_at, ttl = create_pairing_code_for_user(
        user_id=current_user["id"],
        device_name=payload.device_name,
        platform=payload.platform,
    )

    return PairingCodeResponse(
        pairing_code=code,
        expires_at=expires_at,
        expires_in_seconds=ttl,
        instruction=f"Run daemon: python3 -m daemon.stage_daemon --pair {code} --name '{payload.device_name}'",
    )

@router.post(
    "/pair/confirm",
    response_model=PairingConfirmResponse,
    summary="Validate pairing code and issue permanent high-entropy device token",
)
def confirm_device_pairing(payload: PairingConfirmRequest):
    """Daemon calls this endpoint with the user-provided pairing code to receive credentials."""
    pair_res = confirm_pairing_code(
        pairing_code=payload.pairing_code,
        device_name=payload.device_name,
        platform=payload.platform,
        os_version=payload.os_version,
        architecture=payload.architecture,
        daemon_version=payload.daemon_version,
        capabilities=payload.capabilities,
    )
    if not pair_res:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid, expired, or already-consumed pairing code. Please generate a new code in STAGE settings.",
        )

    device_id, user_id, raw_token = pair_res

    return PairingConfirmResponse(
        device_id=device_id,
        device_name=payload.device_name,
        device_token=raw_token,
        websocket_url="/api/ucg/ws",
        message="Device successfully paired. Store this credential securely in local Keychain.",
    )

@router.get(
    "/devices",
    response_model=List[UserDeviceResponse],
    summary="List all registered devices for authenticated user",
)
def list_user_devices(
    current_user: dict = Depends(require_role(["performer", "provider", "audience", "organiser", "admin"])),
):
    """Retrieve all devices bound to the current user with live connection indicators."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        SELECT id, user_id, device_name, platform, is_active, last_connected_at, created_at,
               os_version, architecture, daemon_version, capabilities_json
        FROM user_devices
        WHERE user_id = ?
        ORDER BY created_at DESC;
        """, (current_user["id"],))
        rows = cursor.fetchall()

        devices = []
        for r in rows:
            cursor.execute("""
            SELECT adapter_name, allow_read, allow_mutate, scoped_root_path
            FROM device_adapter_permissions
            WHERE device_id = ?;
            """, (r["id"],))
            perms = {p["adapter_name"]: dict(p) for p in cursor.fetchall()}

            caps = {}
            if "capabilities_json" in r.keys() and r["capabilities_json"]:
                try:
                    caps = json.loads(r["capabilities_json"])
                except Exception:
                    pass

            devices.append(
                UserDeviceResponse(
                    id=r["id"],
                    user_id=r["user_id"],
                    device_name=r["device_name"],
                    platform=r["platform"],
                    os_version=r["os_version"] if "os_version" in r.keys() else None,
                    architecture=r["architecture"] if "architecture" in r.keys() else None,
                    daemon_version=r["daemon_version"] if "daemon_version" in r.keys() else None,
                    capabilities=caps,
                    is_active=bool(r["is_active"]),
                    is_connected=ucg_gateway.is_device_connected(r["id"]),
                    last_connected_at=str(r["last_connected_at"]) if r["last_connected_at"] else None,
                    created_at=str(r["created_at"]),
                    permissions=perms,
                )
            )
        return devices

@router.delete(
    "/devices/{device_id}",
    summary="Revoke device authorization immediately",
)
async def delete_user_device(
    device_id: str,
    current_user: dict = Depends(require_role(["performer", "provider", "audience", "organiser", "admin"])),
):
    """Revoke device authorization. Disconnects active WebSocket session immediately."""
    ok = revoke_device(device_id=device_id, user_id=current_user["id"])
    if not ok:
        raise HTTPException(status_code=404, detail="Device not found or not owned by user.")

    # Drop active socket if connected
    await ucg_gateway.unregister_device(device_id, reason="Revoked by user")
    return {"status": "success", "message": f"Device '{device_id}' revoked."}

# --- Direct REST Proxy Endpoints for Deterministic Tool Execution & Testing ---

@router.get("/tools/status", response_model=LocalStatusResult)
async def get_tool_status(device_id: Optional[str] = None):
    """Execute local_status tool against connected local device."""
    return await local_status(device_id=device_id)

@router.post("/tools/search", response_model=LocalSearchResult)
async def execute_tool_search(payload: LocalSearchParams, device_id: Optional[str] = None):
    """Execute local_search tool within authorized ~/STAGE_Workspace."""
    try:
        return await local_search(
            query=payload.query,
            subpath=payload.subpath,
            limit=payload.limit,
            device_id=device_id,
        )
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except RuntimeError as re:
        raise HTTPException(status_code=503, detail=str(re))

@router.post("/tools/read", response_model=LocalReadResult)
async def execute_tool_read(payload: LocalReadParams, device_id: Optional[str] = None):
    """Execute local_read tool with windowed pagination inside authorized ~/STAGE_Workspace."""
    try:
        return await local_read(
            path=payload.path,
            offset=payload.offset,
            max_chars=payload.max_chars,
            device_id=device_id,
        )
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except RuntimeError as re:
        raise HTTPException(status_code=503, detail=str(re))

# --- Milestone 2: Booking-to-Productivity Native Workflow Endpoints ---

@router.post(
    "/productivity/preview",
    response_model=BookingProductivityPreviewResponse,
    summary="Generate structured action preview and cryptographic approval token for booking sync",
)
def preview_booking_sync(
    payload: BookingProductivityPreviewRequest,
    current_user: dict = Depends(require_role(["performer", "provider", "audience", "organiser", "admin"])),
):
    """Inspect booking and generate single-use approval token bound to SHA-256 action digest.

    Verifies attendee ownership. Prevents Cross-User booking access.
    """
    return preview_booking_productivity_sync(
        user_id=current_user["id"],
        booking_id=payload.booking_id,
        lead_time_hours=payload.lead_time_hours or 2,
        device_id=payload.device_id,
    )

@router.post(
    "/productivity/execute",
    response_model=BookingProductivityExecuteResponse,
    summary="Execute previewed booking sync with one-time approval token and idempotency key",
)
async def execute_booking_sync(
    payload: BookingProductivityExecuteRequest,
    current_user: dict = Depends(require_role(["performer", "provider", "audience", "organiser", "admin"])),
):
    """Atomically consumes the approval token and dispatches actions to native applications.

    Enforces replay protection and idempotency key caching.
    """
    return await execute_booking_productivity_sync(
        user_id=current_user["id"],
        approval_token=payload.approval_token,
        idempotency_key=payload.idempotency_key,
        device_id=payload.device_id,
    )

@router.get(
    "/devices/{device_id}/capabilities",
    summary="Inspect live capabilities, OS details, and supported adapters for a device",
)
async def get_device_capabilities(
    device_id: str,
    current_user: dict = Depends(require_role(["performer", "provider", "audience", "organiser", "admin"])),
):
    """Return OS version, architecture, daemon version, and adapter capability map."""
    device_info = get_device_info_for_user(device_id=device_id, user_id=current_user["id"])
    if not device_info:
        raise HTTPException(status_code=404, detail="Device not found or not owned by user.")

    # If device is currently connected via WebSocket, query live capabilities
    if ucg_gateway.is_device_connected(device_id):
        try:
            live_caps = await ucg_gateway.dispatch(
                device_id=device_id,
                method="capabilities",
                params={},
                timeout_seconds=5.0,
            )
            return {
                "device_id": device_id,
                "connected": True,
                **live_caps,
            }
        except Exception as e:
            logger.warning(f"Failed live capability check for {device_id}: {e}")

    # Fallback to stored registration capabilities
    caps = {}
    if device_info.get("capabilities_json"):
        try:
            parsed = json.loads(device_info["capabilities_json"])
            if isinstance(parsed, dict):
                caps = parsed.get("adapters") if "adapters" in parsed else parsed
        except Exception:
            pass

    return {
        "device_id": device_id,
        "connected": ucg_gateway.is_device_connected(device_id),
        "platform": device_info.get("platform"),
        "os_version": device_info.get("os_version"),
        "architecture": device_info.get("architecture"),
        "daemon_version": device_info.get("daemon_version", "2.0.0"),
        "adapters": caps,
    }

@router.get(
    "/audit",
    summary="Query audit ledger for authenticated user's device operations",
)
def get_user_audit_ledger(
    limit: int = Query(50, ge=1, le=200),
    adapter: Optional[str] = Query(None),
    current_user: dict = Depends(require_role(["performer", "provider", "audience", "organiser", "admin"])),
):
    """Retrieve immutable audit ledger records for security verification."""
    with get_db() as conn:
        cursor = conn.cursor()
        query = """
            SELECT id, device_id, user_id, adapter_name, action,
                   status, idempotency_key, operation_id, details_json,
                   external_ref_id, created_at
            FROM ucg_audit_ledger
            WHERE user_id = ?
        """
        params = [current_user["id"]]
        if adapter:
            query += " AND adapter_name = ?"
            params.append(adapter)
        query += " ORDER BY created_at DESC LIMIT ?;"
        params.append(limit)

        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()
        items = []
        for r in rows:
            d = dict(r)
            d["action_name"] = d.get("action")
            d["timestamp"] = d.get("created_at")
            items.append(d)
        return items
