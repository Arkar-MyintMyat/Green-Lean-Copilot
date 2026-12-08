"""Single-agent baseline: one agent with every tool and one combined instruction.

Used to test whether the multi-agent design is worth its extra cost (Lecture 4:
"a well-prompted single agent with good tools often outperforms a poorly
designed multi-agent system").
"""
from __future__ import annotations

import json
import time
import uuid
from collections import Counter
from datetime import datetime
from pathlib import Path

from google.adk.agents.run_config import RunConfig
from google.adk.runners import InMemoryRunner
from google.genai import types
from pydantic import BaseModel, Field

from green_lean.agents import prompts
from green_lean.agents.definitions import (ENERGY_TOOLS, INVESTIGATION_TOOLS, PLANNING_TOOLS, PRODUCTION_TOOLS,
                                           _agent)
from green_lean.agents.schemas import Category, Figure
from green_lean.tools.dataset import ledger_for


class BaselineIssue(BaseModel):
    machine_id: str
    category: Category
    title: str
    root_cause: str
    action: str
    savings: list[Figure] = Field(description="Savings per week and per year copied from calculator tools")


class BaselineResult(BaseModel):
    issues: list[BaselineIssue]
    report: str = Field(description="Short report for the factory manager")


def build_baseline():
    tools, seen = [], set()
    for t in PRODUCTION_TOOLS + ENERGY_TOOLS + INVESTIGATION_TOOLS + PLANNING_TOOLS:
        if t.__name__ not in seen:
            seen.add(t.__name__)
            tools.append(t)
    return _agent("baseline", prompts.BASELINE, tools, BaselineResult)


async def run_baseline(dataset_dir: Path, out_dir: Path) -> dict:
    analysis_id = f"base-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
    out_dir.mkdir(parents=True, exist_ok=True)
    runner = InMemoryRunner(agent=build_baseline(), app_name="baseline")
    session = await runner.session_service.create_session(
        app_name="baseline", user_id="eval", state={"dataset_dir": str(dataset_dir), "analysis_id": analysis_id})
    t0, llm_calls, tokens, tool_calls, final = time.time(), 0, 0, Counter(), None
    msg = types.Content(role="user", parts=[types.Part(text="Run the weekly lean and energy analysis.")])
    async for ev in runner.run_async(user_id="eval", session_id=session.id, new_message=msg,
                                     run_config=RunConfig(max_llm_calls=200)):
        if ev.usage_metadata:
            llm_calls += 1
            tokens += (ev.usage_metadata.prompt_token_count or 0) + (ev.usage_metadata.candidates_token_count or 0)
        for fc in ev.get_function_calls():
            tool_calls[fc.name] += 1
        if ev.content and ev.content.parts and not ev.get_function_calls() and not ev.partial:
            text = "".join(p.text or "" for p in ev.content.parts)
            if text.strip():
                final = text
    result = None
    try:
        result = json.loads(final) if final else None
    except json.JSONDecodeError:
        result = {"issues": [], "report": final}
    ledger = ledger_for(analysis_id)
    (out_dir / "baseline_result.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    (out_dir / "ledger.json").write_text(json.dumps(ledger.entries, indent=1, default=str), encoding="utf-8")
    summary = {"analysis_id": analysis_id, "seconds": round(time.time() - t0, 1), "llm_calls_total": llm_calls,
               "tokens_total": tokens, "tool_calls_total": sum(tool_calls.values()), "out_dir": str(out_dir)}
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return summary
