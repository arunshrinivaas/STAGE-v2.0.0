"""Structured Municipal Benefit Intimation Letter Generator & Validation Service.

Implements a strict ground-truth pipeline:
1. Retrieve authoritative campaign, organiser, event, venue, and financial records.
2. Validate required fields and detect capacity/recipient/credential contradictions.
3. Retrieve CivicAssist RAG references with explicit source-verification status.
4. Construct an immutable structured document data object.
5. Optionally invoke Gemini for formal prose rendering only (never as source of truth).
6. Validate rendered output against structured data (rejecting fabricated numbers/claims).
7. Persist Draft versions, support organiser editing, review, and explicit status transitions.
"""
import json
import re
import secrets
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from app.config import settings
from app.database import get_db
from app.agents.civic_assist.rag import retrieve_civic_guidance_rag
from app.services.event_metadata import extract_and_sanitize_event_metadata
from app.services.financial_settlement import (
    DEFAULT_CAUSE_PCT,
    DEFAULT_PERFORMER_PCT,
    DEFAULT_VENUE_PCT,
    resolve_model_1_allocation_state,
    _ensure_settlement_allocations_table,
)

CANONICAL_DOCUMENT_TITLE = "Intimation Regarding Proposed Public-Benefit Cultural Event"

ALLOWED_STATUS_TRANSITIONS: Dict[str, set] = {
    "Draft": {"Draft", "Reviewed by organiser"},
    "Reviewed by organiser": {"Draft", "Reviewed by organiser", "Submitted"},
    "Submitted": {"Submitted", "Acknowledged", "Approved", "Rejected"},
    "Acknowledged": {"Acknowledged", "Approved", "Rejected"},
    "Approved": {"Approved"},
    "Rejected": {"Rejected", "Draft"},
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ensure_municipal_documents_table(conn: Any) -> None:
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS municipal_intimation_documents (
        id TEXT PRIMARY KEY,
        cause_id TEXT REFERENCES causes(id) ON DELETE SET NULL,
        event_id TEXT REFERENCES events(id) ON DELETE SET NULL,
        venue_id TEXT REFERENCES stage_venues(id) ON DELETE SET NULL,
        organiser_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Draft' CHECK(status IN ('Draft', 'Reviewed by organiser', 'Submitted', 'Acknowledged', 'Approved', 'Rejected')),
        version INTEGER NOT NULL DEFAULT 1,
        structured_data_json TEXT NOT NULL,
        rendered_text TEXT NOT NULL,
        validation_report_json TEXT NOT NULL,
        rag_sources_json TEXT NOT NULL,
        generation_mode TEXT NOT NULL DEFAULT 'deterministic_template',
        model_used TEXT,
        reviewed_by TEXT,
        reviewed_at TIMESTAMP,
        submitted_at TIMESTAMP,
        status_history_json TEXT NOT NULL DEFAULT '[]',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)


def _build_authoritative_financial_data(
    conn: Any,
    event_row: Optional[Any],
    cause_row: Optional[Any],
) -> Dict[str, Any]:
    """Retrieve authoritative Model 1 / 2 / 3 financial configuration and actual settlement figures."""
    _ensure_settlement_allocations_table(conn)
    cursor = conn.cursor()

    if not event_row:
        # No specific event linked yet; show default Model 1 rule clearly without fabricating monetary amounts
        default_state = resolve_model_1_allocation_state(None, None, None)
        return {
            "event_model": "model_1_commercial",
            "is_default_configuration": True,
            "is_legacy_allocation": False,
            "allocation_source": default_state["allocation_source"],
            "revenue_base": "net_distributable_revenue",
            "cause_percentage": default_state["cause_percentage"],
            "performer_percentage": default_state["performer_percentage"],
            "venue_percentage": default_state["venue_percentage"],
            "platform_percentage": 0.0,
            "statutory_reserve_percentage": 0.0,
            "allocation_complete": True,
            "allocation_valid": True,
            "validation_error": None,
            "is_audited": False,
            "audit_status_label": "Platform configuration (not independently audited)",
            "has_settlement_records": False,
            "authoritative_totals": None,
            "summary_statement": default_state["summary_statement"],
        }

    meta, _ = extract_and_sanitize_event_metadata(event_row["description"])
    ev_keys = set(event_row.keys())
    ev_model = (
        event_row["event_model"]
        if "event_model" in ev_keys and event_row["event_model"]
        else meta.get("event_model") or "model_1_commercial"
    )
    tick_type = (
        event_row["ticketing_type"]
        if "ticketing_type" in ev_keys and event_row["ticketing_type"]
        else meta.get("ticketing_type")
    )

    if ev_model == "model_2_open_talent":
        return {
            "event_model": "model_2_open_talent",
            "ticketing_type": tick_type or "free_rsvp",
            "is_default_configuration": False,
            "revenue_base": "not_applicable",
            "cause_percentage": None,
            "performer_percentage": None,
            "venue_percentage": None,
            "platform_percentage": None,
            "allocation_complete": True,
            "is_audited": False,
            "audit_status_label": "Not applicable (free open-talent showcase)",
            "has_settlement_records": False,
            "authoritative_totals": None,
            "summary_statement": (
                "Model 2 Open Talent Showcase: Public admission is free (RSVP / open walk-in). "
                "No paid-event ticket revenue split applies."
            ),
        }

    if ev_model == "model_3_cause_driven":
        # Sum authoritative voluntary donations recorded for this event/cause if any
        cursor.execute("""
        SELECT COUNT(*) as cnt, COALESCE(SUM(impact_amount), 0.0) as total_donated
        FROM contributions
        WHERE event_id = ? AND tickets_sold = 0;
        """, (event_row["id"],))
        don_row = cursor.fetchone()
        total_donated = float(don_row["total_donated"]) if don_row else 0.0
        don_count = int(don_row["cnt"]) if don_row else 0
        currency = (cause_row["currency"] if cause_row and cause_row["currency"] else "₹")

        return {
            "event_model": "model_3_cause_driven",
            "ticketing_type": tick_type or "open_walkin",
            "is_default_configuration": False,
            "revenue_base": "voluntary_donations_only",
            "cause_percentage": 100.0,
            "performer_percentage": 0.0,
            "venue_percentage": 0.0,
            "platform_percentage": 0.0,
            "allocation_complete": True,
            "is_audited": False,
            "audit_status_label": "Platform ledger record (not externally audited)",
            "has_settlement_records": don_count > 0,
            "authoritative_totals": {
                "currency": currency,
                "voluntary_donation_count": don_count,
                "voluntary_donations_total": round(total_donated, 2),
            } if don_count > 0 else None,
            "summary_statement": (
                "Model 3 Cause-Driven Community Performance: Admission and RSVP passes are separate from "
                "voluntary donations. Any voluntary donations are allocated 100% to the cause endowment "
                "with zero platform, performer, or venue deductions."
            ),
        }

    # Model 1 Commercial / Public-Benefit Fundraising — resolved via single authoritative helper
    c_pct = float(event_row["cause_percentage"]) if event_row["cause_percentage"] is not None else None
    p_pct = float(meta["performer_percentage"]) if meta.get("performer_percentage") is not None else None
    v_pct = float(meta["venue_percentage"]) if meta.get("venue_percentage") is not None else None
    plat_pct = float(meta.get("platform_percentage") or 0.0)
    reserve_pct = float(meta.get("statutory_reserve_percentage") or 0.0)

    alloc_state = resolve_model_1_allocation_state(
        cause_pct=c_pct,
        performer_pct=p_pct,
        venue_pct=v_pct,
        platform_pct=plat_pct,
        statutory_reserve_pct=reserve_pct,
    )
    eff_c = alloc_state["cause_percentage"]
    eff_p = alloc_state["performer_percentage"]
    eff_v = alloc_state["venue_percentage"]
    alloc_complete = alloc_state["allocation_complete"]

    # Retrieve real active settlements (excluding reversed) for this event
    cursor.execute("""
    SELECT fs.id, fs.gross_amount, fs.performer_share, fs.cause_share, fs.platform_fee, fs.status,
           fs.calculation_version, fs.currency,
           sa.refunds_and_deductions, sa.net_distributable_amount, sa.venue_share
    FROM financial_settlements fs
    LEFT JOIN settlement_allocations sa ON sa.settlement_id = fs.id
    WHERE fs.event_id = ? AND fs.status IN ('pending', 'approved', 'settled');
    """, (event_row["id"],))
    stl_rows = cursor.fetchall()

    totals = None
    if stl_rows:
        g_sum = Decimal("0.00")
        d_sum = Decimal("0.00")
        n_sum = Decimal("0.00")
        c_sum = Decimal("0.00")
        p_sum = Decimal("0.00")
        v_sum = Decimal("0.00")
        for r in stl_rows:
            gross_val = Decimal(str(r["gross_amount"]))
            ded_val = Decimal(str(r["refunds_and_deductions"] or "0.00"))
            net_val = Decimal(str(r["net_distributable_amount"] or gross_val))
            g_sum += gross_val
            d_sum += ded_val
            n_sum += net_val
            c_sum += Decimal(str(r["cause_share"]))
            p_sum += Decimal(str(r["performer_share"]))
            v_sum += Decimal(str(r["venue_share"] or "0.00"))
        totals = {
            "settlement_count": len(stl_rows),
            "currency": stl_rows[0]["currency"] or "₹",
            "gross_amount": float(g_sum),
            "refunds_and_deductions": float(d_sum),
            "net_distributable_amount": float(n_sum),
            "cause_share": float(c_sum),
            "performer_share": float(p_sum),
            "venue_share": float(v_sum),
            "statuses": sorted(list({r["status"] for r in stl_rows})),
        }

    return {
        "event_model": "model_1_commercial",
        "ticketing_type": tick_type or "paid_pass",
        "is_default_configuration": alloc_state["is_default_configuration"],
        "is_legacy_allocation": alloc_state["is_legacy_allocation"],
        "allocation_source": alloc_state["allocation_source"],
        "revenue_base": "net_distributable_revenue",
        "cause_percentage": eff_c,
        "performer_percentage": eff_p,
        "venue_percentage": eff_v,
        "platform_percentage": alloc_state["platform_percentage"],
        "statutory_reserve_percentage": alloc_state["statutory_reserve_percentage"],
        "total_percentage": alloc_state["total_percentage"],
        "allocation_complete": alloc_complete,
        "allocation_valid": alloc_state["allocation_valid"],
        "validation_error": alloc_state["validation_error"],
        "is_audited": False,
        "audit_status_label": "Authoritative platform records (not externally audited)",
        "has_settlement_records": bool(stl_rows),
        "authoritative_totals": totals,
        "summary_statement": alloc_state["summary_statement"],
    }


def _collect_rag_references(venue_name: str, venue_type: str, city: str) -> Dict[str, Any]:
    """Query CivicAssist RAG for relevant sample/verified civic references."""
    query = f"{venue_name} {venue_type} {city} municipal cultural event permissions curfew noise safety"
    rag_res = retrieve_civic_guidance_rag(
        query=query,
        city=city or None,
        venue_type=venue_type or None,
        max_evidence_items=4,
    )
    evidence = rag_res.get("retrieved_evidence", [])
    citations: List[Dict[str, Any]] = []
    has_verified_official = False

    for item in evidence:
        doc_status = item.get("document_status") or rag_res.get("document_status") or "UNVERIFIED_SAMPLE_GUIDANCE_FOR_SIMULATION_ONLY"
        is_official = (doc_status == "VERIFIED_OFFICIAL_SOURCE")
        if is_official:
            has_verified_official = True
        citations.append({
            "document_id": item.get("document_id"),
            "document_title": item.get("document_title"),
            "issuing_authority": item.get("jurisdiction"),
            "section_id": item.get("section_id"),
            "heading": item.get("heading"),
            "source_file": item.get("source_file"),
            "version": item.get("version"),
            "effective_date": item.get("effective_date"),
            "document_status": doc_status,
            "is_verified_official": is_official,
            "excerpt": item.get("excerpt"),
            "citation": item.get("citation"),
            "similarity_score": item.get("similarity_score"),
        })

    if not citations:
        verification_notice = (
            "No matching civic guidance document was found for this venue/city. "
            "Applicable municipal, police, fire, and sound requirements require independent verification with local authorities."
        )
    elif not has_verified_official:
        verification_notice = (
            "Only unverified sample planning guidance (UNVERIFIED_SAMPLE_GUIDANCE_FOR_SIMULATION_ONLY) exists in CivicAssist. "
            "Applicable noise limits, curfews, permissions, and filing procedures require independent verification with the competent local authority."
        )
    else:
        verification_notice = "Verified official source citations retrieved."

    return {
        "retrieval_mode": rag_res.get("retrieval_mode"),
        "insufficient_evidence": rag_res.get("insufficient_evidence", len(citations) == 0),
        "has_verified_official_sources": has_verified_official,
        "requires_independent_verification": not has_verified_official,
        "verification_notice": verification_notice,
        "citations": citations,
    }


def _build_structured_document_data(
    conn: Any,
    organiser_user: Dict[str, Any],
    cause_id: Optional[str],
    event_id: Optional[str],
    venue_id: Optional[str],
    event_date: Optional[str],
    expected_attendance: Optional[int],
    recipient_input: Optional[Dict[str, Any]],
    attendance_mode: Optional[str] = None,
    seated_attendance: Optional[int] = None,
    standing_attendance: Optional[int] = None,
    mixed_capacity_limit: Optional[int] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Retrieve authoritative records, validate contradictions, and assemble structured data + validation report."""
    cursor = conn.cursor()

    # 1. Campaign lookup (no fabrication)
    cause_row = None
    if cause_id:
        cursor.execute("SELECT * FROM causes WHERE id = ?;", (cause_id,))
        cause_row = cursor.fetchone()
        if not cause_row:
            raise ValueError(f"Campaign '{cause_id}' not found.")

    # 2. Event lookup
    event_row = None
    if event_id:
        cursor.execute("SELECT * FROM events WHERE id = ?;", (event_id,))
        event_row = cursor.fetchone()
        if not event_row:
            raise ValueError(f"Event '{event_id}' not found.")

    # 3. Venue lookup (from explicit venue_id or linked event.venue_id)
    target_venue_id = venue_id or (event_row["venue_id"] if event_row else None)
    venue_row = None
    if target_venue_id:
        cursor.execute("SELECT * FROM stage_venues WHERE id = ?;", (target_venue_id,))
        venue_row = cursor.fetchone()

    # 4. Recipient validation (never combine unrelated authorities)
    rec = recipient_input or {}
    authority_name = (rec.get("authority_name") or "").strip() or None
    department = (rec.get("department") or "").strip() or None
    rec_address = (rec.get("address") or "").strip() or None

    missing_fields: List[str] = []
    contradictions: List[Dict[str, Any]] = []
    warnings: List[str] = []

    if not authority_name:
        missing_fields.append("Recipient municipal authority (organiser input required)")
    elif "&" in authority_name and ("district magistrate" in authority_name.lower() or "commissioner" in authority_name.lower()):
        contradictions.append({
            "code": "combined_unrelated_authorities",
            "message": "Specify a single relevant municipal authority rather than combining unrelated authorities.",
        })

    if not rec_address:
        missing_fields.append("Verified recipient office address (organiser input required)")

    # 5. Organiser & campaign details
    organiser_name = organiser_user.get("name") or (cause_row["organizer_name"] if cause_row else None)
    organisation_name = cause_row["organizer_name"] if cause_row else None
    organisation_type = cause_row["organizer_type"] if cause_row else None
    platform_vetted = bool(cause_row["organizer_verified"]) if cause_row else False

    if not cause_row:
        missing_fields.append("Beneficiary campaign record (causeId required)")

    # 6. Event & venue details + Capacity validation
    event_title = event_row["title"] if event_row else None
    eff_date = (event_date or (event_row["date"] if event_row else "")).strip() or None
    eff_time = event_row["time"] if event_row else None
    venue_name = venue_row["name"] if venue_row else (event_row["venue_name"] if event_row else None)
    venue_address = venue_row["address"] if venue_row else None
    venue_neighborhood = venue_row["neighborhood"] if venue_row else (event_row["neighborhood"] if event_row else None)
    venue_city = venue_row["city"] if venue_row else (event_row["city"] if event_row else None)
    venue_type = venue_row["venue_type"] if venue_row else ""

    seated_capacity = int(venue_row["seated_capacity"]) if venue_row and venue_row["seated_capacity"] is not None else None
    standing_capacity = int(venue_row["standing_capacity"]) if venue_row and venue_row["standing_capacity"] is not None else None
    event_total_seats = int(event_row["total_seats"]) if event_row and event_row["total_seats"] is not None else None
    event_meta, _ = extract_and_sanitize_event_metadata(event_row["description"]) if event_row else ({}, "")

    # Explicit attendance configuration only — never infer from is_indoor or venue_type
    raw_mode = attendance_mode if attendance_mode is not None else event_meta.get("attendance_mode")
    eff_attendance_mode = str(raw_mode).strip().lower() if raw_mode else None
    eff_seated_att = seated_attendance if seated_attendance is not None else event_meta.get("seated_attendance")
    eff_standing_att = standing_attendance if standing_attendance is not None else event_meta.get("standing_attendance")
    eff_mixed_cap = mixed_capacity_limit if mixed_capacity_limit is not None else event_meta.get("mixed_capacity_limit")

    eff_attendance = expected_attendance if expected_attendance is not None else event_total_seats

    if not event_title:
        missing_fields.append("Event title / linked showcase record")
    if not eff_date:
        missing_fields.append("Event date")
    if not venue_name or not venue_address:
        missing_fields.append("Verified venue name and street address")
    if eff_attendance is None:
        missing_fields.append("Expected attendance count")

    # Authoritative attendance-mode & venue capacity validation
    capacity_valid = True
    attendance_mode_valid = True
    capacity_rule_applied = "Not validated"

    if not eff_attendance_mode:
        attendance_mode_valid = False
        capacity_valid = False
        capacity_rule_applied = "Missing attendance mode (seated, standing, or mixed organiser input required)"
        missing_fields.append(
            "Attendance configuration mode ('seated', 'standing', or 'mixed' — organiser input required before submission)"
        )
    elif eff_attendance_mode not in ("seated", "standing", "mixed"):
        attendance_mode_valid = False
        capacity_valid = False
        capacity_rule_applied = f"Unsupported attendance mode '{eff_attendance_mode}'"
        contradictions.append({
            "code": "invalid_attendance_mode",
            "message": f"Invalid attendance mode '{eff_attendance_mode}'. Must be 'seated', 'standing', or 'mixed'.",
        })
    elif eff_attendance_mode == "seated":
        capacity_rule_applied = f"Seated mode compared against venue seated capacity ({seated_capacity})"
        if seated_capacity is None:
            capacity_valid = False
            missing_fields.append("Venue seated capacity required to validate seated attendance")
        elif eff_attendance is not None and eff_attendance > seated_capacity:
            capacity_valid = False
            contradictions.append({
                "code": "attendance_exceeds_seated_capacity",
                "message": (
                    f"Capacity contradiction: Expected seated attendance ({eff_attendance}) exceeds "
                    f"venue '{venue_name}' seated capacity ({seated_capacity}). "
                    "Reduce expected attendance, switch attendance mode if venue supports standing, or choose a larger venue."
                ),
                "expected_attendance": eff_attendance,
                "venue_capacity": seated_capacity,
                "attendance_mode": "seated",
            })
        elif event_total_seats is not None and eff_attendance is not None and eff_attendance > event_total_seats:
            capacity_valid = False
            contradictions.append({
                "code": "attendance_exceeds_event_capacity",
                "message": (
                    f"Capacity contradiction: Expected attendance ({eff_attendance}) exceeds "
                    f"scheduled event seat capacity ({event_total_seats})."
                ),
                "expected_attendance": eff_attendance,
                "event_capacity": event_total_seats,
            })
    elif eff_attendance_mode == "standing":
        capacity_rule_applied = f"Standing mode compared against venue standing capacity ({standing_capacity})"
        if standing_capacity is None:
            capacity_valid = False
            missing_fields.append("Venue standing capacity required to validate standing attendance")
        elif eff_attendance is not None and eff_attendance > standing_capacity:
            capacity_valid = False
            contradictions.append({
                "code": "attendance_exceeds_standing_capacity",
                "message": (
                    f"Capacity contradiction: Expected standing attendance ({eff_attendance}) exceeds "
                    f"venue '{venue_name}' standing capacity ({standing_capacity})."
                ),
                "expected_attendance": eff_attendance,
                "venue_capacity": standing_capacity,
                "attendance_mode": "standing",
            })
        elif event_total_seats is not None and eff_attendance is not None and eff_attendance > event_total_seats:
            capacity_valid = False
            contradictions.append({
                "code": "attendance_exceeds_event_capacity",
                "message": (
                    f"Capacity contradiction: Expected attendance ({eff_attendance}) exceeds "
                    f"scheduled event seat capacity ({event_total_seats})."
                ),
                "expected_attendance": eff_attendance,
                "event_capacity": event_total_seats,
            })
    elif eff_attendance_mode == "mixed":
        # Explicit supported mixed-capacity rule: requires seated + standing split AND explicit mixed_capacity_limit
        capacity_rule_applied = (
            "Explicit mixed-capacity rule (seated_attendance + standing_attendance == total, "
            "seated_attendance <= seated_capacity, total <= mixed_capacity_limit <= standing_capacity)"
        )
        if eff_seated_att is None or eff_standing_att is None or eff_mixed_cap is None:
            capacity_valid = False
            missing_fields.append(
                "Mixed attendance requires explicit seatedAttendance, standingAttendance, and mixedCapacityLimit"
            )
        else:
            split_total = int(eff_seated_att) + int(eff_standing_att)
            if eff_attendance is not None and split_total != eff_attendance:
                capacity_valid = False
                contradictions.append({
                    "code": "mixed_attendance_split_mismatch",
                    "message": (
                        f"Mixed capacity mismatch: seated ({eff_seated_att}) + standing ({eff_standing_att}) "
                        f"= {split_total}, which does not match expected total attendance ({eff_attendance})."
                    ),
                })
            if seated_capacity is not None and int(eff_seated_att) > seated_capacity:
                capacity_valid = False
                contradictions.append({
                    "code": "mixed_seated_exceeds_seated_capacity",
                    "message": (
                        f"Capacity contradiction: Seated portion ({eff_seated_att}) exceeds "
                        f"venue '{venue_name}' seated capacity ({seated_capacity})."
                    ),
                })
            if standing_capacity is not None and int(eff_mixed_cap) > standing_capacity:
                capacity_valid = False
                contradictions.append({
                    "code": "mixed_limit_exceeds_venue_envelope",
                    "message": (
                        f"Invalid mixed capacity rule: configured mixedCapacityLimit ({eff_mixed_cap}) cannot exceed "
                        f"venue standing envelope ({standing_capacity})."
                    ),
                })
            if split_total > int(eff_mixed_cap):
                capacity_valid = False
                contradictions.append({
                    "code": "mixed_total_exceeds_mixed_limit",
                    "message": (
                        f"Capacity contradiction: Combined mixed attendance ({split_total}) exceeds "
                        f"explicit mixed capacity limit ({eff_mixed_cap})."
                    ),
                })

    # 7. Authoritative financials
    financial_data = _build_authoritative_financial_data(conn, event_row, cause_row)
    if financial_data.get("allocation_complete") is False or financial_data.get("allocation_valid") is False:
        err_detail = financial_data.get("validation_error") or (
            "Model 1 event financial allocation is incomplete or inconsistent and must total 100% before submission."
        )
        contradictions.append({
            "code": "inconsistent_model_1_allocation" if financial_data.get("allocation_source") == "inconsistent_allocation" else "incomplete_model_1_allocation",
            "message": err_detail,
        })

    # 8. CivicAssist RAG references
    rag_data = _collect_rag_references(
        venue_name=venue_name or "",
        venue_type=venue_type,
        city=venue_city or "",
    )
    if rag_data["requires_independent_verification"]:
        warnings.append(rag_data["verification_notice"])

    # Never claim 80G/12A without verified evidence
    warnings.append(
        "Statutory 80G/12A tax-exemption status is not verified in STAGE records and must not be claimed without documentary proof."
    )
    warnings.append(
        "This intimation document is a draft for organiser review and is not a municipal permit, licence, approval, or statutory filing."
    )

    submission_ready = (len(missing_fields) == 0 and len(contradictions) == 0)

    structured_data: Dict[str, Any] = {
        "document_title": CANONICAL_DOCUMENT_TITLE,
        "generated_at": _now_iso(),
        "recipient": {
            "authority_name": authority_name,
            "department": department,
            "address": rec_address,
            "verified": bool(authority_name and rec_address),
            "needs_organiser_input": not bool(authority_name and rec_address),
        },
        "organiser_and_campaign": {
            "organiser_id": organiser_user.get("id"),
            "organiser_name": organiser_name,
            "organisation_name": organisation_name,
            "organisation_type": organisation_type,
            "platform_vetted": platform_vetted,
            "tax_exemption_80g_12a_verified": False,
            "campaign_id": cause_row["id"] if cause_row else None,
            "campaign_title": cause_row["title"] if cause_row else None,
            "cause_objective": (cause_row["tagline"] or cause_row["description"]) if cause_row else None,
            "beneficiary_info": cause_row["description"] if (cause_row and cause_row["description"]) else None,
        },
        "event_and_venue": {
            "event_id": event_row["id"] if event_row else None,
            "event_title": event_title,
            "event_model": financial_data.get("event_model"),
            "date": eff_date,
            "time": eff_time,
            "venue_id": venue_row["id"] if venue_row else None,
            "venue_name": venue_name,
            "venue_address": venue_address,
            "neighborhood": venue_neighborhood,
            "city": venue_city,
            "seated_capacity": seated_capacity,
            "standing_capacity": standing_capacity,
            "event_total_seats": event_total_seats,
            "expected_attendance": eff_attendance,
            "attendance_mode": eff_attendance_mode,
            "seated_attendance": eff_seated_att,
            "standing_attendance": eff_standing_att,
            "mixed_capacity_limit": eff_mixed_cap,
            "attendance_mode_valid": attendance_mode_valid,
            "capacity_rule_applied": capacity_rule_applied,
            "capacity_valid": capacity_valid,
        },
        "financial_transparency": financial_data,
        "civic_guidance": rag_data,
        "signatory": {
            "representative_name": organiser_name or "[Authorised Organiser Representative]",
            "role_title": "Authorised Organiser Representative",
            "organisation_name": organisation_name or "[Organising Body]",
            "platform_role_statement": (
                "Prepared using STAGE as a coordination workflow platform; STAGE is not a government or certifying authority."
            ),
        },
    }

    validation_report: Dict[str, Any] = {
        "submission_ready": submission_ready,
        "missing_fields": missing_fields,
        "contradictions": contradictions,
        "warnings": warnings,
        "capacity_valid": capacity_valid,
        "attendance_mode_valid": attendance_mode_valid,
        "allocation_valid": financial_data.get("allocation_complete", True) and financial_data.get("allocation_valid", True),
        "recipient_complete": bool(authority_name and rec_address),
    }

    return structured_data, validation_report


def render_structured_intimation_letter(
    structured_data: Dict[str, Any],
    validation_report: Dict[str, Any],
) -> str:
    """Deterministically render the factual Municipal Benefit Intimation Letter from structured data."""
    rec = structured_data["recipient"]
    org = structured_data["organiser_and_campaign"]
    ev = structured_data["event_and_venue"]
    fin = structured_data["financial_transparency"]
    civic = structured_data["civic_guidance"]
    sig = structured_data["signatory"]

    lines: List[str] = [
        CANONICAL_DOCUMENT_TITLE,
        "=" * len(CANONICAL_DOCUMENT_TITLE),
        "",
        "NOTICE: Draft for Organiser Review. This intimation is not a permit, licence, approval, or statutory certification.",
        "",
    ]

    if validation_report.get("contradictions") or validation_report.get("missing_fields"):
        lines.append("VALIDATION ALERTS (ACTION REQUIRED BEFORE SUBMISSION):")
        for c in validation_report.get("contradictions", []):
            lines.append(f"- [CONTRADICTION] {c['message']}")
        for m in validation_report.get("missing_fields", []):
            lines.append(f"- [MISSING INFORMATION] {m}")
        lines.append("")

    # A. Recipient details
    lines.extend([
        "A. RECIPIENT DETAILS",
        f"- Municipal Authority: {rec['authority_name'] or '[ORGANISER INPUT REQUIRED: Relevant Municipal Authority]'}",
        f"- Department: {rec['department'] or '[Organiser input required if applicable]'}",
        f"- Office Address: {rec['address'] or '[ORGANISER INPUT REQUIRED: Verified Office Address]'}",
        "",
    ])

    # B. Organiser and campaign details
    lines.extend([
        "B. ORGANISER AND CAMPAIGN DETAILS",
        f"- Organiser Representative: {org['organiser_name'] or '[Missing organiser name]'}",
        f"- Organisation: {org['organisation_name'] or '[Missing organisation name]'} ({org['organisation_type'] or 'Unverified type'})",
        f"- Platform Record Status: {'Platform-vetted organiser profile' if org['platform_vetted'] else 'Pending platform verification'} (Note: 80G/12A statutory tax registration is NOT verified in platform records)",
        f"- Campaign Name: {org['campaign_title'] or '[Missing campaign name]'}",
        f"- Cause Objective: {org['cause_objective'] or '[Not specified]'}",
    ])
    if org.get("beneficiary_info"):
        lines.append(f"- Beneficiary Record: {org['beneficiary_info']}")
    lines.append("")

    # C. Event and venue details
    cap_parts = []
    if ev.get("seated_capacity") is not None:
        cap_parts.append(f"{ev['seated_capacity']} seated")
    if ev.get("standing_capacity") is not None:
        cap_parts.append(f"{ev['standing_capacity']} standing")
    cap_str = " / ".join(cap_parts) if cap_parts else "Not specified in records"

    lines.extend([
        "C. EVENT AND VENUE DETAILS",
        f"- Event Name: {ev['event_title'] or '[Missing event name]'}",
        f"- Date & Schedule: {ev['date'] or '[Missing date]'}" + (f" at {ev['time']}" if ev.get("time") else ""),
        f"- Venue Name: {ev['venue_name'] or '[Missing venue]'}",
        f"- Verified Venue Address: {ev['venue_address'] or '[Missing verified address]'}"
        + (f", {ev['city']}" if ev.get("city") else ""),
        f"- Venue Capacity: {cap_str}"
        + (f" (Event seats configured: {ev['event_total_seats']})" if ev.get("event_total_seats") is not None else ""),
        f"- Attendance Configuration Mode: {ev['attendance_mode'].upper() if ev.get('attendance_mode') else '[ORGANISER INPUT REQUIRED: seated / standing / mixed]'}",
        f"- Expected Attendance: {ev['expected_attendance'] if ev.get('expected_attendance') is not None else '[Missing expected attendance]'}"
        + (
            f" (Seated: {ev['seated_attendance']}, Standing: {ev['standing_attendance']}, Mixed Limit: {ev['mixed_capacity_limit']})"
            if ev.get("attendance_mode") == "mixed" and ev.get("mixed_capacity_limit") is not None
            else ""
        ),
        f"- Capacity Validation Rule: {ev.get('capacity_rule_applied', 'Not evaluated')}",
        f"- Capacity Validation: {'PASSED' if ev.get('capacity_valid') else ('MISSING CONFIGURATION — Organiser attendance mode required' if not ev.get('attendance_mode_valid') else 'CONTRADICTION FLAGGED — Expected attendance exceeds applicable capacity')}",
        "",
    ])

    # D. Compliance and civic guidance
    lines.extend([
        "D. COMPLIANCE AND CIVIC GUIDANCE",
        f"- Verification Status: {civic['verification_notice']}",
    ])
    citations = civic.get("citations") or []
    if citations:
        for cit in citations:
            status_tag = "VERIFIED OFFICIAL" if cit.get("is_verified_official") else cit.get("document_status", "UNVERIFIED SAMPLE")
            lines.append(
                f"- Source [{cit.get('document_id')}] {cit.get('document_title')} "
                f"({cit.get('section_id')}: {cit.get('heading')}) | Authority: {cit.get('issuing_authority') or 'Unknown'} "
                f"| Classification: {status_tag}"
            )
            if cit.get("excerpt"):
                lines.append(f"  Reference Excerpt: \"{cit['excerpt']}\"")
    else:
        lines.append("- Retrieved Citations: None available for this jurisdiction/venue type. Applicable local rules require independent verification.")
    lines.append("")

    # E. Financial transparency
    lines.append("E. FINANCIAL TRANSPARENCY")
    if fin["event_model"] == "model_1_commercial":
        if fin.get("allocation_complete"):
            policy_label = (
                "Current Approved Model 1 Default (model_1_70_15_15_v1)"
                if fin.get("is_default_configuration")
                else "Legacy / Historical Event Allocation (distinct from current approved Model 1 default 70/15/15)"
            )
            lines.extend([
                f"- Event Model: Model 1 — Public-Benefit Fundraising Event",
                f"- Allocation Classification: {policy_label}",
                f"- Revenue Base: Net distributable revenue (after applicable refunds and approved deductions)",
                f"- Cause / Public Benefit: {fin['cause_percentage']:g}%",
                f"- Performer: {fin['performer_percentage']:g}%",
                f"- Venue Provider: {fin['venue_percentage']:g}%",
                f"- Platform Fee / Unapproved Deductions: 0%",
                f"- Total Allocated Percentage: 100%",
                f"- Audit Status: {fin['audit_status_label']}",
            ])
        else:
            lines.extend([
                f"- Event Model: Model 1 — Public-Benefit Fundraising Event",
                f"- Allocation Validation Status: BLOCKED / INCONSISTENT ALLOCATION",
                f"- Validation Error: {fin['summary_statement']}",
            ])

        totals = fin.get("authoritative_totals")
        if totals:
            curr = totals["currency"]
            lines.extend([
                f"- Authoritative Recorded Settlements ({totals['settlement_count']} record(s), status: {', '.join(totals['statuses'])}):",
                f"  Gross Proceeds: {curr}{totals['gross_amount']:,.2f} | Refunds & Deductions: {curr}{totals['refunds_and_deductions']:,.2f} | Net Distributable Revenue: {curr}{totals['net_distributable_amount']:,.2f}",
                f"  Cause Allocation: {curr}{totals['cause_share']:,.2f} | Performer Share: {curr}{totals['performer_share']:,.2f} | Venue Provider Share: {curr}{totals['venue_share']:,.2f}",
            ])
        else:
            lines.append("- Recorded Monetary Settlements: No finalized settlement transactions recorded yet for this event.")
    elif fin["event_model"] == "model_3_cause_driven":
        lines.extend([
            "- Event Model: Model 3 — Cause-Driven Community Performance",
            "- Voluntary Donations: Voluntary donations are separate from event admission/pass booking and allocated 100% to the cause endowment with zero deductions.",
            f"- Verification Note: {fin['audit_status_label']}",
        ])
        totals = fin.get("authoritative_totals")
        if totals:
            lines.append(
                f"- Recorded Voluntary Donations: {totals['voluntary_donation_count']} contribution(s) totaling "
                f"{totals['currency']}{totals['voluntary_donations_total']:,.2f} (100% to cause)."
            )
    else:
        lines.extend([
            "- Event Model: Model 2 — Open Talent Showcase",
            "- Admission & Financials: Free community admission / RSVP only. No paid-event revenue split applies.",
        ])
    lines.append("")

    # F. Signature and platform identity
    lines.extend([
        "F. AUTHORISED REPRESENTATIVE & PLATFORM IDENTITY",
        "Respectfully submitted for review/intimation only,",
        "",
        "_______________________________",
        f"Name: {sig['representative_name']}",
        f"Role: {sig['role_title']}",
        f"Organisation: {sig['organisation_name']}",
        f"Workflow Facilitation: {sig['platform_role_statement']}",
    ])

    return "\n".join(lines)


def validate_generated_letter_against_structured_data(
    rendered_text: str,
    structured_data: Dict[str, Any],
) -> Tuple[bool, List[str]]:
    """Validate rendered letter text against authoritative structured data to block hallucination or financial tampering."""
    errors: List[str] = []
    text_lower = rendered_text.lower()

    if CANONICAL_DOCUMENT_TITLE.lower() not in text_lower:
        errors.append(f"Missing canonical title: '{CANONICAL_DOCUMENT_TITLE}'.")

    # Forbidden claims when unverified / prohibited
    org = structured_data.get("organiser_and_campaign", {})
    if not org.get("tax_exemption_80g_12a_verified"):
        # Allow explicit negative disclaimer ("not verified"), forbid affirmative 80G/12A claims
        for pattern in [
            r"verified\s+80g",
            r"(?:80g|12a)\s*(?:/\s*(?:80g|12a)\s*)?(?:registered|certified|tax[- ]?exempt)",
            r"(?:registered|certified|exempt)\s+(?:under\s+)?(?:section\s+)?(?:80g|12a)",
            r"claim:\s*80g",
        ]:
            if re.search(pattern, text_lower):
                errors.append("Forbidden unverified 80G/12A registration claim detected.")
                break

    forbidden_phrases = [
        "verified via stage national cultural platform",
        "national cultural platform",
        "70/20/10",
        "statutory reserves",
        "statutory reserve",
        "government endorsed",
        "official municipal approval",
    ]
    for phrase in forbidden_phrases:
        if phrase in text_lower:
            errors.append(f"Forbidden misleading phrase detected: '{phrase}'.")

    fin = structured_data.get("financial_transparency", {})
    if not fin.get("is_audited") and "audited under" in text_lower:
        errors.append("Letter claims allocation was 'audited under' without an external audit record.")

    # Verify authoritative Model 1 percentages cannot be overridden by Gemini/edit
    if fin.get("event_model") == "model_1_commercial":
        if fin.get("allocation_complete"):
            c_pct = f"{fin['cause_percentage']:g}%"
            p_pct = f"{fin['performer_percentage']:g}%"
            v_pct = f"{fin['venue_percentage']:g}%"
            for label, pct_str in [("Cause", c_pct), ("Performer", p_pct), ("Venue Provider", v_pct)]:
                if pct_str not in rendered_text:
                    errors.append(f"Authoritative {label} percentage ({pct_str}) missing or altered in letter.")
            if fin.get("is_legacy_allocation") and "current approved model 1 default" in text_lower and "distinct from current approved" not in text_lower:
                errors.append("Legacy event allocation cannot be presented as the current approved 70/15/15 default.")
        else:
            if "blocked / inconsistent allocation" not in text_lower and "incomplete" not in text_lower:
                errors.append("Inconsistent or incomplete Model 1 allocation cannot be edited to appear complete.")

    # Verify Model 3 100% donation rule
    if fin.get("event_model") == "model_3_cause_driven" and "100%" not in rendered_text:
        errors.append("Model 3 voluntary donation 100% cause allocation statement missing.")

    # Verify Model 2 does not contain paid revenue split percentages
    if fin.get("event_model") == "model_2_open_talent":
        if "paid-event" not in text_lower and "free" not in text_lower:
            errors.append("Model 2 free-admission statement missing.")

    # Verify organiser/campaign/venue names when present
    if org.get("campaign_title") and org["campaign_title"].lower() not in text_lower:
        errors.append("Authoritative campaign title missing from letter.")

    ev = structured_data.get("event_and_venue", {})
    if ev.get("venue_name") and ev["venue_name"].lower() not in text_lower:
        errors.append("Authoritative venue name missing from letter.")

    # Block fabricated document IDs not returned by RAG
    allowed_doc_ids = {c.get("document_id") for c in structured_data.get("civic_guidance", {}).get("citations", []) if c.get("document_id")}
    mentioned_doc_ids = set(re.findall(r"DOC-CIVIC-\d+", rendered_text))
    ungrounded_docs = mentioned_doc_ids - allowed_doc_ids
    if ungrounded_docs:
        errors.append(f"Ungrounded civic document references detected: {sorted(list(ungrounded_docs))}.")

    return len(errors) == 0, errors


def _format_prose_with_gemini(
    structured_data: Dict[str, Any],
    deterministic_draft: str,
) -> Tuple[str, str, Optional[str], Optional[str]]:
    """Use Gemini purely for formal language polishing when configured, strictly validated afterward."""
    if not settings.gemini_api_key:
        return deterministic_draft, "deterministic_template", None, None

    try:
        from google import genai
        client = genai.Client(api_key=settings.gemini_api_key)
        prompt = (
            "You are a formal municipal correspondence editor. Rewrite the draft letter below into crisp, "
            "formal official prose while obeying ALL rules:\n"
            "1. Keep the exact title: Intimation Regarding Proposed Public-Benefit Cultural Event\n"
            "2. Keep all exact section headers A through F, exact names, dates, capacities, percentages, and amounts.\n"
            "3. Never claim 80G/12A registration, never mention 'National Cultural Platform', never mention '70/20/10' or 'statutory reserves', never invent noise/curfew numbers or doc IDs.\n"
            "4. Never claim this letter is an approval, licence, permit, or audited statement.\n\n"
            f"STRUCTURED DATA (AUTHORITATIVE):\n{json.dumps(structured_data, indent=2)}\n\n"
            f"DRAFT TEXT:\n{deterministic_draft}"
        )
        resp = client.models.generate_content(
            model=settings.ai_model,
            contents=prompt,
        )
        candidate = (getattr(resp, "text", None) or "").strip()
        if not candidate:
            return deterministic_draft, "deterministic_template_fallback", settings.ai_model, "Empty Gemini response"

        ok, errs = validate_generated_letter_against_structured_data(candidate, structured_data)
        if not ok:
            return (
                deterministic_draft,
                "deterministic_template_post_validation_fallback",
                settings.ai_model,
                "; ".join(errs),
            )
        return candidate, "gemini_validated", settings.ai_model, None
    except Exception as exc:
        return deterministic_draft, "deterministic_template_fallback", settings.ai_model, str(exc)[:250]


def _row_to_document(row: Any) -> Dict[str, Any]:
    r = dict(row)
    return {
        "id": r["id"],
        "causeId": r["cause_id"],
        "eventId": r["event_id"],
        "venueId": r["venue_id"],
        "organiserId": r["organiser_id"],
        "title": r["title"],
        "status": r["status"],
        "version": r["version"],
        "structuredData": json.loads(r["structured_data_json"]),
        "renderedText": r["rendered_text"],
        "validationReport": json.loads(r["validation_report_json"]),
        "ragSources": json.loads(r["rag_sources_json"]),
        "generationMode": r["generation_mode"],
        "modelUsed": r["model_used"],
        "reviewedBy": r["reviewed_by"],
        "reviewedAt": r["reviewed_at"],
        "submittedAt": r["submitted_at"],
        "statusHistory": json.loads(r["status_history_json"] or "[]"),
        "createdAt": r["created_at"],
        "updatedAt": r["updated_at"],
    }


def generate_municipal_intimation_document(
    organiser_user: Dict[str, Any],
    cause_id: Optional[str] = None,
    event_id: Optional[str] = None,
    venue_id: Optional[str] = None,
    event_date: Optional[str] = None,
    expected_attendance: Optional[int] = None,
    recipient_input: Optional[Dict[str, Any]] = None,
    use_gemini: bool = False,
    attendance_mode: Optional[str] = None,
    seated_attendance: Optional[int] = None,
    standing_attendance: Optional[int] = None,
    mixed_capacity_limit: Optional[int] = None,
) -> Dict[str, Any]:
    """Generate and persist a structured v1 Draft Municipal Benefit Intimation Letter."""
    with get_db() as conn:
        _ensure_municipal_documents_table(conn)
        structured_data, validation_report = _build_structured_document_data(
            conn=conn,
            organiser_user=organiser_user,
            cause_id=cause_id,
            event_id=event_id,
            venue_id=venue_id,
            event_date=event_date,
            expected_attendance=expected_attendance,
            recipient_input=recipient_input,
            attendance_mode=attendance_mode,
            seated_attendance=seated_attendance,
            standing_attendance=standing_attendance,
            mixed_capacity_limit=mixed_capacity_limit,
        )

        deterministic_text = render_structured_intimation_letter(structured_data, validation_report)
        if use_gemini:
            rendered_text, gen_mode, model_used, fallback_reason = _format_prose_with_gemini(
                structured_data, deterministic_text
            )
            if fallback_reason:
                validation_report["gemini_fallback_reason"] = fallback_reason
        else:
            rendered_text = deterministic_text
            gen_mode = "deterministic_template"
            model_used = None

        post_ok, post_errs = validate_generated_letter_against_structured_data(rendered_text, structured_data)
        validation_report["post_generation_validated"] = post_ok
        if not post_ok:
            validation_report["post_generation_errors"] = post_errs
            rendered_text = deterministic_text
            gen_mode = "deterministic_template_enforced"

        doc_id = f"muni-{secrets.token_hex(6)}"
        now = _now_iso()
        history = [
            {
                "version": 1,
                "status": "Draft",
                "actor_id": organiser_user["id"],
                "actor_name": organiser_user.get("name"),
                "timestamp": now,
                "note": "Initial structured Draft generated.",
            }
        ]

        cursor = conn.cursor()
        cursor.execute("""
        INSERT INTO municipal_intimation_documents (
            id, cause_id, event_id, venue_id, organiser_id, title, status, version,
            structured_data_json, rendered_text, validation_report_json, rag_sources_json,
            generation_mode, model_used, status_history_json, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, 'Draft', 1, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """, (
            doc_id,
            structured_data["organiser_and_campaign"]["campaign_id"],
            structured_data["event_and_venue"]["event_id"],
            structured_data["event_and_venue"]["venue_id"],
            organiser_user["id"],
            CANONICAL_DOCUMENT_TITLE,
            json.dumps(structured_data),
            rendered_text,
            json.dumps(validation_report),
            json.dumps(structured_data["civic_guidance"].get("citations", [])),
            gen_mode,
            model_used,
            json.dumps(history),
            now,
            now,
        ))
        cursor.execute("SELECT * FROM municipal_intimation_documents WHERE id = ?;", (doc_id,))
        return _row_to_document(cursor.fetchone())


def update_municipal_intimation_document(
    doc_id: str,
    organiser_user: Dict[str, Any],
    rendered_text: Optional[str] = None,
    recipient_input: Optional[Dict[str, Any]] = None,
    expected_attendance: Optional[int] = None,
    event_date: Optional[str] = None,
    reason: Optional[str] = None,
    attendance_mode: Optional[str] = None,
    seated_attendance: Optional[int] = None,
    standing_attendance: Optional[int] = None,
    mixed_capacity_limit: Optional[int] = None,
) -> Dict[str, Any]:
    """Update draft recipient, attendance mode/count, or edited body text, bumping version & validating."""
    with get_db() as conn:
        _ensure_municipal_documents_table(conn)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM municipal_intimation_documents WHERE id = ?;", (doc_id,))
        row = cursor.fetchone()
        if not row:
            raise KeyError(f"Document '{doc_id}' not found.")

        actor_role = organiser_user.get("session_role") or organiser_user.get("role")
        if actor_role != "admin" and row["organiser_id"] != organiser_user["id"]:
            raise PermissionError("Forbidden: You do not own this intimation document.")

        if row["status"] in ("Submitted", "Acknowledged", "Approved"):
            raise ValueError(f"Cannot edit document in '{row['status']}' state.")

        prev_structured = json.loads(row["structured_data_json"])
        prev_rec = prev_structured.get("recipient", {})
        prev_ev = prev_structured.get("event_and_venue", {})
        eff_recipient = {
            "authority_name": (recipient_input or {}).get("authority_name") if recipient_input and "authority_name" in recipient_input else prev_rec.get("authority_name"),
            "department": (recipient_input or {}).get("department") if recipient_input and "department" in recipient_input else prev_rec.get("department"),
            "address": (recipient_input or {}).get("address") if recipient_input and "address" in recipient_input else prev_rec.get("address"),
        }
        eff_att = expected_attendance if expected_attendance is not None else prev_ev.get("expected_attendance")
        eff_date = event_date if event_date is not None else prev_ev.get("date")
        eff_mode = attendance_mode if attendance_mode is not None else prev_ev.get("attendance_mode")
        eff_seated = seated_attendance if seated_attendance is not None else prev_ev.get("seated_attendance")
        eff_standing = standing_attendance if standing_attendance is not None else prev_ev.get("standing_attendance")
        eff_mixed_cap = mixed_capacity_limit if mixed_capacity_limit is not None else prev_ev.get("mixed_capacity_limit")

        new_structured, new_validation = _build_structured_document_data(
            conn=conn,
            organiser_user=organiser_user,
            cause_id=row["cause_id"],
            event_id=row["event_id"],
            venue_id=row["venue_id"],
            event_date=eff_date,
            expected_attendance=eff_att,
            recipient_input=eff_recipient,
            attendance_mode=eff_mode,
            seated_attendance=eff_seated,
            standing_attendance=eff_standing,
            mixed_capacity_limit=eff_mixed_cap,
        )

        if rendered_text is not None:
            ok, errs = validate_generated_letter_against_structured_data(rendered_text, new_structured)
            if not ok:
                raise ValueError("Edited letter violates authoritative data: " + "; ".join(errs))
            final_text = rendered_text
        else:
            final_text = render_structured_intimation_letter(new_structured, new_validation)

        new_version = int(row["version"]) + 1
        now = _now_iso()
        history = json.loads(row["status_history_json"] or "[]")
        history.append({
            "version": new_version,
            "status": "Draft",
            "actor_id": organiser_user["id"],
            "actor_name": organiser_user.get("name"),
            "timestamp": now,
            "note": reason or "Organiser updated draft details.",
        })

        cursor.execute("""
        UPDATE municipal_intimation_documents
        SET status = 'Draft',
            version = ?,
            structured_data_json = ?,
            rendered_text = ?,
            validation_report_json = ?,
            rag_sources_json = ?,
            status_history_json = ?,
            updated_at = ?
        WHERE id = ?;
        """, (
            new_version,
            json.dumps(new_structured),
            final_text,
            json.dumps(new_validation),
            json.dumps(new_structured["civic_guidance"].get("citations", [])),
            json.dumps(history),
            now,
            doc_id,
        ))
        cursor.execute("SELECT * FROM municipal_intimation_documents WHERE id = ?;", (doc_id,))
        return _row_to_document(cursor.fetchone())


def transition_municipal_intimation_status(
    doc_id: str,
    organiser_user: Dict[str, Any],
    target_status: str,
    note: Optional[str] = None,
    approval_reference: Optional[str] = None,
    approval_authority: Optional[str] = None,
) -> Dict[str, Any]:
    """Transition document lifecycle status explicitly with validation & non-self-approval checks."""
    with get_db() as conn:
        _ensure_municipal_documents_table(conn)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM municipal_intimation_documents WHERE id = ?;", (doc_id,))
        row = cursor.fetchone()
        if not row:
            raise KeyError(f"Document '{doc_id}' not found.")

        actor_role = organiser_user.get("session_role") or organiser_user.get("role")
        if actor_role not in ("admin", "municipal_authority") and row["organiser_id"] != organiser_user["id"]:
            raise PermissionError("Forbidden: You do not own this intimation document.")

        # Safeguard: Organisers cannot self-approve or adjudicate municipal authority decisions
        if target_status in ("Approved", "Rejected") and actor_role not in ("admin", "municipal_authority"):
            raise PermissionError(
                f"Forbidden: Organisers cannot mark a municipal intimation document as '{target_status}'. "
                "Approval requires an authorised municipal authority or administrator with evidenced external verification."
            )

        current_status = row["status"]
        if target_status not in ALLOWED_STATUS_TRANSITIONS.get(current_status, set()):
            raise ValueError(f"Invalid status transition from '{current_status}' to '{target_status}'.")

        validation = json.loads(row["validation_report_json"])
        if target_status in ("Submitted", "Acknowledged", "Approved") and not validation.get("submission_ready"):
            issues = validation.get("missing_fields", []) + [c["message"] for c in validation.get("contradictions", [])]
            raise ValueError(
                "Document is not submission-ready. Resolve issues first: " + "; ".join(issues)
            )

        if target_status == "Approved":
            evidenced = bool((approval_reference or "").strip() or (approval_authority or "").strip() or (note or "").strip())
            if not evidenced:
                raise ValueError(
                    "Approval requires external authority verification evidence (approvalReference, approvalAuthority, or verification note)."
                )

        now = _now_iso()
        reviewed_by = row["reviewed_by"]
        reviewed_at = row["reviewed_at"]
        submitted_at = row["submitted_at"]

        if target_status == "Reviewed by organiser":
            reviewed_by = organiser_user.get("name") or organiser_user["id"]
            reviewed_at = now
        elif target_status == "Submitted":
            submitted_at = now

        history_note = note or f"Status transitioned to {target_status}."
        if target_status == "Acknowledged":
            history_note = f"{history_note} (Receipt acknowledgement recorded — not municipal approval.)"
        elif target_status == "Approved" and (approval_reference or approval_authority):
            history_note = f"{history_note} [Authority: {approval_authority or 'Authorised Official'}, Ref: {approval_reference or 'verified'}]"

        history = json.loads(row["status_history_json"] or "[]")
        history.append({
            "version": int(row["version"]),
            "status": target_status,
            "actor_id": organiser_user["id"],
            "actor_name": organiser_user.get("name"),
            "actor_role": actor_role,
            "timestamp": now,
            "note": history_note,
        })

        cursor.execute("""
        UPDATE municipal_intimation_documents
        SET status = ?,
            reviewed_by = ?,
            reviewed_at = ?,
            submitted_at = ?,
            status_history_json = ?,
            updated_at = ?
        WHERE id = ?;
        """, (
            target_status,
            reviewed_by,
            reviewed_at,
            submitted_at,
            json.dumps(history),
            now,
            doc_id,
        ))
        cursor.execute("SELECT * FROM municipal_intimation_documents WHERE id = ?;", (doc_id,))
        return _row_to_document(cursor.fetchone())
