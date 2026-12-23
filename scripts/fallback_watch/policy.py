"""Policy model + change-feed model, with strict validation.

Policy (buyer-supplied, captured at pilot):
  {"client": str, "policy_id": str,
   "workloads": [{"id": str, "name": str, "criticality": "critical|standard",
                  "permitted_routes": [{"provider": str, "model": str,
                                        "priority": int}]}]}

Change feed (pluggable: fixture file now; provider status/deprecation
scrapers later emit the same shape):
  {"events": [{"id": str, "type": one of EVENT_TYPES, "provider": str,
               "model": str, "effective_date": "YYYY-MM-DD",
               "source_url": str, "summary": str}]}
"""
from __future__ import annotations
import json
from datetime import date

EVENT_TYPES = {"model_retirement", "model_deprecation", "provider_outage",
               "price_change", "model_available"}
# Event types that make a permitted route unavailable once effective.
REMOVING_TYPES = {"model_retirement", "model_deprecation", "provider_outage"}


def _require(cond, msg):
    if not cond:
        raise ValueError(msg)


def parse_date(s, field):
    try:
        return date.fromisoformat(s)
    except (TypeError, ValueError):
        raise ValueError(f"{field}: expected YYYY-MM-DD, got {s!r}")


def validate_policy(p):
    _require(isinstance(p, dict), "policy must be an object")
    _require(p.get("client"), "policy.client required")
    _require(p.get("policy_id"), "policy.policy_id required")
    workloads = p.get("workloads")
    _require(isinstance(workloads, list) and workloads,
             "policy.workloads must be a non-empty list")
    seen = set()
    for w in workloads:
        _require(w.get("id") and w.get("name"), "workload id+name required")
        _require(w["id"] not in seen, f"duplicate workload id {w['id']}")
        seen.add(w["id"])
        _require(w.get("criticality", "standard") in ("critical", "standard"),
                 f"{w['id']}: criticality must be critical|standard")
        routes = w.get("permitted_routes")
        _require(isinstance(routes, list) and routes,
                 f"{w['id']}: permitted_routes must be non-empty "
                 "(a workload with zero permitted routes is already broken)")
        for r in routes:
            _require(r.get("provider") and r.get("model"),
                     f"{w['id']}: route needs provider+model")
    return p


def validate_feed(f):
    _require(isinstance(f, dict) and isinstance(f.get("events"), list),
             "feed must be {events: [...]}")
    seen = set()
    for e in f["events"]:
        _require(e.get("id"), "event id required")
        _require(e["id"] not in seen, f"duplicate event id {e['id']}")
        seen.add(e["id"])
        _require(e.get("type") in EVENT_TYPES,
                 f"{e['id']}: type must be one of {sorted(EVENT_TYPES)}")
        _require(e.get("provider") and e.get("model"),
                 f"{e['id']}: provider+model required")
        parse_date(e.get("effective_date"), f"{e['id']}.effective_date")
        _require(e.get("source_url"), f"{e['id']}: source_url required "
                 "(every change in a memo is source-linked)")
    return f


def load_policy(path):
    with open(path) as fh:
        return validate_policy(json.load(fh))


def load_feed(path):
    with open(path) as fh:
        return validate_feed(json.load(fh))
