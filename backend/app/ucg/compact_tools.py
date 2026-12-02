"""Compact gateway tools exposing local device capabilities to Google ADK agents and STAGE API."""
import time
from typing import Optional, Dict, Any, List
from app.ucg.models import (
    LocalStatusParams,
    LocalStatusResult,
    LocalSearchParams,
    LocalSearchResult,
    LocalReadParams,
    LocalReadResult,
    FileMetadataItem,
)
from app.ucg.gateway import ucg_gateway
from app.ucg.security import verify_device_permission

async def local_status(
    device_id: Optional[str] = None,
    user_id: Optional[str] = None,
) -> LocalStatusResult:
    """Inspect local device connection state, authorized workspace root, and adapter health.

    Args:
        device_id: Optional specific device ID. If omitted, uses user's active device.
        user_id: Optional user ID for device lookup.

    Returns:
        Structured LocalStatusResult with connection status and latency.
    """
    target_conn = None
    if device_id:
        target_conn = ucg_gateway.get_connection(device_id)
    elif user_id:
        target_conn = ucg_gateway.get_first_active_device_for_user(user_id)
    else:
        # Fallback to any connected device in single-tenant local environment
        if ucg_gateway._devices:
            target_conn = next(iter(ucg_gateway._devices.values()))

    if not target_conn:
        return LocalStatusResult(
            connected=False,
            device_id=device_id,
            active_connections_count=len(ucg_gateway._devices),
            latency_ms=None,
        )

    t0 = time.time()
    try:
        raw_res = await ucg_gateway.dispatch(
            device_id=target_conn.device_id,
            method="status",
            params={},
            timeout_seconds=5.0,
        )
        latency = round((time.time() - t0) * 1000, 2)

        return LocalStatusResult(
            connected=True,
            device_id=target_conn.device_id,
            device_name=target_conn.device_name,
            platform=target_conn.platform,
            authorized_directory=raw_res.get("authorized_directory", "~/STAGE_Workspace"),
            read_only=raw_res.get("read_only", True),
            active_connections_count=len(ucg_gateway._devices),
            latency_ms=latency,
            supported_adapters=raw_res.get("supported_adapters", ["filesystem"]),
        )
    except Exception as e:
        import logging
        logging.getLogger("compact_tools").error(f"local_status dispatch error for {target_conn.device_id}: {e}", exc_info=True)
        return LocalStatusResult(
            connected=False,
            device_id=target_conn.device_id,
            device_name=target_conn.device_name,
            active_connections_count=len(ucg_gateway._devices),
            latency_ms=None,
        )

async def local_search(
    query: str = "",
    subpath: Optional[str] = None,
    limit: int = 10,
    device_id: Optional[str] = None,
    user_id: Optional[str] = None,
) -> LocalSearchResult:
    """Search for files and folders by filename substring within the authorized ~/STAGE_Workspace.

    Returns compact metadata items (path, name, size, modified_at) without reading file bodies,
    minimizing prompt token consumption.

    Args:
        query: Substring to filter filenames (case-insensitive).
        subpath: Optional subdirectory path within workspace.
        limit: Maximum results to return (default 10, max 50).
        device_id: Optional specific target device ID.
        user_id: Optional user ID to locate active device.
    """
    target_conn = None
    if device_id:
        target_conn = ucg_gateway.get_connection(device_id)
    elif user_id:
        target_conn = ucg_gateway.get_first_active_device_for_user(user_id)
    else:
        if ucg_gateway._devices:
            target_conn = next(iter(ucg_gateway._devices.values()))

    if not target_conn:
        raise RuntimeError("No local device currently connected via UCG Gateway. Please start the STAGE daemon.")

    # Enforce adapter read permission
    if not verify_device_permission(target_conn.device_id, "filesystem", require_mutate=False):
        raise PermissionError(f"Filesystem read access not permitted for device '{target_conn.device_id}'.")

    raw_res = await ucg_gateway.dispatch(
        device_id=target_conn.device_id,
        method="search",
        params={
            "query": query,
            "subpath": subpath,
            "limit": min(max(1, limit), 50),
        },
        timeout_seconds=10.0,
    )

    items = [
        FileMetadataItem(
            path=f["path"],
            name=f["name"],
            is_dir=f.get("is_dir", False),
            size_bytes=f.get("size_bytes", 0),
            modified_at=f.get("modified_at", ""),
            extension=f.get("extension", ""),
        )
        for f in raw_res.get("files", [])
    ]

    return LocalSearchResult(
        files=items,
        total_matches=raw_res.get("total_matches", len(items)),
        query=query,
        truncated=raw_res.get("truncated", False),
        workspace_root=raw_res.get("workspace_root", "~/STAGE_Workspace"),
    )

async def local_read(
    path: str,
    offset: int = 0,
    max_chars: int = 2000,
    device_id: Optional[str] = None,
    user_id: Optional[str] = None,
) -> LocalReadResult:
    """Read a window of text content from an authorized file in ~/STAGE_Workspace.

    Enforces maximum character bounds (max 10,000) and character offset pagination.
    Rejects path traversal and sensitive system files at the daemon boundary.

    Args:
        path: Relative path to the file inside authorized workspace.
        offset: Starting character index for pagination (default: 0).
        max_chars: Maximum characters to retrieve in this window (default: 2000, max: 10000).
        device_id: Optional specific target device ID.
        user_id: Optional user ID to locate active device.
    """
    target_conn = None
    if device_id:
        target_conn = ucg_gateway.get_connection(device_id)
    elif user_id:
        target_conn = ucg_gateway.get_first_active_device_for_user(user_id)
    else:
        if ucg_gateway._devices:
            target_conn = next(iter(ucg_gateway._devices.values()))

    if not target_conn:
        raise RuntimeError("No local device currently connected via UCG Gateway. Please start the STAGE daemon.")

    # Enforce adapter read permission
    if not verify_device_permission(target_conn.device_id, "filesystem", require_mutate=False):
        raise PermissionError(f"Filesystem read access not permitted for device '{target_conn.device_id}'.")

    raw_res = await ucg_gateway.dispatch(
        device_id=target_conn.device_id,
        method="read",
        params={
            "path": path,
            "offset": max(0, offset),
            "max_chars": min(max(1, max_chars), 10000),
        },
        timeout_seconds=10.0,
    )

    return LocalReadResult(
        path=raw_res["path"],
        content=raw_res["content"],
        offset=raw_res["offset"],
        length=raw_res["length"],
        total_size_bytes=raw_res["total_size_bytes"],
        has_more=raw_res.get("has_more", False),
        next_offset=raw_res.get("next_offset"),
        encoding=raw_res.get("encoding", "utf-8"),
    )

async def local_sync_booking(
    booking_code: str,
    approval_token: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    lead_time_hours: int = 2,
    user_id: Optional[str] = None,
    device_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Synchronize confirmed booking to native productivity apps (Calendar, Reminders, Notes).

    If approval_token is omitted:
        Prepares a structured preview and single-use approval token.
        Requires explicit user confirmation in the UI; does not mutate native state.
    If approval_token is provided:
        Validates token, consumes it atomically, and executes native mutations.
    """
    from app.services.booking_productivity import (
        preview_booking_productivity_sync,
        execute_booking_productivity_sync,
    )
    import uuid

    # Resolve target user
    effective_user_id = user_id
    if not effective_user_id:
        # Fallback to connected device owner if user_id is omitted
        if device_id:
            conn = ucg_gateway.get_connection(device_id)
            if conn:
                effective_user_id = conn.user_id
        elif ucg_gateway._devices:
            conn = next(iter(ucg_gateway._devices.values()))
            effective_user_id = conn.user_id

    if not effective_user_id:
        raise ValueError("Cannot resolve user identity for booking sync. Please provide user_id.")

    if not approval_token:
        # Step 1: Preview phase
        preview = preview_booking_productivity_sync(
            user_id=effective_user_id,
            booking_id=booking_code,
            lead_time_hours=lead_time_hours,
            device_id=device_id,
        )
        return {
            "phase": "preview_required",
            "message": "Action preview generated. User must confirm in the STAGE UI using the approval token.",
            "approval_token": preview.approval_token,
            "action_digest": preview.action_digest,
            "expires_at": preview.expires_at,
            "booking_code": preview.booking_code,
            "actions": [a.dict() for a in preview.actions],
        }

    # Step 2: Execution phase
    idem_key = idempotency_key or f"sync-{booking_code}-{uuid.uuid4().hex[:8]}"
    exec_res = await execute_booking_productivity_sync(
        user_id=effective_user_id,
        approval_token=approval_token,
        idempotency_key=idem_key,
        device_id=device_id,
    )
    return exec_res.model_dump()
