# Topic 16: Open-source models in code

Local inference through an OpenAI-compatible server (Ollama or vLLM), constrained JSON, a tool-calling
shim, a 20-prompt benchmark, a hosted fallback router, a dashboard, tests and traces.

## Setup
```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
ollama pull qwen2.5:7b-instruct                        # install Ollama first; it serves on :11434
export OPENAI_API_KEY=your-key                         # PowerShell: $env:OPENAI_API_KEY="your-key"
```

## Run
| What | Command |
|---|---|
| Task 1 to 5 | `python run.py task1` ... `python run.py task5` |
| Stretch / guardrails | `python run.py stretch` / `python run.py guardrails` |
| All evidence | `python run.py evidence` |
| Dashboard | `python -m uvicorn dashboard.app:app --port 8000` |
| Tests | `python -m pytest -v` |
| Secret check | `grep -rnE "sk-[A-Za-z0-9_-]{20,}" . --exclude-dir=.venv` |

Add `--mode rehearsal` to run without any model. **Rehearsal replies are scripted and are not model output.**

Settings: `LOCAL_BASE_URL`, `LOCAL_MODEL`, `HOSTED_BASE_URL`, `HOSTED_MODEL`, `LLM_TIMEOUT_S`, `LOCAL_GRAMMAR`.

## How constrained JSON works
No `response_format` is sent. With Ollama, output is constrained by the prompt, a strict parser and a
capped repair retry; this enforces validity on what is returned but does not restrict tokens during
generation. With vLLM, `LOCAL_GRAMMAR=vllm` also sends a GBNF grammar (`structured_outputs.grammar`).
That vLLM path has not been run here; check the field name for your vLLM version.

## Rehearsal evidence
<!-- rehearsal -->
**Rehearsal: scripted stand-in server, not a real model. Numbers are synthetic.**

| run | result |
|---|---|
| task1 | PASS |
| task2 | PASS |
| task3 | PASS |
| task4 | PASS |
| task5 | PASS |
| stretch | PASS |
| guardrails | PASS |

| target | model | quality | errors | p50_s | p95_s | tokens_per_s | cost_usd | skipped |
|---|---|---|---|---|---|---|---|---|
| local | qwen2.5:7b-instruct | 20/20 | 0 | 0.001 | 0.002 | 6144.3 | 0.0 | - |
| hosted | gpt-4o-mini | 20/20 | 0 | 0.001 | 0.001 | 7364.5 | 0.00018 | - |

```
============================= test session starts ==============================
platform linux -- Python 3.13.18, pytest-9.2.0, pluggy-1.7.0 -- /tmp/v16/bin/python
rootdir: /home/claude/oss-topic16
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.17.0
collecting ... collected 18 items

tests/test_dashboard.py::test_dashboard_runs_task PASSED                 [  5%]
tests/test_dashboard.py::test_dashboard_rejects_bad_requests PASSED      [ 11%]
tests/test_tasks.py::test_task1_success PASSED                           [ 16%]
tests/test_tasks.py::test_task1_failure_server_down PASSED               [ 22%]
tests/test_tasks.py::test_task2_success_without_response_format PASSED   [ 27%]
tests/test_tasks.py::test_task2_failure_step_limit PASSED                [ 33%]
tests/test_tasks.py::test_task3_success PASSED                           [ 38%]
tests/test_tasks.py::test_task3_failure_tool_rejects_code PASSED         [ 44%]
tests/test_tasks.py::test_task4_success PASSED                           [ 50%]
tests/test_tasks.py::test_task4_failure_errors_are_counted PASSED        [ 55%]
tests/test_tasks.py::test_task5_success_stays_local PASSED               [ 61%]
tests/test_tasks.py::test_task5_failure_falls_back[script0-unsure?] PASSED [ 66%]
tests/test_tasks.py::test_task5_failure_falls_back[script1-q] PASSED     [ 72%]
tests/test_tasks.py::test_retry_recovers PASSED                          [ 77%]
tests/test_tasks.py::test_budget PASSED                                  [ 83%]
tests/test_tasks.py::test_all_guardrails_fire PASSED                     [ 88%]
tests/test_tasks.py::test_stretch PASSED                                 [ 94%]
tests/test_tasks.py::test_live_local SKIPPED (needs a running model ...) [100%]

======================== 17 passed, 1 skipped in 10.26s ========================
secret scan: 0 finding(s)
```
<!-- /rehearsal -->

## Live evidence
<!-- live -->
Not captured yet. Run `python run.py evidence` with Ollama running and OPENAI_API_KEY set.
<!-- /live -->

## Reflection
<!-- Draft: rewrite in your own words and add your live findings. -->
The project treats a local model as a useful but unreliable component. Both local and hosted models are
reached through the OpenAI SDK, so one client can apply the same token budget, timeout, retry and tracing
rules to each. Only the base URL, model name and key differ. This keeps the comparison fair and makes it
possible to swap Ollama for vLLM without changing task code.

Because small open models often lack native tool calling or structured output, I defined a plain JSON
protocol. Each reply must be exactly one object that matches a strict schema. Anything else is quarantined,
the model is told what was wrong, and it gets a limited number of further attempts. Tool names and
arguments are checked before execution, and the calculator walks a syntax tree instead of calling eval.
This design cannot make a model choose the right tool, but it does stop malformed output from reaching
the caller.

The router falls back when the local server fails, when validation is exhausted, or when the reported
confidence is below a threshold. Self-reported confidence is a weak signal, since a model can be confident
and wrong. A better router would calibrate the threshold on labelled examples or add a task-specific check.

The benchmark records latency, output tokens per second, a keyword quality score and hosted API cost.
Its twenty questions are short and factual, so it says little about reasoning or long answers. Local cost
is shown as zero API cost and ignores hardware and electricity. Latency is measured end to end, so
tokens per second includes prompt processing.

Testing so far used a scripted stand-in server, which proves the control flow and error handling but
nothing about model quality, speed or cost. The next step is the live run, followed by a comparison of two
quantisation levels of the same model on identical prompts.

## Quantisation
To compare quantisations, pull another tag of the same model, set `LOCAL_MODEL`, and rerun `task4`.
