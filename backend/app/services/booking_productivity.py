"""STAGE Unified Context Gateway (UCG) — Booking-to-Productivity Workflow Service.
Bridges confirmed STAGE bookings to native local applications (Calendar, Reminders, Notes)
with strict cryptographic approval tokens, single-use replay protection, and idempotency.
"""

import json
import logging
import urllib.parse
import uuid
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from fastapi import HTTPException, status

from app.database import get_db
from app.ucg.models import (
    ProductivityActionPreview,
    BookingProductivityPreviewResponse,
    BookingProductivityExecuteResponse,
    ActionResultItem,
)
from app.ucg.security import (
    create_approval_token,
    verify_and_consume_approval_token,
    check_idempotency_key,
    record_audit_log,
    verify_device_permission,
)
from app.ucg.gateway import ucg_gateway

logger = logging.getLogger("booking_productivity_service")


def parse_event_datetimes(date_str: str, time_str: str, lead_time_hours: int = 2):
    """Normalize date and time strings into ISO start, end, and reminder trigger timestamps."""
    dt = None
    formats = [
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %I:%M %p",
        "%Y-%m-%d %I:%M%p",
        "%Y-%m-%d",
    ]
    time_clean = str(time_str).strip().upper()
    for fmt in formats:
        try:
            if fmt == "%Y-%m-%d":
                dt = datetime.strptime(str(date_str).strip(), fmt)
                dt = dt.replace(hour=19, minute=0)
            else:
                dt = datetime.strptime(f"{str(date_str).strip()} {time_clean}", fmt)
            break
        except ValueError:
            continue

    if not dt:
        # Fallback to current time + 2 hours if format is unrecognizable
        dt = datetime.utcnow() + timedelta(hours=2)

    start_iso = dt.isoformat()
    end_iso = (dt + timedelta(hours=2)).isoformat()
    reminder_iso = (dt - timedelta(hours=lead_time_hours)).isoformat()
    return start_iso, end_iso, reminder_iso


def preview_booking_productivity_sync(
    user_id: str,
    booking_id: str,
    lead_time_hours: int = 2,
    device_id: Optional[str] = None,
) -> BookingProductivityPreviewResponse:
    """Generate structured action preview and cryptographic approval token for booking sync.

    Validates attendee ownership and generates single-use token bound to the action digest.
    """
    with get_db() as conn:
        cursor = conn.cursor()

        # 1. Look up user details
        cursor.execute("SELECT id, name, email, role FROM users WHERE id = ?;", (user_id,))
        user_row = cursor.fetchone()
        if not user_row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User '{user_id}' not found.",
            )

        # 2. Look up booking
        cursor.execute("""
            SELECT id, booking_code, event_id, event_title, event_art_form,
                   event_date, event_time, venue_name, city, ticket_count,
                   total_paid, currency, attendee_name, attendee_email, status
            FROM bookings
            WHERE id = ? OR booking_code = ?;
        """, (booking_id, booking_id))
        booking = cursor.fetchone()
        if not booking:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Booking '{booking_id}' not found.",
            )

        # 3. Ownership Isolation: attendee email must match authenticated user email
        user_email = (user_row["email"] or "").strip().lower()
        attendee_email = (booking["attendee_email"] or "").strip().lower()
        if user_row["role"] != "admin" and user_email != attendee_email:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: You can only sync your own bookings.",
            )

        # 4. Status Check
        if booking["status"] not in ("confirmed", "active", "booked"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot sync booking with status '{booking['status']}'. Must be confirmed.",
            )

        # 5. Resolve target device
        target_device_id = device_id
        if not target_device_id:
            # Check currently connected device first
            conn_entry = ucg_gateway.get_first_active_device_for_user(user_id)
            if conn_entry:
                target_device_id = conn_entry.device_id
            else:
                cursor.execute("""
                    SELECT id FROM user_devices
                    WHERE user_id = ? AND is_active = 1
                    ORDER BY last_connected_at DESC LIMIT 1;
                """, (user_id,))
                dev_row = cursor.fetchone()
                if dev_row:
                    target_device_id = dev_row["id"]

        if not target_device_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No registered device found for this account. Please pair a local device in Settings.",
            )

        # 6. Parse timestamps
        start_iso, end_iso, reminder_iso = parse_event_datetimes(
            booking["event_date"], booking["event_time"], lead_time_hours
        )

        booking_code = booking["booking_code"]
        event_title = booking["event_title"]
        venue_name = booking["venue_name"]
        city = booking["city"]
        art_form = booking["event_art_form"]
        ticket_count = booking["ticket_count"]
        total_paid = booking["total_paid"]
        attendee_name = booking["attendee_name"]

        # Resolve detailed venue address and Google Maps deep-link
        venue_address = f"{venue_name}, {city}"
        cursor.execute("""
            SELECT v.address, v.neighborhood, v.city
            FROM events e
            JOIN stage_venues v ON e.venue_id = v.id
            WHERE e.id = ?;
        """, (booking["event_id"],))
        v_row = cursor.fetchone()
        if v_row and v_row["address"]:
            v_dict = dict(v_row)
            neighborhood_str = f", {v_dict['neighborhood']}" if v_dict.get("neighborhood") else ""
            venue_address = f"{venue_name}, {v_dict['address']}{neighborhood_str}, {v_dict.get('city', city)}"
        maps_link = f"https://maps.google.com/?q={urllib.parse.quote(venue_address)}"

        # 7. Construct action previews
        actions: List[ProductivityActionPreview] = [
            ProductivityActionPreview(
                adapter="calendar",
                action="create_event",
                target_app="Apple Calendar",
                summary=f"Add performance '{event_title}' to Apple Calendar on {booking['event_date']} at {booking['event_time']}",
                payload={
                    "title": f"STAGE: {event_title}",
                    "start_iso": start_iso,
                    "end_iso": end_iso,
                    "location": venue_address,
                    "description": (
                        f"STAGE Booking: {booking_code}\n"
                        f"Event: {event_title} ({art_form})\n"
                        f"Date & Time: {booking['event_date']} at {booking['event_time']}\n"
                        f"Venue: {venue_address}\n"
                        f"Directions: {maps_link}\n"
                        f"Tickets: {ticket_count}\n"
                        f"Attendee: {attendee_name}\n"
                        f"Total Paid: ₹{total_paid}\n"
                        f"Digital Pass & QR code available on STAGE."
                    ),
                    "calendar_name": "Calendar",
                    "booking_ref": booking_code,
                },
            ),
            ProductivityActionPreview(
                adapter="reminders",
                action="create_reminder",
                target_app="Apple Reminders",
                summary=f"Set reminder for '{event_title}' {lead_time_hours}h before show",
                payload={
                    "title": f"Upcoming: {event_title} at {venue_name}",
                    "due_date_iso": reminder_iso,
                    "priority": 1,
                    "notes": (
                        f"Reminder for STAGE booking {booking_code}.\n"
                        f"Performance: {event_title}\n"
                        f"Show starts at {booking['event_time']} at {venue_address}.\n"
                        f"Maps: {maps_link}"
                    ),
                    "list_name": "STAGE Platform",
                    "booking_ref": booking_code,
                },
            ),
            ProductivityActionPreview(
                adapter="notes",
                action="create_note",
                target_app="Apple Notes",
                summary=f"Save event dossier and booking pass details for '{event_title}' in Apple Notes",
                payload={
                    "name": f"STAGE Booking Dossier: {event_title}",
                    "body": (
                        f"<div><h1>STAGE Booking Dossier</h1>"
                        f"<p><b>Event:</b> {event_title}<br/>"
                        f"<b>Booking Ref:</b> {booking_code}<br/>"
                        f"<b>Art Form:</b> {art_form}<br/>"
                        f"<b>Date & Time:</b> {booking['event_date']} at {booking['event_time']}<br/>"
                        f"<b>Venue:</b> {venue_address}<br/>"
                        f"<b>Directions:</b> <a href=\"{maps_link}\">{venue_address}</a><br/>"
                        f"<b>Tickets:</b> {ticket_count}<br/>"
                        f"<b>Total Paid:</b> ₹{total_paid}<br/>"
                        f"<b>Attendee:</b> {attendee_name} ({attendee_email})</p>"
                        f"<p><i>Managed securely via STAGE Unified Context Gateway</i></p></div>"
                    ),
                    "folder": "STAGE Bookings",
                    "booking_ref": booking_code,
                },
            ),
        ]

        # 8. Store token in ucg_approval_tokens with SHA-256 action digest
        action_payload_dict = {
            "booking_code": booking_code,
            "event_title": event_title,
            "venue_name": venue_name,
            "actions": [a.dict() for a in actions],
        }

        approval_token, digest, expires_at, ttl = create_approval_token(
            user_id=user_id,
            device_id=target_device_id,
            action_payload=action_payload_dict,
            ttl_seconds=900,
        )

        return BookingProductivityPreviewResponse(
            approval_token=approval_token,
            action_digest=digest,
            expires_at=expires_at,
            expires_in_seconds=ttl,
            booking_code=booking_code,
            event_title=event_title,
            venue_name=venue_name,
            actions=actions,
        )


async def execute_booking_productivity_sync(
    user_id: str,
    approval_token: str,
    idempotency_key: str,
    device_id: Optional[str] = None,
) -> BookingProductivityExecuteResponse:
    """Execute previewed booking productivity actions with atomic single-use verification.

    Replay protection: The approval token is consumed atomically. Subsequent calls fail.
    Idempotency: Repeated calls with the same idempotency_key return the cached result.
    """
    if not idempotency_key or not idempotency_key.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Header or parameter 'idempotency_key' is required for mutation.",
        )

    # 1. Idempotency Check
    cached = check_idempotency_key(idempotency_key.strip())
    if cached:
        logger.info(f"Idempotency hit for key '{idempotency_key}'. Returning cached execution result.")
        cached_results = [
            ActionResultItem(
                adapter=r.get("adapter", "unknown"),
                action=r.get("action", ""),
                status=r.get("status", "success"),
                external_ref_id=r.get("external_ref_id"),
                error=r.get("error"),
            )
            for r in cached.get("results", [])
        ]
        return BookingProductivityExecuteResponse(
            status=cached.get("status", "success"),
            booking_code=cached.get("booking_code", ""),
            operation_id=cached.get("operation_id", ""),
            idempotency_key=idempotency_key,
            results=cached_results,
            message="Retrieved previously completed idempotent execution result.",
        )

    # 2. Validate and atomically consume approval token
    token_record = verify_and_consume_approval_token(approval_token, user_id=user_id)
    if not token_record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid, expired, or already-consumed approval token. Please request a new preview confirmation.",
        )

    target_device_id = device_id or token_record.get("device_id")
    if not target_device_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Target device not specified in approval token.",
        )

    # 3. Connection Check
    if not ucg_gateway.is_device_connected(target_device_id):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Device '{target_device_id}' is offline or disconnected. Ensure the STAGE daemon is running.",
        )

    action_payload = token_record.get("action_payload", {})
    actions = action_payload.get("actions", [])
    booking_code = action_payload.get("booking_code", "UNKNOWN")
    operation_id = f"op-sync-{uuid.uuid4().hex[:10]}"

    results: List[ActionResultItem] = []
    has_failure = False
    has_success = False

    adapter_method_map = {
        "calendar": "calendar_create",
        "reminders": "reminders_create",
        "notes": "notes_create",
    }

    # 4. Sequentially dispatch approved actions down to daemon
    for action_item in actions:
        adapter = action_item.get("adapter")
        action_name = action_item.get("action", "create")
        payload = action_item.get("payload", {})
        method = adapter_method_map.get(adapter, f"{adapter}_create")

        # Permission check
        allowed = verify_device_permission(target_device_id, adapter, "mutate")
        if not allowed:
            logger.warning(f"Permission denied for adapter '{adapter}' on device '{target_device_id}'.")
            res_item = ActionResultItem(
                adapter=adapter,
                action=action_name,
                status="failed",
                error=f"Permission 'mutate' denied for adapter '{adapter}' on this device.",
            )
            results.append(res_item)
            has_failure = True
            record_audit_log(
                device_id=target_device_id,
                user_id=user_id,
                adapter_name=adapter,
                action_name=action_name,
                status="failed",
                idempotency_key=f"{idempotency_key}:{adapter}",
                operation_id=operation_id,
                details_json=json.dumps({"error": "Permission denied"}),
            )
            continue

        try:
            rpc_res = await ucg_gateway.dispatch(
                device_id=target_device_id,
                method=method,
                params=payload,
                timeout_seconds=25.0,
            )

            ext_id = (
                rpc_res.get("event_id")
                or rpc_res.get("reminder_id")
                or rpc_res.get("note_id")
                or rpc_res.get("id")
            )

            res_item = ActionResultItem(
                adapter=adapter,
                action=action_name,
                status="success",
                external_ref_id=str(ext_id) if ext_id else None,
                error=None,
            )
            results.append(res_item)
            has_success = True

            record_audit_log(
                device_id=target_device_id,
                user_id=user_id,
                adapter_name=adapter,
                action_name=action_name,
                status="success",
                idempotency_key=f"{idempotency_key}:{adapter}",
                operation_id=operation_id,
                details_json=json.dumps(rpc_res),
                external_ref_id=str(ext_id) if ext_id else None,
            )

        except Exception as e:
            logger.error(f"Error executing action for adapter '{adapter}': {e}")
            res_item = ActionResultItem(
                adapter=adapter,
                action=action_name,
                status="failed",
                error=str(e),
            )
            results.append(res_item)
            has_failure = True

            record_audit_log(
                device_id=target_device_id,
                user_id=user_id,
                adapter_name=adapter,
                action_name=action_name,
                status="failed",
                idempotency_key=f"{idempotency_key}:{adapter}",
                operation_id=operation_id,
                details_json=json.dumps({"error": str(e)}),
            )

    # 5. Determine overall status
    if has_success and not has_failure:
        overall_status = "success"
        summary_msg = f"Successfully synced booking {booking_code} to native productivity applications."
    elif has_success and has_failure:
        overall_status = "partial_success"
        summary_msg = f"Partially synced booking {booking_code}; one or more application operations failed."
    else:
        overall_status = "failed"
        summary_msg = f"Failed to sync booking {booking_code} to native applications."

    # 6. Record parent audit ledger entry with idempotency key for replay caching
    final_payload = {
        "status": overall_status,
        "booking_code": booking_code,
        "operation_id": operation_id,
        "results": [r.dict() for r in results],
    }
    record_audit_log(
        device_id=target_device_id,
        user_id=user_id,
        adapter_name="productivity_workflow",
        action_name="sync_booking",
        status=overall_status,
        idempotency_key=idempotency_key,
        operation_id=operation_id,
        details_json=json.dumps(final_payload),
    )

    return BookingProductivityExecuteResponse(
        status=overall_status,
        booking_code=booking_code,
        operation_id=operation_id,
        idempotency_key=idempotency_key,
        results=results,
        message=summary_msg,
    )
