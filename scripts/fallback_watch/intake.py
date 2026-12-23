"""Intake / qualification gate.

Three gates (from the Atlas pilot design): named release owner, concrete
fallback/provider change, decision date. All three -> qualified (booking).
Any missing -> nurture sequence, zero Igor time. Pure function, no I/O,
so it drops behind any form/webhook later.
"""
from __future__ import annotations
from datetime import date
from .policy import parse_date

MIN_CHANGE_CHARS = 20       # "switching models" is not a concrete change
MAX_DECISION_DAYS = 120     # dated decision must be near enough to act on


def qualify(intake: dict, today: date | None = None) -> dict:
    today = today or date.today()
    gates, reasons = {}, []

    owner = (intake.get("release_owner") or {})
    gates["release_owner"] = bool(
        str(owner.get("name", "")).strip()
        and "@" in str(owner.get("email", "")))
    if not gates["release_owner"]:
        reasons.append("no named release owner with email")

    change = str(intake.get("concrete_change", "")).strip()
    gates["concrete_change"] = len(change) >= MIN_CHANGE_CHARS
    if not gates["concrete_change"]:
        reasons.append("no concrete fallback/provider change described")

    raw_date = intake.get("decision_date")
    gates["decision_date"] = False
    if raw_date:
        try:
            d = parse_date(raw_date, "decision_date")
            if d < today:
                reasons.append(f"decision date {d} already passed")
            elif (d - today).days > MAX_DECISION_DAYS:
                reasons.append(f"decision date {d} >{MAX_DECISION_DAYS}d out")
            else:
                gates["decision_date"] = True
        except ValueError:
            reasons.append(f"unparseable decision date {raw_date!r}")
    else:
        reasons.append("no decision date")

    qualified = all(gates.values())
    return {
        "qualified": qualified,
        "gates": gates,
        "reasons": reasons,
        "next_step": "book_discovery_call" if qualified else "nurture_sequence",
        "offer": ({"pilot_usd": 1950, "subscription_usd_per_month": 995}
                  if qualified else None),
        "nurture": ([] if qualified else [
            "day0: sample Fallback Watch memo (only-route-lost alert demo)",
            "day7: deprecation-calendar note for their stated providers",
            "day21: re-ask for decision date + release owner",
        ]),
    }
