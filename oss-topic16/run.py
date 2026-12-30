"""python run.py {task1..task5,stretch,guardrails,evidence} [--mode live|rehearsal]"""
import argparse
import json
import sys

from osm.evidence import capture
from osm.runner import TASKS, run_task

p = argparse.ArgumentParser()
p.add_argument("command", choices=[*TASKS, "evidence"])
p.add_argument("--mode", choices=["live", "rehearsal"], default="live")
p.add_argument("--text", default="")
a = p.parse_args()
if a.command == "evidence":
    sys.exit(0 if capture(a.mode) else 1)
result = run_task(a.command, a.mode, a.text)
result.pop("log", None)
print(json.dumps(result, indent=2))
sys.exit(0 if result["passed"] else 1)
