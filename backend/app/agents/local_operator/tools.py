"""Specialist tools for LocalOperator agent connecting to UCG Gateway."""
import asyncio
from typing import Optional, Dict, Any
from app.ucg.compact_tools import local_status, local_search, local_read, local_sync_booking

def _run_async_or_coro(coro):
    """Run coroutine safely in existing or new event loop."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        # In an active event loop, return the coroutine for async execution
        return coro
    else:
        return asyncio.run(coro)

async def inspect_local_device(device_id: Optional[str] = None) -> Dict[str, Any]:
    """Inspect local device connection status, authorized workspace root, and adapter health.

    Args:
        device_id: Optional specific device ID. If omitted, checks user's active connected device.

    Returns:
        Dictionary with connected status, device name, platform, and authorized directory.
    """
    res = await local_status(device_id=device_id)
    return res.model_dump()

async def search_local_workspace(
    query: str = "",
    subpath: Optional[str] = None,
    limit: int = 10,
) -> Dict[str, Any]:
    """Search for files and folders by filename substring within the authorized ~/STAGE_Workspace.

    Args:
        query: Substring to filter filenames (e.g. 'rider', 'setlist', 'audio').
        subpath: Optional subdirectory path within workspace.
        limit: Maximum results to return (default: 10, max: 50).

    Returns:
        Dictionary containing matching files with metadata and truncation status.
    """
    res = await local_search(query=query, subpath=subpath, limit=limit)
    return res.model_dump()

async def read_local_file(
    path: str,
    offset: int = 0,
    max_chars: int = 2000,
) -> Dict[str, Any]:
    """Read a window of text content from an authorized file in ~/STAGE_Workspace.

    Args:
        path: Relative path to the file inside authorized workspace (e.g. 'notes/rehearsal.txt').
        offset: Starting character index for pagination (default: 0).
        max_chars: Maximum characters to retrieve in this window (default: 2000, max: 10000).

    Returns:
        Dictionary containing file content slice, offset, length, total size, and has_more flag.
    """
    res = await local_read(path=path, offset=offset, max_chars=max_chars)
    return res.model_dump()

async def sync_booking_to_device(
    booking_code: str,
    approval_token: Optional[str] = None,
    lead_time_hours: int = 2,
    device_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Sync a confirmed booking to native productivity apps (Calendar, Reminders, Notes).

    If approval_token is omitted, this generates an action preview and requires the user
    to confirm the sync action in the web UI. If approval_token is provided, it executes the sync.

    Args:
        booking_code: Booking reference code (e.g. 'BK-2026-001' or 'STG-8821-KOL').
        approval_token: One-time approval token from the preview step (if user has confirmed).
        lead_time_hours: Hours prior to show for reminder notification (default: 2).
        device_id: Optional specific target device ID.

    Returns:
        Structured preview dictionary or execution results dictionary.
    """
    return await local_sync_booking(
        booking_code=booking_code,
        approval_token=approval_token,
        lead_time_hours=lead_time_hours,
        device_id=device_id,
    )
