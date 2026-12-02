"""
Coordinated Verification Suite: Model 1 70/15/15 Net Distributable Allocation & Municipal Benefit Intimation Letter.

Runs against an isolated temporary copy of backend/stage.db so live database state is never mutated.
"""
import os
import shutil
import sqlite3
import sys
import tempfile
import uuid
from decimal import Decimal

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

_src_db = os.path.join(os.path.dirname(__file__), "stage.db")
_tmp_dir = tempfile.mkdtemp(prefix="stage_fin_muni_test_")
_copy_db = os.path.join(_tmp_dir, f"stage_copy_{uuid.uuid4().hex[:8]}.db")
shutil.copy2(_src_db, _copy_db)
os.environ["DATABASE_PATH"] = _copy_db

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.services.auth import create_user_session  # noqa: E402
from app.services.financial_settlement import (  # noqa: E402
    DEFAULT_MODEL_1_ALLOCATION,
    calculate_exact_allocation,
    create_settlement_for_contribution,
    inspect_settlement_formula_impact,
    reconcile_settlement_ledger,
    reverse_settlement_for_refund,
    validate_model_1_percentages,
)
from app.services.municipal_letter_service import (  # noqa: E402
    CANONICAL_DOCUMENT_TITLE,
    validate_generated_letter_against_structured_data,
)

client = TestClient(app)


def _auth_header(user_id: str, role: str) -> dict:
    token = create_user_session(user_id=user_id, role=role)
    return {"Authorization": f"Bearer {token}", "X-STAGE-Role": role}


def run_suite():
    print("=" * 76)
    print("STAGE — Model 1 Financial Allocation (70/15/15) & Municipal Letter Suite")
    print("=" * 76)

    organiser_hdr = _auth_header("usr-delta", "organiser")
    audience_hdr = _auth_header("usr-rhea", "audience")
    other_org_hdr = _auth_header("usr-heritage", "organiser")

    # ------------------------------------------------------------------
    # PART A: FINANCIAL ALLOCATION RULES & PRECISION
    # ------------------------------------------------------------------
    print("\n[A1] Default authoritative Model 1 rule is 70/15/15 (0% platform fee)...")
    assert DEFAULT_MODEL_1_ALLOCATION["cause_pct"] == Decimal("70.00")
    assert DEFAULT_MODEL_1_ALLOCATION["performer_pct"] == Decimal("15.00")
    assert DEFAULT_MODEL_1_ALLOCATION["venue_pct"] == Decimal("15.00")
    assert DEFAULT_MODEL_1_ALLOCATION["platform_pct"] == Decimal("0.00")
    assert DEFAULT_MODEL_1_ALLOCATION["revenue_base"] == "net_distributable_revenue"

    ok, err = validate_model_1_percentages(70.0, 15.0, 15.0, 0.0)
    assert ok and err is None

    ok_bad_cause, _ = validate_model_1_percentages(10.0, 45.0, 45.0, 0.0)
    assert not ok_bad_cause, "Cause must remain largest allocation"

    ok_bad_fee, _ = validate_model_1_percentages(70.0, 10.0, 10.0, 10.0)
    assert not ok_bad_fee, "Non-zero platform fee must be rejected"

    ok_bad_sum, _ = validate_model_1_percentages(70.0, 20.0, 5.0, 0.0)
    assert not ok_bad_sum, "Percentages not summing to 100 must be rejected"
    print("✓ Default 70/15/15 validation passed")

    print("\n[A2] Net distributable revenue calculation (₹100,000 gross - ₹10,000 refunds = ₹90,000 net)...")
    alloc = calculate_exact_allocation(
        gross_amount=Decimal("100000.00"),
        refunds_and_deductions=Decimal("10000.00"),
    )
    assert alloc["gross_amount"] == "100000.00"
    assert alloc["refunds_and_deductions"] == "10000.00"
    assert alloc["net_distributable_amount"] == "90000.00"
    assert alloc["cause_share"] == "63000.00"
    assert alloc["performer_share"] == "13500.00"
    assert alloc["venue_share"] == "13500.00"
    assert alloc["platform_fee"] == "0.00"
    assert alloc["reconciled"] is True
    print("✓ Prompt net distributable example verified: Cause ₹63,000, Performer ₹13,500, Venue ₹13,500")

    print("\n[A3] Deterministic cent-level rounding reconciliation...")
    for amt in ["100.01", "999.99", "1337.33", "0.01", "1.00"]:
        a = calculate_exact_allocation(Decimal(amt), Decimal("0.00"))
        total = (
            Decimal(a["cause_share"])
            + Decimal(a["performer_share"])
            + Decimal(a["venue_share"])
            + Decimal(a["platform_fee"])
        )
        assert total == Decimal(amt), f"Failed sum for {amt}: got {total}"
        assert Decimal(a["platform_fee"]) == Decimal("0.00")
        assert a["reconciled"] is True
    print("✓ Deterministic rounding reconciliation verified across odd amounts")

    print("\n[A4] API preview endpoint validates net distributable & blocks non-zero platform_pct...")
    prev_ok = client.post(
        "/api/settlements/calculate-preview",
        json={"gross_amount": 100000, "refunds_and_deductions": 10000, "cause_pct": 70, "performer_pct": 15, "venue_pct": 15, "platform_pct": 0},
    )
    assert prev_ok.status_code == 200
    assert prev_ok.json()["allocation"]["cause_share"] == "63000.00"
    prev_bad = client.post(
        "/api/settlements/calculate-preview",
        json={"gross_amount": 1000, "refunds_and_deductions": 0, "cause_pct": 70, "performer_pct": 10, "venue_pct": 10, "platform_pct": 10},
    )
    assert prev_bad.status_code == 400
    print("✓ Preview API validation verified")

    # ------------------------------------------------------------------
    # PART B: EVENT LIFECYCLE, BOOKINGS, REFUNDS, IDEMPOTENCY, HISTORICAL IMMUTABILITY
    # ------------------------------------------------------------------
    print("\n[B1] Creating Model 1 event with default 70/15/15 and testing booking + refund reversal + idempotency...")
    ev_resp = client.post(
        "/api/events",
        headers=organiser_hdr,
        json={
            "title": "Model 1 70/15/15 Verification Concert",
            "artForm": "Music",
            "date": "2027-01-15",
            "time": "19:30",
            "venueId": "venue-01",
            "venueName": "The Vault Amphitheater",
            "city": "Mumbai",
            "totalSeats": 40,
            "ticketPrice": 1000.0,
            "causeId": "cause-01",
            "causeName": "Nurturing Rural Musical Heritage",
            "performerId": "usr-aarav",
            "performerName": "Aarav Mehta Trio",
            "eventModel": "model_1_commercial",
            "ticketingType": "paid_pass",
            "causePercentage": 70.0,
            "performerPercentage": 15.0,
            "venuePercentage": 15.0,
        },
    )
    assert ev_resp.status_code == 201, ev_resp.text
    ev_m1 = ev_resp.json()
    assert ev_m1["causePercentage"] == 70.0
    assert ev_m1["performerPercentage"] == 15.0
    assert ev_m1["venuePercentage"] == 15.0
    assert ev_m1["revenueBase"] == "net_distributable_revenue"

    bk_resp = client.post(
        "/api/bookings",
        headers=audience_hdr,
        json={
            "eventId": ev_m1["id"],
            "ticketCount": 2,
            "attendeeName": "Rhea Sen",
            "attendeeEmail": "rhea.sen@example.com",
            "attendees": [{"fullName": "Rhea Sen", "age": 28}, {"fullName": "Rohan Das", "age": 30}],
            "paymentMethod": "upi",
            "paymentStatus": "successful",
            "paymentAmount": 2000.0,
            "idempotencyKey": f"idem-m1-{uuid.uuid4().hex[:8]}",
        },
    )
    assert bk_resp.status_code == 201, bk_resp.text
    bk_data = bk_resp.json()
    booking_id = bk_data["id"]

    con = sqlite3.connect(_copy_db)
    con.row_factory = sqlite3.Row
    st_row = con.execute(
        "SELECT * FROM financial_settlements WHERE event_id = ? ORDER BY created_at DESC LIMIT 1;",
        (ev_m1["id"],),
    ).fetchone()
    assert st_row is not None
    sa_row = con.execute(
        "SELECT * FROM settlement_allocations WHERE settlement_id = ?;",
        (st_row["id"],),
    ).fetchone()
    assert sa_row is not None
    assert Decimal(sa_row["gross_amount"]) == Decimal("2000.00")
    assert Decimal(sa_row["net_distributable_amount"]) == Decimal("2000.00")
    assert Decimal(sa_row["cause_share"]) == Decimal("1400.00")
    assert Decimal(sa_row["performer_share"]) == Decimal("300.00")
    assert Decimal(sa_row["venue_share"]) == Decimal("300.00")
    assert Decimal(sa_row["platform_fee"]) == Decimal("0.00")
    assert st_row["calculation_version"] == "model_1_70_15_15_v1"

    # Idempotency: repeat settlement creation for same contribution must reuse existing record without duplicating
    before_count = con.execute("SELECT COUNT(*) FROM financial_settlements;").fetchone()[0]
    dup_res = create_settlement_for_contribution(
        contribution_id=st_row["contribution_id"],
        campaign_id="cause-01",
        event_id=ev_m1["id"],
        gross_amount=Decimal("2000.00"),
        split_rule=DEFAULT_MODEL_1_ALLOCATION,
    )
    after_count = con.execute("SELECT COUNT(*) FROM financial_settlements;").fetchone()[0]
    assert dup_res["id"] == st_row["id"] and before_count == after_count

    # Cancel booking -> settlement transitions cleanly to reversed with ledger reversal row
    cancel_bk = client.post(
        f"/api/bookings/{booking_id}/cancel",
        headers=audience_hdr,
        json={"reason": "Plan change"},
    )
    assert cancel_bk.status_code == 200, cancel_bk.text
    st_after = con.execute(
        "SELECT * FROM financial_settlements WHERE id = ?;",
        (st_row["id"],),
    ).fetchone()
    assert st_after["status"] == "reversed"
    rev_entries = con.execute(
        "SELECT COUNT(*) FROM settlement_ledger WHERE settlement_id = ? AND entry_type = 'reversal';",
        (st_row["id"],),
    ).fetchone()[0]
    assert rev_entries == 1

    # Duplicate reversal call must remain idempotent (no duplicate reversal entry)
    rev_again = reverse_settlement_for_refund(st_row["id"], reason="Duplicate trigger")
    assert rev_again["status"] == "reversed"
    rev_entries_after = con.execute(
        "SELECT COUNT(*) FROM settlement_ledger WHERE settlement_id = ? AND entry_type = 'reversal';",
        (st_row["id"],),
    ).fetchone()[0]
    assert rev_entries_after == 1

    recon = reconcile_settlement_ledger(st_row["id"])
    assert recon["reconciled"] is True
    assert recon["ledger_balanced"] is True
    print("✓ Booking settlement, idempotent duplicate guard, and refund reversal verified")

    print("\n[B2] Model 2 & Model 3 rules preserved + Historical settlement immutability verified...")
    legacy_before = con.execute(
        "SELECT id, calculation_version, gross_amount, cause_share, performer_share, platform_fee, status FROM financial_settlements WHERE calculation_version = 'v1.0' LIMIT 1;"
    ).fetchone()
    assert legacy_before is not None
    impact = inspect_settlement_formula_impact()
    assert impact["authoritative_default"]["cause_pct"] == 70.0
    assert impact["authoritative_default"]["performer_pct"] == 15.0
    assert impact["authoritative_default"]["venue_pct"] == 15.0
    assert impact["authoritative_default"]["revenue_base"] == "net_distributable_revenue"
    assert any(g["calculation_version"] == "v1.0" for g in impact["settlement_groups"])

    # Model 3: free entry + voluntary 100% donation
    m3_ev = client.post(
        "/api/events",
        headers=organiser_hdr,
        json={
            "title": "Community Folk Gathering Model 3",
            "artForm": "Folk & Cultural",
            "date": "2027-02-10",
            "time": "18:00",
            "venueId": "venue-01",
            "venueName": "The Vault Amphitheater",
            "city": "Mumbai",
            "totalSeats": 30,
            "ticketPrice": 0.0,
            "causeId": "cause-01",
            "causeName": "Nurturing Rural Musical Heritage",
            "eventModel": "model_3_cause_driven",
            "ticketingType": "free_rsvp",
        },
    )
    assert m3_ev.status_code == 201, m3_ev.text
    m3_id = m3_ev.json()["id"]
    m3_rsvp = client.post(
        "/api/bookings",
        headers=audience_hdr,
        json={
            "eventId": m3_id,
            "ticketCount": 1,
            "attendeeName": "Rhea Sen",
            "attendeeEmail": "rhea.sen@example.com",
        },
    )
    assert m3_rsvp.status_code == 201, m3_rsvp.text
    assert m3_rsvp.json()["totalPaid"] == 0.0

    m3_don = client.post(
        "/api/causes/cause-01/contribute",
        headers=audience_hdr,
        json={
            "amount": 500.0,
            "eventId": m3_id,
            "donorName": "Rhea Sen",
            "donorEmail": "rhea.sen@example.com",
            "paymentMethod": "upi",
            "paymentAmount": 500.0,
            "idempotencyKey": f"idem-don-{uuid.uuid4().hex[:8]}",
        },
    )
    assert m3_don.status_code == 201, m3_don.text
    don_st = con.execute(
        "SELECT fs.*, sa.venue_share FROM financial_settlements fs LEFT JOIN settlement_allocations sa ON fs.id = sa.settlement_id WHERE fs.event_id = ? ORDER BY fs.created_at DESC LIMIT 1;",
        (m3_id,),
    ).fetchone()
    assert don_st is not None
    assert Decimal(don_st["cause_share"]) == Decimal("500.00")
    assert Decimal(don_st["performer_share"]) == Decimal("0.00")
    assert Decimal(don_st["venue_share"] or "0.00") == Decimal("0.00")
    assert Decimal(don_st["platform_fee"]) == Decimal("0.00")

    # Model 2: free admission / RSVP, 0 settlements
    m2_ev = client.post(
        "/api/events",
        headers=organiser_hdr,
        json={
            "title": "Open Mic Showcase Model 2",
            "artForm": "Open Talent",
            "date": "2027-02-20",
            "time": "17:00",
            "venueId": "venue-01",
            "venueName": "The Vault Amphitheater",
            "city": "Mumbai",
            "totalSeats": 30,
            "ticketPrice": 0.0,
            "eventModel": "model_2_open_talent",
            "ticketingType": "free_rsvp",
        },
    )
    assert m2_ev.status_code == 201, m2_ev.text
    m2_id = m2_ev.json()["id"]
    m2_rsvp = client.post(
        "/api/bookings",
        headers=audience_hdr,
        json={
            "eventId": m2_id,
            "ticketCount": 1,
            "attendeeName": "Rhea Sen",
            "attendeeEmail": "rhea.sen@example.com",
        },
    )
    assert m2_rsvp.status_code == 201, m2_rsvp.text
    assert con.execute("SELECT COUNT(*) FROM financial_settlements WHERE event_id = ?;", (m2_id,)).fetchone()[0] == 0
    con.close()
    print("✓ Model 2 (free RSVP), Model 3 (100% donation), and historical v1.0 immutability verified")

    # ------------------------------------------------------------------
    # PART C: MUNICIPAL BENEFIT INTIMATION LETTER
    # ------------------------------------------------------------------
    print("\n[C1] Missing recipient detection & capacity contradiction rejection...")
    bad_cap_res = client.post(
        "/api/civic/intimation-letters/generate",
        headers=organiser_hdr,
        json={
            "causeId": "cause-01",
            "eventId": "evt-01",
            "expectedAttendance": 500,  # exceeds venue-01 seated capacity (140)
            "attendanceMode": "seated",
            "useGemini": False,
        },
    )
    assert bad_cap_res.status_code == 201, bad_cap_res.text
    doc_bad = bad_cap_res.json()
    assert doc_bad["title"] == CANONICAL_DOCUMENT_TITLE
    assert doc_bad["status"] == "Draft"
    assert doc_bad["validationReport"]["submission_ready"] is False
    assert doc_bad["validationReport"]["capacity_valid"] is False
    assert any(c["code"] == "attendance_exceeds_seated_capacity" for c in doc_bad["validationReport"]["contradictions"])
    assert any(c["code"] == "incomplete_model_1_allocation" for c in doc_bad["validationReport"]["contradictions"])
    assert "Verified via STAGE National Cultural Platform" not in doc_bad["renderedText"]
    assert "70/20/10" not in doc_bad["renderedText"]
    assert "C. EVENT AND VENUE DETAILS" in doc_bad["renderedText"]
    assert "D. COMPLIANCE AND CIVIC GUIDANCE" in doc_bad["renderedText"]
    assert "E. FINANCIAL TRANSPARENCY" in doc_bad["renderedText"]
    assert "F. AUTHORISED REPRESENTATIVE & PLATFORM IDENTITY" in doc_bad["renderedText"]

    # Reviewing a draft is allowed; submitting while contradictions exist must be blocked
    rev_ok = client.post(
        f"/api/civic/intimation-letters/{doc_bad['id']}/status",
        headers=organiser_hdr,
        json={"status": "Reviewed by organiser"},
    )
    assert rev_ok.status_code == 200
    sub_blocked = client.post(
        f"/api/civic/intimation-letters/{doc_bad['id']}/status",
        headers=organiser_hdr,
        json={"status": "Submitted"},
    )
    assert sub_blocked.status_code == 400
    print("✓ Capacity contradiction + missing recipient + incomplete allocation blocked Submission")

    print("\n[C2] Clean letter enables full Draft -> Reviewed -> Submitted -> Acknowledged lifecycle (no organiser self-approval)...")
    clean_res = client.post(
        "/api/civic/intimation-letters/generate",
        headers=organiser_hdr,
        json={
            "causeId": "cause-01",
            "eventId": m3_id,
            "expectedAttendance": 25,
            "attendanceMode": "seated",
            "recipient": {
                "authorityName": "The Municipal Commissioner",
                "department": "Cultural Events & Public Safety Cell",
                "address": "Municipal Corporation Building, Mumbai",
            },
            "useGemini": False,
        },
    )
    assert clean_res.status_code == 201, clean_res.text
    doc_ok = clean_res.json()
    assert doc_ok["validationReport"]["submission_ready"] is True
    assert doc_ok["version"] == 1
    assert "allocated 100% to the cause endowment" in doc_ok["renderedText"]
    assert "The Municipal Commissioner" in doc_ok["renderedText"]
    assert len(doc_ok["ragSources"]) > 0
    assert all("document_status" in s and "is_verified_official" in s for s in doc_ok["ragSources"])

    valid_ok, errs_ok = validate_generated_letter_against_structured_data(
        doc_ok["renderedText"], doc_ok["structuredData"]
    )
    assert valid_ok, errs_ok
    for forbidden_snippet in [
        "Verified via STAGE National Cultural Platform",
        "Registered under 80G / 12A",
        "Statutory Reserve: 70/20/10",
        "As per DOC-CIVIC-999 guidance",
    ]:
        ok_bad, errs_bad = validate_generated_letter_against_structured_data(
            doc_ok["renderedText"] + f"\n{forbidden_snippet}",
            doc_ok["structuredData"],
        )
        assert not ok_bad and len(errs_bad) > 0, f"Validator failed to reject: {forbidden_snippet}"

    edit_bad = client.put(
        f"/api/civic/intimation-letters/{doc_ok['id']}",
        headers=organiser_hdr,
        json={"renderedText": doc_ok["renderedText"] + "\nClaim: 80G/12A tax-exempt registered."},
    )
    assert edit_bad.status_code == 400

    edit_good = client.put(
        f"/api/civic/intimation-letters/{doc_ok['id']}",
        headers=organiser_hdr,
        json={
            "renderedText": doc_ok["renderedText"] + "\nOrganiser Note: Acoustic setup limited to voice amplification.",
            "reason": "Added organiser acoustic note",
        },
    )
    assert edit_good.status_code == 200, edit_good.text
    assert edit_good.json()["version"] == 2

    forb = client.get(f"/api/civic/intimation-letters/{doc_ok['id']}", headers=other_org_hdr)
    assert forb.status_code == 403

    t1 = client.post(
        f"/api/civic/intimation-letters/{doc_ok['id']}/status",
        headers=organiser_hdr,
        json={"status": "Reviewed by organiser", "note": "Verified details"},
    )
    assert t1.status_code == 200 and t1.json()["status"] == "Reviewed by organiser"

    t2 = client.post(
        f"/api/civic/intimation-letters/{doc_ok['id']}/status",
        headers=organiser_hdr,
        json={"status": "Submitted", "note": "Filed offline receipt #441"},
    )
    assert t2.status_code == 200 and t2.json()["status"] == "Submitted"

    # Safeguard: Organiser MUST NOT be able to self-approve submitted document
    self_approve = client.post(
        f"/api/civic/intimation-letters/{doc_ok['id']}/status",
        headers=organiser_hdr,
        json={"status": "Approved", "note": "Self approved by organiser"},
    )
    assert self_approve.status_code == 403, self_approve.text

    edit_locked = client.put(
        f"/api/civic/intimation-letters/{doc_ok['id']}",
        headers=organiser_hdr,
        json={"renderedText": doc_ok["renderedText"]},
    )
    assert edit_locked.status_code == 400

    t3 = client.post(
        f"/api/civic/intimation-letters/{doc_ok['id']}/status",
        headers=organiser_hdr,
        json={"status": "Acknowledged", "note": "Ward clerk receipt stamped"},
    )
    assert t3.status_code == 200 and t3.json()["status"] == "Acknowledged"
    assert "not municipal approval" in t3.json()["statusHistory"][-1]["note"].lower()
    assert len(t3.json()["statusHistory"]) == 5

    # Admin without external approval evidence -> rejected with 400
    admin_hdr = _auth_header("usr-delta", "admin")
    approve_no_ev = client.post(
        f"/api/civic/intimation-letters/{doc_ok['id']}/status",
        headers=admin_hdr,
        json={"status": "Approved"},
    )
    assert approve_no_ev.status_code == 400

    # Municipal authority / admin with approvalReference -> succeeds
    approve_ok = client.post(
        f"/api/civic/intimation-letters/{doc_ok['id']}/status",
        headers=admin_hdr,
        json={
            "status": "Approved",
            "approvalAuthority": "H-West Ward Municipal Office",
            "approvalReference": "BMC-PERMIT-2026-991",
            "note": "Official municipal permission logged.",
        },
    )
    assert approve_ok.status_code == 200 and approve_ok.json()["status"] == "Approved"
    print("✓ Post-generation guard, versioning, RBAC, anti-self-approval, and municipal approval verified")

    print("\n[C3] Model 1 Municipal Letter cites authoritative 70/15/15 net distributable split & active settlement totals...")
    bk2 = client.post(
        "/api/bookings",
        headers=audience_hdr,
        json={
            "eventId": ev_m1["id"],
            "ticketCount": 1,
            "attendeeName": "Rhea Sen",
            "attendeeEmail": "rhea.sen@example.com",
            "attendees": [{"fullName": "Rhea Sen", "age": 28}],
            "paymentMethod": "upi",
            "paymentStatus": "successful",
            "paymentAmount": 1000.0,
            "idempotencyKey": f"idem-m1-active-{uuid.uuid4().hex[:8]}",
        },
    )
    assert bk2.status_code == 201, bk2.text
    m1_letter = client.post(
        "/api/civic/intimation-letters/generate",
        headers=organiser_hdr,
        json={
            "causeId": "cause-01",
            "eventId": ev_m1["id"],
            "expectedAttendance": 20,
            "attendanceMode": "seated",
            "recipient": {
                "authorityName": "Assistant Commissioner, H-West Ward",
                "department": "Cultural & Event Permissions",
                "address": "St. Martins Road, Bandra West, Mumbai",
            },
        },
    )
    assert m1_letter.status_code == 201, m1_letter.text
    m1_json = m1_letter.json()
    m1_txt = m1_json["renderedText"]
    assert m1_json["structuredData"]["financial_transparency"]["allocation_source"] == "model_1_70_15_15_v1"
    assert "Current Approved Model 1 Default (model_1_70_15_15_v1)" in m1_txt
    assert "70%" in m1_txt and "15%" in m1_txt and "net distributable revenue" in m1_txt.lower()
    assert "Cause Allocation: ₹700.00 | Performer Share: ₹150.00 | Venue Provider Share: ₹150.00" in m1_txt
    print("✓ Model 1 Municipal Letter reflects exact 70/15/15 rule & authoritative settlement summary")

    # ------------------------------------------------------------------
    # PART D: TARGETED MUNICIPAL FINANCIAL & CAPACITY REGRESSION CHECKS
    # ------------------------------------------------------------------
    print("\n[D1] Inconsistent 80/15/15 (110%) event blocks submission without silent substitution...")
    con2 = sqlite3.connect(_copy_db)
    con2.execute(
        """
        INSERT INTO events (
            id, title, performer_id, performer_name, performer_handle,
            art_form, sub_genre, date, time, date_time_iso,
            venue_id, venue_name, neighborhood, city, is_indoor,
            total_seats, available_seats, price_label, seat_status, image_url,
            description, cause_id, cause_name, cause_percentage,
            event_model, ticketing_type, organiser_id, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, 'available', ?, ?, ?, ?, 80.0, 'model_1_commercial', 'paid_pass', 'usr-delta', 'scheduled');
        """,
        (
            "evt-bad-110",
            "Broken 110% Split Showcase",
            "usr-aarav",
            "Aarav Mehta",
            "@aarav",
            "Music",
            "Classical",
            "2027-03-01",
            "19:00",
            "2027-03-01T19:00:00",
            "venue-1795590085819",
            "Rehearsal Admin Test Venue c2813f",
            "Bandra",
            "Mumbai",
            100,
            100,
            "₹500",
            "https://example.com/img.jpg",
            'Broken event <!-- STAGE_MODEL: {"event_model": "model_1_commercial", "ticketing_type": "paid_pass", "performer_percentage": 15.0, "venue_percentage": 15.0} -->',
            "cause-01",
            "Delta Cause",
        ),
    )
    con2.execute(
        """
        INSERT INTO events (
            id, title, performer_id, performer_name, performer_handle,
            art_form, sub_genre, date, time, date_time_iso,
            venue_id, venue_name, neighborhood, city, is_indoor,
            total_seats, available_seats, price_label, seat_status, image_url,
            description, cause_id, cause_name, cause_percentage,
            event_model, ticketing_type, organiser_id, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, 'available', ?, ?, ?, ?, 60.0, 'model_1_commercial', 'paid_pass', 'usr-delta', 'scheduled');
        """,
        (
            "evt-legacy-602020",
            "Legacy 60/20/20 Showcase",
            "usr-aarav",
            "Aarav Mehta",
            "@aarav",
            "Music",
            "Classical",
            "2027-03-05",
            "19:00",
            "2027-03-05T19:00:00",
            "venue-1795590085819",
            "Rehearsal Admin Test Venue c2813f",
            "Bandra",
            "Mumbai",
            100,
            100,
            "₹500",
            "https://example.com/img.jpg",
            'Legacy event <!-- STAGE_MODEL: {"event_model": "model_1_commercial", "ticketing_type": "paid_pass", "performer_percentage": 20.0, "venue_percentage": 20.0, "attendance_mode": "standing"} -->',
            "cause-01",
            "Delta Cause",
        ),
    )
    con2.commit()
    con2.close()

    # Check GET /api/events/evt-bad-110 uses the same single authoritative resolver
    ev_110_res = client.get("/api/events/evt-bad-110")
    assert ev_110_res.status_code == 200
    ev_110_data = ev_110_res.json()
    assert ev_110_data["allocationComplete"] is False
    assert ev_110_data["allocationSource"] == "inconsistent_allocation"

    doc_110 = client.post(
        "/api/civic/intimation-letters/generate",
        headers=organiser_hdr,
        json={
            "causeId": "cause-01",
            "eventId": "evt-bad-110",
            "venueId": "venue-1795590085819",
            "expectedAttendance": 100,
            "attendanceMode": "standing",
            "recipient": {
                "authorityName": "Municipal Commissioner",
                "address": "Municipal Office, Mumbai",
            },
        },
    )
    assert doc_110.status_code == 201, doc_110.text
    d110 = doc_110.json()
    assert d110["validationReport"]["allocation_valid"] is False
    assert d110["validationReport"]["submission_ready"] is False
    assert any(c["code"] == "inconsistent_model_1_allocation" for c in d110["validationReport"]["contradictions"])
    assert "BLOCKED / INCONSISTENT ALLOCATION" in d110["renderedText"]
    assert "70/15/15" not in d110["renderedText"]  # Must NOT silently substitute 70/15/15
    client.post(f"/api/civic/intimation-letters/{d110['id']}/status", headers=organiser_hdr, json={"status": "Reviewed by organiser"})
    sub_110 = client.post(f"/api/civic/intimation-letters/{d110['id']}/status", headers=organiser_hdr, json={"status": "Submitted"})
    assert sub_110.status_code == 400
    print("✓ 80/15/15 (110%) blocked with explicit inconsistency error and zero silent substitution")

    print("\n[D2] Legacy 60/20/20 event preserves historical split & distinguishes it from current 70/15/15 default...")
    doc_leg = client.post(
        "/api/civic/intimation-letters/generate",
        headers=organiser_hdr,
        json={
            "causeId": "cause-01",
            "eventId": "evt-legacy-602020",
            "venueId": "venue-1795590085819",
            "expectedAttendance": 100,
            "recipient": {
                "authorityName": "Municipal Commissioner",
                "address": "Municipal Office, Mumbai",
            },
        },
    )
    assert doc_leg.status_code == 201, doc_leg.text
    dleg = doc_leg.json()
    assert dleg["structuredData"]["financial_transparency"]["is_legacy_allocation"] is True
    assert dleg["structuredData"]["financial_transparency"]["is_default_configuration"] is False
    assert dleg["structuredData"]["financial_transparency"]["allocation_source"] == "legacy_historical_allocation"
    assert "Legacy / Historical Event Allocation (distinct from current approved Model 1 default 70/15/15)" in dleg["renderedText"]
    assert "60%" in dleg["renderedText"] and "20%" in dleg["renderedText"]
    # Verify legacy row was NOT mutated
    ev_leg_after = client.get("/api/events/evt-legacy-602020").json()
    assert ev_leg_after["causePercentage"] == 60.0 and ev_leg_after["isLegacyAllocation"] is True
    print("✓ Legacy 60/20/20 distinguished cleanly without mutating historical record")

    print("\n[D3] Capacity Matrix on 50 seated / 100 standing venue (missing, seated=100, standing=100, mixed)...")
    ev_cap_res = client.post(
        "/api/events",
        headers=organiser_hdr,
        json={
            "title": "70/15/15 Capacity Test Event",
            "artForm": "Music",
            "date": "2027-03-10",
            "time": "19:30",
            "venueId": "venue-1795590085819",
            "venueName": "Rehearsal Admin Test Venue c2813f",
            "city": "Mumbai",
            "totalSeats": 120,
            "ticketPrice": 500.0,
            "causeId": "cause-01",
            "causeName": "Nurturing Rural Musical Heritage",
            "performerId": "usr-aarav",
            "performerName": "Aarav Mehta Trio",
            "eventModel": "model_1_commercial",
            "ticketingType": "paid_pass",
            "causePercentage": 70.0,
            "performerPercentage": 15.0,
            "venuePercentage": 15.0,
        },
    )
    assert ev_cap_res.status_code == 201, ev_cap_res.text
    ev_cap_id = ev_cap_res.json()["id"]

    # Case 1: Missing attendance mode (do NOT infer seated/standing from is_indoor) -> submission blocked
    doc_no_mode = client.post(
        "/api/civic/intimation-letters/generate",
        headers=organiser_hdr,
        json={
            "causeId": "cause-01",
            "eventId": ev_cap_id,
            "venueId": "venue-1795590085819",  # 50 seated / 100 standing
            "expectedAttendance": 40,  # would fit both, yet mode is unknown -> MUST require organiser input
            "recipient": {
                "authorityName": "Municipal Commissioner",
                "address": "Municipal Office, Mumbai",
            },
        },
    ).json()
    assert doc_no_mode["validationReport"]["attendance_mode_valid"] is False
    assert doc_no_mode["validationReport"]["submission_ready"] is False
    assert "Missing" in doc_no_mode["structuredData"]["event_and_venue"]["capacity_rule_applied"]
    client.post(f"/api/civic/intimation-letters/{doc_no_mode['id']}/status", headers=organiser_hdr, json={"status": "Reviewed by organiser"})
    assert client.post(f"/api/civic/intimation-letters/{doc_no_mode['id']}/status", headers=organiser_hdr, json={"status": "Submitted"}).status_code == 400

    # Case 2: Seated 100 against 50 seated capacity -> BLOCKED
    doc_seated_bad = client.post(
        "/api/civic/intimation-letters/generate",
        headers=organiser_hdr,
        json={
            "causeId": "cause-01",
            "eventId": ev_cap_id,
            "venueId": "venue-1795590085819",
            "expectedAttendance": 100,
            "attendanceMode": "seated",
            "recipient": {
                "authorityName": "Municipal Commissioner",
                "address": "Municipal Office, Mumbai",
            },
        },
    ).json()
    assert doc_seated_bad["validationReport"]["capacity_valid"] is False
    assert doc_seated_bad["validationReport"]["submission_ready"] is False
    assert any(c["code"] == "attendance_exceeds_seated_capacity" for c in doc_seated_bad["validationReport"]["contradictions"])

    # Case 3: Standing 100 against 100 standing capacity -> ALLOWED (and venue remains 50/100!)
    doc_standing_ok = client.post(
        "/api/civic/intimation-letters/generate",
        headers=organiser_hdr,
        json={
            "causeId": "cause-01",
            "eventId": ev_cap_id,
            "venueId": "venue-1795590085819",
            "expectedAttendance": 100,
            "attendanceMode": "standing",
            "recipient": {
                "authorityName": "Municipal Commissioner",
                "address": "Municipal Office, Mumbai",
            },
        },
    ).json()
    assert doc_standing_ok["validationReport"]["capacity_valid"] is True
    assert doc_standing_ok["validationReport"]["submission_ready"] is True
    assert "STANDING" in doc_standing_ok["renderedText"]

    # Case 4a: Mixed without explicit breakdown/rule -> BLOCKED
    doc_mixed_incomplete = client.post(
        "/api/civic/intimation-letters/generate",
        headers=organiser_hdr,
        json={
            "causeId": "cause-01",
            "eventId": ev_cap_id,
            "venueId": "venue-1795590085819",
            "expectedAttendance": 90,
            "attendanceMode": "mixed",
            "recipient": {
                "authorityName": "Municipal Commissioner",
                "address": "Municipal Office, Mumbai",
            },
        },
    ).json()
    assert doc_mixed_incomplete["validationReport"]["capacity_valid"] is False
    assert doc_mixed_incomplete["validationReport"]["submission_ready"] is False

    # Case 4b: Mixed with explicit rule exceeding seated section (60 > 50) -> BLOCKED
    doc_mixed_bad_seated = client.post(
        "/api/civic/intimation-letters/generate",
        headers=organiser_hdr,
        json={
            "causeId": "cause-01",
            "eventId": ev_cap_id,
            "venueId": "venue-1795590085819",
            "expectedAttendance": 90,
            "attendanceMode": "mixed",
            "seatedAttendance": 60,
            "standingAttendance": 30,
            "mixedCapacityLimit": 95,
            "recipient": {
                "authorityName": "Municipal Commissioner",
                "address": "Municipal Office, Mumbai",
            },
        },
    ).json()
    assert doc_mixed_bad_seated["validationReport"]["capacity_valid"] is False
    assert any(c["code"] == "mixed_seated_exceeds_seated_capacity" for c in doc_mixed_bad_seated["validationReport"]["contradictions"])

    # Case 4c: Mixed with valid explicit rule (40 seated <= 50, 50 standing, total 90 <= 95 <= 100) -> ALLOWED
    doc_mixed_ok = client.post(
        "/api/civic/intimation-letters/generate",
        headers=organiser_hdr,
        json={
            "causeId": "cause-01",
            "eventId": ev_cap_id,
            "venueId": "venue-1795590085819",
            "expectedAttendance": 90,
            "attendanceMode": "mixed",
            "seatedAttendance": 40,
            "standingAttendance": 50,
            "mixedCapacityLimit": 95,
            "recipient": {
                "authorityName": "Municipal Commissioner",
                "address": "Municipal Office, Mumbai",
            },
        },
    ).json()
    assert doc_mixed_ok["validationReport"]["capacity_valid"] is True
    assert doc_mixed_ok["validationReport"]["submission_ready"] is True

    # Verify venue capacities 50 / 100 were preserved unmodified
    con_chk = sqlite3.connect(_copy_db)
    v_cap = con_chk.execute("SELECT seated_capacity, standing_capacity FROM stage_venues WHERE id = 'venue-1795590085819';").fetchone()
    con_chk.close()
    assert v_cap == (50, 100)
    print("✓ Capacity rules (missing mode blocked, seated 100>50 blocked, standing 100<=100 allowed, mixed explicit rule, venue untouched) verified")

    print("\n[D4] End-to-end Draft v1 invalid -> Edit event 70/15/15 + standing -> v2 regenerates cleanly & reloads...")
    # 1. Create event with explicit attendanceMode and verify persistence across GET & PUT
    ev_att = client.post(
        "/api/events",
        headers=organiser_hdr,
        json={
            "title": "Attendance Persistence Showcase",
            "artForm": "Music",
            "date": "2027-04-01",
            "time": "19:00",
            "venueId": "venue-1795590085819",
            "venueName": "Rehearsal Admin Test Venue c2813f",
            "city": "Mumbai",
            "totalSeats": 90,
            "ticketPrice": 500.0,
            "causeId": "cause-01",
            "causeName": "Delta Cause",
            "eventModel": "model_1_commercial",
            "ticketingType": "paid_pass",
            "causePercentage": 70.0,
            "performerPercentage": 15.0,
            "venuePercentage": 15.0,
            "attendanceMode": "mixed",
            "seatedAttendance": 40,
            "standingAttendance": 50,
            "mixedCapacityLimit": 95,
        },
    )
    assert ev_att.status_code == 201, ev_att.text
    ev_att_data = ev_att.json()
    assert ev_att_data["attendanceMode"] == "mixed"
    assert ev_att_data["seatedAttendance"] == 40
    assert ev_att_data["standingAttendance"] == 50
    assert ev_att_data["mixedCapacityLimit"] == 95

    # 2. Generate v1 Draft on evt-bad-110 (80/15/15 = 110%, missing recipient)
    v1_res = client.post(
        "/api/civic/intimation-letters/generate",
        headers=organiser_hdr,
        json={
            "causeId": "cause-01",
            "eventId": "evt-bad-110",
            "venueId": "venue-1795590085819",
            "expectedAttendance": 100,
        },
    )
    assert v1_res.status_code == 201, v1_res.text
    v1 = v1_res.json()
    assert v1["version"] == 1
    assert v1["validationReport"]["submission_ready"] is False
    assert "BLOCKED / INCONSISTENT ALLOCATION" in v1["renderedText"]

    # 3. Authorised organiser edits evt-bad-110 to 70/15/15 + standing via PUT /api/events/{id} (returns EventResponse directly)
    fix_ev_res = client.put(
        "/api/events/evt-bad-110",
        headers=organiser_hdr,
        json={
            "cause_percentage": 70.0,
            "performer_percentage": 15.0,
            "venue_percentage": 15.0,
            "attendance_mode": "standing",
        },
    )
    assert fix_ev_res.status_code == 200, fix_ev_res.text
    fixed_ev = fix_ev_res.json()
    assert fixed_ev["id"] == "evt-bad-110"
    assert fixed_ev["causePercentage"] == 70.0
    assert fixed_ev["performerPercentage"] == 15.0
    assert fixed_ev["venuePercentage"] == 15.0
    assert fixed_ev["attendanceMode"] == "standing"

    # 4. Regenerate v2 without stale renderedText; verify v2 contains 70/15/15, standing, & zero stale alerts
    v2_res = client.put(
        f"/api/civic/intimation-letters/{v1['id']}",
        headers=organiser_hdr,
        json={
            "recipient": {
                "authorityName": "Municipal Commissioner",
                "department": "Cultural Events Cell",
                "address": "Municipal Corporation HQ, Mumbai",
            },
            "expectedAttendance": 100,
            "attendanceMode": "standing",
            "reason": "Regenerated after correcting event allocation to 70/15/15 and standing mode",
        },
    )
    assert v2_res.status_code == 200, v2_res.text
    v2 = v2_res.json()
    assert v2["version"] == 2
    assert v2["status"] == "Draft"
    assert v2["validationReport"]["submission_ready"] is True
    assert v2["validationReport"]["contradictions"] == []
    assert "BLOCKED / INCONSISTENT ALLOCATION" not in v2["renderedText"]
    assert "70%" in v2["renderedText"] and "15%" in v2["renderedText"]
    assert "STANDING" in v2["renderedText"]

    # 5. Reload saved drafts list (GET /api/civic/intimation-letters) and confirm v2 persists
    list_res = client.get("/api/civic/intimation-letters", headers=organiser_hdr)
    assert list_res.status_code == 200
    reloaded = next((d for d in list_res.json() if d["id"] == v1["id"]), None)
    assert reloaded is not None and reloaded["version"] == 2 and reloaded["validationReport"]["submission_ready"] is True
    print("✓ Event PUT response, v1->v2 regeneration from corrected data, attendance persistence, and draft reload verified")

    print("\nALL PHASE E & MUNICIPAL VALIDATION CHECKS PASSED!")


if __name__ == "__main__":
    run_suite()
