import time
import secrets
from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, HTTPException, Depends
from app.database import get_db
from app.schemas.request import (
    TalentApplicationCreate,
    TalentApplicationWithdrawRequest,
    TalentApplicationStatusUpdate,
    TalentApplicationResponse,
)
from app.schemas.event import EventResponse
from app.routers.events import row_to_event, extract_and_sanitize_event_metadata
from app.services.outbox import record_outbox_event
from app.services.auth import require_role, get_current_user

router = APIRouter(prefix="/api/talent", tags=["Open Talent Opportunities & Applications"])

MAX_APPLICATIONS_PER_SHOWCASE = 10
INACTIVE_OPPORTUNITY_STATUSES = ("cancelled", "withdrawn", "unpublished", "draft", "closed")


def _is_opportunity_owner(cursor, event_row, user_id: Optional[str], user_role: Optional[str]) -> bool:
    """Return True if user is admin, event organiser, or owning Model 2 venue provider."""
    if user_role == "admin":
        return True
    if not user_id:
        return False
    keys = set(event_row.keys()) if hasattr(event_row, "keys") else set()
    organiser_id = event_row["organiser_id"] if "organiser_id" in keys else None
    if organiser_id and organiser_id == user_id:
        return True
    if user_role == "provider":
        event_model = event_row["event_model"] if "event_model" in keys else "model_2_open_talent"
        venue_id = event_row["venue_id"] if "venue_id" in keys else None
        if event_model == "model_2_open_talent" and venue_id:
            cursor.execute("SELECT provider_id FROM stage_venues WHERE id = ?;", (venue_id,))
            v_row = cursor.fetchone()
            if v_row and v_row["provider_id"] == user_id:
                return True
    return False


def row_to_talent_app(r) -> TalentApplicationResponse:
    keys = set(r.keys()) if hasattr(r, "keys") else ()
    return TalentApplicationResponse(
        id=r["id"],
        eventId=r["event_id"],
        eventTitle=r["event_title"] if "event_title" in keys else None,
        performerId=r["performer_id"],
        performerName=r["performer_name"],
        performerHandle=r["performer_handle"] if "performer_handle" in keys else None,
        artForm=r["art_form"],
        sampleWorkUrl=r["sample_work_url"] if "sample_work_url" in keys else None,
        statement=r["statement"] if "statement" in keys else None,
        technicalRequirements=r["technical_requirements"] if "technical_requirements" in keys else None,
        status=r["status"],
        statusReason=r["status_reason"] if "status_reason" in keys else None,
        appliedAt=str(r["applied_at"]),
        updatedAt=str(r["updated_at"]) if "updated_at" in keys and r["updated_at"] else None,
        withdrawnAt=str(r["withdrawn_at"]) if "withdrawn_at" in keys and r["withdrawn_at"] else None,
    )


@router.get("/opportunities", response_model=List[EventResponse])
def get_talent_opportunities():
    """
    Browse eligible Open Talent opportunities (Model 2 showcases).
    Excludes cancelled and withdrawn events.
    """
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(events);")
        ev_cols = {col["name"] for col in cursor.fetchall()}
        if "event_model" in ev_cols:
            cursor.execute("""
            SELECT * FROM events
            WHERE event_model = 'model_2_open_talent'
              AND status NOT IN ('cancelled', 'completed', 'withdrawn')
            ORDER BY date ASC, time ASC;
            """)
        else:
            cursor.execute("""
            SELECT * FROM events
            WHERE status NOT IN ('cancelled', 'completed', 'withdrawn')
            ORDER BY date ASC, time ASC;
            """)
        rows = cursor.fetchall()
        events = [row_to_event(r) for r in rows]
        return [e for e in events if e.status not in INACTIVE_OPPORTUNITY_STATUSES]


@router.get("/opportunities/my", response_model=List[EventResponse])
def get_my_talent_opportunities(
    current_user: dict = Depends(require_role(["organiser", "provider", "admin"])),
):
    """
    List Model 2 Open Talent opportunities owned by the authenticated organiser or venue provider
    (including draft, unpublished, closed, and cancelled opportunities for lifecycle management).
    """
    user_id = current_user.get("id")
    user_role = current_user.get("session_role") or current_user.get("role")
    with get_db() as conn:
        cursor = conn.cursor()
        if user_role == "admin":
            cursor.execute("""
            SELECT * FROM events
            WHERE event_model = 'model_2_open_talent'
            ORDER BY date ASC, time ASC;
            """)
        else:
            cursor.execute("""
            SELECT DISTINCT e.*
            FROM events e
            LEFT JOIN stage_venues v ON e.venue_id = v.id
            WHERE e.event_model = 'model_2_open_talent'
              AND (e.organiser_id = ? OR v.provider_id = ?)
            ORDER BY e.date ASC, e.time ASC;
            """, (user_id, user_id))
        rows = cursor.fetchall()
        return [row_to_event(r) for r in rows]


@router.post("/opportunities/{event_id}/apply", response_model=TalentApplicationResponse, status_code=201)
def apply_to_opportunity(
    event_id: str,
    payload: TalentApplicationCreate,
    current_user: dict = Depends(require_role(["performer", "admin"])),
):
    """
    Submit a dedicated performer application to an Open Talent opportunity.
    Enforces role validation, duplicate application prevention, and capacity limits.
    Kept strictly separate from audience RSVPs.
    """
    performer_id = current_user.get("id")
    performer_name = current_user.get("name") or "Performing Artist"
    now_iso = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    app_id = f"tapp-{int(time.time() * 1000)}-{secrets.token_hex(3)}"

    with get_db() as conn:
        cursor = conn.cursor()

        # 1. Verify event exists and is an active Model 2 Open Talent showcase
        cursor.execute("SELECT * FROM events WHERE id = ?;", (event_id,))
        event = cursor.fetchone()
        if not event:
            raise HTTPException(status_code=404, detail="Open talent opportunity not found.")

        ev_keys = set(event.keys()) if hasattr(event, "keys") else ()
        event_model = event["event_model"] if "event_model" in ev_keys else "model_2_open_talent"
        if event_model != "model_2_open_talent":
            raise HTTPException(
                status_code=400,
                detail=f"Event '{event['title']}' is not an open talent showcase (model: {event_model})."
            )

        ev_meta, _ = extract_and_sanitize_event_metadata(event["description"])
        effective_opp_status = ev_meta.get("opportunity_status") if event["status"] == "scheduled" and ev_meta.get("opportunity_status") else event["status"]
        if event["status"] in INACTIVE_OPPORTUNITY_STATUSES or effective_opp_status in INACTIVE_OPPORTUNITY_STATUSES:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot apply: Open talent showcase '{event['title']}' is {effective_opp_status}."
            )

        # 2. Prevent duplicate active applications
        cursor.execute("""
        SELECT id, status FROM performer_talent_applications
        WHERE event_id = ? AND performer_id = ? AND status != 'withdrawn';
        """, (event_id, performer_id))
        existing_app = cursor.fetchone()
        if existing_app:
            raise HTTPException(
                status_code=409,
                detail=f"Duplicate application: You have already submitted an active application for '{event['title']}'."
            )

        # 3. Enforce application capacity limits
        cursor.execute("""
        SELECT COUNT(*) FROM performer_talent_applications
        WHERE event_id = ? AND status IN ('submitted', 'under_review', 'accepted');
        """, (event_id,))
        active_app_count = cursor.fetchone()[0]
        if active_app_count >= MAX_APPLICATIONS_PER_SHOWCASE:
            raise HTTPException(
                status_code=400,
                detail=f"Performer application capacity reached for this showcase ({MAX_APPLICATIONS_PER_SHOWCASE} slots filled)."
            )

        # 4. Resolve performer handle from performer_profiles if available
        performer_handle = f"@{performer_name.lower().replace(' ', '.')}"
        cursor.execute("SELECT handle FROM performer_profiles WHERE user_id = ? LIMIT 1;", (performer_id,))
        p_row = cursor.fetchone()
        if p_row and p_row["handle"]:
            performer_handle = p_row["handle"]

        # 5. Insert application
        cursor.execute("""
        INSERT INTO performer_talent_applications (
            id, event_id, performer_id, performer_name, performer_handle,
            art_form, sample_work_url, statement, technical_requirements,
            status, applied_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'submitted', ?, ?);
        """, (
            app_id,
            event_id,
            performer_id,
            performer_name,
            performer_handle,
            payload.artForm,
            payload.sampleWorkUrl,
            payload.statement,
            payload.technicalRequirements,
            now_iso,
            now_iso,
        ))

        # 6. Targeted notification to event host/organizer
        target_recipient_id = event["organiser_id"] if "organiser_id" in ev_keys and event["organiser_id"] else None
        if not target_recipient_id and event["venue_id"]:
            cursor.execute("SELECT provider_id FROM stage_venues WHERE id = ?;", (event["venue_id"],))
            v_row = cursor.fetchone()
            if v_row and v_row["provider_id"]:
                target_recipient_id = v_row["provider_id"]

        if target_recipient_id:
            cursor.execute("SELECT id FROM users WHERE id = ?;", (target_recipient_id,))
            if cursor.fetchone():
                notif_id = f"notif-tapp-{secrets.token_hex(4)}"
                cursor.execute("""
                INSERT OR IGNORE INTO notifications (id, role, recipient_id, title, message, timestamp, read, type, created_at, dedup_key)
                VALUES (?, 'provider', ?, 'New Open Talent Application', ?, 'Just now', 0, 'request', ?, ?);
                """, (
                    notif_id,
                    target_recipient_id,
                    f"{performer_name} applied to perform at '{event['title']}' ({payload.artForm}).",
                    now_iso,
                    f"talent_application.submitted:{target_recipient_id}:{app_id}"
                ))

        # 7. Outbox event
        record_outbox_event(
            conn=conn,
            event_type="talent_application.submitted",
            aggregate_type="talent_application",
            aggregate_id=app_id,
            payload={
                "id": app_id,
                "event_id": event_id,
                "event_title": event["title"],
                "performer_id": performer_id,
                "performer_name": performer_name,
                "art_form": payload.artForm,
                "status": "submitted",
                "timestamp": now_iso,
            }
        )

        cursor.execute("""
        SELECT pta.*, e.title as event_title
        FROM performer_talent_applications pta
        JOIN events e ON pta.event_id = e.id
        WHERE pta.id = ?;
        """, (app_id,))
        return row_to_talent_app(cursor.fetchone())


@router.get("/applications/my", response_model=List[TalentApplicationResponse])
def get_my_applications(
    current_user: dict = Depends(require_role(["performer", "admin"])),
):
    """
    Retrieve applications submitted by the authenticated performer.
    Strictly scoped to prevent cross-user leakage (IDOR protection).
    """
    user_id = current_user.get("id")
    is_admin = current_user.get("role") == "admin"

    with get_db() as conn:
        cursor = conn.cursor()
        if is_admin:
            cursor.execute("""
            SELECT pta.*, e.title as event_title
            FROM performer_talent_applications pta
            JOIN events e ON pta.event_id = e.id
            ORDER BY pta.applied_at DESC;
            """)
        else:
            cursor.execute("""
            SELECT pta.*, e.title as event_title
            FROM performer_talent_applications pta
            JOIN events e ON pta.event_id = e.id
            WHERE pta.performer_id = ?
            ORDER BY pta.applied_at DESC;
            """, (user_id,))
        rows = cursor.fetchall()
        return [row_to_talent_app(r) for r in rows]


@router.get("/applications/incoming", response_model=List[TalentApplicationResponse])
def get_incoming_talent_applications(
    current_user: dict = Depends(require_role(["organiser", "provider", "admin"])),
):
    """
    List performer applications for Open Talent opportunities owned by the authenticated
    organiser or venue provider (or all applications for admin).
    """
    user_id = current_user.get("id")
    user_role = current_user.get("session_role") or current_user.get("role")
    with get_db() as conn:
        cursor = conn.cursor()
        if user_role == "admin":
            cursor.execute("""
            SELECT pta.*, e.title as event_title
            FROM performer_talent_applications pta
            JOIN events e ON pta.event_id = e.id
            ORDER BY pta.applied_at DESC;
            """)
        else:
            cursor.execute("""
            SELECT DISTINCT pta.*, e.title as event_title
            FROM performer_talent_applications pta
            JOIN events e ON pta.event_id = e.id
            LEFT JOIN stage_venues v ON e.venue_id = v.id
            WHERE e.organiser_id = ? OR (e.event_model = 'model_2_open_talent' AND v.provider_id = ?)
            ORDER BY pta.applied_at DESC;
            """, (user_id, user_id))
        rows = cursor.fetchall()
        return [row_to_talent_app(r) for r in rows]


@router.get("/opportunities/{event_id}/applications", response_model=List[TalentApplicationResponse])
def get_opportunity_applications(
    event_id: str,
    current_user: dict = Depends(require_role(["organiser", "provider", "admin"])),
):
    """List applications for a specific Open Talent opportunity owned by the caller."""
    user_id = current_user.get("id")
    user_role = current_user.get("session_role") or current_user.get("role")
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM events WHERE id = ?;", (event_id,))
        ev = cursor.fetchone()
        if not ev:
            raise HTTPException(status_code=404, detail="Open talent opportunity not found.")
        if not _is_opportunity_owner(cursor, ev, user_id, user_role):
            raise HTTPException(
                status_code=403,
                detail="Forbidden: You do not own this Open Talent opportunity."
            )
        cursor.execute("""
        SELECT pta.*, e.title as event_title
        FROM performer_talent_applications pta
        JOIN events e ON pta.event_id = e.id
        WHERE pta.event_id = ?
        ORDER BY pta.applied_at DESC;
        """, (event_id,))
        rows = cursor.fetchall()
        return [row_to_talent_app(r) for r in rows]


@router.get("/applications/{application_id}", response_model=TalentApplicationResponse)
def get_application(
    application_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Retrieve single talent application with ownership authorization."""
    user_id = current_user.get("id")
    user_role = current_user.get("session_role") or current_user.get("role")

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        SELECT pta.*, e.title as event_title, e.organiser_id, e.venue_id, e.event_model
        FROM performer_talent_applications pta
        JOIN events e ON pta.event_id = e.id
        WHERE pta.id = ?;
        """, (application_id,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Talent application not found.")

        # Scoping: performer owner, opportunity owner (organiser or venue provider), or admin
        is_owner = row["performer_id"] == user_id
        is_host = _is_opportunity_owner(cursor, row, user_id, user_role)

        if not (is_owner or is_host):
            raise HTTPException(
                status_code=403,
                detail="Forbidden: You do not have permission to inspect this application."
            )

        return row_to_talent_app(row)


@router.post("/applications/{application_id}/withdraw", response_model=TalentApplicationResponse)
def withdraw_talent_application(
    application_id: str,
    payload: Optional[TalentApplicationWithdrawRequest] = None,
    current_user: dict = Depends(require_role(["performer", "admin"])),
):
    """
    Withdraw an open talent performer application.
    Authorized for the applying performer or administrator only.
    """
    user_id = current_user.get("id")
    is_admin = current_user.get("role") == "admin"
    now_iso = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        SELECT pta.*, e.title as event_title
        FROM performer_talent_applications pta
        JOIN events e ON pta.event_id = e.id
        WHERE pta.id = ?;
        """, (application_id,))
        app_row = cursor.fetchone()
        if not app_row:
            raise HTTPException(status_code=404, detail="Talent application not found.")

        if not is_admin and app_row["performer_id"] != user_id:
            raise HTTPException(
                status_code=403,
                detail="Forbidden: You do not have permission to withdraw this application."
            )

        # Idempotency check
        if app_row["status"] == "withdrawn":
            return row_to_talent_app(app_row)

        reason = payload.reason if payload and payload.reason else "Application withdrawn by performer."

        cursor.execute("""
        UPDATE performer_talent_applications
        SET status = 'withdrawn', status_reason = ?, withdrawn_at = ?, updated_at = ?
        WHERE id = ?;
        """, (reason, now_iso, now_iso, application_id))

        record_outbox_event(
            conn=conn,
            event_type="talent_application.withdrawn",
            aggregate_type="talent_application",
            aggregate_id=application_id,
            payload={
                "id": application_id,
                "event_id": app_row["event_id"],
                "event_title": app_row["event_title"],
                "performer_id": app_row["performer_id"],
                "status": "withdrawn",
                "reason": reason,
                "timestamp": now_iso,
            }
        )

        cursor.execute("""
        SELECT pta.*, e.title as event_title
        FROM performer_talent_applications pta
        JOIN events e ON pta.event_id = e.id
        WHERE pta.id = ?;
        """, (application_id,))
        return row_to_talent_app(cursor.fetchone())


@router.patch("/applications/{application_id}/status", response_model=TalentApplicationResponse)
def update_talent_application_status(
    application_id: str,
    payload: TalentApplicationStatusUpdate,
    current_user: dict = Depends(require_role(["organiser", "provider", "admin"])),
):
    """
    Update status of an open talent performer application (under_review, accepted, rejected).
    Authorized for the owning event organiser, owning Model 2 venue provider, or platform administrator.
    Records transactional outbox event 'talent_application.status_changed'.
    """
    valid_statuses = ("under_review", "accepted", "rejected")
    if payload.status not in valid_statuses:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status '{payload.status}'. Allowed statuses: {', '.join(valid_statuses)}."
        )

    user_id = current_user.get("id")
    user_role = current_user.get("session_role") or current_user.get("role")
    now_iso = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        SELECT pta.*, e.title as event_title, e.organiser_id, e.venue_id, e.event_model
        FROM performer_talent_applications pta
        JOIN events e ON pta.event_id = e.id
        WHERE pta.id = ?;
        """, (application_id,))
        app_row = cursor.fetchone()
        if not app_row:
            raise HTTPException(status_code=404, detail="Talent application not found.")

        # Scoping: owning event organiser, owning Model 2 venue provider, or platform admin
        if not _is_opportunity_owner(cursor, app_row, user_id, user_role):
            raise HTTPException(
                status_code=403,
                detail="Forbidden: Only the opportunity owner (organiser or venue provider) or platform administrator can review this application."
            )

        if app_row["status"] == "withdrawn":
            raise HTTPException(
                status_code=400,
                detail="Cannot update status: Application has already been withdrawn by the performer."
            )

        reason = payload.reason or f"Application status updated to {payload.status}."

        cursor.execute("""
        UPDATE performer_talent_applications
        SET status = ?, status_reason = ?, updated_at = ?
        WHERE id = ?;
        """, (payload.status, reason, now_iso, application_id))

        # 1. Record outbox event for Kafka publication
        record_outbox_event(
            conn=conn,
            event_type="talent_application.status_changed",
            aggregate_type="talent_application",
            aggregate_id=application_id,
            payload={
                "id": application_id,
                "event_id": app_row["event_id"],
                "event_title": app_row["event_title"],
                "performer_id": app_row["performer_id"],
                "status": payload.status,
                "previous_status": app_row["status"],
                "reason": reason,
                "timestamp": now_iso,
            }
        )

        # 2. Targeted in-app notification to the performer
        notif_id = f"notif-tapp-status-{int(time.time() * 1000)}"
        cursor.execute("""
        INSERT OR IGNORE INTO notifications (id, role, recipient_id, title, message, timestamp, read, type, created_at, dedup_key)
        VALUES (?, 'performer', ?, 'Talent Application Update', ?, 'Just now', 0, 'approval', ?, ?);
        """, (
            notif_id,
            app_row["performer_id"],
            f"Your application for '{app_row['event_title']}' has been marked '{payload.status}': {reason}",
            now_iso,
            f"talent_application.status_changed:{app_row['performer_id']}:{application_id}"
        ))

        cursor.execute("""
        SELECT pta.*, e.title as event_title
        FROM performer_talent_applications pta
        JOIN events e ON pta.event_id = e.id
        WHERE pta.id = ?;
        """, (application_id,))
        return row_to_talent_app(cursor.fetchone())
