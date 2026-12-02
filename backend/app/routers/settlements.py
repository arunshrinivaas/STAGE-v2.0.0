"""FastAPI Router for Deterministic Financial Settlements & Ledger Audits."""
from typing import Optional, Dict, Any, List
from decimal import Decimal
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field

from app.database import get_db
from app.services.auth import require_role
from app.services.financial_settlement import (
    DEFAULT_CAUSE_PCT,
    DEFAULT_PERFORMER_PCT,
    DEFAULT_VENUE_PCT,
    DEFAULT_MODEL_1_ALLOCATION,
    calculate_exact_allocation,
    execute_settlement,
    reconcile_settlement_ledger,
    backfill_settlements_for_contributions,
    inspect_settlement_formula_impact,
    validate_model_1_percentages,
    _hydrate_settlement_row,
)

router = APIRouter(prefix="/api/settlements", tags=["Financial Settlements & Ledger"])

class AllocationPreviewRequest(BaseModel):
    gross_amount: float = Field(..., gt=0)
    refunds_and_deductions: float = Field(0.0, ge=0)
    cause_pct: Optional[float] = Field(DEFAULT_CAUSE_PCT)
    performer_pct: Optional[float] = Field(DEFAULT_PERFORMER_PCT)
    venue_pct: Optional[float] = Field(DEFAULT_VENUE_PCT)
    platform_pct: Optional[float] = Field(0.0)

@router.post("/calculate-preview")
def preview_allocation(payload: AllocationPreviewRequest):
    """Preview exact deterministic Model 1 financial allocation on net distributable revenue."""
    c_pct = payload.cause_pct if payload.cause_pct is not None else DEFAULT_CAUSE_PCT
    p_pct = payload.performer_pct if payload.performer_pct is not None else DEFAULT_PERFORMER_PCT
    v_pct = payload.venue_pct if payload.venue_pct is not None else DEFAULT_VENUE_PCT
    plat_pct = payload.platform_pct if payload.platform_pct is not None else 0.0

    is_valid, err_msg = validate_model_1_percentages(c_pct, p_pct, v_pct, plat_pct)
    if not is_valid:
        raise HTTPException(status_code=400, detail=err_msg)

    try:
        rule = {
            "version": DEFAULT_MODEL_1_ALLOCATION["version"],
            "cause_pct": Decimal(str(c_pct)),
            "performer_pct": Decimal(str(p_pct)),
            "venue_pct": Decimal(str(v_pct)),
            "platform_pct": Decimal("0.00"),
        }
        alloc = calculate_exact_allocation(
            Decimal(str(payload.gross_amount)),
            split_rule=rule,
            refunds_and_deductions=Decimal(str(payload.refunds_and_deductions)),
        )
        return {
            "status": "success",
            "allocation": alloc,
            "disclaimer": "Simulated platform calculation on net distributable revenue. Allocation guaranteed exact to the cent.",
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/audit/formula-impact")
def get_formula_impact_audit(
    current_user: dict = Depends(require_role(["organiser", "admin"])),
):
    """Read-only inspection of persisted events and settlements showing legacy vs current 70/15/15 records."""
    return inspect_settlement_formula_impact()

@router.get("")
def list_settlements(
    status: Optional[str] = None,
    current_user: dict = Depends(require_role(["organiser", "admin", "provider"])),
):
    """List financial settlements across campaigns and events."""
    with get_db() as conn:
        cursor = conn.cursor()
        query = """
        SELECT s.*, c.title as campaign_title, e.title as event_title
        FROM financial_settlements s
        JOIN causes c ON s.campaign_id = c.id
        JOIN events e ON s.event_id = e.id
        """
        params = []
        if status:
            query += " WHERE s.status = ?"
            params.append(status)
        query += " ORDER BY s.created_at DESC LIMIT 50;"

        cursor.execute(query, params)
        rows = cursor.fetchall()
        return [_hydrate_settlement_row(conn, dict(r)) for r in rows]

@router.get("/{settlement_id}")
def get_settlement(
    settlement_id: str,
    current_user: dict = Depends(require_role(["organiser", "admin", "provider"])),
):
    """Retrieve full settlement details along with reconciliation report."""
    recon = reconcile_settlement_ledger(settlement_id)
    if not recon.get("reconciled") and "error" in recon:
        raise HTTPException(status_code=404, detail="Settlement not found")

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        SELECT s.*, c.title as campaign_title, e.title as event_title
        FROM financial_settlements s
        JOIN causes c ON s.campaign_id = c.id
        JOIN events e ON s.event_id = e.id
        WHERE s.id = ?;
        """, (settlement_id,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Settlement not found")
        hydrated_settlement = _hydrate_settlement_row(conn, dict(row))

    return {
        "settlement": hydrated_settlement,
        "reconciliation": recon,
    }

@router.post("/{settlement_id}/execute")
def execute_settlement_disbursement(
    settlement_id: str,
    current_user: dict = Depends(require_role(["organiser", "admin"])),
):
    """Execute settlement disbursement: debit clearing escrow and credit account ledgers."""
    success, message, record = execute_settlement(
        settlement_id=settlement_id,
        actor_id=current_user["id"],
    )
    if not success:
        raise HTTPException(status_code=400, detail=message)

    recon = reconcile_settlement_ledger(settlement_id)
    return {
        "status": "success",
        "message": message,
        "settlement": record,
        "reconciliation": recon,
    }

@router.get("/{settlement_id}/reconciliation")
def audit_settlement_ledger(
    settlement_id: str,
    current_user: dict = Depends(require_role(["organiser", "admin"])),
):
    """Audit endpoint: verify ledger equality and journal entries for a settlement."""
    recon = reconcile_settlement_ledger(settlement_id)
    if "error" in recon:
        raise HTTPException(status_code=404, detail=recon["error"])
    return recon

@router.post("/backfill")
def backfill(current_user: dict = Depends(require_role(["admin"]))):
    """Backfill settlements for all existing contributions."""
    created = backfill_settlements_for_contributions()
    return {"status": "success", "settlements_created": created}
