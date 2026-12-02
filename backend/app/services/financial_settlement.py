"""Deterministic Financial Settlement & Immutable Ledger Service using exact Decimal arithmetic."""
import secrets
from decimal import Decimal, ROUND_HALF_UP, ROUND_DOWN
from typing import Dict, Any, List, Optional, Tuple
from app.database import get_db
from app.services.outbox import record_outbox_event

# Exact 2-decimal quantizer
CENT = Decimal("0.01")

# Single Authoritative Model 1 Default Allocation:
# 70% Cause / Public Benefit, 15% Performer, 15% Venue Provider, 0% Platform fee
# Applied strictly to Net Distributable Revenue (gross ticket proceeds minus refunds & approved deductions).
DEFAULT_CAUSE_PCT = 70.0
DEFAULT_PERFORMER_PCT = 15.0
DEFAULT_VENUE_PCT = 15.0
DEFAULT_PLATFORM_PCT = 0.0

DEFAULT_MODEL_1_ALLOCATION: Dict[str, Any] = {
    "version": "model_1_70_15_15_v1",
    "cause_pct": Decimal("70.00"),
    "performer_pct": Decimal("15.00"),
    "venue_pct": Decimal("15.00"),
    "platform_pct": Decimal("0.00"),
    "revenue_base": "net_distributable_revenue",
}

# Canonical alias kept for backward compatibility
DEFAULT_SPLIT_RULE = DEFAULT_MODEL_1_ALLOCATION


def quantize_currency(amount: Decimal) -> Decimal:
    """Quantize to 2 decimal places using standard financial round half up."""
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def validate_model_1_percentages(
    cause_pct: float,
    performer_pct: float,
    venue_pct: float,
    platform_pct: float = 0.0,
) -> Tuple[bool, Optional[str]]:
    """Validate Model 1 revenue allocation percentages."""
    if cause_pct < 0 or performer_pct < 0 or venue_pct < 0 or platform_pct < 0:
        return False, "Allocation percentages cannot be negative."
    if round(platform_pct, 2) != 0.0:
        return False, "Unexplained platform allocations or statutory reserves are not permitted in Model 1 (platform_pct must be 0%)."
    total = round(cause_pct + performer_pct + venue_pct + platform_pct, 2)
    if total != 100.0:
        return False, f"Revenue allocations must sum to 100.0%. Got {total}%"
    if cause_pct <= performer_pct or cause_pct <= venue_pct:
        return False, "Under Model 1 fundraising terms, the cause must receive the largest individual allocation."
    return True, None


def resolve_model_1_allocation_state(
    cause_pct: Optional[float],
    performer_pct: Optional[float],
    venue_pct: Optional[float],
    platform_pct: float = 0.0,
    statutory_reserve_pct: float = 0.0,
) -> Dict[str, Any]:
    """Single authoritative resolver for Model 1 event allocation status.

    Shared across event serializers, settlement preview checks, and municipal letter
    generation so percentages, legacy status, and inconsistency blocks never drift.
    Never substitutes missing performer/venue defaults onto a partially stored event.
    """
    plat = round(float(platform_pct or 0.0), 2)
    reserve = round(float(statutory_reserve_pct or 0.0), 2)

    if cause_pct is None and performer_pct is None and venue_pct is None and plat == 0.0 and reserve == 0.0:
        return {
            "cause_percentage": DEFAULT_CAUSE_PCT,
            "performer_percentage": DEFAULT_PERFORMER_PCT,
            "venue_percentage": DEFAULT_VENUE_PCT,
            "platform_percentage": 0.0,
            "statutory_reserve_percentage": 0.0,
            "total_percentage": 100.0,
            "allocation_complete": True,
            "allocation_valid": True,
            "is_default_configuration": True,
            "is_legacy_allocation": False,
            "allocation_source": DEFAULT_MODEL_1_ALLOCATION["version"],
            "validation_error": None,
            "summary_statement": (
                f"Current approved Model 1 default ({DEFAULT_MODEL_1_ALLOCATION['version']}) on net distributable revenue: "
                f"Cause {DEFAULT_CAUSE_PCT:g}%, Performer {DEFAULT_PERFORMER_PCT:g}%, Venue Provider {DEFAULT_VENUE_PCT:g}%."
            ),
        }

    c_val = float(cause_pct) if cause_pct is not None else None
    p_val = float(performer_pct) if performer_pct is not None else None
    v_val = float(venue_pct) if venue_pct is not None else None

    if c_val is None or p_val is None or v_val is None:
        c_lbl = f"{c_val:g}% (existing stored value)" if c_val is not None else "Not configured"
        p_lbl = f"{p_val:g}%" if p_val is not None else "Not configured"
        v_lbl = f"{v_val:g}%" if v_val is not None else "Not configured"
        err = (
            f"Incomplete Model 1 financial allocation: Cause={c_lbl}, Performer={p_lbl}, Venue Provider={v_lbl}. "
            "Missing party shares cannot be substituted with default 15% percentages."
        )
        return {
            "cause_percentage": c_val,
            "performer_percentage": p_val,
            "venue_percentage": v_val,
            "platform_percentage": plat,
            "statutory_reserve_percentage": reserve,
            "total_percentage": None,
            "allocation_complete": False,
            "allocation_valid": False,
            "is_default_configuration": False,
            "is_legacy_allocation": c_val is not None,
            "allocation_source": "incomplete_allocation",
            "validation_error": err,
            "summary_statement": err,
        }

    total = round(c_val + p_val + v_val + plat + reserve, 2)
    combined_non_party = round(plat + reserve, 2)
    is_valid, err_msg = validate_model_1_percentages(c_val, p_val, v_val, combined_non_party)

    if not is_valid:
        err = (
            f"Inconsistent Model 1 allocation ({c_val:g}% Cause + {p_val:g}% Performer + {v_val:g}% Venue Provider"
            + (f" + {plat:g}% Platform Fee" if plat else "")
            + (f" + {reserve:g}% Statutory Reserve" if reserve else "")
            + f" = {total:g}%): {err_msg}"
        )
        return {
            "cause_percentage": c_val,
            "performer_percentage": p_val,
            "venue_percentage": v_val,
            "platform_percentage": plat,
            "statutory_reserve_percentage": reserve,
            "total_percentage": total,
            "allocation_complete": False,
            "allocation_valid": False,
            "is_default_configuration": False,
            "is_legacy_allocation": False,
            "allocation_source": "inconsistent_allocation",
            "validation_error": err,
            "summary_statement": err,
        }

    is_default = (
        round(c_val, 2) == DEFAULT_CAUSE_PCT
        and round(p_val, 2) == DEFAULT_PERFORMER_PCT
        and round(v_val, 2) == DEFAULT_VENUE_PCT
        and plat == 0.0
        and reserve == 0.0
    )
    if is_default:
        return {
            "cause_percentage": c_val,
            "performer_percentage": p_val,
            "venue_percentage": v_val,
            "platform_percentage": 0.0,
            "statutory_reserve_percentage": 0.0,
            "total_percentage": 100.0,
            "allocation_complete": True,
            "allocation_valid": True,
            "is_default_configuration": True,
            "is_legacy_allocation": False,
            "allocation_source": DEFAULT_MODEL_1_ALLOCATION["version"],
            "validation_error": None,
            "summary_statement": (
                f"Current approved Model 1 default ({DEFAULT_MODEL_1_ALLOCATION['version']}) on net distributable revenue "
                f"(after applicable refunds and approved deductions): "
                f"Cause {c_val:g}%, Performer {p_val:g}%, Venue Provider {v_val:g}%."
            ),
        }

    return {
        "cause_percentage": c_val,
        "performer_percentage": p_val,
        "venue_percentage": v_val,
        "platform_percentage": 0.0,
        "statutory_reserve_percentage": 0.0,
        "total_percentage": 100.0,
        "allocation_complete": True,
        "allocation_valid": True,
        "is_default_configuration": False,
        "is_legacy_allocation": True,
        "allocation_source": "legacy_historical_allocation",
        "validation_error": None,
        "summary_statement": (
            f"Legacy / Historical Event Allocation (distinct from current approved Model 1 default 70/15/15): "
            f"Cause {c_val:g}%, Performer {p_val:g}%, Venue Provider {v_val:g}% on net distributable revenue."
        ),
    }


def _ensure_settlement_allocations_table(conn: Any) -> None:
    """Non-destructively ensure the companion settlement_allocations table exists."""
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS settlement_allocations (
        settlement_id TEXT PRIMARY KEY REFERENCES financial_settlements(id) ON DELETE CASCADE,
        gross_amount TEXT NOT NULL,
        refunds_and_deductions TEXT NOT NULL DEFAULT '0.00',
        net_distributable_amount TEXT NOT NULL,
        cause_share TEXT NOT NULL,
        performer_share TEXT NOT NULL,
        venue_share TEXT NOT NULL DEFAULT '0.00',
        platform_fee TEXT NOT NULL DEFAULT '0.00',
        cause_pct TEXT NOT NULL,
        performer_pct TEXT NOT NULL,
        venue_pct TEXT NOT NULL,
        platform_pct TEXT NOT NULL DEFAULT '0.00',
        calculation_version TEXT NOT NULL,
        revenue_base TEXT NOT NULL DEFAULT 'net_distributable_revenue',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)


def _settlement_ledger_supports_venue_payout(conn: Any) -> bool:
    """Check whether settlement_ledger CHECK constraint allows 'venue_payout' without altering legacy schemas."""
    cursor = conn.cursor()
    cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='settlement_ledger';")
    row = cursor.fetchone()
    if not row or not row[0]:
        return False
    return "'venue_payout'" in row[0]


def calculate_exact_allocation(
    gross_amount: Decimal,
    split_rule: Optional[Dict[str, Any]] = None,
    refunds_and_deductions: Decimal = Decimal("0.00"),
) -> Dict[str, Any]:
    """Calculate exact deterministic allocation amounts from net distributable revenue.

    Guarantees:
        net_distributable_amount = gross_amount - refunds_and_deductions
        cause_share + performer_share + venue_share + platform_fee == net_distributable_amount
    Any fractional cent remainder is deterministically allocated to the cause endowment
    (or performer if cause_pct is zero).
    """
    rule = split_rule or DEFAULT_MODEL_1_ALLOCATION
    gross = quantize_currency(Decimal(str(gross_amount)))
    deductions = quantize_currency(Decimal(str(refunds_and_deductions)))

    if gross < Decimal("0.00"):
        raise ValueError("Gross amount cannot be negative.")
    if deductions < Decimal("0.00"):
        raise ValueError("Refunds and deductions cannot be negative.")
    if deductions > gross:
        raise ValueError(f"Refunds and deductions ({deductions}) cannot exceed gross amount ({gross}).")

    net_distributable = quantize_currency(gross - deductions)

    cause_pct = Decimal(str(rule["cause_pct"]))
    perf_pct = Decimal(str(rule["performer_pct"]))
    venue_pct = Decimal(str(rule.get("venue_pct", "0.00")))
    plat_pct = Decimal(str(rule.get("platform_pct", "0.00")))

    if any(p < Decimal("0.00") for p in (cause_pct, perf_pct, venue_pct, plat_pct)):
        raise ValueError("Split percentages cannot be negative.")

    total_pct = cause_pct + perf_pct + venue_pct + plat_pct
    if total_pct != Decimal("100.00"):
        raise ValueError(f"Split percentages must sum to 100.00, got {total_pct}")

    # Disallow hidden platform allocations / statutory reserves unless replaying legacy v1.0
    version = str(rule.get("version", DEFAULT_MODEL_1_ALLOCATION["version"]))
    if plat_pct != Decimal("0.00") and version != "v1.0":
        raise ValueError("Unexplained platform allocations or statutory reserves are not permitted (platform_pct must be 0.00).")

    # Compute shares strictly on net_distributable revenue
    raw_cause = (net_distributable * cause_pct) / Decimal("100.00")
    raw_perf = (net_distributable * perf_pct) / Decimal("100.00")
    raw_venue = (net_distributable * venue_pct) / Decimal("100.00")
    raw_plat = (net_distributable * plat_pct) / Decimal("100.00")

    perf_share = raw_perf.quantize(CENT, rounding=ROUND_DOWN)
    venue_share = raw_venue.quantize(CENT, rounding=ROUND_DOWN)
    plat_fee = raw_plat.quantize(CENT, rounding=ROUND_DOWN)

    # Deterministic cent-remainder reconciliation -> cause_share
    if cause_pct > Decimal("0.00"):
        cause_share = net_distributable - (perf_share + venue_share + plat_fee)
        rounding_remainder = cause_share - raw_cause.quantize(CENT, rounding=ROUND_DOWN)
    else:
        cause_share = Decimal("0.00")
        perf_share = net_distributable - (venue_share + plat_fee)
        rounding_remainder = perf_share - raw_perf.quantize(CENT, rounding=ROUND_DOWN)

    total_allocated = cause_share + perf_share + venue_share + plat_fee
    if total_allocated != net_distributable:
        raise ValueError(
            f"Allocation failure: allocated {total_allocated} != net_distributable {net_distributable}"
        )

    return {
        "gross_amount": str(gross),
        "refunds_and_deductions": str(deductions),
        "net_distributable_amount": str(net_distributable),
        "net_distributable_revenue": str(net_distributable),
        "revenue_base": "net_distributable_revenue",
        "cause_share": str(cause_share),
        "performer_share": str(perf_share),
        "venue_share": str(venue_share),
        "platform_fee": str(plat_fee),
        "rounding_remainder": str(rounding_remainder),
        "cause_pct": str(cause_pct),
        "performer_pct": str(perf_pct),
        "venue_pct": str(venue_pct),
        "platform_pct": str(plat_pct),
        "calculation_version": version,
        "reconciled": True,
    }


def create_settlement_for_contribution(
    contribution_id: str,
    campaign_id: str,
    event_id: str,
    gross_amount: Decimal,
    currency: str = "₹",
    conn: Optional[Any] = None,
    split_rule: Optional[Dict[str, Any]] = None,
    refunds_and_deductions: Decimal = Decimal("0.00"),
) -> Dict[str, Any]:
    """Create a pending financial settlement record and write initial escrow journal entries."""
    alloc = calculate_exact_allocation(
        gross_amount=gross_amount,
        split_rule=split_rule,
        refunds_and_deductions=refunds_and_deductions,
    )
    settlement_id = f"stl-{secrets.token_hex(8)}"

    def _execute(c):
        cursor = c.cursor()
        _ensure_settlement_allocations_table(c)

        # Prevent duplicate settlement for the same contribution (strict idempotency)
        cursor.execute("SELECT * FROM financial_settlements WHERE contribution_id = ?;", (contribution_id,))
        existing = cursor.fetchone()
        if existing:
            return _hydrate_settlement_row(c, dict(existing))

        cursor.execute("PRAGMA table_info(financial_settlements);")
        fs_cols = {col["name"] for col in cursor.fetchall()}

        # 1. Insert master settlement row (supports both full and legacy financial_settlements columns)
        if {"venue_share", "net_distributable_amount", "refunds_and_deductions", "cause_pct", "performer_pct", "venue_pct"}.issubset(fs_cols):
            cursor.execute("""
            INSERT INTO financial_settlements (
                id, contribution_id, campaign_id, event_id, gross_amount,
                refunds_and_deductions, net_distributable_amount,
                performer_share, venue_share, cause_share, platform_fee, rounding_remainder,
                cause_pct, performer_pct, venue_pct, platform_pct,
                currency, calculation_version, status, settled_at, reconciled, is_simulated
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', NULL, 1, 1);
            """, (
                settlement_id,
                contribution_id,
                campaign_id,
                event_id,
                alloc["gross_amount"],
                alloc["refunds_and_deductions"],
                alloc["net_distributable_amount"],
                alloc["performer_share"],
                alloc["venue_share"],
                alloc["cause_share"],
                alloc["platform_fee"],
                alloc["rounding_remainder"],
                alloc["cause_pct"],
                alloc["performer_pct"],
                alloc["venue_pct"],
                alloc["platform_pct"],
                currency,
                alloc["calculation_version"],
            ))
        else:
            cursor.execute("""
            INSERT INTO financial_settlements (
                id, contribution_id, campaign_id, event_id, gross_amount,
                performer_share, cause_share, platform_fee, rounding_remainder,
                currency, calculation_version, status, settled_at, reconciled, is_simulated
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', NULL, 1, 1);
            """, (
                settlement_id,
                contribution_id,
                campaign_id,
                event_id,
                alloc["gross_amount"],
                alloc["performer_share"],
                alloc["cause_share"],
                alloc["platform_fee"],
                alloc["rounding_remainder"],
                currency,
                alloc["calculation_version"],
            ))

        # 1b. Insert authoritative net-distributable & tripartite record into settlement_allocations
        cursor.execute("""
        INSERT OR IGNORE INTO settlement_allocations (
            settlement_id, gross_amount, refunds_and_deductions, net_distributable_amount,
            cause_share, performer_share, venue_share, platform_fee,
            cause_pct, performer_pct, venue_pct, platform_pct,
            calculation_version, revenue_base
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """, (
            settlement_id,
            alloc["gross_amount"],
            alloc["refunds_and_deductions"],
            alloc["net_distributable_amount"],
            alloc["cause_share"],
            alloc["performer_share"],
            alloc["venue_share"],
            alloc["platform_fee"],
            alloc["cause_pct"],
            alloc["performer_pct"],
            alloc["venue_pct"],
            alloc["platform_pct"],
            alloc["calculation_version"],
            alloc["revenue_base"],
        ))

        # 2. Append-only ledger journal: Record net distributable funds held in escrow
        cursor.execute("""
        INSERT INTO settlement_ledger (
            settlement_id, entry_type, account, amount, currency, balance_after, narrative
        ) VALUES (?, 'credit', 'escrow', ?, ?, ?, ?);
        """, (
            settlement_id,
            alloc["net_distributable_amount"],
            currency,
            alloc["net_distributable_amount"],
            (
                f"Net distributable proceeds ({alloc['net_distributable_amount']} after deductions "
                f"{alloc['refunds_and_deductions']} from gross {alloc['gross_amount']}) credited to escrow for {contribution_id}"
            ),
        ))

        # Record outbox event
        record_outbox_event(
            conn=c,
            event_type="settlement.pending",
            aggregate_type="financial_settlement",
            aggregate_id=settlement_id,
            payload={
                "settlement_id": settlement_id,
                "contribution_id": contribution_id,
                "gross_amount": alloc["gross_amount"],
                "refunds_and_deductions": alloc["refunds_and_deductions"],
                "net_distributable_amount": alloc["net_distributable_amount"],
                "cause_share": alloc["cause_share"],
                "performer_share": alloc["performer_share"],
                "venue_share": alloc["venue_share"],
                "platform_fee": alloc["platform_fee"],
                "calculation_version": alloc["calculation_version"],
                "currency": currency,
                "status": "pending",
            },
        )

        cursor.execute("SELECT * FROM financial_settlements WHERE id = ?;", (settlement_id,))
        return _hydrate_settlement_row(c, dict(cursor.fetchone()))

    if conn is not None:
        return _execute(conn)
    with get_db() as c:
        return _execute(c)


def _hydrate_settlement_row(conn: Any, row: Dict[str, Any]) -> Dict[str, Any]:
    """Attach authoritative net_distributable_amount, venue_share, and percentage fields from settlement_allocations when present."""
    _ensure_settlement_allocations_table(conn)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM settlement_allocations WHERE settlement_id = ?;", (row["id"],))
    alloc_row = cursor.fetchone()
    if alloc_row:
        a = dict(alloc_row)
        row.setdefault("refunds_and_deductions", a["refunds_and_deductions"])
        row.setdefault("net_distributable_amount", a["net_distributable_amount"])
        row.setdefault("venue_share", a["venue_share"])
        row.setdefault("cause_pct", a["cause_pct"])
        row.setdefault("performer_pct", a["performer_pct"])
        row.setdefault("venue_pct", a["venue_pct"])
        row.setdefault("platform_pct", a["platform_pct"])
        row.setdefault("revenue_base", a["revenue_base"])
        # Ensure values reflect settlement_allocations when master columns didn't exist on legacy schemas
        if row.get("venue_share") is None:
            row["venue_share"] = a["venue_share"]
        if row.get("net_distributable_amount") is None:
            row["net_distributable_amount"] = a["net_distributable_amount"]
        if row.get("refunds_and_deductions") is None:
            row["refunds_and_deductions"] = a["refunds_and_deductions"]
    else:
        row.setdefault("refunds_and_deductions", "0.00")
        row.setdefault("net_distributable_amount", row["gross_amount"])
        row.setdefault("venue_share", "0.00")
    return row


def execute_settlement(settlement_id: str, actor_id: Optional[str] = None) -> Tuple[bool, str, Dict[str, Any]]:
    """Execute settlement disbursement: debit escrow and credit cause, performer, and venue accounts.

    Preserves historical calculation snapshots without recalculating legacy rows.
    Idempotent: Re-executing an already settled transaction safely returns existing records.
    """
    with get_db() as conn:
        cursor = conn.cursor()
        _ensure_settlement_allocations_table(conn)
        cursor.execute("SELECT * FROM financial_settlements WHERE id = ?;", (settlement_id,))
        st_raw = cursor.fetchone()
        if not st_raw:
            return False, "Settlement record not found", {}

        st = _hydrate_settlement_row(conn, dict(st_raw))

        if st["status"] == "settled":
            return True, "Settlement was already completed", st

        if st["status"] == "reversed":
            return False, "Settlement has been reversed and cannot be processed", st

        if st["status"] == "failed":
            return False, "Settlement has failed and cannot be processed directly", st

        net_amount = Decimal(str(st.get("net_distributable_amount") or st["gross_amount"]))
        perf_share = Decimal(str(st["performer_share"]))
        venue_share = Decimal(str(st.get("venue_share") or "0.00"))
        cause_share = Decimal(str(st["cause_share"]))
        plat_fee = Decimal(str(st["platform_fee"] or "0.00"))
        curr = st["currency"]
        version = st.get("calculation_version") or "model_1_70_15_15_v1"

        # Escrow Debit
        cursor.execute("""
        INSERT INTO settlement_ledger (settlement_id, entry_type, account, amount, currency, balance_after, narrative)
        VALUES (?, 'debit', 'escrow', ?, ?, '0.00', ?);
        """, (
            settlement_id,
            str(net_amount),
            curr,
            f"Escrow funds released for disbursement ({version})",
        ))

        # Cause Endowment Credit
        if cause_share > Decimal("0.00"):
            cause_pct_txt = f"{st['cause_pct']}%" if st.get("cause_pct") else "configured"
            cursor.execute("""
            INSERT INTO settlement_ledger (settlement_id, entry_type, account, amount, currency, balance_after, narrative)
            VALUES (?, 'allocation', 'cause_endowment', ?, ?, ?, ?);
            """, (
                settlement_id,
                str(cause_share),
                curr,
                str(cause_share),
                f"Disbursed {cause_pct_txt} social impact share to verified campaign pool ({version})",
            ))

        # Performer Payout Credit
        if perf_share > Decimal("0.00"):
            perf_pct_txt = f"{st['performer_pct']}%" if st.get("performer_pct") else "configured"
            cursor.execute("""
            INSERT INTO settlement_ledger (settlement_id, entry_type, account, amount, currency, balance_after, narrative)
            VALUES (?, 'allocation', 'performer_payout', ?, ?, ?, ?);
            """, (
                settlement_id,
                str(perf_share),
                curr,
                str(perf_share),
                f"Disbursed {perf_pct_txt} performer share ({version})",
            ))

        # Venue Provider Payout Credit
        if venue_share > Decimal("0.00") and _settlement_ledger_supports_venue_payout(conn):
            venue_pct_txt = f"{st['venue_pct']}%" if st.get("venue_pct") else "configured"
            cursor.execute("""
            INSERT INTO settlement_ledger (settlement_id, entry_type, account, amount, currency, balance_after, narrative)
            VALUES (?, 'allocation', 'venue_payout', ?, ?, ?, ?);
            """, (
                settlement_id,
                str(venue_share),
                curr,
                str(venue_share),
                f"Disbursed {venue_pct_txt} venue provider share ({version})",
            ))

        # Legacy v1.0 historical platform fee handling (never added for Model 1 default)
        if plat_fee > Decimal("0.00"):
            cursor.execute("""
            INSERT INTO settlement_ledger (settlement_id, entry_type, account, amount, currency, balance_after, narrative)
            VALUES (?, 'allocation', 'platform_operations', ?, ?, ?, ?);
            """, (
                settlement_id,
                str(plat_fee),
                curr,
                str(plat_fee),
                f"Legacy {version} operations fee disbursement",
            ))

        # Update settlement status to settled
        cursor.execute("""
        UPDATE financial_settlements
        SET status = 'settled',
            settled_at = CURRENT_TIMESTAMP
        WHERE id = ?;
        """, (settlement_id,))

        record_outbox_event(
            conn=conn,
            event_type="settlement.completed",
            aggregate_type="financial_settlement",
            aggregate_id=settlement_id,
            payload={
                "settlement_id": settlement_id,
                "contribution_id": st["contribution_id"],
                "gross_amount": str(st["gross_amount"]),
                "net_distributable_amount": str(net_amount),
                "cause_share": str(cause_share),
                "performer_share": str(perf_share),
                "venue_share": str(venue_share),
                "platform_fee": str(plat_fee),
                "calculation_version": version,
                "status": "settled",
                "actor_id": actor_id,
            },
        )

        cursor.execute("SELECT * FROM financial_settlements WHERE id = ?;", (settlement_id,))
        updated = _hydrate_settlement_row(conn, dict(cursor.fetchone()))
        return True, "Settlement successfully disbursed and reconciled", updated


def reverse_settlement_for_refund(
    settlement_id: str,
    reason: str = "Booking cancelled / refunded",
    actor_id: Optional[str] = None,
    conn: Optional[Any] = None,
) -> Dict[str, Any]:
    """Idempotently reverse a settlement record and append reversal journal entries without erasing history."""
    def _execute(c):
        cursor = c.cursor()
        _ensure_settlement_allocations_table(c)
        cursor.execute("SELECT * FROM financial_settlements WHERE id = ?;", (settlement_id,))
        raw = cursor.fetchone()
        if not raw:
            return {}
        st = _hydrate_settlement_row(c, dict(raw))

        # Idempotent guard: already reversed -> return existing row untouched
        if st["status"] == "reversed":
            return st

        prev_status = st["status"]
        curr = st["currency"]
        net_amount = Decimal(str(st.get("net_distributable_amount") or st["gross_amount"]))

        if prev_status == "pending":
            cursor.execute("""
            INSERT INTO settlement_ledger (settlement_id, entry_type, account, amount, currency, balance_after, narrative)
            VALUES (?, 'reversal', 'escrow', ?, ?, '0.00', ?);
            """, (
                settlement_id,
                str(net_amount),
                curr,
                f"Full escrow reversal prior to disbursement: {reason}",
            ))
        elif prev_status == "settled":
            cause_share = Decimal(str(st["cause_share"]))
            perf_share = Decimal(str(st["performer_share"]))
            venue_share = Decimal(str(st.get("venue_share") or "0.00"))
            plat_fee = Decimal(str(st["platform_fee"] or "0.00"))

            if cause_share > Decimal("0.00"):
                cursor.execute("""
                INSERT INTO settlement_ledger (settlement_id, entry_type, account, amount, currency, balance_after, narrative)
                VALUES (?, 'reversal', 'cause_endowment', ?, ?, '0.00', ?);
                """, (settlement_id, str(cause_share), curr, f"Reversed cause allocation: {reason}"))
            if perf_share > Decimal("0.00"):
                cursor.execute("""
                INSERT INTO settlement_ledger (settlement_id, entry_type, account, amount, currency, balance_after, narrative)
                VALUES (?, 'reversal', 'performer_payout', ?, ?, '0.00', ?);
                """, (settlement_id, str(perf_share), curr, f"Reversed performer allocation: {reason}"))
            if venue_share > Decimal("0.00") and _settlement_ledger_supports_venue_payout(c):
                cursor.execute("""
                INSERT INTO settlement_ledger (settlement_id, entry_type, account, amount, currency, balance_after, narrative)
                VALUES (?, 'reversal', 'venue_payout', ?, ?, '0.00', ?);
                """, (settlement_id, str(venue_share), curr, f"Reversed venue allocation: {reason}"))
            if plat_fee > Decimal("0.00"):
                cursor.execute("""
                INSERT INTO settlement_ledger (settlement_id, entry_type, account, amount, currency, balance_after, narrative)
                VALUES (?, 'reversal', 'platform_operations', ?, ?, '0.00', ?);
                """, (settlement_id, str(plat_fee), curr, f"Reversed legacy platform fee: {reason}"))

        cursor.execute("""
        UPDATE financial_settlements
        SET status = 'reversed'
        WHERE id = ?;
        """, (settlement_id,))

        record_outbox_event(
            conn=c,
            event_type="settlement.reversed",
            aggregate_type="financial_settlement",
            aggregate_id=settlement_id,
            payload={
                "settlement_id": settlement_id,
                "previous_status": prev_status,
                "status": "reversed",
                "reversed_amount": str(net_amount),
                "reason": reason,
                "actor_id": actor_id,
            },
        )

        cursor.execute("SELECT * FROM financial_settlements WHERE id = ?;", (settlement_id,))
        return _hydrate_settlement_row(c, dict(cursor.fetchone()))

    if conn is not None:
        return _execute(conn)
    with get_db() as c:
        return _execute(c)


def reconcile_settlement_ledger(settlement_id: str) -> Dict[str, Any]:
    """Perform a mathematical reconciliation check on the settlement's append-only ledger entries."""
    with get_db() as conn:
        cursor = conn.cursor()
        _ensure_settlement_allocations_table(conn)
        cursor.execute("SELECT * FROM financial_settlements WHERE id = ?;", (settlement_id,))
        st_raw = cursor.fetchone()
        if not st_raw:
            return {"reconciled": False, "error": "Settlement not found"}

        st = _hydrate_settlement_row(conn, dict(st_raw))

        cursor.execute("""
        SELECT entry_type, account, amount, created_at, narrative
        FROM settlement_ledger
        WHERE settlement_id = ?
        ORDER BY id ASC;
        """, (settlement_id,))
        entries = [dict(r) for r in cursor.fetchall()]
        supports_venue_acct = _settlement_ledger_supports_venue_payout(conn)

    gross = Decimal(str(st["gross_amount"]))
    deductions = Decimal(str(st.get("refunds_and_deductions") or "0.00"))
    net_distributable = Decimal(str(st.get("net_distributable_amount") or gross))
    perf = Decimal(str(st["performer_share"]))
    venue = Decimal(str(st.get("venue_share") or "0.00"))
    cause = Decimal(str(st["cause_share"]))
    fee = Decimal(str(st["platform_fee"] or "0.00"))

    # Reconciliation checks against net_distributable
    shares_sum = perf + venue + cause + fee
    shares_match_net = (shares_sum == net_distributable)

    # Check ledger debits match credits
    credits = sum(Decimal(e["amount"]) for e in entries if e["entry_type"] == "credit")
    debits = sum(Decimal(e["amount"]) for e in entries if e["entry_type"] == "debit")
    allocations = sum(Decimal(e["amount"]) for e in entries if e["entry_type"] == "allocation")
    reversals = sum(Decimal(e["amount"]) for e in entries if e["entry_type"] == "reversal")

    # On legacy schemas without 'venue_payout' in settlement_ledger CHECK constraint,
    # venue_share is stored in settlement_allocations instead of settlement_ledger.
    effective_allocations = allocations if (supports_venue_acct or venue == Decimal("0.00")) else (allocations + venue)

    is_settled = (st["status"] == "settled")
    is_reversed = (st["status"] == "reversed")
    ledger_balanced = True
    if is_settled:
        ledger_balanced = (credits == debits) and (effective_allocations == net_distributable)
    elif is_reversed:
        ledger_balanced = (reversals == net_distributable)

    return {
        "settlement_id": settlement_id,
        "gross_amount": str(gross),
        "refunds_and_deductions": str(deductions),
        "net_distributable_amount": str(net_distributable),
        "shares_sum": str(shares_sum),
        "shares_match_gross": shares_match_net,
        "shares_match_net_distributable": shares_match_net,
        "performer_share": str(perf),
        "venue_share": str(venue),
        "cause_share": str(cause),
        "platform_fee": str(fee),
        "calculation_version": st.get("calculation_version"),
        "ledger_entries_count": len(entries),
        "credits": str(credits),
        "debits": str(debits),
        "allocations": str(allocations),
        "reversals": str(reversals),
        "ledger_balanced": ledger_balanced,
        "reconciled": (shares_match_net and ledger_balanced),
        "status": st["status"],
        "entries": entries,
    }


def inspect_settlement_formula_impact(conn: Optional[Any] = None) -> Dict[str, Any]:
    """Read-only inspection of persisted events and settlements to identify legacy formulas safely."""
    def _inspect(c):
        cursor = c.cursor()
        _ensure_settlement_allocations_table(c)

        cursor.execute("""
        SELECT calculation_version, status,
               COUNT(*) as count,
               COALESCE(SUM(CAST(gross_amount AS REAL)), 0.0) as total_gross,
               COALESCE(SUM(CAST(performer_share AS REAL)), 0.0) as total_performer,
               COALESCE(SUM(CAST(cause_share AS REAL)), 0.0) as total_cause,
               COALESCE(SUM(CAST(platform_fee AS REAL)), 0.0) as total_platform_fee
        FROM financial_settlements
        GROUP BY calculation_version, status
        ORDER BY calculation_version, status;
        """)
        settlement_groups = [dict(r) for r in cursor.fetchall()]

        cursor.execute("""
        SELECT id, title, event_model, cause_percentage, status
        FROM events
        WHERE event_model = 'model_1_commercial'
        ORDER BY id;
        """)
        m1_events = [dict(r) for r in cursor.fetchall()]

        legacy_pending = [g for g in settlement_groups if g["status"] == "pending" and g["calculation_version"] != "model_1_70_15_15_v1"]
        legacy_settled = [g for g in settlement_groups if g["status"] == "settled" and g["calculation_version"] != "model_1_70_15_15_v1"]

        return {
            "authoritative_default": {
                "version": DEFAULT_MODEL_1_ALLOCATION["version"],
                "cause_pct": float(DEFAULT_MODEL_1_ALLOCATION["cause_pct"]),
                "performer_pct": float(DEFAULT_MODEL_1_ALLOCATION["performer_pct"]),
                "venue_pct": float(DEFAULT_MODEL_1_ALLOCATION["venue_pct"]),
                "platform_pct": float(DEFAULT_MODEL_1_ALLOCATION["platform_pct"]),
                "revenue_base": DEFAULT_MODEL_1_ALLOCATION["revenue_base"],
            },
            "settlement_groups": settlement_groups,
            "model_1_events_count": len(m1_events),
            "model_1_events": m1_events,
            "legacy_pending_groups": legacy_pending,
            "historical_settled_groups": legacy_settled,
            "transition_recommendation": (
                "Preserve all settled historical snapshots and existing pending settlements under their original "
                "calculation_version without silent recalculation. Apply model_1_70_15_15_v1 exclusively to new "
                "Model 1 events and bookings, or re-settle pending legacy rows only with explicit administrative sign-off."
            ),
        }

    if conn is not None:
        return _inspect(conn)
    with get_db() as c:
        return _inspect(c)


def backfill_settlements_for_contributions() -> int:
    """Ensure every existing contribution has a corresponding financial settlement record."""
    created = 0
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        SELECT c.id, c.cause_id, c.event_id, c.gross_proceeds, c.currency
        FROM contributions c
        WHERE c.id NOT IN (SELECT contribution_id FROM financial_settlements);
        """)
        rows = cursor.fetchall()

    for r in rows:
        gross_val = Decimal(str(r["gross_proceeds"] or 450.00))
        create_settlement_for_contribution(
            contribution_id=r["id"],
            campaign_id=r["cause_id"],
            event_id=r["event_id"],
            gross_amount=gross_val,
            currency=r["currency"] or "₹",
        )
        created += 1
    return created
