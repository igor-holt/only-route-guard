#!/usr/bin/env python3
"""Only-Route Guard run: policy re-run + state diff + memo/receipt.

Exit 2 = CRITICAL ONLY_ROUTE_LOST (page), 0 = no critical, 1 = error.
State lives in ../state/ so scheduled OpenClaw runs diff against the
previous receipt instead of re-firing the same alert as new.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from fallback_watch.engine import diff_evaluations, evaluate
from fallback_watch.memo import render_memo
from fallback_watch.policy import load_feed, load_policy, parse_date


def main():
    policy_path = os.environ.get(
        "ORG_POLICY", os.path.join(SKILL, "fixtures", "sample_policy.json"))
    feed_path = os.environ.get(
        "ORG_FEED", os.path.join(SKILL, "fixtures", "sample_feed.json"))
    as_of = os.environ.get("ORG_AS_OF", "2026-12-14")
    state_dir = os.path.join(SKILL, "state")
    os.makedirs(state_dir, exist_ok=True)
    receipt_path = os.path.join(state_dir, "receipt.json")
    memo_path = os.path.join(state_dir, "memo.md")

    result = evaluate(load_policy(policy_path), load_feed(feed_path),
                      parse_date(as_of, "as-of"), 45)
    diff = None
    if os.path.exists(receipt_path):
        with open(receipt_path) as fh:
            diff = diff_evaluations(json.load(fh), result)
    memo = render_memo(result, diff)
    print(memo)
    with open(memo_path, "w") as fh:
        fh.write(memo)
    with open(receipt_path, "w") as fh:
        json.dump(result, fh, indent=2)
    print(f"state: {memo_path} + {receipt_path}", file=sys.stderr)
    return 2 if result["verdict"] == "ALERT" else 0


if __name__ == "__main__":
    sys.exit(main())
