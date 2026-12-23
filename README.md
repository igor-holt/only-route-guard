# Only-Route Guard

An OpenClaw skill that alerts when a workload loses its **only permitted
model route**. A workload permitted to use exactly one route turns a
provider retirement into a silent outage; this guard surfaces that before
the effective date — alerting only, never auto-migrating.

Built for the OpenClaw DEV Challenge Round 2 (Workshop Wonders track).

## Demo

[Terminal demo video (56s)](demo/only-route-guard-terminal-demo.mp4) —
run 1 raises the `ONLY_ROUTE_LOST` alert (exit 2), run 2 reports the same
alert as persisting (New 0, Persisting 5) instead of re-paging. The demo
uses the fictional SAMPLE fixtures in `fixtures/` and shows the guard
script in a terminal; it is not a live OpenClaw invocation (see Honest
limits).

## How it works

On a schedule (e.g. daily via OpenClaw cron) or on `/only-route-guard`
invocation, the skill runs `scripts/run_guard.py`, which:

1. Loads the operator's permitted-route policy (workloads × routes).
2. Re-runs the policy against a provider change feed (retirements, price
   changes; every event must carry a `source_url`).
3. Diffs against the previous run's receipt — new / resolved / persisting
   alerts — so a persisting alert is reported as persisting, not re-fired
   as new on every scheduled run.
4. Writes a memo + receipt (with input hashes) to `state/`.

Exit code 2 = CRITICAL `ONLY_ROUTE_LOST` alert. Exit 0 = no critical
alert. The skill then delivers the memo through the operator's configured
OpenClaw channel and, if a reroute exists, proposes it for human approval.
It never edits policy, sends mail, or migrates a workload itself.

## Try it

```bash
# as an OpenClaw skill: copy this directory to
# ~/.openclaw/workspace/skills/only-route-guard/, then invoke
# /only-route-guard or schedule it via OpenClaw cron.

# or run the guard directly (stdlib Python 3, no dependencies):
python3 scripts/run_guard.py; echo "exit=$?"   # run 1: ALERT, exit 2
python3 scripts/run_guard.py; echo "exit=$?"   # run 2: Persisting 5, New 0
```

Replace `fixtures/sample_policy.json` / `fixtures/sample_feed.json` with
your real policy and a provider-verified change feed for production use.
`ORG_POLICY`, `ORG_FEED`, and `ORG_AS_OF` environment variables override
the fixture paths and run date.

## Measured receipts (Dec 23, 2026, this repo's fixtures)

- Engine tests: **14/14 PASS** (`receipts/engine-tests.txt`).
- Run 1 (fresh state): exit 2, Verdict **ALERT** — Checkout agent loses its
  only permitted route, 1 → 0 (`receipts/run1-alert.txt`).
- Run 2 (state diff): exit 2, **New 0 · Resolved 0 · Persisting 5**
  (`receipts/run2-persisting.txt`).

## Honest limits

- **Not yet verified loaded by a live OpenClaw instance.** The skill
  package format was checked against OpenClaw skill docs; the guard script
  itself is tested end-to-end as above. A live `/only-route-guard`
  invocation recording is pending.
- Demo fixtures are fictional and labeled SAMPLE; no client data, pilots,
  or subscribers are claimed.
- Coverage is only as good as the change-feed sources. Policy permission
  is not runtime availability — this proves route permission against
  announced changes, nothing more.
- Main-track entry; no OpenShell-specific behavior is claimed.

## License

Dual-licensed under MIT OR Apache-2.0 (`LICENSE-MIT`, `LICENSE-APACHE`).
Copyright 2026 Igor Holt, Kovach Enterprises LLC.
