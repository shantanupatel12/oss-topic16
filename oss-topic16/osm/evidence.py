"""Run everything and save the output under evidence/<mode>/ and in the README."""
import json
import os
import subprocess
import sys

from .config import ROOT
from .runner import TASKS, run_task


def _cmd(*args: str) -> str:
    env = {k: v for k, v in os.environ.items() if k != "RUN_LIVE"}
    done = subprocess.run([sys.executable, *args], cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
    return (done.stdout + done.stderr).strip()


def capture(mode: str) -> bool:
    folder = ROOT / "evidence" / mode
    folder.mkdir(parents=True, exist_ok=True)
    rows, passed, bench = [], True, ""
    for name in TASKS:
        result = run_task(name, mode)
        (folder / f"{name}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        rows.append(f"| {name} | {'PASS' if result['passed'] else 'FAIL'} |")
        passed &= result["passed"]
        if name == "task4" and "reports" in result:
            cols = ["target", "model", "quality", "errors", "p50_s", "p95_s", "tokens_per_s", "cost_usd", "skipped"]
            bench = "\n".join(["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols),
                               *("| " + " | ".join(str(r["summary"].get(c, "-")) for c in cols) + " |"
                                 for r in result["reports"])])
    tests, scan = _cmd("-m", "pytest", "-v", "-p", "no:cacheprovider"), _cmd("scripts/check_secrets.py")
    (folder / "pytest.txt").write_text(tests, encoding="utf-8")
    (folder / "secret_scan.txt").write_text(scan, encoding="utf-8")
    note = "Real models." if mode == "live" else "**Rehearsal: scripted stand-in server, not a real model. Numbers are synthetic.**"
    body = "\n".join([note, "", "| run | result |", "|---|---|", *rows, "", bench, "", "```",
                      "\n".join(tests.splitlines()[-30:]), scan, "```"])
    readme = ROOT / "README.md"
    start, end = f"<!-- {mode} -->", f"<!-- /{mode} -->"
    text = readme.read_text(encoding="utf-8")
    head, rest = text.split(start, 1)
    readme.write_text(f"{head}{start}\n{body}\n{end}{rest.split(end, 1)[1]}", encoding="utf-8")
    print("\n".join(rows))
    return passed and "failed" not in tests and "0 finding" in scan
