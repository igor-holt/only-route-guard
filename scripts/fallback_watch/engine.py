"""Monthly re-run engine: policy snapshot x change feed -> diff + alerts.

Alert taxonomy (the product):
  ONLY_ROUTE_LOST  CRITICAL  workload had >=1 permitted route, now 0 remain
                             available within the horizon. This is the alert
                             an infra team pays to never learn the hard way.
  REDUNDANCY_LOST  WARNING   routes remain, but fallback depth dropped to 1.
  ROUTE_REMOVED    INFO      a permitted route is going away; alternatives hold.
  UPCOMING_REMOVAL WARNING   removing event effective beyond the horizon.
  PRICE_CHANGE     INFO      permitted route repriced.

False-fire guards: events for non-permitted provider/model pairs are ignored;
events effective beyond the horizon never produce ONLY_ROUTE_LOST.
Deterministic: same inputs -> same output + same receipt hash.
"""
from __future__ import annotations
import hashlib
import json
from datetime import date, timedelta
from .policy import REMOVING_TYPES, parse_date, validate_feed, validate_policy


def _key(route_or_event):
    return (route_or_event["provider"].lower(),
            route_or_event["model"].lower())


def evaluate(policy: dict, feed: dict, as_of: date,
             horizon_days: int = 45) -> dict:
    validate_policy(policy)
    validate_feed(feed)
    horizon_end = as_of + timedelta(days=horizon_days)

    removing_now, upcoming, price = {}, {}, {}
    for e in feed["events"]:
        eff = parse_date(e["effective_date"], "effective_date")
        if e["type"] in REMOVING_TYPES:
            if eff <= horizon_end:
                removing_now.setdefault(_key(e), []).append(e)
            else:
                upcoming.setdefault(_key(e), []).append(e)
        elif e["type"] == "price_change" and eff <= horizon_end:
            price.setdefault(_key(e), []).append(e)

    workloads, alerts = [], []
    for w in policy["workloads"]:
        routes_before = list(w["permitted_routes"])
        surviving, removed = [], []
        for r in routes_before:
            evs = removing_now.get(_key(r))
            (removed if evs else surviving).append(
                {"route": r, "events": evs or []})
        entry = {
            "id": w["id"], "name": w["name"],
            "criticality": w.get("criticality", "standard"),
            "routes_before": len(routes_before),
            "routes_after": len(surviving),
            "surviving_routes": [s["route"] for s in surviving],
            "removed_routes": removed,
        }
        workloads.append(entry)

        def alert(kind, severity, detail, events):
            alerts.append({"kind": kind, "severity": severity,
                           "workload_id": w["id"], "workload": w["name"],
                           "detail": detail, "events": events})

        removed_events = [e for rm in removed for e in rm["events"]]
        if routes_before and not surviving:
            alert("ONLY_ROUTE_LOST", "critical",
                  f"{w['name']} loses its only permitted route(s) "
                  f"({len(routes_before)} -> 0) by {horizon_end}. "
                  "No policy-permitted fallback remains.",
                  removed_events)
        elif removed and len(surviving) == 1 and len(routes_before) > 1:
            alert("REDUNDANCY_LOST", "warning",
                  f"{w['name']} drops to a single permitted route "
                  f"({len(routes_before)} -> 1); next removal strands it.",
                  removed_events)
        elif removed:
            alert("ROUTE_REMOVED", "info",
                  f"{w['name']}: {len(removed)} permitted route(s) removed, "
                  f"{len(surviving)} remain.", removed_events)

        for r in routes_before:
            for e in upcoming.get(_key(r), []):
                alert("UPCOMING_REMOVAL", "warning",
                      f"{w['name']}: {r['provider']}/{r['model']} "
                      f"{e['type']} effective {e['effective_date']} "
                      f"(beyond {horizon_days}d horizon).", [e])
            for e in price.get(_key(r), []):
                alert("PRICE_CHANGE", "info",
                      f"{w['name']}: {r['provider']}/{r['model']} "
                      f"price change effective {e['effective_date']}.", [e])

    sev_rank = {"critical": 0, "warning": 1, "info": 2}
    alerts.sort(key=lambda a: (sev_rank[a["severity"]], a["workload_id"],
                               a["kind"]))
    result = {
        "client": policy["client"], "policy_id": policy["policy_id"],
        "as_of": as_of.isoformat(), "horizon_days": horizon_days,
        "horizon_end": horizon_end.isoformat(),
        "verdict": ("ALERT" if any(a["severity"] == "critical"
                                   for a in alerts)
                    else "WATCH" if alerts else "CLEAR"),
        "workloads": workloads, "alerts": alerts,
    }
    result["receipt_sha256"] = hashlib.sha256(json.dumps(
        {"policy": policy, "feed": feed, "as_of": result["as_of"],
         "horizon_days": horizon_days, "alerts": alerts},
        sort_keys=True).encode()).hexdigest()
    return result


def diff_evaluations(previous: dict, current: dict) -> dict:
    """Month-over-month diff: which alerts are new, resolved, or persisting."""
    def sig(a):
        return (a["kind"], a["workload_id"])
    prev = {sig(a): a for a in previous["alerts"]}
    cur = {sig(a): a for a in current["alerts"]}
    return {
        "new_alerts": [cur[k] for k in sorted(cur.keys() - prev.keys())],
        "resolved_alerts": [prev[k] for k in sorted(prev.keys() - cur.keys())],
        "persisting_alerts": [cur[k] for k in sorted(cur.keys() & prev.keys())],
        "verdict_change": f"{previous['verdict']} -> {current['verdict']}",
    }
