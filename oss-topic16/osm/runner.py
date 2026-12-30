"""Runnable tasks used by the CLI and dashboard."""
from contextlib import contextmanager

from .bench import run_benchmark
from .client import Client, LLMError
from .config import Settings, load
from .fake import Fake
from .jsonmode import answer_question
from .router import route
from .shim import run_agent
from .trace import Tracer

TASKS = ("task1", "task2", "task3", "task4", "task5", "stretch", "guardrails")


@contextmanager
def session(mode: str):
    if mode == "live":
        yield load()
    elif mode == "rehearsal":
        with Fake() as fake:
            yield load().with_(local_url=fake.url, hosted_url=fake.url, hosted_key="placeholder",
                               backoff_s=0.05, mode="rehearsal", grammar="")
    else:
        raise LLMError("mode must be live or rehearsal")


def _task(name: str, s: Settings, t: Tracer, text: str) -> dict:
    local = Client(s, t)
    if name == "task1":
        reply = local.chat([{"role": "user", "content": text or "Say in one sentence that you are running."}])
        if len(reply.text) > 4000 or not reply.text.strip():
            raise LLMError("reply failed validation")
        return {"model": local.model, "base_url": s.local_url, "answer": reply.text.strip()}
    if name == "task2":
        return answer_question(local, text or "Capital of France?").model_dump()
    if name == "task3":
        out = run_agent(local, text or "Use the calculator: what is 37 * 12?")
        if not out["tool_calls"]:
            raise LLMError("model answered without calling a tool")
        return out
    if name == "task4":
        reports = [run_benchmark(local)]
        try:
            reports.append(run_benchmark(Client(s, t, "hosted")))
        except LLMError as exc:
            reports.append({"summary": {"target": "hosted", "skipped": str(exc)}, "rows": []})
        # A comparison only counts if both sides answered.
        complete = all("skipped" not in r["summary"] and r["summary"]["errors"] == 0 for r in reports)
        return {"complete": complete, "reports": reports}
    if name == "task5":
        questions = [text] if text else ["Capital of Japan?", "I am unsure: what is the capital of Japan?"]
        if not text and s.mode == "live":
            strict = Client(s.with_(min_confidence=1.01), t)  # forces the fallback path for evidence
            return {"routes": [route(local, lambda: Client(s, t, "hosted"), questions[0], t),
                               route(strict, lambda: Client(s, t, "hosted"), questions[0], t)]}
        return {"routes": [route(local, lambda: Client(s, t, "hosted"), q, t) for q in questions]}
    # stretch: the same goal without and with the model in the loop
    goal = text or "Use the calculator: what is 37 * 12?"
    before = {"planner": "rule-based, no model", "actions": [], "answer": "cannot solve this goal"}
    after = {"planner": "local model", **run_agent(local, goal)}
    t.event("agent_run", f"without model: {before['answer']}; with model: {after['answer']}")
    return {"goal": goal, "before": before, "after": after, "behaviour_changed": bool(after["tool_calls"])}


def guardrails(mode: str) -> dict:
    """Trigger each control. Faults are injected with the local stand-in in every mode."""
    t = Tracer("guardrails", "rehearsal")
    user = [{"role": "user", "content": "hi"}]
    cases = [
        ("timeout", (("delay", 0.6), ("delay", 0.6)), {"timeout_s": 0.2, "attempts": 2}, lambda c: c.chat(user)),
        ("retry", (("status", 503), ("status", 429)), {}, lambda c: c.chat(user)),
        ("budget_rejected", (), {"max_input_tokens": 5}, lambda c: c.chat([{"role": "user", "content": "x " * 100}])),
        ("quarantine", (("text", "not json"),), {}, lambda c: answer_question(c, "Capital of France?")),
        ("step_limit", (("text", "bad"),) * 2, {"max_steps": 2}, lambda c: answer_question(c, "q")),
    ]
    results = {}
    for expected, script, changes, action in cases:
        with Fake(*script) as fake:
            s = load().with_(local_url=fake.url, backoff_s=0.05, mode="rehearsal", grammar="", **changes)
            try:
                action(Client(s, t))
            except LLMError:
                pass
        results[expected] = any(e["type"] == expected for e in t.events)
    return {"passed": all(results.values()), "fired": results, "log": t.lines, "trace_id": t.save(all(results.values()))}


def run_task(name: str, mode: str, text: str = "") -> dict:
    if name == "guardrails":
        return {"task": name, "mode": "rehearsal", **guardrails(mode)}
    t = Tracer(name, mode)
    result = {"task": name, "mode": mode, "passed": False}
    try:
        with session(mode) as settings:
            result.update(_task(name, settings, t, text))
        result["passed"] = result.get("complete", True)
    except (LLMError, ValueError) as exc:
        t.event("handled_error", str(exc))
        result["error"] = str(exc)
    result["log"] = t.lines
    result["trace_id"] = t.save(result["passed"])
    return result
