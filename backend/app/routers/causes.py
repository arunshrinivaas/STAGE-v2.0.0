import time
import secrets
from datetime import datetime
from fastapi import APIRouter, HTTPException, Depends
from typing import List, Optional, Tuple, Any, Dict
from app.database import get_db
from app.schemas.cause import (
    CauseCreate, CauseResponse, CauseOrganizer, CauseUpdate,
    CauseActionRequest, CauseChangeHistoryResponse
)
from app.schemas.contribution import ContributionResponse, VoluntaryContributionCreate
from app.services.outbox import record_outbox_event
from app.services.auth import require_role, get_current_user
from app.services.change_history import record_cause_modification, get_cause_change_history

router = APIRouter(prefix="/api", tags=["Causes & Contributions"])

def row_to_cause(r) -> CauseResponse:
    keys = set(r.keys()) if hasattr(r, "keys") else ()
    return CauseResponse(
        id=r["id"],
        title=r["title"],
        tagline=r["tagline"],
        description=r["description"],
        targetAmount=r["target_amount"],
        currentAmount=r["current_amount"],
        currency=r["currency"] or "₹",
        linkedPerformancesCount=r["linked_performances_count"],
        organizer=CauseOrganizer(
            name=r["organizer_name"],
            type=r["organizer_type"],
            verified=bool(r["organizer_verified"]),
        ),
        focusArea=r["focus_area"],
        imageUrl=r["image_url"],
        isDemonstration=bool(r["is_demonstration"]),
        organizer_id=r["organizer_id"] if "organizer_id" in keys else None,
        status=r["status"] if "status" in keys else "active",
        updatedAt=r["updated_at"] if "updated_at" in keys else None,
        pausedAt=r["paused_at"] if "paused_at" in keys else None,
        withdrawnAt=r["withdrawn_at"] if "withdrawn_at" in keys else None,
        statusReason=r["status_reason"] if "status_reason" in keys else None,
    )


def _authorize_cause_mutation(cause: Any, current_user: dict) -> Tuple[str, str, str]:
    """
    Enforces immutable organizer ownership or authorized administrator access.
    Per Phase 1.4 security baseline:
    - If organizer_id is set: only matching user.id or admin is authorized.
    - If organizer_id IS NULL: only platform administrator is authorized.
    - Never falls back to organizer_name or domain matching.
    """
    caller_id = current_user.get("id")
    caller_role = current_user.get("session_role") or current_user.get("role")
    is_admin = bool(current_user.get("is_admin")) or caller_role == "admin"

    if is_admin:
        return (caller_id or "admin", current_user.get("name") or "Platform Administrator", "admin")

    if caller_role != "organiser":
        raise HTTPException(
            status_code=403,
            detail="Forbidden: only an organizer or platform administrator can modify cause campaigns."
        )

    keys = set(cause.keys()) if hasattr(cause, "keys") else ()
    org_id = cause["organizer_id"] if "organizer_id" in keys else None

    if org_id:
        if org_id != caller_id:
            raise HTTPException(
                status_code=403,
                detail="Forbidden: you do not have permission to manage this cause campaign."
            )
    else:
        raise HTTPException(
            status_code=403,
            detail="Forbidden: legacy cause campaigns without an assigned organizer can only be modified by an administrator."
        )

    return (caller_id, current_user.get("name") or "Campaign Organiser", caller_role)


@router.get("/causes", response_model=List[CauseResponse])
def get_causes():
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM causes ORDER BY created_at ASC;")
        rows = cursor.fetchall()
        return [row_to_cause(r) for r in rows]


@router.get("/causes/{cause_id}", response_model=CauseResponse)
def get_cause(cause_id: str):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM causes WHERE id = ?;", (cause_id,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Campaign not found")
        return row_to_cause(row)


@router.put("/causes/{cause_id}", response_model=CauseResponse)
def update_cause(
    cause_id: str,
    payload: CauseUpdate,
    current_user: dict = Depends(get_current_user),
):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM causes WHERE id = ?;", (cause_id,))
        cause = cursor.fetchone()
        if not cause:
            raise HTTPException(status_code=404, detail="Campaign not found")

        actor_id, actor_name, actor_role = _authorize_cause_mutation(cause, current_user)

        if cause["status"] == "withdrawn":
            raise HTTPException(status_code=400, detail="Cannot edit a withdrawn cause campaign.")

        # Title uniqueness check if title is changed
        if payload.title and payload.title.strip().lower() != cause["title"].lower():
            cursor.execute(
                "SELECT id FROM causes WHERE LOWER(title) = LOWER(?) AND id != ?;",
                (payload.title.strip(), cause_id)
            )
            if cursor.fetchone():
                raise HTTPException(status_code=400, detail="A campaign with this title already exists.")

        if payload.targetAmount is not None and payload.targetAmount <= 0:
            raise HTTPException(status_code=400, detail="Target amount must be greater than zero.")

        changed_fields = []
        previous_values = {}
        new_values = {}
        updates = []
        params = []

        if payload.title is not None and payload.title.strip() != cause["title"]:
            changed_fields.append("title")
            previous_values["title"] = cause["title"]
            new_values["title"] = payload.title.strip()
            updates.append("title = ?")
            params.append(payload.title.strip())

        if payload.tagline is not None and payload.tagline != cause["tagline"]:
            changed_fields.append("tagline")
            previous_values["tagline"] = cause["tagline"]
            new_values["tagline"] = payload.tagline
            updates.append("tagline = ?")
            params.append(payload.tagline)

        if payload.description is not None and payload.description != cause["description"]:
            changed_fields.append("description")
            previous_values["description"] = cause["description"]
            new_values["description"] = payload.description
            updates.append("description = ?")
            params.append(payload.description)

        if payload.targetAmount is not None and float(payload.targetAmount) != float(cause["target_amount"]):
            changed_fields.append("target_amount")
            previous_values["target_amount"] = cause["target_amount"]
            new_values["target_amount"] = float(payload.targetAmount)
            updates.append("target_amount = ?")
            params.append(float(payload.targetAmount))

        if payload.focusArea is not None and payload.focusArea != cause["focus_area"]:
            changed_fields.append("focus_area")
            previous_values["focus_area"] = cause["focus_area"]
            new_values["focus_area"] = payload.focusArea
            updates.append("focus_area = ?")
            params.append(payload.focusArea)

        if payload.imageUrl is not None and payload.imageUrl != cause["image_url"]:
            changed_fields.append("image_url")
            previous_values["image_url"] = cause["image_url"]
            new_values["image_url"] = payload.imageUrl
            updates.append("image_url = ?")
            params.append(payload.imageUrl)

        if payload.organizer:
            if payload.organizer.name != cause["organizer_name"]:
                changed_fields.append("organizer_name")
                previous_values["organizer_name"] = cause["organizer_name"]
                new_values["organizer_name"] = payload.organizer.name
                updates.append("organizer_name = ?")
                params.append(payload.organizer.name)
            if payload.organizer.type != cause["organizer_type"]:
                changed_fields.append("organizer_type")
                previous_values["organizer_type"] = cause["organizer_type"]
                new_values["organizer_type"] = payload.organizer.type
                updates.append("organizer_type = ?")
                params.append(payload.organizer.type)
            if int(payload.organizer.verified) != int(cause["organizer_verified"]):
                if not (bool(current_user.get("is_admin")) or actor_role == "admin"):
                    raise HTTPException(status_code=403, detail="Only platform administrators can change verification status.")
                changed_fields.append("organizer_verified")
                previous_values["organizer_verified"] = bool(cause["organizer_verified"])
                new_values["organizer_verified"] = bool(payload.organizer.verified)
                updates.append("organizer_verified = ?")
                params.append(1 if payload.organizer.verified else 0)

        if not changed_fields:
            return row_to_cause(cause)

        now_iso = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        updates.append("updated_at = ?")
        params.append(now_iso)
        params.append(cause_id)

        cursor.execute(f"UPDATE causes SET {', '.join(updates)} WHERE id = ?;", params)

        record_cause_modification(
            conn=conn,
            cause_id=cause_id,
            actor_id=actor_id,
            actor_name=actor_name,
            actor_role=actor_role,
            change_type="details_update",
            changed_fields=changed_fields,
            previous_values=previous_values,
            new_values=new_values,
            reason=payload.reason or "Cause campaign details updated",
        )

        cursor.execute("SELECT * FROM causes WHERE id = ?;", (cause_id,))
        return row_to_cause(cursor.fetchone())


@router.post("/causes/{cause_id}/pause", response_model=CauseResponse)
def pause_cause(
    cause_id: str,
    payload: Optional[CauseActionRequest] = None,
    current_user: dict = Depends(get_current_user),
):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM causes WHERE id = ?;", (cause_id,))
        cause = cursor.fetchone()
        if not cause:
            raise HTTPException(status_code=404, detail="Campaign not found")

        actor_id, actor_name, actor_role = _authorize_cause_mutation(cause, current_user)

        if cause["status"] == "withdrawn":
            raise HTTPException(status_code=400, detail="Cannot pause a withdrawn cause campaign.")

        # Idempotent if already paused
        if cause["status"] == "paused":
            return row_to_cause(cause)

        reason = payload.reason if payload and payload.reason else "Campaign paused by organiser"
        now_iso = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

        cursor.execute("""
        UPDATE causes
        SET status = 'paused', paused_at = ?, status_reason = ?, updated_at = ?
        WHERE id = ?;
        """, (now_iso, reason, now_iso, cause_id))

        record_cause_modification(
            conn=conn,
            cause_id=cause_id,
            actor_id=actor_id,
            actor_name=actor_name,
            actor_role=actor_role,
            change_type="status_change",
            changed_fields=["status", "paused_at", "status_reason"],
            previous_values={"status": cause["status"]},
            new_values={"status": "paused", "paused_at": now_iso, "status_reason": reason},
            reason=reason,
        )

        cursor.execute("SELECT * FROM causes WHERE id = ?;", (cause_id,))
        return row_to_cause(cursor.fetchone())


@router.post("/causes/{cause_id}/resume", response_model=CauseResponse)
def resume_cause(
    cause_id: str,
    payload: Optional[CauseActionRequest] = None,
    current_user: dict = Depends(get_current_user),
):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM causes WHERE id = ?;", (cause_id,))
        cause = cursor.fetchone()
        if not cause:
            raise HTTPException(status_code=404, detail="Campaign not found")

        actor_id, actor_name, actor_role = _authorize_cause_mutation(cause, current_user)

        if cause["status"] == "withdrawn":
            raise HTTPException(status_code=400, detail="Cannot resume a withdrawn cause campaign.")

        # Idempotent if already active
        if cause["status"] == "active":
            return row_to_cause(cause)

        # Eligibility check: organiser must be verified
        if not bool(cause["organizer_verified"]):
            raise HTTPException(
                status_code=400,
                detail="Cannot resume campaign: campaign organiser must be verified by the platform before resuming public campaigns."
            )

        reason = payload.reason if payload and payload.reason else "Campaign resumed by organiser"
        now_iso = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

        cursor.execute("""
        UPDATE causes
        SET status = 'active', status_reason = ?, updated_at = ?
        WHERE id = ?;
        """, (reason, now_iso, cause_id))

        record_cause_modification(
            conn=conn,
            cause_id=cause_id,
            actor_id=actor_id,
            actor_name=actor_name,
            actor_role=actor_role,
            change_type="status_change",
            changed_fields=["status", "status_reason"],
            previous_values={"status": cause["status"]},
            new_values={"status": "active", "status_reason": reason},
            reason=reason,
        )

        cursor.execute("SELECT * FROM causes WHERE id = ?;", (cause_id,))
        return row_to_cause(cursor.fetchone())


@router.post("/causes/{cause_id}/withdraw", response_model=CauseResponse)
def withdraw_cause(
    cause_id: str,
    payload: Optional[CauseActionRequest] = None,
    current_user: dict = Depends(get_current_user),
):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM causes WHERE id = ?;", (cause_id,))
        cause = cursor.fetchone()
        if not cause:
            raise HTTPException(status_code=404, detail="Campaign not found")

        actor_id, actor_name, actor_role = _authorize_cause_mutation(cause, current_user)

        # Idempotent if already withdrawn
        if cause["status"] == "withdrawn":
            return row_to_cause(cause)

        # Safeguard 1: Active scheduled events linked to this cause
        cursor.execute("""
        SELECT id, title, status FROM events
        WHERE cause_id = ? AND status NOT IN ('cancelled', 'completed');
        """, (cause_id,))
        active_events = cursor.fetchall()
        if active_events:
            event_titles = ", ".join([f"'{e['title']}' ({e['status']})" for e in active_events[:3]])
            raise HTTPException(
                status_code=400,
                detail=f"Cannot withdraw campaign '{cause['title']}': {len(active_events)} active event(s) ({event_titles}) are linked to this cause. Active events must be completed or cancelled before withdrawal."
            )

        # Safeguard 2: Outstanding financial obligations (pending settlements)
        cursor.execute("""
        SELECT id, gross_amount FROM financial_settlements
        WHERE campaign_id = ? AND status = 'pending';
        """, (cause_id,))
        pending_settlements = cursor.fetchall()
        if pending_settlements:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot withdraw campaign '{cause['title']}': {len(pending_settlements)} pending financial settlement(s) exist. Outstanding settlements must be processed or reconciled first."
            )

        reason = payload.reason if payload and payload.reason else "Campaign formally withdrawn/closed by organiser"
        now_iso = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

        cursor.execute("""
        UPDATE causes
        SET status = 'withdrawn', withdrawn_at = ?, status_reason = ?, updated_at = ?
        WHERE id = ?;
        """, (now_iso, reason, now_iso, cause_id))

        record_cause_modification(
            conn=conn,
            cause_id=cause_id,
            actor_id=actor_id,
            actor_name=actor_name,
            actor_role=actor_role,
            change_type="status_change",
            changed_fields=["status", "withdrawn_at", "status_reason"],
            previous_values={"status": cause["status"]},
            new_values={"status": "withdrawn", "withdrawn_at": now_iso, "status_reason": reason},
            reason=reason,
        )

        cursor.execute("SELECT * FROM causes WHERE id = ?;", (cause_id,))
        return row_to_cause(cursor.fetchone())


@router.get("/causes/{cause_id}/history", response_model=List[CauseChangeHistoryResponse])
def get_cause_history(cause_id: str):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM causes WHERE id = ?;", (cause_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Campaign not found")
        records = get_cause_change_history(conn, cause_id)
        return [
            CauseChangeHistoryResponse(
                id=r["id"],
                causeId=r["causeId"],
                actorId=r["actorId"],
                actorName=r["actorName"],
                actorRole=r["actorRole"],
                changeType=r["changeType"],
                changedFields=r["changedFields"],
                previousValues=r["previousValues"],
                newValues=r["newValues"],
                reason=r["reason"],
                createdAt=r["createdAt"],
            )
            for r in records
        ]


@router.post("/causes", response_model=CauseResponse, status_code=201)
def create_cause(
    payload: CauseCreate,
    current_user: dict = Depends(require_role(["organiser"])),
):
    cause_id = f"cause-{int(time.time() * 1000)}"

    with get_db() as conn:
        cursor = conn.cursor()
        # Check duplicate by title
        cursor.execute("SELECT id FROM causes WHERE LOWER(title) = LOWER(?);", (payload.title.strip(),))
        if cursor.fetchone():
            raise HTTPException(status_code=400, detail="A campaign with this title already exists")

        org_name = payload.organizer.name if payload.organizer else "Compassion Arts Collective"
        org_type = payload.organizer.type if payload.organizer else "Grassroots Cultural Trust"
        org_verified = 1 if (payload.organizer and payload.organizer.verified) else 1
        raw_org_id = current_user.get("id")
        org_id = None
        if raw_org_id:
            cursor.execute("SELECT id FROM users WHERE id = ?;", (raw_org_id,))
            if cursor.fetchone():
                org_id = raw_org_id

        cursor.execute("PRAGMA table_info(causes);")
        causes_cols = {col["name"] for col in cursor.fetchall()}

        if "organizer_id" in causes_cols:
            cursor.execute("""
            INSERT INTO causes (
                id, title, tagline, description, target_amount, current_amount,
                currency, linked_performances_count, organizer_name, organizer_type,
                organizer_verified, focus_area, image_url, is_demonstration,
                organizer_id, status
            ) VALUES (?, ?, ?, ?, ?, 0.0, ?, 0, ?, ?, ?, ?, ?, 1, ?, 'active');
            """, (
                cause_id,
                payload.title,
                payload.tagline,
                payload.description,
                payload.targetAmount,
                payload.currency or "₹",
                org_name,
                org_type,
                org_verified,
                payload.focusArea,
                payload.imageUrl,
                org_id,
            ))
        else:
            cursor.execute("""
            INSERT INTO causes (
                id, title, tagline, description, target_amount, current_amount,
                currency, linked_performances_count, organizer_name, organizer_type,
                organizer_verified, focus_area, image_url, is_demonstration
            ) VALUES (?, ?, ?, ?, ?, 0.0, ?, 0, ?, ?, ?, ?, ?, 1);
            """, (
                cause_id,
                payload.title,
                payload.tagline,
                payload.description,
                payload.targetAmount,
                payload.currency or "₹",
                org_name,
                org_type,
                org_verified,
                payload.focusArea,
                payload.imageUrl,
            ))

        # Record transactional outbox event for campaign creation
        record_outbox_event(
            conn=conn,
            event_type="campaign.created",
            aggregate_type="campaign",
            aggregate_id=cause_id,
            payload={
                "id": cause_id,
                "title": payload.title,
                "tagline": payload.tagline,
                "target_amount": payload.targetAmount,
                "currency": payload.currency or "₹",
                "organizer_name": org_name,
                "focus_area": payload.focusArea,
            },
        )

        cursor.execute("SELECT * FROM causes WHERE id = ?;", (cause_id,))
        row = cursor.fetchone()
        return row_to_cause(row)

@router.get("/contributions", response_model=List[ContributionResponse])
def get_contributions():
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM contributions ORDER BY created_at DESC;")
        rows = cursor.fetchall()
        return [
            ContributionResponse(
                id=r["id"],
                causeId=r["cause_id"],
                causeTitle=r["cause_title"],
                eventId=r["event_id"],
                eventTitle=r["event_title"],
                performerName=r["performer_name"],
                venueName=r["venue_name"],
                date=r["date"],
                ticketsSold=r["tickets_sold"],
                grossProceeds=r["gross_proceeds"],
                pledgedPercentage=r["pledged_percentage"],
                impactAmount=r["impact_amount"],
                currency=r["currency"] or "₹",
                isSimulated=bool(r["is_simulated"]),
                campaignEligibility="verified_eligible",
                paymentStatus="simulated_cleared",
                settlementStatus="simulated_escrow",
                verificationStatus="verified",
                contributionType="voluntary_donation" if r["tickets_sold"] == 0 else "ticket_pledge",
            )
            for r in rows
        ]

@router.post("/causes/{cause_id}/contribute", response_model=ContributionResponse, status_code=201)
def make_voluntary_contribution(
    cause_id: str,
    payload: VoluntaryContributionCreate,
    current_user: dict = Depends(require_role(["audience", "performer", "organiser", "admin"])),
):
    """Voluntary Community Impact Donation for Model 3 / Cause Campaigns.
    Enforces that unverified campaigns cannot accept public donations.
    Guarantees 100% allocation to cause endowment with zero deductions.
    """
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM causes WHERE id = ?;", (cause_id,))
        cause = cursor.fetchone()
        if not cause:
            raise HTTPException(status_code=404, detail="Campaign not found")

        # Authoritative Model 3 Rule: Unverified campaigns cannot accept public donations
        if not bool(cause["organizer_verified"]):
            raise HTTPException(
                status_code=400,
                detail="Campaign organizer is not platform-vetted. Organiser credential verification required before public contributions can be accepted."
            )

        # Lifecycle Rule: Paused or Withdrawn campaigns cannot accept contributions
        cause_status = cause["status"] if "status" in cause.keys() else "active"
        if cause_status == "paused":
            raise HTTPException(
                status_code=400,
                detail=f"Campaign '{cause['title']}' is currently paused and cannot accept new contributions."
            )
        if cause_status == "withdrawn":
            raise HTTPException(
                status_code=400,
                detail=f"Campaign '{cause['title']}' has been withdrawn and is closed to contributions."
            )
        if cause_status != "active":
            raise HTTPException(
                status_code=400,
                detail=f"Campaign '{cause['title']}' is not active (status: {cause_status})."
            )

        uid_suffix = secrets.token_hex(3)
        contrib_id = f"vol-{int(time.time() * 1000)}-{uid_suffix}"
        now_date = datetime.utcnow().strftime("%Y-%m-%d")
        amount = float(payload.amount)

        if payload.payment_amount is not None and round(float(payload.payment_amount), 2) != round(amount, 2):
            raise HTTPException(
                status_code=400,
                detail=f"Contribution payment amount mismatch: expected ₹{amount:.2f}, got ₹{payload.payment_amount:.2f}.",
            )

        if payload.idempotency_key:
            cursor.execute(
                "SELECT event_id FROM event_outbox WHERE aggregate_type = 'donation_idempotency' AND aggregate_id = ? LIMIT 1;",
                (payload.idempotency_key,),
            )
            if cursor.fetchone():
                raise HTTPException(
                    status_code=409,
                    detail="Duplicate donation payment blocked: this contribution has already been processed.",
                )

        if payload.simulated_outcome == "failed":
            raise HTTPException(
                status_code=402,
                detail="Simulated donation payment failed. No funds were credited to the cause.",
            )
        if payload.simulated_outcome == "cancelled":
            raise HTTPException(
                status_code=400,
                detail="Simulated donation payment was cancelled.",
            )

        tx_ref = f"SIM-DON-{int(time.time() * 1000)}-{contrib_id[-4:].upper()}"
        if payload.idempotency_key:
            cursor.execute(
                "INSERT INTO event_outbox (event_id, event_type, aggregate_type, aggregate_id, payload) VALUES (?, 'donation.simulated_transaction', 'donation_idempotency', ?, ?);",
                (
                    f"ev-don-{int(time.time() * 1000)}",
                    payload.idempotency_key,
                    f'{{"cause_id": "{cause_id}", "amount": {amount}, "transaction_ref": "{tx_ref}"}}',
                ),
            )

        # 1. Update cause balance
        cursor.execute("UPDATE causes SET current_amount = current_amount + ? WHERE id = ?;", (amount, cause_id))

        # 2. Insert into contributions ledger
        # Determine valid event_id: if not provided, find event linked to this cause or any valid event
        event_id = payload.event_id
        event_title = "Direct Community Campaign Support"
        if event_id:
            cursor.execute("SELECT title FROM events WHERE id = ?;", (event_id,))
            ev_row = cursor.fetchone()
            if ev_row:
                event_title = ev_row["title"]
            else:
                event_id = None

        if not event_id:
            cursor.execute("SELECT id, title FROM events WHERE cause_id = ? LIMIT 1;", (cause_id,))
            ev_row = cursor.fetchone()
            if not ev_row:
                cursor.execute("SELECT id, title FROM events LIMIT 1;")
                ev_row = cursor.fetchone()
            if ev_row:
                event_id = ev_row["id"]
                event_title = ev_row["title"]

        cursor.execute("""
        INSERT INTO contributions (
            id, cause_id, cause_title, event_id, event_title,
            performer_name, venue_name, booking_id, date, tickets_sold,
            gross_proceeds, pledged_percentage, impact_amount, currency, is_simulated
        ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, 0, ?, 100.0, ?, '₹', 1);
        """, (
            contrib_id, cause["id"], cause["title"],
            event_id,
            event_title,
            payload.donor_name or "Anonymous Patron",
            "Direct Impact Endowment",
            now_date,
            amount,
            amount,
        ))

        # 3. Create 100% Cause Endowment Settlement (Zero platform fee deduction)
        settlement_id = f"stl-{int(time.time() * 1000)}-{uid_suffix}"
        cursor.execute("""
        INSERT INTO financial_settlements (
            id, contribution_id, campaign_id, event_id, gross_amount,
            performer_share, cause_share, platform_fee, rounding_remainder,
            currency, calculation_version, status, settled_at, reconciled, is_simulated
        ) VALUES (?, ?, ?, ?, ?, '0.00', ?, '0.00', '0.00', '₹', 'v1.0_direct_donation', 'settled', ?, 1, 1);
        """, (
            settlement_id, contrib_id, cause_id, event_id,
            f"{amount:.2f}", f"{amount:.2f}", datetime.utcnow().isoformat()
        ))

        cursor.execute("""
        INSERT INTO settlement_ledger (
            settlement_id, entry_type, account, amount, currency, balance_after, narrative
        ) VALUES (?, 'credit', 'cause_endowment', ?, '₹', ?, ?);
        """, (
            settlement_id, f"{amount:.2f}", f"{amount:.2f}",
            f"100% voluntary contribution to verified cause '{cause['title']}' by {payload.donor_name}"
        ))

        return ContributionResponse(
            id=contrib_id,
            causeId=cause["id"],
            causeTitle=cause["title"],
            eventId=payload.event_id or "direct-campaign",
            eventTitle="Voluntary Community Donation",
            performerName=payload.donor_name or "Anonymous Patron",
            venueName="Direct Impact Endowment",
            date=now_date,
            ticketsSold=0,
            grossProceeds=amount,
            pledgedPercentage=100.0,
            impactAmount=amount,
            currency="₹",
            isSimulated=True,
            campaignEligibility="verified_eligible",
            paymentStatus="simulated_cleared",
            settlementStatus="simulated_escrow",
            verificationStatus="verified",
            contributionType="voluntary_donation",
            paymentMethod=payload.payment_method or "simulated_direct",
            transactionRef=tx_ref,
        )
