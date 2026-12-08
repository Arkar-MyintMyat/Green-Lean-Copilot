"""Run one analysis: drive the workflow, record a trace and save all outputs."""
from __future__ import annotations

import asyncio
import inspect
import json
import time
import uuid
import warnings
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from google.adk.agents.run_config import RunConfig
from google.adk.runners import InMemoryRunner
from google.genai import types

from green_lean.config import AGENT_MODELS, RUNS_DIR, model_for
from green_lean.tools.dataset import ledger_for

warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=UserWarning, module="google.adk")

APP = "green_lean_copilot"
REQUEST_INPUT = "adk_request_input"
Decider = Callable[[dict], Any]  # approval payload -> {"decisions": [...]}, or an awaitable of it
Printer = Callable[[str], None]
Recorder = Callable[[dict], None]  # receives each trace record as it is written (live web view)


# Shown once, when the first event of a stage arrives (command line progress).
STAGES = {
    "production_analyst": "Step 1/5: production and energy analysts measure the week (in parallel)",
    "energy_analyst": "Step 1/5: production and energy analysts measure the week (in parallel)",
    "triage_lead": "Step 2/5: Triage Lead ranks the findings",
    "investigate_issues": "Step 3/5: one Root-Cause Investigator per issue (the longest step)",
    "improvement_planner": "Step 4/5: Improvement Planner and Reviewer (up to 3 review rounds)",
    "reviewer": "Step 4/5: Improvement Planner and Reviewer (up to 3 review rounds)",
    "report_writer": "Step 5/5: Report Writer writes the final report",
}


def _short(obj: Any, n: int = 300) -> str:
    text = obj if isinstance(obj, str) else json.dumps(obj, default=str, ensure_ascii=False)
    return text if len(text) <= n else text[:n] + "..."


async def run_analysis(dataset_dir: Path, *, workflow: Any, out_dir: Path | None = None,
                       decide: Decider | None = None, auto_approve: bool = False,
                       log: Printer = print, on_record: Recorder | None = None,
                       heartbeat: float | None = None) -> dict:
    """Run the workflow on one dataset. Returns a summary dict and writes outputs to out_dir.

    heartbeat: if set, log a "still working" line after that many seconds without any event, so a
    slow model reply does not look like a frozen program.
    """
    analysis_id = f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
    out_dir = out_dir or RUNS_DIR / analysis_id
    out_dir.mkdir(parents=True, exist_ok=True)
    runner = InMemoryRunner(agent=workflow, app_name=APP)
    session = await runner.session_service.create_session(
        app_name=APP, user_id="manager",
        state={"dataset_dir": str(dataset_dir), "analysis_id": analysis_id, "auto_approve": auto_approve})

    trace_file = (out_dir / "trace.jsonl").open("w", encoding="utf-8")
    llm_calls: Counter = Counter()
    tokens: dict[str, Counter] = defaultdict(Counter)
    tool_calls: Counter = Counter()
    t_start = time.time()
    # The model of each agent for this run (environment overrides and the CLI fallback included).
    models = {agent: model_for(agent) for agent in AGENT_MODELS if agent != "baseline"}
    last_event = [t_start]
    stages_shown: set[str] = set()

    async def beat() -> None:
        while True:
            await asyncio.sleep(heartbeat)
            idle = time.time() - last_event[0]
            if idle >= heartbeat:
                log(f"  ... still working: waiting for a model reply ({idle:.0f} s, "
                    f"{(time.time() - t_start) / 60:.1f} min in total)")

    async def drive(message: types.Content, invocation_id: str | None = None) -> tuple[str, str, dict] | None:
        interrupt = None
        async for ev in runner.run_async(user_id="manager", session_id=session.id, new_message=message,
                                         invocation_id=invocation_id, run_config=RunConfig(max_llm_calls=400)):
            author = ev.author or "?"
            last_event[0] = time.time()
            stage = STAGES.get(author)
            if stage and stage not in stages_shown:
                stages_shown.add(stage)
                log(f"\n== {stage} ==")
            record = {"t": round(time.time() - t_start, 2), "author": author}
            if ev.usage_metadata:
                llm_calls[author] += 1
                tokens[author]["prompt"] += ev.usage_metadata.prompt_token_count or 0
                tokens[author]["output"] += ev.usage_metadata.candidates_token_count or 0
                record["tokens"] = [ev.usage_metadata.prompt_token_count, ev.usage_metadata.candidates_token_count]
            calls = ev.get_function_calls()
            for fc in calls:
                if fc.name == REQUEST_INPUT:
                    interrupt = (fc.id, ev.invocation_id, dict(fc.args or {}))
                    continue
                tool_calls[fc.name] += 1
                log(f"  [{author}] -> {fc.name}({_short(fc.args or {}, 90)})")
            if calls:
                record["calls"] = [{"name": fc.name, "args": fc.args} for fc in calls]
            responses = ev.get_function_responses()
            if responses:
                record["responses"] = [{"name": fr.name, "response": _short(fr.response, 600)} for fr in responses]
            if ev.content and ev.content.parts and not calls and not responses:
                text = "".join(p.text or "" for p in ev.content.parts)
                if text:
                    record["text"] = _short(text, 2000)
                    if not ev.partial:
                        log(f"  [{author}] {_short(text, 160)}")
            trace_file.write(json.dumps(record, default=str, ensure_ascii=False) + "\n")
            if on_record:
                on_record(record)
        return interrupt

    first = types.Content(role="user", parts=[types.Part(text="Run the weekly lean and energy analysis.")])
    beat_task = asyncio.create_task(beat()) if heartbeat else None
    try:
        interrupt = await drive(first)
        while interrupt is not None:
            interrupt_id, invocation_id, args = interrupt
            payload = args.get("payload") or args
            decision = decide(payload) if decide else {"decisions": [
                {"action_id": a["action_id"], "approved": True, "comment": "approved"} for a in payload.get("actions", [])]}
            if inspect.isawaitable(decision):  # the web view waits for the manager's answer in the browser
                decision = await decision
            last_event[0] = time.time()  # time spent by the manager is not model waiting time
            reply = types.Content(role="user", parts=[types.Part(function_response=types.FunctionResponse(
                id=interrupt_id, name=REQUEST_INPUT, response=decision))])
            interrupt = await drive(reply, invocation_id)
    finally:
        if beat_task:
            beat_task.cancel()
        trace_file.close()

    final = await runner.session_service.get_session(app_name=APP, user_id="manager", session_id=session.id)
    state = dict(final.state)
    elapsed = round(time.time() - t_start, 1)
    ledger = ledger_for(analysis_id)
    outputs = {
        "findings.json": state.get("findings"), "triage.json": state.get("triage"),
        "root_causes.json": state.get("root_causes"), "plan.json": state.get("plan"),
        "review_history.json": state.get("review_history"), "decisions.json": state.get("decisions"),
        "ledger.json": ledger.entries,
    }
    for name, value in outputs.items():
        (out_dir / name).write_text(json.dumps(value, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
    (out_dir / "report.md").write_text(state.get("report") or "(no report produced)", encoding="utf-8")
    summary = {
        "analysis_id": analysis_id, "dataset": str(dataset_dir), "seconds": elapsed, "models": models,
        "llm_calls": dict(llm_calls), "llm_calls_total": sum(llm_calls.values()),
        "tokens": {a: dict(c) for a, c in tokens.items()},
        "tokens_total": sum(c["prompt"] + c["output"] for c in tokens.values()),
        "tool_calls": dict(tool_calls), "tool_calls_total": sum(tool_calls.values()),
        "review_rounds": state.get("review_round"), "plan_warnings": state.get("plan_warnings"),
        "analysis_warnings": state.get("analysis_warnings"),
        "finding_figure_problems": state.get("finding_figure_problems"),
        "report_problems": state.get("report_problems"), "out_dir": str(out_dir),
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return {**summary, "report": state.get("report") or ""}
