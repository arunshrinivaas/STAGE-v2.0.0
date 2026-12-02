"""FastAPI Router for Structured Municipal Benefit Intimation Letters."""
from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException
from app.database import get_db
from app.services.auth import require_role
from app.schemas.civic_document import (
    MunicipalIntimationGenerateRequest,
    MunicipalIntimationUpdateRequest,
    MunicipalIntimationStatusRequest,
    MunicipalIntimationResponse,
)
from app.services.municipal_letter_service import (
    _ensure_municipal_documents_table,
    _row_to_document,
    generate_municipal_intimation_document,
    update_municipal_intimation_document,
    transition_municipal_intimation_status,
)

router = APIRouter(prefix="/api/civic/intimation-letters", tags=["Civic Compliance Documents"])


@router.get("", response_model=List[MunicipalIntimationResponse])
def list_intimation_letters(
    current_user: Dict[str, Any] = Depends(require_role(["organiser", "admin"])),
):
    """List Municipal Benefit Intimation documents scoped to the authenticated organiser (or all for admin)."""
    actor_role = current_user.get("session_role") or current_user.get("role")
    with get_db() as conn:
        _ensure_municipal_documents_table(conn)
        cursor = conn.cursor()
        if actor_role == "admin":
            cursor.execute("SELECT * FROM municipal_intimation_documents ORDER BY updated_at DESC;")
        else:
            cursor.execute(
                "SELECT * FROM municipal_intimation_documents WHERE organiser_id = ? ORDER BY updated_at DESC;",
                (current_user["id"],),
            )
        return [_row_to_document(r) for r in cursor.fetchall()]


@router.get("/{doc_id}", response_model=MunicipalIntimationResponse)
def get_intimation_letter(
    doc_id: str,
    current_user: Dict[str, Any] = Depends(require_role(["organiser", "admin"])),
):
    """Retrieve a single Municipal Benefit Intimation document with ownership enforcement."""
    actor_role = current_user.get("session_role") or current_user.get("role")
    with get_db() as conn:
        _ensure_municipal_documents_table(conn)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM municipal_intimation_documents WHERE id = ?;", (doc_id,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Intimation document not found.")
        if actor_role != "admin" and row["organiser_id"] != current_user["id"]:
            raise HTTPException(status_code=403, detail="Forbidden: You do not have access to this document.")
        return _row_to_document(row)


@router.post("/generate", response_model=MunicipalIntimationResponse, status_code=201)
def generate_intimation_letter(
    payload: MunicipalIntimationGenerateRequest,
    current_user: Dict[str, Any] = Depends(require_role(["organiser", "admin"])),
):
    """Generate a structured Draft Municipal Benefit Intimation Letter with contradiction checks & RAG citations."""
    try:
        return generate_municipal_intimation_document(
            organiser_user=current_user,
            cause_id=payload.cause_id,
            event_id=payload.event_id,
            venue_id=payload.venue_id,
            event_date=payload.event_date,
            expected_attendance=payload.expected_attendance,
            recipient_input=payload.recipient.model_dump() if payload.recipient else None,
            use_gemini=payload.use_gemini,
            attendance_mode=payload.attendance_mode,
            seated_attendance=payload.seated_attendance,
            standing_attendance=payload.standing_attendance,
            mixed_capacity_limit=payload.mixed_capacity_limit,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/{doc_id}", response_model=MunicipalIntimationResponse)
def edit_intimation_letter(
    doc_id: str,
    payload: MunicipalIntimationUpdateRequest,
    current_user: Dict[str, Any] = Depends(require_role(["organiser", "admin"])),
):
    """Edit Draft intimation details or text, incrementing version and validating against structured records."""
    try:
        return update_municipal_intimation_document(
            doc_id=doc_id,
            organiser_user=current_user,
            rendered_text=payload.rendered_text,
            recipient_input=payload.recipient.model_dump() if payload.recipient else None,
            expected_attendance=payload.expected_attendance,
            event_date=payload.event_date,
            reason=payload.reason,
            attendance_mode=payload.attendance_mode,
            seated_attendance=payload.seated_attendance,
            standing_attendance=payload.standing_attendance,
            mixed_capacity_limit=payload.mixed_capacity_limit,
        )
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{doc_id}/status", response_model=MunicipalIntimationResponse)
def update_intimation_letter_status(
    doc_id: str,
    payload: MunicipalIntimationStatusRequest,
    current_user: Dict[str, Any] = Depends(require_role(["organiser", "admin", "municipal_authority"])),
):
    """Explicitly transition document lifecycle state (never allows organiser self-approval)."""
    try:
        return transition_municipal_intimation_status(
            doc_id=doc_id,
            organiser_user=current_user,
            target_status=payload.status,
            note=payload.note,
            approval_reference=payload.approval_reference,
            approval_authority=payload.approval_authority,
        )
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
