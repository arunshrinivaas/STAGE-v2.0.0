"""FastAPI Router for Digital Passes, QR Verification, and Concurrency-Safe Check-in."""
from typing import Optional, Dict, Any, List
from fastapi import APIRouter, HTTPException, Depends, Header
from pydantic import BaseModel, Field

from app.database import get_db
from app.config import get_frontend_url
from app.services.auth import get_user_by_token, require_role
from app.services.pass_service import (
    get_pass_by_booking_id,
    get_passes_by_booking_id,
    verify_pass_details,
    check_in_pass_transactional,
    backfill_passes_for_existing_bookings,
)

router = APIRouter(prefix="/api/passes", tags=["Digital Passes & QR Verification"])

class CheckInRequest(BaseModel):
    token: str = Field(..., description="High-entropy cryptographic verification token from pass QR code")
    device_info: Optional[str] = Field("web-scanner", description="Information about scanning device/browser")

class PassVerificationResponse(BaseModel):
    valid: bool
    status: str
    message: str
    passDetails: Optional[Dict[str, Any]] = None

@router.get("/my-passes")
def get_my_passes(authorization: Optional[str] = Header(None)):
    """Retrieve all digital passes for the authenticated user, or public demo fallback."""
    user = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:].strip()
        user = get_user_by_token(token)

    with get_db() as conn:
        cursor = conn.cursor()
        query = """
        SELECT p.id as pass_id, p.booking_id, p.event_id, p.user_id, p.booking_code,
               p.pass_index, COALESCE(p.attendee_name, b.attendee_name) as pass_attendee_name,
               COALESCE(p.attendee_email, b.attendee_email) as pass_attendee_email,
               p.attendee_age,
               p.verification_token, p.token_signature, p.status as pass_status,
               p.issued_at, p.used_at, p.used_by_scanner,
               b.ticket_count, b.total_paid, b.attendee_name, b.attendee_email,
               b.linked_cause_name, b.cause_contribution_amount, b.booked_at,
               e.title as event_title, e.date as event_date, e.time as event_time,
               e.venue_name, e.city, e.image_url, e.art_form, e.sub_genre
        FROM digital_passes p
        JOIN bookings b ON p.booking_id = b.id
        JOIN events e ON p.event_id = e.id
        """
        params = []
        if user and user.get("role") != "admin":
            query += " WHERE (p.user_id = ? OR LOWER(b.attendee_email) = LOWER(?))"
            params.extend([user["id"], user["email"].strip()])
        elif not user:
            # Fallback for demo audience patron
            query += " WHERE LOWER(b.attendee_email) = 'rhea.sen@example.com'"

        query += " ORDER BY p.issued_at DESC, p.pass_index ASC;"
        cursor.execute(query, params)
        rows = cursor.fetchall()

        frontend_base = get_frontend_url()
        results = []
        for r in rows:
            verification_token = r["verification_token"]
            results.append({
                "passId": r["pass_id"],
                "bookingId": r["booking_id"],
                "eventId": r["event_id"],
                "bookingCode": r["booking_code"],
                "passIndex": r["pass_index"],
                "verificationToken": verification_token,
                "verificationUrl": f"{frontend_base}/verify-pass?token={verification_token}",
                "status": r["pass_status"],
                "issuedAt": str(r["issued_at"]) if r["issued_at"] else "",
                "usedAt": str(r["used_at"]) if r["used_at"] else None,
                "ticketCount": 1,
                "bookingTicketCount": r["ticket_count"],
                "totalPaid": round(float(r["total_paid"] or 0) / max(1, int(r["ticket_count"] or 1)), 2),
                "attendeeName": r["pass_attendee_name"],
                "attendeeEmail": r["pass_attendee_email"],
                "attendeeAge": r["attendee_age"],
                "linkedCauseName": r["linked_cause_name"],
                "causeContributionAmount": r["cause_contribution_amount"],
                "bookedAt": str(r["booked_at"]) if r["booked_at"] else "",
                "eventTitle": r["event_title"],
                "eventDate": r["event_date"],
                "eventTime": r["event_time"],
                "venueName": r["venue_name"],
                "city": r["city"],
                "imageUrl": r["image_url"],
                "artForm": r["art_form"],
                "subGenre": r["sub_genre"],
            })
        return results

@router.get("/booking/{booking_id}")
def get_pass_for_booking(booking_id: str, authorization: Optional[str] = Header(None)):
    """Retrieve all digital passes, verification tokens, and QR payloads for a booking."""
    passes = get_passes_by_booking_id(booking_id)
    if not passes:
        raise HTTPException(status_code=404, detail="Digital pass not found for booking")

    # If caller is authenticated, verify ownership or role
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:].strip()
        user = get_user_by_token(token)
        if user and user["role"] not in ("provider", "admin", "organiser"):
            # Check ownership
            with get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT attendee_email FROM bookings WHERE id = ?;", (booking_id,))
                b = cursor.fetchone()
                if b and b["attendee_email"].lower() != user["email"].lower():
                    raise HTTPException(status_code=403, detail="Not authorized to access this pass")

    frontend_base = get_frontend_url()
    for p in passes:
        p["verification_url"] = f"{frontend_base}/verify-pass?token={p['verification_token']}"

    primary = dict(passes[0])
    primary["passes"] = passes
    return primary

@router.get("/verify/{token}", response_model=PassVerificationResponse)
def verify_pass_token(token: str):
    """Public verification endpoint: validates cryptographic authenticity and returns sanitized pass details.

    Safe for public consumption; masks personal details and payment card information.
    """
    valid, message, details = verify_pass_details(token)
    if not valid:
        return PassVerificationResponse(
            valid=False,
            status="invalid",
            message=message,
            passDetails=None,
        )

    return PassVerificationResponse(
        valid=(details["status"] == "valid"),
        status=details["status"],
        message=f"Pass is {details['status'].upper()}",
        passDetails=details,
    )

@router.post("/check-in")
def check_in_guest(
    payload: CheckInRequest,
    current_user: dict = Depends(require_role(["provider", "admin", "organiser"])),
):
    """Execute a concurrency-safe atomic check-in transaction.

    Prevents simultaneous duplicate entry through compare-and-swap database locking.
    """
    success, status_code, message, details = check_in_pass_transactional(
        token=payload.token.strip(),
        scanner_user_id=current_user["id"],
        scanner_role=current_user["role"],
        device_info=payload.device_info,
    )

    if not success:
        raise HTTPException(status_code=status_code, detail=message)

    return {
        "status": "success",
        "message": message,
        "passDetails": details,
    }

@router.get("/audit/check-ins")
def list_checkin_audits(current_user: dict = Depends(require_role(["provider", "admin"]))):
    """Audit endpoint: lists recent check-in events and admissions."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        SELECT c.id, c.pass_id, c.scanner_user_id, c.scanner_role, c.scanned_at,
               c.action, c.device_info, c.notes,
               p.booking_code, e.title as event_title
        FROM pass_checkins c
        JOIN digital_passes p ON c.pass_id = p.id
        JOIN events e ON p.event_id = e.id
        ORDER BY c.scanned_at DESC LIMIT 50;
        """)
        rows = cursor.fetchall()
        return [dict(r) for r in rows]

@router.post("/backfill")
def backfill_passes(current_user: dict = Depends(require_role(["admin"]))):
    """Backfill passes for all existing bookings missing a pass."""
    count = backfill_passes_for_existing_bookings()
    return {"status": "success", "passes_created": count}
