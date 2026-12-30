"""JSON traces and a log file."""
import json
import logging
import os
import sys
import time
import uuid

from .config import out_dir


def scrub(text: str) -> str:
    key = os.environ.get("OPENAI_API_KEY", "")
    return text.replace(key, "***") if key else text


class Tracer:
    def __init__(self, task: str, mode: str) -> None:
        self.id = f"{time.strftime('%Y%m%dT%H%M%S')}_{task}_{uuid.uuid4().hex[:6]}"
        self.task, self.mode = task, mode
        self.events: list[dict] = []
        self.lines: list[str] = []

    def event(self, kind: str, message: str, **data: object) -> None:
        message = scrub(message)
        self.events.append({"ts": time.time(), "type": kind, "message": message,
                            **json.loads(scrub(json.dumps(data, default=str)))})
        line = f"[{self.task}] [{self.mode}] {kind}: {message}"
        self.lines.append(line)
        print(line, file=sys.stderr)
        path = out_dir() / "logs" / "app.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(f"{time.strftime('%F %T')} {line}\n")

    def save(self, ok: bool) -> str:
        folder = out_dir() / "traces"
        folder.mkdir(parents=True, exist_ok=True)
        body = {"trace_id": self.id, "task": self.task, "mode": self.mode,
                "status": "ok" if ok else "failed", "events": self.events}
        (folder / f"{self.id}.json").write_text(json.dumps(body, indent=2), encoding="utf-8")
        return self.id


def quarantine(tracer: Tracer, reason: str, raw: str) -> None:
    folder = out_dir() / "quarantine"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{tracer.id}_{len(tracer.events)}.json"
    (folder / name).write_text(json.dumps({"reason": scrub(reason), "raw": scrub(raw)[:2000]}), encoding="utf-8")
    tracer.event("quarantine", reason, raw=raw[:300], file=name)
