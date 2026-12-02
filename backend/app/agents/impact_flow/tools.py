"""Specialist tools for ImpactFlow agent.
Retrieves SQLite campaign details and contribution ledgers, and performs deterministic financial allocations.
All financial calculations are executed by deterministic Python functions.
"""
from typing import Dict, Any, List, Optional
from decimal import Decimal
from app.database import get_db
from app.services.event_metadata import extract_and_sanitize_event_metadata
from app.services.financial_settlement import (
    DEFAULT_CAUSE_PCT,
    DEFAULT_PERFORMER_PCT,
    DEFAULT_VENUE_PCT,
    DEFAULT_MODEL_1_ALLOCATION,
    calculate_exact_allocation,
)

# Data-driven allocation rules retrieved from SQLite records (events, causes, and venues)

def get_campaign_details(
    cause_id: Optional[str] = None,
    title_keyword: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Retrieve social impact campaign details from the platform database.

    Args:
        cause_id: Optional specific cause identifier (e.g. 'cause-01').
        title_keyword: Optional search term to filter campaigns by title or focus area.

    Returns:
        List of campaign records with fundraising progress and organizer details.
    """
    query = "SELECT * FROM causes WHERE 1=1"
    params: List[Any] = []

    if cause_id and cause_id.strip():
        query += " AND id = ?"
        params.append(cause_id.strip())

    if title_keyword and title_keyword.strip():
        query += " AND (LOWER(title) LIKE ? OR LOWER(focus_area) LIKE ?)"
        term = f"%{title_keyword.strip().lower()}%"
        params.extend([term, term])

    query += " ORDER BY current_amount DESC"

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(query, params)
        rows = cursor.fetchall()
        return [
            {
                "id": r["id"],
                "title": r["title"],
                "tagline": r["tagline"],
                "description": r["description"],
                "target_amount": r["target_amount"],
                "current_amount": r["current_amount"],
                "currency": r["currency"] or "₹",
                "progress_percentage": round((r["current_amount"] / r["target_amount"]) * 100, 1) if r["target_amount"] > 0 else 0,
                "linked_performances_count": r["linked_performances_count"],
                "organizer": {
                    "name": r["organizer_name"],
                    "type": r["organizer_type"],
                    "verified": bool(r["organizer_verified"]),
                },
                "focus_area": r["focus_area"],
                "is_demonstration": bool(r["is_demonstration"]),
            }
            for r in rows
        ]

def get_contribution_ledger(
    cause_id: Optional[str] = None,
    limit: int = 20,
) -> List[Dict[str, Any]]:
    """Retrieve transparent simulated contribution ledger entries from SQLite.

    Args:
        cause_id: Optional campaign ID filter.
        limit: Maximum number of ledger entries to return.

    Returns:
        List of simulated ledger entries recording ticket contributions.
    """
    query = "SELECT * FROM contributions WHERE 1=1"
    params: List[Any] = []

    if cause_id and cause_id.strip():
        query += " AND cause_id = ?"
        params.append(cause_id.strip())

    query += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(query, params)
        rows = cursor.fetchall()
        return [
            {
                "id": r["id"],
                "cause_id": r["cause_id"],
                "cause_title": r["cause_title"],
                "event_id": r["event_id"],
                "event_title": r["event_title"],
                "performer_name": r["performer_name"],
                "venue_name": r["venue_name"],
                "booking_id": r["booking_id"],
                "date": r["date"],
                "tickets_sold": r["tickets_sold"],
                "gross_proceeds": r["gross_proceeds"],
                "pledged_percentage": r["pledged_percentage"],
                "amount": r["impact_amount"],
                "currency": r["currency"] or "₹",
                "is_simulated": bool(r["is_simulated"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

def resolve_allocation_rule(
    event_id: Optional[str] = None,
    cause_id: Optional[str] = None,
    venue_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Retrieve the applicable allocation percentages from existing database records and authoritative defaults."""
    with get_db() as conn:
        cursor = conn.cursor()

        # Case 1: Specific event requested or matched
        if event_id:
            cursor.execute("SELECT * FROM events WHERE id = ? OR LOWER(title) LIKE ?;", (event_id, f"%{event_id.lower()}%"))
            event_row = cursor.fetchone()
            if event_row:
                meta, _ = extract_and_sanitize_event_metadata(event_row["description"])
                ev_keys = set(event_row.keys())
                ev_model = (event_row["event_model"] if "event_model" in ev_keys and event_row["event_model"] else meta.get("event_model"))

                if ev_model == "model_2_open_talent":
                    return {
                        "event_model": "model_2_open_talent",
                        "artist_percentage": 0.0,
                        "venue_percentage": 0.0,
                        "cause_percentage": 0.0,
                        "campaign_id": event_row["cause_id"],
                        "campaign_name": event_row["cause_name"] or "None (Free Open Talent)",
                        "rule_source": f"Event '{event_row['title']}' (Model 2 Open Talent — Free RSVP, no paid-event split)",
                    }
                if ev_model == "model_3_cause_driven":
                    return {
                        "event_model": "model_3_cause_driven",
                        "artist_percentage": 0.0,
                        "venue_percentage": 0.0,
                        "cause_percentage": 100.0,
                        "campaign_id": event_row["cause_id"] or "cause-01",
                        "campaign_name": event_row["cause_name"] or "Verified Cause Endowment",
                        "rule_source": f"Event '{event_row['title']}' (Model 3 Voluntary Donations — 100% to cause endowment)",
                    }

                c_id = event_row["cause_id"] or "cause-01"
                c_name = event_row["cause_name"] or "Community Arts Impact Fund"
                perf_meta = meta.get("performer_percentage")
                venue_meta = meta.get("venue_percentage")
                cause_val = event_row["cause_percentage"]

                # If event has an explicit complete Model 1 split, use it deterministically
                if cause_val is not None and perf_meta is not None and venue_meta is not None:
                    cause_pct = float(cause_val)
                    artist_pct = float(perf_meta)
                    venue_pct = float(venue_meta)
                    if round(cause_pct + artist_pct + venue_pct, 2) == 100.0:
                        return {
                            "event_model": ev_model or "model_1_commercial",
                            "artist_percentage": artist_pct,
                            "venue_percentage": venue_pct,
                            "cause_percentage": cause_pct,
                            "campaign_id": c_id,
                            "campaign_name": c_name,
                            "rule_source": f"Event '{event_row['title']}' configured Model 1 split ({cause_pct}% cause / {artist_pct}% performer / {venue_pct}% venue)",
                        }

                # Legacy seeded record without metadata split: preserve stored cause_percentage + host policy if explicitly queried
                if cause_val is not None and float(cause_val) > 0:
                    cause_pct = float(cause_val)
                    v_id = event_row["venue_id"]
                    venue_pct = DEFAULT_VENUE_PCT
                    if v_id:
                        cursor.execute("SELECT host_policy FROM stage_venues WHERE id = ?;", (v_id,))
                        v_row = cursor.fetchone()
                        if v_row and v_row["host_policy"]:
                            pol = v_row["host_policy"].lower()
                            if "free venue hire" in pol:
                                venue_pct = 0.0
                            elif "85%" in pol:
                                venue_pct = 15.0
                            elif "80%" in pol:
                                venue_pct = 10.0
                            elif "75/25" in pol:
                                venue_pct = 25.0
                    artist_pct = max(0.0, round(100.0 - (cause_pct + venue_pct), 2))
                    if round(cause_pct + artist_pct + venue_pct, 2) == 100.0:
                        return {
                            "event_model": ev_model or "model_1_commercial",
                            "artist_percentage": artist_pct,
                            "venue_percentage": venue_pct,
                            "cause_percentage": cause_pct,
                            "campaign_id": c_id,
                            "campaign_name": c_name,
                            "rule_source": f"Legacy event '{event_row['title']}' stored pledge ({cause_pct}%) & venue policy ({venue_pct}%)",
                        }

        # Case 2: Specific cause requested -> check linked complete Model 1 event, else authoritative 70/15/15 default
        if cause_id:
            cursor.execute("SELECT * FROM events WHERE cause_id = ? AND event_model = 'model_1_commercial' ORDER BY created_at DESC LIMIT 1;", (cause_id,))
            event_row = cursor.fetchone()
            if event_row:
                meta, _ = extract_and_sanitize_event_metadata(event_row["description"])
                perf_meta = meta.get("performer_percentage")
                venue_meta = meta.get("venue_percentage")
                cause_val = event_row["cause_percentage"]
                if cause_val is not None and perf_meta is not None and venue_meta is not None:
                    cause_pct = float(cause_val)
                    artist_pct = float(perf_meta)
                    venue_pct = float(venue_meta)
                    if round(cause_pct + artist_pct + venue_pct, 2) == 100.0:
                        return {
                            "event_model": "model_1_commercial",
                            "artist_percentage": artist_pct,
                            "venue_percentage": venue_pct,
                            "cause_percentage": cause_pct,
                            "campaign_id": cause_id,
                            "campaign_name": event_row["cause_name"],
                            "rule_source": f"Configured campaign Model 1 rule from '{event_row['title']}' ({cause_pct}% cause / {artist_pct}% performer / {venue_pct}% venue)",
                        }

            cursor.execute("SELECT title FROM causes WHERE id = ?;", (cause_id,))
            cause_row = cursor.fetchone()
            c_name = cause_row["title"] if cause_row else "Grassroots Arts Fund"
            return {
                "event_model": "model_1_commercial",
                "artist_percentage": DEFAULT_PERFORMER_PCT,
                "venue_percentage": DEFAULT_VENUE_PCT,
                "cause_percentage": DEFAULT_CAUSE_PCT,
                "campaign_id": cause_id,
                "campaign_name": c_name,
                "rule_source": f"Authoritative Model 1 default for '{c_name}' (70% cause / 15% performer / 15% venue provider)",
            }

        # Case 3: Authoritative Model 1 Platform Default (70% Cause / 15% Performer / 15% Venue Provider)
        cursor.execute("SELECT id, title FROM causes WHERE id = 'cause-01';")
        c_row = cursor.fetchone()
        return {
            "event_model": "model_1_commercial",
            "artist_percentage": DEFAULT_PERFORMER_PCT,
            "venue_percentage": DEFAULT_VENUE_PCT,
            "cause_percentage": DEFAULT_CAUSE_PCT,
            "campaign_id": c_row["id"] if c_row else "cause-01",
            "campaign_name": c_row["title"] if c_row else "Instruments for Riverbank Classrooms",
            "rule_source": "Authoritative Model 1 default (70% cause / 15% performer / 15% venue provider of net distributable revenue)",
        }

def calculate_contribution_allocation(
    ticket_price: float,
    ticket_count: int,
    event_id: Optional[str] = None,
    cause_id: Optional[str] = None,
    venue_id: Optional[str] = None,
    refunds_and_deductions: float = 0.0,
) -> Dict[str, Any]:
    """Deterministically calculate revenue splits and social cause allocation on net distributable revenue."""
    if ticket_price < 0 or ticket_count <= 0:
        return {"error": "Invalid ticket pricing or count", "gross_total": 0.0}
    if refunds_and_deductions < 0:
        return {"error": "Refunds and deductions cannot be negative", "gross_total": 0.0}

    gross_d = Decimal(str(ticket_price)) * Decimal(str(ticket_count))
    deductions_d = Decimal(str(refunds_and_deductions))
    if deductions_d > gross_d:
        return {"error": "Refunds and deductions cannot exceed gross proceeds", "gross_total": float(gross_d)}

    rule = resolve_allocation_rule(event_id=event_id, cause_id=cause_id, venue_id=venue_id)
    if rule.get("event_model") == "model_2_open_talent":
        return {
            "is_simulated": True,
            "event_model": "model_2_open_talent",
            "pricing_parameters": {
                "ticket_price": 0.0,
                "ticket_count": ticket_count,
                "currency": "₹",
            },
            "gross_total": 0.0,
            "refunds_and_deductions": 0.0,
            "net_distributable_revenue": 0.0,
            "reconciled_sum": 0.0,
            "allocation_breakdown": None,
            "rule_source": rule["rule_source"],
            "formula_notice": "Model 2 Open Talent events use free admission / RSVP. No paid-event settlement split applies.",
        }

    cause_pct = float(rule["cause_percentage"])
    venue_pct = float(rule["venue_percentage"])
    artist_pct = float(rule["artist_percentage"])

    alloc = calculate_exact_allocation(
        gross_amount=gross_d,
        split_rule={
            "version": DEFAULT_MODEL_1_ALLOCATION["version"],
            "cause_pct": Decimal(str(cause_pct)),
            "performer_pct": Decimal(str(artist_pct)),
            "venue_pct": Decimal(str(venue_pct)),
            "platform_pct": Decimal("0.00"),
        },
        refunds_and_deductions=deductions_d,
    )

    gross_total = float(Decimal(alloc["gross_amount"]))
    net_distributable = float(Decimal(alloc["net_distributable_amount"]))
    artist_share = float(Decimal(alloc["performer_share"]))
    venue_share = float(Decimal(alloc["venue_share"]))
    cause_pledge = float(Decimal(alloc["cause_share"]))

    return {
        "is_simulated": True,
        "event_model": rule.get("event_model", "model_1_commercial"),
        "revenue_base": "net_distributable_revenue",
        "pricing_parameters": {
            "ticket_price": ticket_price,
            "ticket_count": ticket_count,
            "currency": "₹",
        },
        "gross_total": gross_total,
        "refunds_and_deductions": float(Decimal(alloc["refunds_and_deductions"])),
        "net_distributable_revenue": net_distributable,
        "reconciled_sum": net_distributable,
        "allocation_breakdown": {
            "artist_share": {
                "amount": artist_share,
                "percentage": f"{artist_pct:.1f}%",
                "description": "Performer compensation from net distributable revenue",
            },
            "venue_host_share": {
                "amount": venue_share,
                "percentage": f"{venue_pct:.1f}%",
                "description": "Venue provider share from net distributable revenue",
            },
            "social_cause_pledge": {
                "amount": cause_pledge,
                "percentage": f"{cause_pct:.1f}%",
                "campaign_id": rule["campaign_id"],
                "campaign_name": rule["campaign_name"],
                "description": "Direct public-benefit allocation to verified cause campaign",
            },
        },
        "rule_source": rule["rule_source"],
        "formula_notice": f"Calculated deterministically using: {rule['rule_source']}. Reconciled to net distributable revenue.",
    }

def generate_impact_report(cause_id: str) -> Dict[str, Any]:
    """Generate a deterministic social impact report from real database figures and verify ledger consistency.

    Args:
        cause_id: Unique campaign identifier.

    Returns:
        Structured impact audit containing raised totals, deterministic tangible outcomes, and ledger verification.
    """
    campaigns = get_campaign_details(cause_id=cause_id)
    if not campaigns:
        return {"error": f"Campaign '{cause_id}' not found in registry."}

    campaign = campaigns[0]
    total_raised = campaign["current_amount"]
    focus = campaign["focus_area"].lower()

    # Deterministic tangible impact units derived from actual totals raised
    tangible_metrics: Dict[str, Any] = {}
    if "education" in focus or "youth" in focus:
        instruments = int(total_raised / 6250)
        workshops = int(total_raised / 12500)
        students = int(total_raised / 1200)
        tangible_metrics = {
            "primary_metric": f"{instruments} Student Instrument Kits Funded",
            "secondary_metric": f"{workshops} Acoustic Mentorship Workshops",
            "community_beneficiaries": f"{students} Delta & Rural Schoolchildren Supported",
        }
    elif "heritage" in focus or "folk" in focus or "elder" in focus:
        masterclasses = int(total_raised / 15000)
        stipends = int(total_raised / 25000)
        archives = int(total_raised / 8000)
        tangible_metrics = {
            "primary_metric": f"{stipends} Elder Folk Artist Living Stipends",
            "secondary_metric": f"{masterclasses} Oral Tradition Masterclasses",
            "community_beneficiaries": f"{archives} Field Audio Archives Digitized",
        }
    elif "theatre" in focus or "disability" in focus or "access" in focus:
        access_passes = int(total_raised / 500)
        ramps = int(total_raised / 20000)
        sign_sessions = int(total_raised / 4000)
        tangible_metrics = {
            "primary_metric": f"{access_passes} Subsidized Accessibility Passes",
            "secondary_metric": f"{sign_sessions} Sign-Language Interpreted Showings",
            "community_beneficiaries": f"{ramps} Mobile Accessibility Ramps Deployed",
        }
    else:
        performances_funded = int(total_raised / 10000)
        community_sessions = int(total_raised / 3000)
        tangible_metrics = {
            "primary_metric": f"{performances_funded} Grassroots Outreach Showcases",
            "secondary_metric": f"{community_sessions} Public Cultural Gatherings",
            "community_beneficiaries": "Open Community Audience Across Districts",
        }

    # Verify ledger integrity
    ledger_entries = get_contribution_ledger(cause_id=cause_id, limit=100)
    ledger_total = round(sum(entry["amount"] for entry in ledger_entries), 2)
    ledger_count = len(ledger_entries)

    discrepancy = round(total_raised - ledger_total, 2)
    ledger_status = "CONSISTENT" if abs(discrepancy) < 1.0 else f"DISCREPANCY_NOTED (Seed difference: ₹{discrepancy:,.2f})"

    return {
        "cause_id": campaign["id"],
        "title": campaign["title"],
        "focus_area": campaign["focus_area"],
        "organizer": campaign["organizer"]["name"],
        "target_amount": campaign["target_amount"],
        "current_amount": total_raised,
        "progress_percentage": campaign["progress_percentage"],
        "deterministic_outcomes": tangible_metrics,
        "ledger_audit": {
            "tracked_contributions_count": ledger_count,
            "tracked_ledger_sum": ledger_total,
            "campaign_balance": total_raised,
            "audit_status": ledger_status,
        },
        "is_simulated": True,
        "transparency_notice": "All figures derived deterministically from the STAGE verified SQLite ledger.",
    }
