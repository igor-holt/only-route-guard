"""CLI: qualify | run | demo. Exit 2 when a CRITICAL alert fires, so cron /
CI / a Worker can page on it without parsing output."""
from __future__ import annotations
import argparse
import json
import os
import sys
from datetime import date

from .engine import diff_evaluations, evaluate
from .intake import qualify
from .memo import render_memo
from .policy import load_feed, load_policy, parse_date

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main(argv=None):
    p = argparse.ArgumentParser(prog="fallback-watch")
    sub = p.add_subparsers(dest="cmd", required=True)

    q = sub.add_parser("qualify", help="intake qualification gate")
    q.add_argument("intake_json")

    r = sub.add_parser("run", help="monthly re-run -> memo + receipt")
    r.add_argument("--policy", required=True)
    r.add_argument("--feed", required=True)
    r.add_argument("--as-of", default=date.today().isoformat())
    r.add_argument("--horizon-days", type=int, default=45)
    r.add_argument("--previous", help="previous receipt JSON for MoM diff")
    r.add_argument("--memo-out")
    r.add_argument("--receipt-out")

    sub.add_parser("demo", help="sample end-to-end run on fixtures")
    args = p.parse_args(argv)

    if args.cmd == "qualify":
        with open(args.intake_json) as fh:
            print(json.dumps(qualify(json.load(fh)), indent=2))
        return 0

    if args.cmd == "demo":
        args.policy = os.path.join(HERE, "fixtures/sample_policy.json")
        args.feed = os.path.join(HERE, "fixtures/sample_feed.json")
        args.as_of, args.horizon_days = "2026-12-14", 45
        args.previous = None
        args.memo_out = os.path.join(HERE, "out/sample-memo.md")
        args.receipt_out = os.path.join(HERE, "out/sample-receipt.json")

    result = evaluate(load_policy(args.policy), load_feed(args.feed),
                      parse_date(args.as_of, "as-of"), args.horizon_days)
    diff = None
    if getattr(args, "previous", None):
        with open(args.previous) as fh:
            diff = diff_evaluations(json.load(fh), result)
    memo = render_memo(result, diff)
    print(memo)
    for path, content in ((args.memo_out, memo),
                          (args.receipt_out,
                           json.dumps(result, indent=2))):
        if path:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w") as fh:
                fh.write(content)
            print(f"wrote {path}", file=sys.stderr)
    return 2 if result["verdict"] == "ALERT" else 0


if __name__ == "__main__":
    sys.exit(main())
