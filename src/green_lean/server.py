"""Live demo server: the website plus real analyses streamed to the browser.

    python -m green_lean.server            then open http://localhost:8000

The page in site/ finds this server through /api/health. It can then start a real run of the
workflow, show every agent step as it happens (Server-Sent Events) and send the manager's
approval decisions back, so the human-in-the-loop step happens in the browser. Without the
server (for example on a static host) the page replays a recorded run instead.

Needs the Lehmus API key in .env and the university network or VPN, like the command line.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import uuid
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from green_lean.config import DATA_DIR, ROOT, RUNS_DIR
from green_lean.models import choose_models
from green_lean.runner import run_analysis

SITE = ROOT / "site"
SCENARIOS = sorted(p.name for p in (DATA_DIR / "scenarios").iterdir() if (p / "timeseries.csv").exists())
app = FastAPI(title="Green Lean Copilot")


@dataclass
class Run:
    id: str
    scenario: str
    events: list[dict] = field(default_factory=list)
    changed: asyncio.Event = field(default_factory=asyncio.Event)
    decision: asyncio.Future | None = None
    finished: bool = False

    def emit(self, event: dict) -> None:
        self.events.append(event)
        self.changed.set()


RUNS: dict[str, Run] = {}
_busy = asyncio.Lock()  # one analysis at a time keeps the shared model quota predictable


class Start(BaseModel):
    scenario: str = "injection_s1"


class Decision(BaseModel):
    decisions: list[dict[str, Any]]


async def _execute(run: Run) -> None:
    from green_lean.workflow import build_workflow

    async def decide(payload: dict) -> dict:
        run.decision = asyncio.get_running_loop().create_future()
        run.emit({"type": "approval", "payload": payload})
        return await run.decision

    def note(line: str) -> None:
        run.emit({"type": "note", "message": line.strip()})

    async with _busy:
        run.emit({"type": "started", "scenario": run.scenario})
        try:
            # Same check as the command line: an overloaded model on the shared server is replaced
            # for this run, and the page says so. Must run before build_workflow.
            await choose_models(log=lambda line: note(line) if "overloaded" in line or "slow" in line else None)
            summary = await run_analysis(
                DATA_DIR / "scenarios" / run.scenario, workflow=build_workflow(max_parallel_investigations=5, demo=True), decide=decide,
                out_dir=RUNS_DIR / f"live-{run.id}", heartbeat=30,
                log=lambda line: note(line) if "still working" in line else None,  # steps arrive as records
                on_record=lambda rec: run.emit({"type": "record", **rec}))
            run.emit({"type": "done", "report": summary.pop("report", ""), "summary": summary})
        except Exception as exc:  # shown in the page; the details are in the server console
            run.emit({"type": "error", "message": f"{type(exc).__name__}: {exc}"})
            raise
        finally:
            run.finished = True
            run.changed.set()


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "scenarios": SCENARIOS, "busy": _busy.locked()}


@app.post("/api/runs")
async def start(body: Start) -> dict:
    if body.scenario not in SCENARIOS:
        raise HTTPException(400, f"Unknown scenario. Choose one of: {', '.join(SCENARIOS)}")
    if _busy.locked():
        raise HTTPException(409, "An analysis is already running. Wait for it to finish.")
    run = Run(id=uuid.uuid4().hex[:8], scenario=body.scenario)
    RUNS[run.id] = run
    asyncio.create_task(_execute(run))
    return {"id": run.id}


@app.get("/api/runs/{run_id}/events")
async def events(run_id: str) -> StreamingResponse:
    run = RUNS.get(run_id) or _missing()

    async def stream():
        sent = 0
        while True:
            while sent < len(run.events):
                yield f"data: {json.dumps(run.events[sent], default=str, ensure_ascii=False)}\n\n"
                sent += 1
            if run.finished:
                return
            run.changed.clear()
            try:
                await asyncio.wait_for(run.changed.wait(), timeout=15)
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/runs/{run_id}/decision")
async def decision(run_id: str, body: Decision) -> dict:
    run = RUNS.get(run_id) or _missing()
    if run.decision is None or run.decision.done():
        raise HTTPException(409, "This run is not waiting for a decision.")
    run.decision.set_result({"decisions": body.decisions})
    return {"ok": True}


def _missing():
    raise HTTPException(404, "Unknown run.")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(SITE / "index.html")


app.mount("/", StaticFiles(directory=SITE), name="site")


def main() -> None:
    import uvicorn

    ap = argparse.ArgumentParser(description="Serve the website with live analyses.")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    print(f"Green Lean Copilot: open http://localhost:{args.port}  (Ctrl+C to stop)")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
