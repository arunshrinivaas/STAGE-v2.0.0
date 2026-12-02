import json
import re
import secrets
import time
import random
from datetime import datetime
from decimal import Decimal
from fastapi import APIRouter, HTTPException, Depends, Header
from typing import List, Optional, Tuple, Dict, Any
from app.database import get_db
from app.services.auth import require_role, get_user_by_token, get_current_user
from app.services.event_metadata import (
    extract_and_sanitize_event_metadata,
    embed_event_metadata,
)
from app.schemas.event import (
    EventResponse,
    EventPerformer,
    EventLocation,
    EventSeats,
    EventLinkedCause,
    EventCreate,
    EventUpdate,
    EventChangeHistoryResponse,
    EventCancelRequest,
    assert_valid_event_discriminators,
)
from app.schemas.booking import BookingCreate, BookingResponse, BookingCancelRequest
from app.services.outbox import record_outbox_event
from app.services.pass_service import issue_digital_pass, issue_digital_passes_for_booking
from app.services.financial_settlement import (
    create_settlement_for_contribution,
    reverse_settlement_for_refund,
    validate_model_1_percentages,
    resolve_model_1_allocation_state,
    DEFAULT_CAUSE_PCT,
    DEFAULT_PERFORMER_PCT,
    DEFAULT_VENUE_PCT,
    DEFAULT_MODEL_1_ALLOCATION,
)
from app.services.change_history import record_event_modification, get_event_change_history

router = APIRouter(prefix="/api", tags=["Events & Bookings"])

# Canonical mappings for baseline seeded events across STAGE
LEGACY_EVENT_DISCRIMINATORS: Dict[str, Tuple[str, str]] = {
    "evt-01": ("model_1_commercial", "paid_pass"),
    "evt-02": ("model_1_commercial", "paid_pass"),
    "evt-03": ("model_1_commercial", "paid_pass"),
    "evt-04": ("model_2_open_talent", "free_rsvp"),
    "evt-05": ("model_3_cause_driven", "open_walkin"),
    "evt-06": ("model_1_commercial", "paid_pass"),
}

def resolve_event_discriminators(r) -> Tuple[Optional[str], Optional[str], Optional[float], Optional[float], Optional[str], str]:
    """
    Deterministically resolves (event_model, ticketing_type, performer_pct, venue_pct, verification_tier, clean_description)
    from database row without mutating or migrating the database.
    """
    keys = r.keys() if hasattr(r, "keys") else ()
    event_model = r["event_model"] if ("event_model" in keys and r["event_model"]) else None
    ticketing_type = r["ticketing_type"] if ("ticketing_type" in keys and r["ticketing_type"]) else None

    meta_data, clean_desc = extract_and_sanitize_event_metadata(r["description"])
    if not event_model:
        event_model = meta_data.get("event_model")
    if not ticketing_type:
        ticketing_type = meta_data.get("ticketing_type")
    performer_pct_meta = meta_data.get("performer_percentage")
    venue_pct_meta = meta_data.get("venue_percentage")
    verification_tier_meta = meta_data.get("verification_tier")

    # 2. Check canonical seed mapping for baseline events
    if not event_model and r["id"] in LEGACY_EVENT_DISCRIMINATORS:
        event_model, ticketing_type = LEGACY_EVENT_DISCRIMINATORS[r["id"]]

    return event_model, ticketing_type, performer_pct_meta, venue_pct_meta, verification_tier_meta, clean_desc

def _fmt_pct(val: float) -> str:
    return str(int(val)) if val.is_integer() else str(val)

def row_to_event(r) -> EventResponse:
    keys = set(r.keys()) if hasattr(r, "keys") else ()
    meta_data, clean_desc = extract_and_sanitize_event_metadata(r["description"])
    event_model, ticketing_type, perf_pct_meta, venue_pct_meta, verif_tier_meta, clean_desc = resolve_event_discriminators(r)

    linked_cause = None
    if r["cause_id"] and r["cause_name"]:
        linked_cause = EventLinkedCause(
            id=r["cause_id"],
            name=r["cause_name"],
            percentageContribution=r["cause_percentage"] or 0.0,
        )

    allocation_summary = None
    verification_tier = verif_tier_meta
    allocation_complete: Optional[bool] = None
    cause_pct_out: Optional[float] = None
    perf_pct_out: Optional[float] = None
    venue_pct_out: Optional[float] = None
    alloc_source_out: Optional[str] = None
    is_legacy_alloc_out: Optional[bool] = None

    if event_model == "model_1_commercial":
        cause_pct = float(r["cause_percentage"]) if r["cause_percentage"] is not None else None
        plat_pct_meta = float(meta_data.get("platform_percentage") or 0.0)
        res_pct_meta = float(meta_data.get("statutory_reserve_percentage") or 0.0)
        alloc_state = resolve_model_1_allocation_state(
            cause_pct=cause_pct,
            performer_pct=float(perf_pct_meta) if perf_pct_meta is not None else None,
            venue_pct=float(venue_pct_meta) if venue_pct_meta is not None else None,
            platform_pct=plat_pct_meta,
            statutory_reserve_pct=res_pct_meta,
        )
        cause_pct_out = alloc_state["cause_percentage"]
        perf_pct_out = alloc_state["performer_percentage"]
        venue_pct_out = alloc_state["venue_percentage"]
        allocation_complete = alloc_state["allocation_complete"]
        alloc_source_out = alloc_state["allocation_source"]
        is_legacy_alloc_out = alloc_state["is_legacy_allocation"]
        if allocation_complete:
            prefix = "Legacy Split · " if is_legacy_alloc_out else ""
            allocation_summary = (
                f"{prefix}Cause: {_fmt_pct(cause_pct_out)}% · "
                f"Performers Pool: {_fmt_pct(perf_pct_out)}% · "
                f"Venues Pool: {_fmt_pct(venue_pct_out)}%"
            )
        else:
            allocation_summary = alloc_state["summary_statement"]
    elif event_model == "model_2_open_talent":
        allocation_complete = True
        allocation_summary = "Free Community Talent Showcase · No Platform Fee"
    elif event_model == "model_3_cause_driven":
        allocation_complete = True
        cause_pct_out = 100.0
        allocation_summary = "100% Direct Community Cause Support · No Deductions"
        if not verification_tier:
            verification_tier = "verified_ngo_led" if r["cause_id"] else "individual_under_verification"
    else:
        # Unclassified legacy event: do not invent model or allocation shares
        allocation_complete = False
        if r["cause_id"] and r["cause_percentage"] is not None:
            cause_pct = float(r["cause_percentage"])
            cause_pct_out = cause_pct
            allocation_summary = (
                f"Cause: {_fmt_pct(cause_pct)}% (existing stored value) · "
                "Performer: Not configured · Venue: Not configured · "
                "Allocation: Incomplete — settlement breakdown unavailable"
            )
        else:
            allocation_summary = "Legacy Unclassified · Allocation not configured"

    return EventResponse(
        id=r["id"],
        title=r["title"],
        performer=EventPerformer(
            name=r["performer_name"],
            handle=r["performer_handle"],
            avatarUrl=r["performer_avatar_url"] or "",
            bio=r["performer_bio"] or "",
        ),
        artForm=r["art_form"],
        subGenre=r["sub_genre"],
        date=r["date"],
        time=r["time"],
        dateTimeISO=r["date_time_iso"],
        location=EventLocation(
            venueName=r["venue_name"],
            neighborhood=r["neighborhood"],
            city=r["city"],
            isIndoor=bool(r["is_indoor"]),
        ),
        seats=EventSeats(
            total=r["total_seats"],
            available=r["available_seats"],
            priceLabel=r["price_label"],
            status=r["seat_status"],
        ),
        imageUrl=r["image_url"],
        description=clean_desc,
        linkedCause=linked_cause,
        isDemonstration=bool(r["is_demonstration"]),
        featured=bool(r["featured"]),
        event_model=event_model,
        ticketing_type=ticketing_type,
        allocation_summary=allocation_summary,
        verification_tier=verification_tier,
        allocation_complete=allocation_complete,
        cause_percentage=cause_pct_out,
        performer_percentage=perf_pct_out,
        venue_percentage=venue_pct_out,
        revenue_base="net_distributable_revenue",
        allocation_source=alloc_source_out,
        is_legacy_allocation=is_legacy_alloc_out,
        attendance_mode=meta_data.get("attendance_mode"),
        seated_attendance=meta_data.get("seated_attendance"),
        standing_attendance=meta_data.get("standing_attendance"),
        mixed_capacity_limit=meta_data.get("mixed_capacity_limit"),
        organiser_id=r["organiser_id"] if ("organiser_id" in keys and r["organiser_id"]) else None,
        status=(
            meta_data.get("opportunity_status")
            if (
                (r["status"] if ("status" in keys and r["status"]) else "scheduled") == "scheduled"
                and meta_data.get("opportunity_status") in ("unpublished", "draft")
            )
            else (r["status"] if ("status" in keys and r["status"]) else "scheduled")
        ),
    )

@router.get("/events", response_model=List[EventResponse])
def get_events():
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM events ORDER BY created_at ASC;")
        rows = cursor.fetchall()
        return [row_to_event(r) for r in rows]

@router.get("/events/{event_id}", response_model=EventResponse)
def get_event(event_id: str):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM events WHERE id = ?;", (event_id,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Event not found")
        return row_to_event(row)

@router.post("/events", response_model=EventResponse, status_code=201)
def create_event(
    payload: EventCreate,
    current_user: dict = Depends(require_role(["organiser", "performer", "provider", "admin"])),
):
    # 1. Validate canonical matrix
    assert_valid_event_discriminators(payload.event_model, payload.ticketing_type)

    actor_role = current_user.get("session_role") or current_user.get("role")
    if actor_role == "provider" and payload.event_model != "model_2_open_talent":
        raise HTTPException(
            status_code=403,
            detail="Forbidden: Venue providers may only publish Model 2 Open Talent opportunities."
        )

    # 2. Model-specific validations
    if payload.event_model == "model_1_commercial":
        if payload.ticketing_type != "paid_pass":
            raise HTTPException(status_code=400, detail="Model 1 requires 'paid_pass' ticketing type.")
        c_pct = payload.cause_percentage if payload.cause_percentage is not None else DEFAULT_CAUSE_PCT
        p_pct = payload.performer_percentage if payload.performer_percentage is not None else DEFAULT_PERFORMER_PCT
        v_pct = payload.venue_percentage if payload.venue_percentage is not None else DEFAULT_VENUE_PCT
        is_valid_alloc, alloc_err = validate_model_1_percentages(c_pct, p_pct, v_pct, 0.0)
        if not is_valid_alloc:
            raise HTTPException(status_code=400, detail=alloc_err)
    elif payload.event_model == "model_2_open_talent":
        if payload.ticketing_type not in ("free_rsvp", "open_walkin"):
            raise HTTPException(status_code=400, detail="Model 2 Open Talent supports only 'free_rsvp' or 'open_walkin'.")
        c_pct = 0.0
        p_pct = None
        v_pct = None
    elif payload.event_model == "model_3_cause_driven":
        if not payload.cause_id and not payload.beneficiary_name:
            raise HTTPException(status_code=400, detail="Model 3 Community Performance must identify a campaign or beneficiary.")
        c_pct = 100.0
        p_pct = 0.0
        v_pct = 0.0
    else:
        c_pct = payload.cause_percentage
        p_pct = payload.performer_percentage
        v_pct = payload.venue_percentage

    # 3. Determine price label
    if payload.event_model == "model_2_open_talent":
        price_label = "Free entry / RSVP required" if payload.ticketing_type == "free_rsvp" else "Open Walk-in · Free Access"
    elif payload.event_model == "model_3_cause_driven":
        price_label = payload.price_label or ("Free entry · Voluntary donations" if payload.ticketing_type != "paid_pass" else "₹250 Community Pass")
    else:
        price_label = payload.price_label or f"₹{int(payload.ticket_price or 450)}"

    event_id = f"evt-{int(time.time() * 1000)}"

    with get_db() as conn:
        cursor = conn.cursor()

        if payload.cause_id:
            cursor.execute("SELECT id, title, status FROM causes WHERE id = ?;", (payload.cause_id,))
            c_row = cursor.fetchone()
            if c_row and c_row["status"] != "active":
                raise HTTPException(
                    status_code=400,
                    detail=f"Cannot link campaign '{c_row['title']}' to an event: campaign is {c_row['status']}."
                )

        if payload.venue_id:
            cursor.execute("SELECT id, name, provider_id, is_published, status FROM stage_venues WHERE id = ?;", (payload.venue_id,))
            v_chk = cursor.fetchone()
            if v_chk:
                v_keys = set(v_chk.keys()) if hasattr(v_chk, "keys") else ()
                v_provider_id = v_chk["provider_id"] if "provider_id" in v_keys else None
                if actor_role == "provider" and v_provider_id and v_provider_id != current_user.get("id"):
                    raise HTTPException(
                        status_code=403,
                        detail="Forbidden: You can only publish Open Talent opportunities for venues you own."
                    )
                is_pub = v_chk["is_published"] if "is_published" in v_keys else 1
                v_stat = v_chk["status"] if "status" in v_keys else "published"
                if is_pub == 0 or v_stat == "unpublished":
                    raise HTTPException(
                        status_code=400,
                        detail=f"Cannot schedule event: Venue '{v_chk['name']}' is currently unpublished and not accepting new events."
                    )

        cursor.execute("PRAGMA table_info(events);")
        ev_cols = [c["name"] for c in cursor.fetchall()]
        has_disc = "event_model" in ev_cols and "ticketing_type" in ev_cols

        performer_name = payload.performer_name or current_user.get("name", "STAGE Ensemble")
        performer_handle = payload.performer_handle or f"@{performer_name.lower().replace(' ', '.')}"
        performer_id = payload.performer_id or current_user.get("id", "perf-stage")
        venue_id = payload.venue_id or "venue-01"
        venue_name = payload.venue_name or "The Vault Amphitheater"
        image_url = payload.image_url or "https://images.unsplash.com/photo-1511192336575-5a79af67a629?w=900&auto=format&fit=crop&q=85"

        meta_dict = {
            "event_model": payload.event_model,
            "ticketing_type": payload.ticketing_type,
            "performer_percentage": p_pct,
            "venue_percentage": v_pct,
            "platform_percentage": 0.0 if payload.event_model == "model_1_commercial" else None,
            "statutory_reserve_percentage": 0.0 if payload.event_model == "model_1_commercial" else None,
            "verification_tier": getattr(payload, "verification_tier", None),
        }
        if payload.attendance_mode is not None:
            meta_dict["attendance_mode"] = payload.attendance_mode
        if payload.seated_attendance is not None:
            meta_dict["seated_attendance"] = payload.seated_attendance
        if payload.standing_attendance is not None:
            meta_dict["standing_attendance"] = payload.standing_attendance
        if payload.mixed_capacity_limit is not None:
            meta_dict["mixed_capacity_limit"] = payload.mixed_capacity_limit
        persisted_description = embed_event_metadata(payload.description, meta_dict)

        cursor.execute("PRAGMA table_info(events);")
        events_cols = {col["name"] for col in cursor.fetchall()}
        has_org_col = "organiser_id" in events_cols

        # Verify user exists in users table before setting foreign key
        user_id = current_user.get("id")
        organiser_id = None
        if user_id and current_user.get("role") in ("organiser", "provider", "admin"):
            cursor.execute("SELECT id FROM users WHERE id = ?;", (user_id,))
            if cursor.fetchone():
                organiser_id = user_id

        if has_disc:
            if has_org_col:
                cursor.execute("""
                INSERT INTO events (
                    id, title, performer_id, performer_name, performer_handle,
                    performer_avatar_url, performer_bio, art_form, sub_genre,
                    date, time, date_time_iso, venue_id, venue_name,
                    neighborhood, city, is_indoor, total_seats, available_seats,
                    price_label, seat_status, image_url, description,
                    cause_id, cause_name, cause_percentage, featured, is_demonstration,
                    event_model, ticketing_type, organiser_id, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'available', ?, ?, ?, ?, ?, 0, 1, ?, ?, ?, 'scheduled');
                """, (
                    event_id, payload.title, performer_id, performer_name, performer_handle,
                    "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=160",
                    "STAGE Verified Performing Artist",
                    payload.art_form, payload.sub_genre or "Classical", payload.date, payload.time,
                    f"{payload.date}T{payload.time}:00", venue_id, venue_name,
                    "Waterfront Arts", payload.city, 1, payload.total_seats, payload.total_seats,
                    price_label, image_url, persisted_description,
                    payload.cause_id, payload.cause_name, c_pct,
                    payload.event_model, payload.ticketing_type,
                    organiser_id,
                ))
            else:
                cursor.execute("""
                INSERT INTO events (
                    id, title, performer_id, performer_name, performer_handle,
                    performer_avatar_url, performer_bio, art_form, sub_genre,
                    date, time, date_time_iso, venue_id, venue_name,
                    neighborhood, city, is_indoor, total_seats, available_seats,
                    price_label, seat_status, image_url, description,
                    cause_id, cause_name, cause_percentage, featured, is_demonstration,
                    event_model, ticketing_type
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'available', ?, ?, ?, ?, ?, 0, 1, ?, ?);
                """, (
                    event_id, payload.title, performer_id, performer_name, performer_handle,
                    "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=160",
                    "STAGE Verified Performing Artist",
                    payload.art_form, payload.sub_genre or "Classical", payload.date, payload.time,
                    f"{payload.date}T{payload.time}:00", venue_id, venue_name,
                    "Waterfront Arts", payload.city, 1, payload.total_seats, payload.total_seats,
                    price_label, image_url, persisted_description,
                    payload.cause_id, payload.cause_name, c_pct,
                    payload.event_model, payload.ticketing_type,
                ))
        else:
            if has_org_col:
                cursor.execute("""
                INSERT INTO events (
                    id, title, performer_id, performer_name, performer_handle,
                    performer_avatar_url, performer_bio, art_form, sub_genre,
                    date, time, date_time_iso, venue_id, venue_name,
                    neighborhood, city, is_indoor, total_seats, available_seats,
                    price_label, seat_status, image_url, description,
                    cause_id, cause_name, cause_percentage, featured, is_demonstration,
                    organiser_id, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'available', ?, ?, ?, ?, ?, 0, 1, ?, 'scheduled');
                """, (
                    event_id, payload.title, performer_id, performer_name, performer_handle,
                    "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=160",
                    "STAGE Verified Performing Artist",
                    payload.art_form, payload.sub_genre or "Classical", payload.date, payload.time,
                    f"{payload.date}T{payload.time}:00", venue_id, venue_name,
                    "Waterfront Arts", payload.city, 1, payload.total_seats, payload.total_seats,
                    price_label, image_url, persisted_description,
                    payload.cause_id, payload.cause_name, c_pct,
                    organiser_id,
                ))
            else:
                cursor.execute("""
                INSERT INTO events (
                    id, title, performer_id, performer_name, performer_handle,
                    performer_avatar_url, performer_bio, art_form, sub_genre,
                    date, time, date_time_iso, venue_id, venue_name,
                    neighborhood, city, is_indoor, total_seats, available_seats,
                    price_label, seat_status, image_url, description,
                    cause_id, cause_name, cause_percentage, featured, is_demonstration
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'available', ?, ?, ?, ?, ?, 0, 1);
                """, (
                    event_id, payload.title, performer_id, performer_name, performer_handle,
                    "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=160",
                    "STAGE Verified Performing Artist",
                    payload.art_form, payload.sub_genre or "Classical", payload.date, payload.time,
                    f"{payload.date}T{payload.time}:00", venue_id, venue_name,
                    "Waterfront Arts", payload.city, 1, payload.total_seats, payload.total_seats,
                    price_label, image_url, persisted_description,
                    payload.cause_id, payload.cause_name, c_pct,
                ))

        # Record transactional outbox event
        record_outbox_event(
            conn=conn,
            event_type="event.created",
            aggregate_type="event",
            aggregate_id=event_id,
            payload={
                "id": event_id,
                "title": payload.title,
                "performer_id": performer_id,
                "performer_name": performer_name,
                "venue_id": venue_id,
                "venue_name": venue_name,
                "event_model": payload.event_model,
                "ticketing_type": payload.ticketing_type,
                "organiser_id": organiser_id,
                "date": payload.date,
                "time": payload.time,
                "total_seats": payload.total_seats,
                "price_label": price_label,
            },
        )

        cursor.execute("SELECT * FROM events WHERE id = ?;", (event_id,))
        row = cursor.fetchone()
        return row_to_event(row)

@router.put("/events/{event_id}", response_model=EventResponse)
def update_event(
    event_id: str,
    payload: EventUpdate,
    authorization: Optional[str] = Header(None),
):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Authentication required. Please provide a valid Bearer token."
        )
    token = authorization.split("Bearer ", 1)[1].strip()
    user = get_user_by_token(token)
    if not user:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session token."
        )

    actor_id = user["id"]
    actor_name = user["name"]
    actor_role = user.get("session_role") or user["role"]
    if actor_role not in ("organiser", "provider", "admin"):
        raise HTTPException(
            status_code=403,
            detail=f"Forbidden: Role '{actor_role}' is not authorized to edit showcases."
        )

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM events WHERE id = ?;", (event_id,))
        existing_row = cursor.fetchone()
        if not existing_row:
            raise HTTPException(status_code=404, detail=f"Event '{event_id}' not found.")

        existing_keys = set(existing_row.keys())
        event_owner_id = existing_row["organiser_id"] if "organiser_id" in existing_keys else None
        if not event_owner_id and "organizer_id" in existing_keys:
            event_owner_id = existing_row["organizer_id"]

        ev_model_existing, _, perf_pct_existing, venue_pct_existing, _, _ = resolve_event_discriminators(existing_row)

        # Strict Server-Side Ownership Verification: ID-based only, strictly no display-name or cause-name matching
        if actor_role == "provider":
            if ev_model_existing != "model_2_open_talent":
                raise HTTPException(
                    status_code=403,
                    detail="Forbidden: Venue providers may only manage Model 2 Open Talent opportunities."
                )
            owns_via_venue = False
            if existing_row["venue_id"]:
                cursor.execute("SELECT provider_id FROM stage_venues WHERE id = ?;", (existing_row["venue_id"],))
                v_row = cursor.fetchone()
                if v_row and v_row["provider_id"] == actor_id:
                    owns_via_venue = True
            if event_owner_id != actor_id and not owns_via_venue:
                raise HTTPException(
                    status_code=403,
                    detail="Forbidden: You do not have ownership rights to edit this Open Talent opportunity."
                )
        elif actor_role != "admin":
            if event_owner_id and event_owner_id != actor_id:
                raise HTTPException(
                    status_code=403,
                    detail="Forbidden: You do not have ownership rights to edit this showcase."
                )
            if not event_owner_id:
                raise HTTPException(
                    status_code=403,
                    detail="Forbidden: Unassigned legacy events can only be modified by an authorized administrator."
                )

        changed_fields = []
        previous_values = {}
        new_values = {}

        existing_meta, existing_clean_desc = extract_and_sanitize_event_metadata(existing_row["description"])
        existing_keys = set(existing_row.keys())

        # Enforce financial allocation integrity if modified (Model 1)
        effective_cause = payload.cause_percentage if payload.cause_percentage is not None else existing_row["cause_percentage"]
        effective_perf = payload.performer_percentage if payload.performer_percentage is not None else perf_pct_existing
        effective_venue = payload.venue_percentage if payload.venue_percentage is not None else venue_pct_existing

        alloc_updated = (
            payload.cause_percentage is not None
            or payload.performer_percentage is not None
            or payload.venue_percentage is not None
        )
        if alloc_updated and (ev_model_existing == "model_1_commercial" or (effective_cause is not None and effective_cause > 0)):
            if effective_cause is None or effective_perf is None or effective_venue is None:
                raise HTTPException(
                    status_code=400,
                    detail="Partial Model 1 allocation update rejected: Cause, Performer, and Venue percentages must all be provided.",
                )
            is_valid_alloc, alloc_err = validate_model_1_percentages(
                float(effective_cause),
                float(effective_perf),
                float(effective_venue),
                0.0,
            )
            if not is_valid_alloc:
                raise HTTPException(status_code=400, detail=alloc_err)

        field_mappings = [
            ("title", payload.title),
            ("art_form", payload.art_form),
            ("sub_genre", payload.sub_genre),
            ("date", payload.date),
            ("time", payload.time),
            ("venue_id", payload.venue_id),
            ("venue_name", payload.venue_name),
            ("city", payload.city),
            ("total_seats", payload.total_seats),
            ("price_label", payload.price_label),
            ("image_url", payload.image_url),
            ("cause_percentage", payload.cause_percentage),
        ]

        update_clauses = []
        update_params = []

        for col_name, val in field_mappings:
            if val is not None:
                old_val = existing_row[col_name] if col_name in existing_keys else None
                if str(old_val) != str(val):
                    changed_fields.append(col_name)
                    previous_values[col_name] = old_val
                    new_values[col_name] = val
                    if col_name in existing_keys:
                        update_clauses.append(f"{col_name} = ?")
                        update_params.append(val)

        # Handle description and STAGE_MODEL metadata updates (performer_percentage / venue_percentage)
        desc_changed = payload.description is not None and payload.description != existing_clean_desc
        perf_pct_changed = payload.performer_percentage is not None and payload.performer_percentage != perf_pct_existing
        venue_pct_changed = payload.venue_percentage is not None and payload.venue_percentage != venue_pct_existing

        if desc_changed:
            changed_fields.append("description")
            previous_values["description"] = existing_clean_desc
            new_values["description"] = payload.description
        if perf_pct_changed:
            changed_fields.append("performer_percentage")
            previous_values["performer_percentage"] = perf_pct_existing
            new_values["performer_percentage"] = payload.performer_percentage
        if venue_pct_changed:
            changed_fields.append("venue_percentage")
            previous_values["venue_percentage"] = venue_pct_existing
            new_values["venue_percentage"] = payload.venue_percentage

        att_mode_changed = payload.attendance_mode is not None and payload.attendance_mode != existing_meta.get("attendance_mode")
        opp_status_changed = payload.status is not None
        if opp_status_changed:
            changed_fields.append("status")
            previous_values["status"] = existing_meta.get("opportunity_status") or existing_row["status"]
            new_values["status"] = payload.status
            db_status_target = "completed" if payload.status == "closed" else "scheduled"
            if "status" in existing_keys and existing_row["status"] != db_status_target:
                update_clauses.append("status = ?")
                update_params.append(db_status_target)
        if (
            desc_changed
            or perf_pct_changed
            or venue_pct_changed
            or att_mode_changed
            or opp_status_changed
            or payload.seated_attendance is not None
            or payload.standing_attendance is not None
            or payload.mixed_capacity_limit is not None
        ):
            updated_meta = dict(existing_meta)
            if ev_model_existing:
                updated_meta.setdefault("event_model", ev_model_existing)
            if payload.status in ("unpublished", "draft", "closed"):
                updated_meta["opportunity_status"] = payload.status
            elif payload.status == "scheduled":
                updated_meta["opportunity_status"] = "published"
            if payload.performer_percentage is not None:
                updated_meta["performer_percentage"] = payload.performer_percentage
            if payload.venue_percentage is not None:
                updated_meta["venue_percentage"] = payload.venue_percentage
            if payload.attendance_mode is not None:
                updated_meta["attendance_mode"] = payload.attendance_mode
            if payload.seated_attendance is not None:
                updated_meta["seated_attendance"] = payload.seated_attendance
            if payload.standing_attendance is not None:
                updated_meta["standing_attendance"] = payload.standing_attendance
            if payload.mixed_capacity_limit is not None:
                updated_meta["mixed_capacity_limit"] = payload.mixed_capacity_limit
            target_clean_desc = payload.description if payload.description is not None else existing_clean_desc
            new_persisted_desc = embed_event_metadata(target_clean_desc, updated_meta)
            update_clauses.append("description = ?")
            update_params.append(new_persisted_desc)

        if "date" in changed_fields or "time" in changed_fields:
            new_date = payload.date or existing_row["date"]
            new_time = payload.time or existing_row["time"]
            new_iso = f"{new_date}T{new_time}:00"
            if "date_time_iso" in existing_keys:
                update_clauses.append("date_time_iso = ?")
                update_params.append(new_iso)

        if update_clauses:
            update_params.append(event_id)
            cursor.execute(f"UPDATE events SET {', '.join(update_clauses)} WHERE id = ?;", tuple(update_params))

        # Record auditable modification and generate stakeholder notifications
        if changed_fields:
            record_event_modification(
                conn=conn,
                event_id=event_id,
                actor_id=actor_id,
                actor_name=actor_name,
                actor_role=actor_role,
                changed_fields=changed_fields,
                previous_values=previous_values,
                new_values=new_values,
                reason=payload.reason,
            )

        cursor.execute("SELECT * FROM events WHERE id = ?;", (event_id,))
        updated_row = cursor.fetchone()
        return row_to_event(updated_row)

@router.post("/events/{event_id}/apply-standard-allocation", response_model=EventResponse)
def apply_standard_model1_allocation(
    event_id: str,
    current_user: Dict[str, Any] = Depends(require_role(["organiser", "admin"])),
):
    """Explicitly apply standard Model 1 (70/15/15) allocation to an unpublished incomplete legacy event with zero financial activity."""
    actor_id = current_user["id"]
    actor_name = current_user.get("name") or "Organiser"
    actor_role = current_user.get("session_role") or current_user.get("role")

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM events WHERE id = ?;", (event_id,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Event '{event_id}' not found.")

        keys = set(row.keys())
        owner_id = row["organiser_id"] if "organiser_id" in keys else None
        if actor_role != "admin" and (not owner_id or owner_id != actor_id):
            raise HTTPException(status_code=403, detail="Forbidden: You do not own this event.")

        ev_model, _, perf_pct, venue_pct, _, _ = resolve_event_discriminators(row)
        if ev_model != "model_1_commercial":
            raise HTTPException(status_code=400, detail="Only Model 1 events can apply the standard 70/15/15 allocation.")

        existing_meta, clean_desc = extract_and_sanitize_event_metadata(row["description"])
        is_unpublished = (
            row["status"] in ("unpublished", "draft")
            or existing_meta.get("opportunity_status") in ("unpublished", "draft")
        )
        if not is_unpublished:
            raise HTTPException(
                status_code=400,
                detail="Only unpublished events can apply the standard 70/15/15 rule via this action.",
            )

        alloc_state = resolve_model_1_allocation_state(row["cause_percentage"], perf_pct, venue_pct)
        if alloc_state["allocation_complete"]:
            raise HTTPException(
                status_code=400,
                detail="Event already has a complete allocation; existing valid or legacy allocations cannot be silently overwritten.",
            )

        b_cnt = cursor.execute("SELECT COUNT(*) FROM bookings WHERE event_id = ?;", (event_id,)).fetchone()[0]
        c_cnt = cursor.execute("SELECT COUNT(*) FROM contributions WHERE event_id = ?;", (event_id,)).fetchone()[0]
        s_cnt = cursor.execute("SELECT COUNT(*) FROM financial_settlements WHERE event_id = ?;", (event_id,)).fetchone()[0]
        if b_cnt > 0 or c_cnt > 0 or s_cnt > 0:
            raise HTTPException(
                status_code=400,
                detail="Cannot modify allocation: event has existing bookings, payments, or settlements.",
            )

        prev_vals = {
            "cause_percentage": row["cause_percentage"],
            "performer_percentage": perf_pct,
            "venue_percentage": venue_pct,
        }
        new_vals = {
            "cause_percentage": DEFAULT_CAUSE_PCT,
            "performer_percentage": DEFAULT_PERFORMER_PCT,
            "venue_percentage": DEFAULT_VENUE_PCT,
            "platform_percentage": 0.0,
            "statutory_reserve_percentage": 0.0,
        }

        updated_meta = dict(existing_meta)
        updated_meta.update({
            "event_model": "model_1_commercial",
            "performer_percentage": DEFAULT_PERFORMER_PCT,
            "venue_percentage": DEFAULT_VENUE_PCT,
            "platform_percentage": 0.0,
            "statutory_reserve_percentage": 0.0,
        })
        new_desc = embed_event_metadata(clean_desc, updated_meta)
        cursor.execute(
            "UPDATE events SET cause_percentage = ?, description = ? WHERE id = ?;",
            (DEFAULT_CAUSE_PCT, new_desc, event_id),
        )

        record_event_modification(
            conn=conn,
            event_id=event_id,
            actor_id=actor_id,
            actor_name=actor_name,
            actor_role=actor_role,
            changed_fields=["cause_percentage", "performer_percentage", "venue_percentage"],
            previous_values=prev_vals,
            new_values=new_vals,
            reason="Explicitly applied standard Model 1 70/15/15 allocation rule",
        )
        cursor.execute("SELECT * FROM events WHERE id = ?;", (event_id,))
        return row_to_event(cursor.fetchone())


@router.get("/events/{event_id}/history", response_model=List[EventChangeHistoryResponse])
def get_event_history(event_id: str):
    with get_db() as conn:
        records = get_event_change_history(conn, event_id)
        return [
            EventChangeHistoryResponse(
                id=r["id"],
                eventId=r["event_id"],
                actorId=r["actor_id"],
                actorName=r["actor_name"],
                actorRole=r["actor_role"],
                changeType=r["change_type"],
                changedFields=r["changed_fields"],
                previousValues=r["previous_values"],
                newValues=r["new_values"],
                reason=r["reason"],
                createdAt=r["created_at"],
            )
            for r in records
        ]

def row_to_booking(r) -> BookingResponse:
    keys = set(r.keys()) if hasattr(r, "keys") else set()
    return BookingResponse(
        id=r["id"],
        bookingCode=r["booking_code"],
        eventId=r["event_id"],
        eventTitle=r["event_title"],
        eventArtForm=r["event_art_form"],
        eventDate=r["event_date"],
        eventTime=r["event_time"],
        venueName=r["venue_name"],
        city=r["city"],
        ticketCount=r["ticket_count"],
        totalPaid=r["total_paid"],
        currency=r["currency"] or "₹",
        attendeeName=r["attendee_name"],
        attendeeEmail=r["attendee_email"],
        userId=r["user_id"] if "user_id" in keys else None,
        linkedCauseName=r["linked_cause_name"],
        causeContributionAmount=r["cause_contribution_amount"] or 0.0,
        bookedAt=r["booked_at"],
        qrCodePlaceholder=r["qr_code_placeholder"],
        status=r["status"],
        isSimulated=bool(r["is_simulated"]),
        cancelledAt=r["cancelled_at"] if "cancelled_at" in keys else None,
        cancellationReason=r["cancellation_reason"] if "cancellation_reason" in keys else None,
        refundStatus=r["refund_status"] if "refund_status" in keys else "none",
        refundAmount=float(r["refund_amount"]) if "refund_amount" in keys and r["refund_amount"] is not None else 0.0,
    )

@router.get("/bookings", response_model=List[BookingResponse])
def get_bookings(
    event_id: Optional[str] = None,
    attendee_email: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    actor_id = current_user["id"]
    actor_email = current_user.get("email", "").strip().lower()
    actor_role = current_user.get("session_role") or current_user.get("role")

    with get_db() as conn:
        cursor = conn.cursor()

        # 1. Admin: Full platform visibility with optional filters
        if actor_role == "admin":
            query = "SELECT * FROM bookings"
            params = []
            conditions = []
            if event_id:
                conditions.append("event_id = ?")
                params.append(event_id)
            if attendee_email:
                conditions.append("LOWER(attendee_email) = LOWER(?)")
                params.append(attendee_email.strip())
            if conditions:
                query += " WHERE " + " AND ".join(conditions)
            query += " ORDER BY booked_at DESC;"
            cursor.execute(query, params)
            rows = cursor.fetchall()

        # 2. Audience: Strictly scoped to own bookings (IDOR prevention)
        elif actor_role == "audience":
            query = "SELECT * FROM bookings WHERE (user_id = ? OR LOWER(attendee_email) = ?)"
            params = [actor_id, actor_email]
            if event_id:
                query += " AND event_id = ?"
                params.append(event_id)
            query += " ORDER BY booked_at DESC;"
            cursor.execute(query, params)
            rows = cursor.fetchall()

        # 3. Organiser: Only allowed for showcases they are authorized to manage
        elif actor_role == "organiser":
            if event_id:
                cursor.execute("SELECT organiser_id FROM events WHERE id = ?;", (event_id,))
                ev_row = cursor.fetchone()
                if not ev_row:
                    raise HTTPException(status_code=404, detail=f"Event '{event_id}' not found.")
                ev_owner = ev_row["organiser_id"] if "organiser_id" in ev_row.keys() else None
                if not ev_owner or ev_owner != actor_id:
                    raise HTTPException(
                        status_code=403,
                        detail="Forbidden: You can only view bookings for showcases you organize."
                    )
                cursor.execute(
                    "SELECT * FROM bookings WHERE event_id = ? ORDER BY booked_at DESC;",
                    (event_id,)
                )
                rows = cursor.fetchall()
            else:
                cursor.execute("""
                SELECT b.* FROM bookings b
                JOIN events e ON b.event_id = e.id
                WHERE e.organiser_id = ?
                ORDER BY b.booked_at DESC;
                """, (actor_id,))
                rows = cursor.fetchall()

        # 4. Other roles (performers, providers): blocked from unrestricted audience booking access
        else:
            raise HTTPException(
                status_code=403,
                detail=f"Forbidden: Role '{actor_role}' is not authorized to access audience booking records."
            )

        return [row_to_booking(r) for r in rows]

@router.post("/bookings", response_model=BookingResponse, status_code=201)
def create_booking(
    payload: BookingCreate,
    current_user: dict = Depends(require_role(["audience"])),
):
    normalized_email = payload.attendeeEmail.strip().lower()
    with get_db() as conn:
        if not conn.in_transaction:
            conn.execute("BEGIN IMMEDIATE;")
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM events WHERE id = ?;", (payload.eventId,))
        event = cursor.fetchone()
        if not event:
            raise HTTPException(status_code=404, detail="Event not found")
        if event["status"] == "cancelled":
            raise HTTPException(
                status_code=400,
                detail="Booking unavailable: this event has been cancelled by the organiser."
            )

        # Resolve event discriminators deterministically
        ev_model, tick_type, perf_pct_meta, venue_pct_meta, _, _ = resolve_event_discriminators(event)

        # Determine if this is a free RSVP / open walk-in
        is_free_booking = (
            ev_model == "model_2_open_talent"
            or (ev_model == "model_3_cause_driven" and tick_type in ("free_rsvp", "open_walkin"))
            or tick_type in ("free_rsvp", "open_walkin")
            or "free" in str(event["price_label"]).lower()
            or "open" in str(event["price_label"]).lower()
        )
        booking_type = "free_rsvp" if is_free_booking else "paid_pass"

        # Model 2 duplicate RSVP protection: one active RSVP per attendee email per Model 2 event
        if ev_model == "model_2_open_talent":
            cursor.execute("""
            SELECT id, booking_code FROM bookings
            WHERE event_id = ? AND LOWER(TRIM(attendee_email)) = ? AND status != 'cancelled'
            LIMIT 1;
            """, (payload.eventId, normalized_email))
            existing_rsvp = cursor.fetchone()
            if existing_rsvp:
                raise HTTPException(
                    status_code=409,
                    detail=f"Duplicate RSVP blocked: an active RSVP ({existing_rsvp['booking_code']}) already exists for {normalized_email} on this event.",
                )

        # Gate paid bookings BEFORE any persistent write: require complete, valid Model 1 allocation
        if not is_free_booking:
            c_pct = event["cause_percentage"]
            if ev_model != "model_1_commercial" or c_pct is None or perf_pct_meta is None or venue_pct_meta is None:
                raise HTTPException(
                    status_code=400,
                    detail="Paid booking unavailable: this event's financial allocation is incomplete. The organiser must configure and validate the full allocation before ticket sales can proceed.",
                )
            c_f, p_f, v_f = float(c_pct), float(perf_pct_meta), float(venue_pct_meta)
            if round(c_f + p_f + v_f, 2) != 100.0 or c_f <= p_f or c_f <= v_f:
                raise HTTPException(
                    status_code=400,
                    detail="Paid booking unavailable: this event's financial allocation is invalid. Allocations must total 100% with the cause receiving the largest individual share.",
                )

        available_seats = event["available_seats"]
        if available_seats < payload.ticketCount:
            raise HTTPException(
                status_code=400,
                detail=f"Not enough seats available ({available_seats} remaining)"
            )

        # Validate dynamic attendee list if provided
        if payload.attendees is not None:
            if len(payload.attendees) != payload.ticketCount:
                raise HTTPException(
                    status_code=400,
                    detail=f"Attendee count ({len(payload.attendees)}) must match selected pass quantity ({payload.ticketCount}).",
                )
            for idx, att in enumerate(payload.attendees, start=1):
                if not att.fullName.strip():
                    raise HTTPException(
                        status_code=400,
                        detail=f"Attendee {idx} full name is required.",
                    )

        if is_free_booking:
            ticket_price = 0
            total_paid = 0.0
            cause_contrib = 0.0
            payment_status_out = "not_required"
            payment_method_out = None
            transaction_ref_out = None
        else:
            # Deterministic price parsing from price_label for Model 1 paid passes
            match = re.search(r"\d[\d,]*", event["price_label"])
            ticket_price = int(match.group(0).replace(",", "")) if match else 450
            total_paid = float(ticket_price * payload.ticketCount)

            # Duplicate payment submission protection via idempotencyKey
            if payload.idempotencyKey:
                cursor.execute(
                    "SELECT event_id FROM event_outbox WHERE aggregate_type = 'payment_idempotency' AND aggregate_id = ? LIMIT 1;",
                    (payload.idempotencyKey,),
                )
                if cursor.fetchone():
                    raise HTTPException(
                        status_code=409,
                        detail="Duplicate payment submission blocked: this transaction has already been processed.",
                    )

            # Validate payment amount against server-calculated amount
            if payload.paymentAmount is not None and round(float(payload.paymentAmount), 2) != round(total_paid, 2):
                raise HTTPException(
                    status_code=400,
                    detail=f"Payment amount mismatch: expected ₹{total_paid:.2f}, got ₹{payload.paymentAmount:.2f}.",
                )

            # Enforce payment method & confirmed outcome when payment workflow fields are supplied
            if payload.paymentStatus is not None or payload.paymentMethod is not None or payload.simulatedOutcome is not None:
                if not payload.paymentMethod:
                    raise HTTPException(
                        status_code=400,
                        detail="Payment method selection is required for paid bookings.",
                    )
                if payload.paymentStatus in ("pending", "processing") and payload.simulatedOutcome is None:
                    raise HTTPException(
                        status_code=400,
                        detail="Payment confirmation is required before digital passes can be issued.",
                    )
                outcome = payload.simulatedOutcome or payload.paymentStatus or "successful"
                if outcome == "failed":
                    raise HTTPException(
                        status_code=402,
                        detail="Simulated payment failed. No pass was issued and no financial settlement was recorded.",
                    )
                if outcome == "cancelled":
                    raise HTTPException(
                        status_code=400,
                        detail="Simulated payment was cancelled. No pass was issued.",
                    )

            payment_status_out = "successful"
            payment_method_out = payload.paymentMethod or "simulated_direct"
            transaction_ref_out = f"SIM-TXN-{int(time.time() * 1000)}-{secrets.token_hex(3).upper()}"

            cause_contrib = 0.0
            if event["cause_id"] and event["cause_percentage"]:
                cause_contrib = round(total_paid * (event["cause_percentage"] / 100.0), 2)

        uid_suffix = secrets.token_hex(3)
        booking_id = f"book-{int(time.time() * 1000)}-{uid_suffix}"
        city_prefix = (event["city"][:3] if event["city"] else "STG").upper()
        booking_code = f"STG-{random.randint(1000, 9999)}-{city_prefix}"
        booked_at = datetime.utcnow().isoformat()
        qr_code = f"STG-PASS-{int(time.time())}-{uid_suffix}"

        # 1. Insert booking
        cursor.execute("PRAGMA table_info(bookings);")
        b_cols = {col["name"] for col in cursor.fetchall()}
        has_uid = "user_id" in b_cols

        booking_user_id = None
        raw_uid = current_user.get("id")
        if raw_uid:
            cursor.execute("SELECT id FROM users WHERE id = ?;", (raw_uid,))
            if cursor.fetchone():
                booking_user_id = raw_uid

        if has_uid:
            cursor.execute("""
            INSERT INTO bookings (
                id, booking_code, event_id, event_title, event_art_form,
                event_date, event_time, venue_name, city, ticket_count,
                total_paid, currency, attendee_name, attendee_email,
                linked_cause_name, cause_contribution_amount, booked_at,
                qr_code_placeholder, status, is_simulated, user_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '₹', ?, ?, ?, ?, ?, ?, 'confirmed', 1, ?);
            """, (
                booking_id,
                booking_code,
                event["id"],
                event["title"],
                event["art_form"],
                event["date"],
                event["time"],
                event["venue_name"],
                event["city"],
                payload.ticketCount,
                total_paid,
                payload.attendeeName,
                payload.attendeeEmail,
                event["cause_name"],
                cause_contrib,
                booked_at,
                qr_code,
                booking_user_id,
            ))
        else:
            cursor.execute("""
            INSERT INTO bookings (
                id, booking_code, event_id, event_title, event_art_form,
                event_date, event_time, venue_name, city, ticket_count,
                total_paid, currency, attendee_name, attendee_email,
                linked_cause_name, cause_contribution_amount, booked_at,
                qr_code_placeholder, status, is_simulated
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '₹', ?, ?, ?, ?, ?, ?, 'confirmed', 1);
            """, (
                booking_id,
                booking_code,
                event["id"],
                event["title"],
                event["art_form"],
                event["date"],
                event["time"],
                event["venue_name"],
                event["city"],
                payload.ticketCount,
                total_paid,
                payload.attendeeName,
                payload.attendeeEmail,
                event["cause_name"],
                cause_contrib,
                booked_at,
                qr_code,
            ))

        # 2. Decrement available seats in event
        new_avail = available_seats - payload.ticketCount
        new_status = "sold_out" if new_avail == 0 else "limited" if new_avail <= 5 else event["seat_status"]
        cursor.execute("""
        UPDATE events
        SET available_seats = ?, seat_status = ?
        WHERE id = ?;
        """, (new_avail, new_status, event["id"]))

        # 3. If linked cause, increment cause pool and add to contributions ledger
        if event["cause_id"] and cause_contrib > 0:
            cursor.execute("""
            UPDATE causes
            SET current_amount = current_amount + ?
            WHERE id = ?;
            """, (cause_contrib, event["cause_id"]))

            led_id = f"led-{int(time.time() * 1000)}-{uid_suffix}"
            cursor.execute("""
            INSERT INTO contributions (
                id, cause_id, cause_title, event_id, event_title,
                performer_name, venue_name, booking_id, date, tickets_sold,
                gross_proceeds, pledged_percentage, impact_amount, currency, is_simulated
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '₹', 1);
            """, (
                led_id,
                event["cause_id"],
                event["cause_name"] or "Social Impact Initiative",
                event["id"],
                event["title"],
                event["performer_name"],
                event["venue_name"],
                booking_id,
                datetime.utcnow().strftime("%Y-%m-%d"),
                payload.ticketCount,
                total_paid,
                event["cause_percentage"],
                cause_contrib,
            ))

            # Only create deterministic financial settlement record when full Model 1 allocation is configured and valid (100%)
            has_complete_allocation = (
                ev_model == "model_1_commercial"
                and event["cause_percentage"] is not None
                and perf_pct_meta is not None
                and venue_pct_meta is not None
                and round(float(event["cause_percentage"]) + float(perf_pct_meta) + float(venue_pct_meta), 2) == 100.0
            )
            if has_complete_allocation:
                c_pct_val = Decimal(str(event["cause_percentage"]))
                p_pct_val = Decimal(str(perf_pct_meta))
                v_pct_val = Decimal(str(venue_pct_meta))
                split_rule = {
                    "version": DEFAULT_MODEL_1_ALLOCATION["version"],
                    "cause_pct": c_pct_val,
                    "performer_pct": p_pct_val,
                    "venue_pct": v_pct_val,
                    "platform_pct": Decimal("0.00"),
                }
                create_settlement_for_contribution(
                    contribution_id=led_id,
                    campaign_id=event["cause_id"],
                    event_id=event["id"],
                    gross_amount=Decimal(str(total_paid)),
                    currency="₹",
                    conn=conn,
                    split_rule=split_rule,
                )

            # Record transactional outbox event for contribution
            record_outbox_event(
                conn=conn,
                event_type="contribution.recorded",
                aggregate_type="contribution",
                aggregate_id=led_id,
                payload={
                    "id": led_id,
                    "cause_id": event["cause_id"],
                    "cause_title": event["cause_name"] or "Social Impact Initiative",
                    "event_id": event["id"],
                    "event_title": event["title"],
                    "performer_name": event["performer_name"],
                    "venue_name": event["venue_name"],
                    "booking_id": booking_id,
                    "tickets_sold": payload.ticketCount,
                    "gross_proceeds": total_paid,
                    "impact_amount": cause_contrib,
                    "currency": "₹",
                },
            )

        # 4. Push booking notification
        notif_id = f"notif-{int(time.time() * 1000)}-{uid_suffix}"
        dedup = f"booking.created:{booking_user_id}:{booking_id}"
        cursor.execute("""
        INSERT OR IGNORE INTO notifications (
            id, role, recipient_id, title, message, timestamp, read, type,
            source_entity_id, source_entity_type, dedup_key, created_at
        ) VALUES (?, 'audience', ?, 'Booking Confirmed', ?, 'Just now', 0, 'booking', ?, 'booking', ?, CURRENT_TIMESTAMP);
        """, (notif_id, booking_user_id, f"Pass {booking_code} for '{event['title']}' is confirmed.", booking_id, dedup))

        # 5. Record transactional outbox event for booking
        record_outbox_event(
            conn=conn,
            event_type="booking.created",
            aggregate_type="booking",
            aggregate_id=booking_id,
            payload={
                "id": booking_id,
                "booking_code": booking_code,
                "event_id": event["id"],
                "event_title": event["title"],
                "event_art_form": event["art_form"],
                "event_date": event["date"],
                "venue_name": event["venue_name"],
                "city": event["city"],
                "ticket_count": payload.ticketCount,
                "total_paid": total_paid,
                "currency": "₹",
                "attendee_name": payload.attendeeName,
                "attendee_email": payload.attendeeEmail,
                "linked_cause_name": event["cause_name"],
                "cause_contribution_amount": cause_contrib,
                "status": "confirmed",
            },
        )

        # 5b. Record payment idempotency & audit event for paid bookings
        if not is_free_booking:
            record_outbox_event(
                conn=conn,
                event_type="payment.simulated_transaction",
                aggregate_type="payment_idempotency",
                aggregate_id=payload.idempotencyKey or transaction_ref_out,
                payload={
                    "booking_id": booking_id,
                    "event_id": event["id"],
                    "payment_status": payment_status_out,
                    "payment_method": payment_method_out,
                    "transaction_ref": transaction_ref_out,
                    "amount": total_paid,
                    "is_simulated": True,
                },
            )

        # 6. Issue verified digital passes (1 pass per attendee/ticket)
        issue_digital_passes_for_booking(
            booking_id=booking_id,
            event_id=event["id"],
            user_id=current_user.get("id"),
            booking_code=booking_code,
            ticket_count=payload.ticketCount,
            attendee_name=payload.attendeeName,
            attendee_email=payload.attendeeEmail,
            attendees=payload.attendees,
            conn=conn,
        )

        cursor.execute("SELECT * FROM bookings WHERE id = ?;", (booking_id,))
        row = cursor.fetchone()
        return BookingResponse(
            id=row["id"],
            bookingCode=row["booking_code"],
            eventId=row["event_id"],
            eventTitle=row["event_title"],
            eventArtForm=row["event_art_form"],
            eventDate=row["event_date"],
            eventTime=row["event_time"],
            venueName=row["venue_name"],
            city=row["city"],
            ticketCount=row["ticket_count"],
            totalPaid=row["total_paid"],
            currency=row["currency"] or "₹",
            attendeeName=row["attendee_name"],
            attendeeEmail=row["attendee_email"],
            purchaserPhone=payload.purchaserPhone,
            attendees=payload.attendees,
            linkedCauseName=row["linked_cause_name"],
            causeContributionAmount=row["cause_contribution_amount"],
            bookedAt=row["booked_at"],
            qrCodePlaceholder=row["qr_code_placeholder"],
            status=row["status"],
            isSimulated=bool(row["is_simulated"]),
            bookingType=booking_type,
            paymentStatus=payment_status_out,
            paymentMethod=payment_method_out,
            transactionRef=transaction_ref_out,
        )


@router.post("/bookings/{booking_id}/cancel", response_model=BookingResponse)
def cancel_booking(
    booking_id: str,
    payload: Optional[BookingCancelRequest] = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Cancel an audience booking or free RSVP with transactional capacity release and refund handling."""
    actor_id = current_user["id"]
    actor_email = current_user.get("email", "").strip().lower()
    actor_role = current_user.get("session_role") or current_user.get("role")
    is_admin = actor_role == "admin"
    now_iso = datetime.utcnow().isoformat()
    reason = payload.reason.strip() if payload and payload.reason else "Cancelled by attendee"

    with get_db() as conn:
        if not conn.in_transaction:
            conn.execute("BEGIN IMMEDIATE;")
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM bookings WHERE id = ?;", (booking_id,))
        booking = cursor.fetchone()
        if not booking:
            raise HTTPException(status_code=404, detail=f"Booking '{booking_id}' not found.")

        # Check ownership: booking.user_id, attendee_email, digital_passes.user_id, or admin
        booking_keys = set(booking.keys())
        booking_user_id = booking["user_id"] if "user_id" in booking_keys else None
        booking_email = (booking["attendee_email"] or "").strip().lower()

        is_pass_owner = False
        if not booking_user_id:
            cursor.execute("SELECT user_id FROM digital_passes WHERE booking_id = ?;", (booking_id,))
            dp_row = cursor.fetchone()
            if dp_row and dp_row["user_id"] and dp_row["user_id"] == actor_id:
                is_pass_owner = True

        has_ownership = (
            (booking_user_id and booking_user_id == actor_id)
            or (booking_email and booking_email == actor_email)
            or is_pass_owner
            or is_admin
        )
        if not has_ownership:
            raise HTTPException(
                status_code=403,
                detail="Forbidden: You do not have permission to cancel this booking."
            )

        # Idempotency check: if already cancelled, return existing cancelled state
        if booking["status"] == "cancelled":
            cursor.execute("SELECT * FROM bookings WHERE id = ?;", (booking_id,))
            return row_to_booking(cursor.fetchone())

        # Fetch associated event
        cursor.execute("SELECT * FROM events WHERE id = ?;", (booking["event_id"],))
        event = cursor.fetchone()
        if not event:
            raise HTTPException(status_code=404, detail=f"Associated event '{booking['event_id']}' not found.")

        if event["status"] == "completed":
            raise HTTPException(status_code=400, detail="Cannot cancel booking for a completed showcase.")

        ticket_count = booking["ticket_count"]
        total_paid = float(booking["total_paid"])
        is_paid = total_paid > 0.0

        # 1. Release event capacity exactly once (only if event is still active)
        if event["status"] != "cancelled":
            new_avail = event["available_seats"] + ticket_count
            new_seat_status = "available" if new_avail > 5 else "limited"
            cursor.execute("""
            UPDATE events
            SET available_seats = ?, seat_status = ?
            WHERE id = ?;
            """, (new_avail, new_seat_status, event["id"]))

        # 2. Invalidate / void associated digital passes
        cursor.execute("""
        UPDATE digital_passes
        SET status = 'cancelled'
        WHERE booking_id = ?;
        """, (booking_id,))

        # 3. Handle financial settlement & refund
        refund_status = "not_applicable"
        refund_amount = 0.0

        if is_paid:
            refund_amount = total_paid
            refund_status = "completed"

            # Check if this booking generated a contribution & financial settlement (Model 1)
            cursor.execute("""
            SELECT c.id as contrib_id, c.impact_amount, fs.id as settlement_id, fs.status as settlement_status
            FROM contributions c
            LEFT JOIN financial_settlements fs ON fs.contribution_id = c.id
            WHERE c.booking_id = ?;
            """, (booking_id,))
            contrib_row = cursor.fetchone()

            if contrib_row:
                settlement_id = contrib_row["settlement_id"]
                if settlement_id:
                    reverse_settlement_for_refund(
                        settlement_id=settlement_id,
                        reason=f"Booking {booking_id} cancelled: {reason}",
                        actor_id=actor_id,
                        conn=conn,
                    )

                # If cause pool was incremented, decrement it safely
                cause_contrib = float(booking["cause_contribution_amount"] or 0.0)
                if cause_contrib > 0 and event["cause_id"]:
                    cursor.execute("""
                    UPDATE causes
                    SET current_amount = MAX(0.0, current_amount - ?)
                    WHERE id = ?;
                    """, (cause_contrib, event["cause_id"]))

            # Record simulated refund outbox event
            record_outbox_event(
                conn=conn,
                event_type="payment.refund_simulated",
                aggregate_type="payment_refund",
                aggregate_id=f"ref-{booking_id}",
                payload={
                    "booking_id": booking_id,
                    "event_id": event["id"],
                    "refund_amount": refund_amount,
                    "currency": "₹",
                    "status": "completed",
                    "is_simulated": True,
                    "cancelled_at": now_iso,
                    "actor_id": actor_id,
                }
            )

        # 4. Update booking record
        cursor.execute("""
        UPDATE bookings
        SET status = 'cancelled',
            cancelled_at = ?,
            cancellation_reason = ?,
            refund_status = ?,
            refund_amount = ?
        WHERE id = ?;
        """, (now_iso, reason, refund_status, refund_amount, booking_id))

        # 5. Targeted Notifications
        target_uid = booking_user_id or (actor_id if actor_role == "audience" else None)
        if target_uid:
            cursor.execute("SELECT id FROM users WHERE id = ?;", (target_uid,))
            if not cursor.fetchone():
                target_uid = None
        if target_uid:
            notif_id = f"notif-cancel-{int(time.time() * 1000)}"
            cursor.execute("""
            INSERT OR IGNORE INTO notifications (id, role, recipient_id, title, message, timestamp, read, type, dedup_key)
            VALUES (?, 'audience', ?, 'Booking Cancelled', ?, 'Just now', 0, 'alert', ?);
            """, (
                notif_id,
                target_uid,
                f"Booking {booking['booking_code']} for '{event['title']}' has been cancelled. "
                + (f"Simulated refund of ₹{refund_amount:.2f} has been processed." if is_paid else "Your RSVP reservation has been released."),
                f"booking.cancelled:{target_uid}:{booking_id}"
            ))

        # Organiser notification
        if event["organiser_id"]:
            notif_org_id = f"notif-org-cancel-{int(time.time() * 1000)}"
            cursor.execute("""
            INSERT OR IGNORE INTO notifications (id, role, recipient_id, title, message, timestamp, read, type, dedup_key)
            VALUES (?, 'organiser', ?, 'Attendee Reservation Cancelled', ?, 'Just now', 0, 'alert', ?);
            """, (
                notif_org_id,
                event["organiser_id"],
                f"Pass {booking['booking_code']} for '{event['title']}' was cancelled. Capacity restored (+{ticket_count}).",
                f"booking.cancelled:{event['organiser_id']}:{booking_id}"
            ))

        # 6. Record outbox event
        record_outbox_event(
            conn=conn,
            event_type="booking.cancelled",
            aggregate_type="booking",
            aggregate_id=booking_id,
            payload={
                "id": booking_id,
                "booking_code": booking["booking_code"],
                "event_id": event["id"],
                "ticket_count": ticket_count,
                "refund_status": refund_status,
                "refund_amount": refund_amount,
                "actor_id": actor_id,
                "cancelled_at": now_iso,
            }
        )

        cursor.execute("SELECT * FROM bookings WHERE id = ?;", (booking_id,))
        return row_to_booking(cursor.fetchone())


@router.post("/events/{event_id}/cancel", response_model=EventResponse)
def cancel_event(
    event_id: str,
    payload: Optional[EventCancelRequest] = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Cancel a showcase with cascade voiding of passes, refunding of bookings, and stakeholder notifications."""
    actor_id = current_user["id"]
    actor_name = current_user.get("name", "Organiser")
    actor_role = current_user.get("session_role") or current_user.get("role")
    is_admin = actor_role == "admin"
    now_iso = datetime.utcnow().isoformat()
    reason = payload.reason.strip() if payload and payload.reason else "Cancelled by organiser"

    with get_db() as conn:
        if not conn.in_transaction:
            conn.execute("BEGIN IMMEDIATE;")
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM events WHERE id = ?;", (event_id,))
        event = cursor.fetchone()
        if not event:
            raise HTTPException(status_code=404, detail=f"Event '{event_id}' not found.")

        # Ownership authorization: Must be event organiser, owning Model 2 provider, or admin
        event_keys = set(event.keys())
        event_owner = event["organiser_id"] if "organiser_id" in event_keys else None
        ev_model_cancel = event["event_model"] if "event_model" in event_keys else None
        if not is_admin:
            if actor_role == "provider":
                if ev_model_cancel != "model_2_open_talent":
                    raise HTTPException(
                        status_code=403,
                        detail="Forbidden: Venue providers may only close Model 2 Open Talent opportunities."
                    )
                owns_via_venue = False
                if event["venue_id"]:
                    cursor.execute("SELECT provider_id FROM stage_venues WHERE id = ?;", (event["venue_id"],))
                    v_row = cursor.fetchone()
                    if v_row and v_row["provider_id"] == actor_id:
                        owns_via_venue = True
                if event_owner != actor_id and not owns_via_venue:
                    raise HTTPException(
                        status_code=403,
                        detail="Forbidden: You do not have ownership rights to close this opportunity."
                    )
            elif actor_role != "organiser":
                raise HTTPException(
                    status_code=403,
                    detail=f"Forbidden: Role '{actor_role}' is not authorized to cancel showcases."
                )
            elif not event_owner or event_owner != actor_id:
                raise HTTPException(
                    status_code=403,
                    detail="Forbidden: You do not have ownership rights to cancel this showcase."
                )

        # Idempotency check: if already cancelled, return existing event state cleanly
        if event["status"] == "cancelled":
            cursor.execute("SELECT * FROM events WHERE id = ?;", (event_id,))
            return row_to_event(cursor.fetchone())

        previous_status = event["status"]

        # 1. Update event status to cancelled, seat_status to cancelled
        cursor.execute("""
        UPDATE events
        SET status = 'cancelled', seat_status = 'cancelled', available_seats = 0
        WHERE id = ?;
        """, (event_id,))

        # 2. Cascade across all active bookings and digital passes
        cursor.execute("""
        SELECT * FROM bookings
        WHERE event_id = ? AND status != 'cancelled';
        """, (event_id,))
        active_bookings = cursor.fetchall()

        for b in active_bookings:
            b_id = b["id"]
            b_paid = float(b["total_paid"])
            is_paid_b = b_paid > 0.0
            r_status = "completed" if is_paid_b else "not_applicable"
            r_amount = b_paid if is_paid_b else 0.0

            cursor.execute("""
            UPDATE bookings
            SET status = 'cancelled',
                cancelled_at = ?,
                cancellation_reason = ?,
                refund_status = ?,
                refund_amount = ?
            WHERE id = ?;
            """, (now_iso, f"Showcase cancelled by organiser: {reason}", r_status, r_amount, b_id))

            # Void digital pass
            cursor.execute("""
            UPDATE digital_passes
            SET status = 'cancelled'
            WHERE booking_id = ?;
            """, (b_id,))

            # Reverse financial settlement if Model 1 paid booking
            if is_paid_b:
                cursor.execute("""
                SELECT c.id as contrib_id, fs.id as settlement_id
                FROM contributions c
                LEFT JOIN financial_settlements fs ON fs.contribution_id = c.id
                WHERE c.booking_id = ?;
                """, (b_id,))
                c_row = cursor.fetchone()
                if c_row and c_row["settlement_id"]:
                    reverse_settlement_for_refund(
                        settlement_id=c_row["settlement_id"],
                        reason=f"Event {event_id} cancelled: {reason}",
                        actor_id=actor_id,
                        conn=conn,
                    )

                # Decrement cause amount if cause contribution was part of ticket pass price
                c_amount = float(b["cause_contribution_amount"] or 0.0)
                if c_amount > 0 and event["cause_id"]:
                    cursor.execute("""
                    UPDATE causes
                    SET current_amount = MAX(0.0, current_amount - ?)
                    WHERE id = ?;
                    """, (c_amount, event["cause_id"]))

                # Outbox simulated refund
                record_outbox_event(
                    conn=conn,
                    event_type="payment.refund_simulated",
                    aggregate_type="payment_refund",
                    aggregate_id=f"ref-{b_id}",
                    payload={
                        "booking_id": b_id,
                        "event_id": event_id,
                        "refund_amount": r_amount,
                        "currency": "₹",
                        "status": "completed",
                        "reason": f"Event cancelled: {reason}",
                        "is_simulated": True,
                    }
                )

            # Targeted notification to attendee
            attendee_uid = b["user_id"] if "user_id" in b.keys() and b["user_id"] else None
            if not attendee_uid:
                cursor.execute("SELECT user_id FROM digital_passes WHERE booking_id = ?;", (b_id,))
                dp = cursor.fetchone()
                if dp and dp["user_id"]:
                    attendee_uid = dp["user_id"]

            if attendee_uid:
                notif_attendee_id = f"notif-evcancel-{secrets.token_hex(4)}"
                cursor.execute("""
                INSERT OR IGNORE INTO notifications (id, role, recipient_id, title, message, timestamp, read, type, dedup_key)
                VALUES (?, 'audience', ?, ?, ?, 'Just now', 0, 'alert', ?);
                """, (
                    notif_attendee_id,
                    attendee_uid,
                    f"Notice: '{event['title']}' Cancelled",
                    f"'{event['title']}' on {event['date']} has been cancelled by the organiser. "
                    + (f"A full refund of ₹{r_amount:.2f} has been processed." if is_paid_b else "Your reservation has been cancelled."),
                    f"event.cancelled:{attendee_uid}:{event_id}"
                ))

        # 3. Notification to Performer
        if event["performer_id"]:
            notif_perf_id = f"notif-perf-evcancel-{secrets.token_hex(4)}"
            cursor.execute("""
            INSERT OR IGNORE INTO notifications (id, role, recipient_id, title, message, timestamp, read, type, dedup_key)
            VALUES (?, 'performer', ?, ?, ?, 'Just now', 0, 'alert', ?);
            """, (
                notif_perf_id,
                event["performer_id"],
                f"Showcase Cancelled: {event['title']}",
                f"'{event['title']}' scheduled on {event['date']} has been formally cancelled by {actor_name}.",
                f"event.cancelled:{event['performer_id']}:{event_id}"
            ))

        # 4. Notification to Venue Provider
        if event["venue_id"]:
            cursor.execute("SELECT provider_id FROM stage_venues WHERE id = ?;", (event["venue_id"],))
            v_row = cursor.fetchone()
            if v_row and v_row["provider_id"]:
                notif_prov_id = f"notif-prov-evcancel-{secrets.token_hex(4)}"
                cursor.execute("""
                INSERT OR IGNORE INTO notifications (id, role, recipient_id, title, message, timestamp, read, type, dedup_key)
                VALUES (?, 'provider', ?, ?, ?, 'Just now', 0, 'alert', ?);
                """, (
                    notif_prov_id,
                    v_row["provider_id"],
                    f"Stage Slot Released: '{event['title']}' Cancelled",
                    f"'{event['title']}' scheduled on {event['date']} has been cancelled. Your venue slot has been released.",
                    f"event.cancelled:{v_row['provider_id']}:{event_id}"
                ))

        # 5. Record Change History & Outbox
        record_event_modification(
            conn=conn,
            event_id=event_id,
            actor_id=actor_id,
            actor_name=actor_name,
            actor_role=actor_role,
            changed_fields=["status", "seat_status"],
            previous_values={"status": previous_status, "seat_status": event["seat_status"]},
            new_values={"status": "cancelled", "seat_status": "cancelled"},
            reason=f"Showcase cancelled by organiser: {reason}",
        )

        record_outbox_event(
            conn=conn,
            event_type="event.cancelled",
            aggregate_type="event",
            aggregate_id=event_id,
            payload={
                "event_id": event_id,
                "title": event["title"],
                "actor_id": actor_id,
                "actor_role": actor_role,
                "reason": reason,
                "cancelled_bookings_count": len(active_bookings),
                "timestamp": now_iso,
            }
        )

        cursor.execute("SELECT * FROM events WHERE id = ?;", (event_id,))
        return row_to_event(cursor.fetchone())
