import os

import pytest

from osm.bench import is_correct, run_benchmark
from osm.client import BudgetExceeded, Client, LLMError
from osm.jsonmode import answer_question
from osm.router import route
from osm.runner import guardrails, run_task
from osm.shim import run_agent, run_tool

HI = [{"role": "user", "content": "hi"}]


def test_task1_success(make):
    assert make().chat(HI).text


def test_task1_failure_server_down():
    client_settings = run_task("task1", "bogus")
    assert not client_settings["passed"]


def test_task2_success_without_response_format(make):
    client = make(("text", "Sure! here"))
    assert answer_question(client, "Capital of France?").answer == "paris"
    assert all("response_format" not in r for r in client.fake.requests)


def test_task2_failure_step_limit(make):
    client = make(*[("text", '{"answer": 5}')] * 2, max_steps=2)
    with pytest.raises(LLMError, match="STEP LIMIT"):
        answer_question(client, "q")


def test_task3_success(make):
    out = run_agent(make(), "what is 37 * 12?")
    assert out["tool_calls"][0]["result"] == 444 and "444" in out["answer"]


def test_task3_failure_tool_rejects_code():
    assert "error" in run_tool("calculator", {"expression": "__import__('os')"})
    assert "error" in run_tool("shell", {})


def test_task4_success(make):
    s = run_benchmark(make())["summary"]
    assert s["prompts"] == 20 and s["quality"] == "20/20" and s["tokens_per_s"] > 0


def test_task4_failure_errors_are_counted(make):
    s = run_benchmark(make(("status", 400)), limit=2)["summary"]
    assert s["errors"] == 1 and s["quality"] == "1/2"
    assert not is_correct("1420", "42")


def test_task5_success_stays_local(make):
    local = make()
    assert route(local, lambda: None, "Capital of Japan?", local.tracer)["source"] == "local"


@pytest.mark.parametrize("script,question", [((), "unsure?"), ((("status", 400),), "q")])
def test_task5_failure_falls_back(make, script, question):
    local = make(*script)
    out = route(local, lambda: Client(local.s, local.tracer, "hosted"), question, local.tracer)
    assert out["source"] == "hosted" and out["fallback_reason"]


def test_retry_recovers(make):
    client = make(("status", 503))
    assert client.chat(HI).text and any(e["type"] == "retry" for e in client.tracer.events)


def test_budget(make):
    client = make(max_input_tokens=1)
    with pytest.raises(BudgetExceeded):
        client.chat([{"role": "user", "content": "long " * 20}])
    assert not client.fake.requests


def test_all_guardrails_fire():
    assert guardrails("rehearsal")["passed"]


def test_stretch():
    assert run_task("stretch", "rehearsal")["behaviour_changed"]


@pytest.mark.skipif(os.environ.get("RUN_LIVE") != "1", reason="needs a running model server; set RUN_LIVE=1")
def test_live_local():
    assert run_task("task1", "live")["passed"]
