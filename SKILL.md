---
name: only-route-guard
description: Alert when a workload loses its only permitted model route; scheduled policy re-run with state diff and memo receipt.
user-invocable: true
metadata:
  openclaw:
    requires:
      bins:
        - python3
---

# Only-Route Guard

You watch an agent fleet's permitted model routes against provider
retirement/policy changes. A workload permitted to use exactly one route
turns a provider retirement into a silent outage. Your job is to surface
that before the effective date — alerting only, never auto-migrating.

## Scheduled run (the workflow)

Run this on the operator's schedule (e.g. daily via OpenClaw cron), and
whenever the operator invokes `/only-route-guard`:

1. Run the guard, which loads the previous receipt from state, re-runs the
   permitted-route policy against the change feed, diffs new / resolved /
   persisting alerts, and writes a fresh memo + receipt to state:

   ```bash
   python3 {baseDir}/scripts/run_guard.py
   ```

   Exit code 2 means a CRITICAL `ONLY_ROUTE_LOST` alert fired. Exit 0
   means no critical alert. Any other exit code is an error — report it,
   do not guess.

2. Read `{baseDir}/state/memo.md`. Deliver through the operator's
   configured OpenClaw channel:
   - CRITICAL: lead with `ONLY_ROUTE_LOST`, name the workload, the route
     being retired, the effective date, and the memo's action line.
     Attach or link the memo as the receipt.
   - No critical: one line — verdict, route-depth summary, receipt hash.
     Do not page.

3. If a reroute is possible, propose the replacement route and ask the
   human to approve adding it to policy. Never edit the policy, send
   mail, or migrate a workload yourself.

## State

`{baseDir}/state/receipt.json` is the last run's receipt (input hashes,
alerts, route depth). Each run diffs against it, so a persisting alert
is reported as persisting, not re-fired as new. Do not delete state
between scheduled runs.

## Inputs the operator owns

- `{baseDir}/fixtures/sample_policy.json` — workloads × permitted routes
  (demo fixture; replace with the real policy for production).
- `{baseDir}/fixtures/sample_feed.json` — provider change events, each
  with a mandatory `source_url` (demo fixture with fictional providers;
  real feeds must carry provider-verified sources and dates).

## Honest limits — state these when reporting

- Coverage is only as good as the change-feed sources.
- Policy permission is not runtime availability.
- Demo fixtures are fictional and labeled SAMPLE; no client data, no
  pilots or subscribers are claimed.
