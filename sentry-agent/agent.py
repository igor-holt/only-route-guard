"""Fallback Watch agent, instrumented with Sentry Agent Tracing (manual gen_ai spans).

Planner is a deterministic local rule planner (no hosted LLM key in this
environment); chat spans are labeled provider=local-rule-planner and token
counts are chars/4 estimates, disclosed in the DEV draft. Swap in a hosted
model by setting FW_MODEL_PROVIDER/FW_MODEL and wiring chat() to that API;
span shape stays identical.

Without SENTRY_DSN, envelopes are captured locally via a capture transport
(real sentry-sdk envelopes, not sent anywhere). With SENTRY_DSN set, the
same code sends to Sentry.
"""
from __future__ import annotations
import argparse, json, os, sys, time, uuid
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import sentry_sdk
from sentry_sdk.transport import Transport
from fallback_watch.engine import evaluate
from fallback_watch.intake import qualify
from fallback_watch.memo import render_memo

ROOT = Path(__file__).parent
FW = Path(__file__).resolve().parent.parent
CAPTURE = ROOT / "evidence" / "envelopes.jsonl"
CALLS = {"evaluate": 0, "qualify": 0, "render_memo": 0}

class CaptureTransport(Transport):
    def capture_envelope(self, envelope):
        CAPTURE.parent.mkdir(parents=True, exist_ok=True)
        with CAPTURE.open("a") as f:
            for item in envelope.items:
                payload = item.payload.json if item.payload else None
                f.write(json.dumps({"type": item.type, "payload": payload}) + "\n")

def est_tokens(text: str) -> int:
    return max(1, len(text) // 4)

def tool_span(name, args, fn):
    with sentry_sdk.start_span(name=f"execute_tool {name}", attributes={
        "sentry.op": "gen_ai.execute_tool", "gen_ai.operation.name": "execute_tool",
        "gen_ai.agent.name": "FallbackWatch", "gen_ai.tool.name": name,
        "gen_ai.tool.call.arguments": json.dumps(args)[:2000]}) as span:
        t0 = time.perf_counter()
        try:
            result = fn()
        except Exception as exc:
            span.set_attribute("error.type", type(exc).__name__)
            span.set_attribute("sentry.status.message", str(exc))
            raise
        span.set_attribute("gen_ai.tool.call.result", json.dumps(result, default=str)[:2000])
        span.set_attribute("app.tool.duration_ms", round((time.perf_counter()-t0)*1000, 3))
        return result

def chat_span(prompt: str, reply: str):
    with sentry_sdk.start_span(name="chat fallback-watch-planner-v1", attributes={
        "sentry.op": "gen_ai.chat", "gen_ai.operation.name": "chat",
        "gen_ai.provider.name": "local-rule-planner",
        "gen_ai.request.model": "fallback-watch-planner-v1",
        "gen_ai.input.messages": json.dumps([{"role": "user", "parts": [{"type": "text", "content": prompt[:4000]}]}]),
        "gen_ai.output.messages": json.dumps([{"role": "assistant", "parts": [{"type": "text", "content": reply[:2000]}]}]),
        "gen_ai.usage.input_tokens": est_tokens(prompt),
        "gen_ai.usage.output_tokens": est_tokens(reply),
        "gen_ai.response.finish_reasons": json.dumps(["stop"])}) as span:
        return reply

def run(mode: str) -> dict:
    policy = json.loads((FW / "fixtures/sample_policy.json").read_text())
    feed = json.loads((FW / "fixtures/sample_feed.json").read_text())
    intake = json.loads((ROOT / "sample_intake_qualified.json").read_text())
    as_of = date(2026, 12, 14)
    conv = f"fw-{mode}-{uuid.uuid4().hex[:8]}"
    try:
        sentry_sdk.ai.set_conversation_id(conv)
    except Exception:
        pass
    t0 = time.perf_counter()
    with sentry_sdk.start_span(name="invoke_agent FallbackWatch", attributes={
        "sentry.op": "gen_ai.invoke_agent", "gen_ai.operation.name": "invoke_agent",
        "gen_ai.agent.name": "FallbackWatch", "app.agent.mode": mode,
        "gen_ai.input.messages": json.dumps([{"role": "user", "parts": [{"type": "text",
            "content": "Re-run routing policy vs change feed; alert on only-route loss; qualify intake."}]}])}) as root:
        if mode == "v1":
            # v1 flaw: full policy+feed in every planner prompt, evaluate re-run per workload
            blob = json.dumps({"policy": policy, "feed": feed})
            chat_span(f"Plan re-run. Context: {blob}", "Calling evaluate_routes per workload.")
            results = []
            for w in policy["workloads"]:
                chat_span(f"Check workload {w['id']}. Context: {blob}", f"Evaluating {w['id']}.")
                results.append(tool_span("evaluate_routes", {"workload": w["id"], "as_of": str(as_of)},
                    lambda: (CALLS.__setitem__("evaluate", CALLS["evaluate"]+1), evaluate(policy, feed, as_of))[1]))
            result = results[-1]
        else:
            # v2 fix: evaluate once, planner sees only the alert summary
            result = tool_span("evaluate_routes", {"as_of": str(as_of), "horizon_days": 45},
                lambda: (CALLS.__setitem__("evaluate", CALLS["evaluate"]+1), evaluate(policy, feed, as_of))[1])
            summary = json.dumps([{"kind": a["kind"], "workload": a["workload"]} for a in result["alerts"]])
            chat_span(f"Summarize alerts: {summary}", f"{len(result['alerts'])} alerts; critical: "
                      + ", ".join(a["workload"] for a in result["alerts"] if a["severity"] == "critical"))
        verdict = tool_span("qualify_intake", {"owner": intake.get("release_owner", {}).get("email", "?")},
            lambda: (CALLS.__setitem__("qualify", CALLS["qualify"]+1), qualify(intake, today=as_of))[1])
        memo = tool_span("render_memo", {"alerts": len(result["alerts"])},
            lambda: (CALLS.__setitem__("render_memo", CALLS["render_memo"]+1),
                     {"chars": len(render_memo(result))})[1])
        root.set_attribute("app.result.alerts", len(result["alerts"]))
        root.set_attribute("app.result.critical", sum(1 for a in result["alerts"] if a["severity"] == "critical"))
    return {"mode": mode, "conversation_id": conv, "calls": dict(CALLS),
            "alerts": [(a["kind"], a["workload"]) for a in result["alerts"]],
            "qualify": verdict, "memo_chars": memo["chars"],
            "wall_ms": round((time.perf_counter()-t0)*1000, 2)}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--mode", choices=["v1", "v2"], required=True)
    args = ap.parse_args()
    dsn = os.environ.get("SENTRY_DSN")
    sentry_sdk.init(dsn=dsn or "https://public@o0.ingest.sentry.io/0",
                    transport=None if dsn else CaptureTransport(),
                    traces_sample_rate=1.0, environment="challenge-demo",
                    release=f"fallback-watch-agent@{args.mode}",
                    data_collection={"gen_ai": {"inputs": True, "outputs": True}})
    out = run(args.mode)
    sentry_sdk.flush(timeout=5)
    print(json.dumps(out, indent=2, default=str))

if __name__ == "__main__":
    main()
