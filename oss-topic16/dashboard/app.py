"""python -m uvicorn dashboard.app:app --host 0.0.0.0 --port $PORT"""
import json
import os

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from osm.config import ROOT, out_dir
from osm.runner import TASKS, run_task

allowed_hosts = ["localhost", "127.0.0.1", "testserver"]
render_host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "")
if render_host:
    allowed_hosts.append(render_host)

app = FastAPI(docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)


class Run(BaseModel):
    task: str
    mode: str = Field(default="rehearsal", pattern="^(live|rehearsal)$")
    text: str = Field(default="", max_length=20000)


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (ROOT / "dashboard" / "index.html").read_text(encoding="utf-8")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/api/run")
def run(body: Run, x_dashboard: str = Header(default="")) -> dict:
    if x_dashboard != "1":
        raise HTTPException(403, "missing header")
    if body.task not in TASKS:
        raise HTTPException(422, "unknown task")
    return run_task(body.task, body.mode, body.text)


@app.get("/api/traces")
def traces() -> list:
    files = sorted((out_dir() / "traces").glob("*.json"), reverse=True)[:50]
    return [json.loads(f.read_text(encoding="utf-8")) for f in files]
