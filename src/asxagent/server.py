"""Small web UI and JSON API. Run: `uvicorn asxagent.server:app` (documents must be cached under ASXAGENT_DOCS)."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .agent import Agent, Budget
from .tools import Toolbox

WEB = Path(__file__).resolve().parents[2] / "web"
app = FastAPI(title="ASX drinks research agent", version="0.1.0")


class Ask(BaseModel):
    request: str = Field(min_length=3, max_length=500)
    max_steps: int = Field(default=12, ge=1, le=20)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB / "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/ask")
def ask(body: Ask) -> JSONResponse:
    tb = Toolbox(docs_dir=Path(os.environ.get("ASXAGENT_DOCS", "data/raw")))
    r = Agent(tb, budget=Budget(max_steps=body.max_steps)).run(body.request)
    steps = [
        {
            "step": t["step"],
            "tool": t["tool"],
            "args": t["args"],
            "thought": t["thought"],
            "tokens": t["tokens"],
            "ms": t["ms"],
            "error": t["error"],
        }
        for t in r.trace
        if t.get("tool")
    ]
    return JSONResponse(
        {
            "note": r.note,
            "facts": [f.as_dict() for f in r.facts],
            "steps": steps,
            "events": r.guardrail_events,
            "stopped": r.stopped,
            "tokens": r.tokens,
            "seconds": round(r.seconds, 3),
        }
    )
