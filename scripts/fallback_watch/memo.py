"""One-page memo generator. Markdown, source-linked, receipt-hashed.
This memo is the monthly retention artifact for the $995/mo subscription."""
from __future__ import annotations


def render_memo(result: dict, diff: dict | None = None) -> str:
    lines = [
        f"# Fallback Watch — {result['client']}",
        f"Policy `{result['policy_id']}` · run {result['as_of']} · "
        f"horizon {result['horizon_days']}d (to {result['horizon_end']}) · "
        f"**Verdict: {result['verdict']}**",
        "",
    ]
    crit = [a for a in result["alerts"] if a["severity"] == "critical"]
    if crit:
        lines += ["## ⚠ ALERT — only permitted route lost", ""]
        for a in crit:
            lines.append(f"- **{a['workload']}**: {a['detail']}")
            for e in a["events"]:
                lines.append(f"  - {e['provider']}/{e['model']} "
                             f"{e['type']} {e['effective_date']} — "
                             f"{e.get('summary','')} ([source]({e['source_url']}))")
        lines += ["", "**Action:** approve a replacement route into policy "
                  "before the effective date, or accept a hard outage on "
                  "this workload. This is the failure Fallback Watch exists "
                  "to surface early.", ""]
    other = [a for a in result["alerts"] if a["severity"] != "critical"]
    if other:
        lines += ["## Other changes", ""]
        for a in other:
            src = "; ".join(f"[source]({e['source_url']})"
                            for e in a["events"])
            lines.append(f"- [{a['severity']}] {a['detail']} {src}")
        lines.append("")
    if not result["alerts"]:
        lines += ["No permitted route is affected by provider/model changes "
                  "in this horizon. Policy holds as written.", ""]
    lines += ["## Route depth by workload", "",
              "| Workload | Criticality | Routes before | Routes after |",
              "|---|---|---|---|"]
    for w in result["workloads"]:
        flag = " ⚠" if w["routes_after"] == 0 else ""
        lines.append(f"| {w['name']} | {w['criticality']} | "
                     f"{w['routes_before']} | {w['routes_after']}{flag} |")
    if diff:
        lines += ["", f"## Since last run: {diff['verdict_change']}", "",
                  f"- New alerts: {len(diff['new_alerts'])} · "
                  f"Resolved: {len(diff['resolved_alerts'])} · "
                  f"Persisting: {len(diff['persisting_alerts'])}"]
        for a in diff["new_alerts"]:
            lines.append(f"- NEW [{a['severity']}] {a['detail']}")
        for a in diff["resolved_alerts"]:
            lines.append(f"- RESOLVED {a['kind']} on {a['workload']}")
    lines += ["", "---",
              "Scope: policy-permitted routes vs announced provider/model "
              "changes. Proves route permission, not runtime availability.",
              f"Receipt sha256: `{result['receipt_sha256']}`"]
    return "\n".join(lines) + "\n"
