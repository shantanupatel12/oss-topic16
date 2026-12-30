"""Scripted OpenAI-compatible stand-in for offline tests. Its replies are NOT model output."""
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .bench import PROMPTS


def respond(messages: list[dict]) -> str:
    system = messages[0]["content"] if messages[0]["role"] == "system" else ""
    user = next(m["content"] for m in messages if m["role"] == "user")
    if '"action"' in system:
        if messages[-1]["content"].startswith("TOOL_RESULT"):
            result = json.loads(messages[-1]["content"][12:]).get("result")
            return json.dumps({"action": "final", "args": {}, "answer": f"The result is {result}"})
        maths = re.search(r"\d+(?:\s*[-+*/]\s*\d+)+", user)
        if maths:
            return json.dumps({"action": "calculator", "args": {"expression": maths.group(0)}, "answer": ""})
        return json.dumps({"action": "final", "args": {}, "answer": "No tool needed"})
    known = next((e.split("|")[0] for q, e in PROMPTS if user.startswith(q)), "rehearsal answer")
    if '"confidence"' in system:
        return json.dumps({"answer": known, "confidence": 0.2 if "unsure" in user else 0.9})
    return known


class Fake:
    """script entries override replies: ("text", str) | ("status", int) | ("delay", seconds)."""

    def __init__(self, *script: tuple) -> None:
        self.script, self.requests = list(script), []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.requests.append(body)
                kind, value = fake.script.pop(0) if fake.script else ("text", None)
                if kind == "delay":
                    time.sleep(value)
                    kind, value = "text", "late"
                status = value if kind == "status" else 200
                text = value if kind == "text" and value is not None else respond(body["messages"])
                payload = {"error": {"message": "injected"}} if kind == "status" else {
                    "id": "x", "object": "chat.completion", "created": 0, "model": "rehearsal",
                    "choices": [{"index": 0, "finish_reason": "stop",
                                 "message": {"role": "assistant", "content": text}}],
                    "usage": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30}}
                raw = json.dumps(payload).encode()
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                except OSError:
                    pass

            def log_message(self, *args: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"

    def __enter__(self) -> "Fake":
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.server.shutdown()
        self.server.server_close()
