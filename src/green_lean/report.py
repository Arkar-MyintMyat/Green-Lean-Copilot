"""The Report Writer's brief, and a command to rewrite the report of a saved run.

All arithmetic happens here, in code: weekly and yearly savings are separated per action,
minutes are also given in hours, and the totals are summed. The Report Writer agent only
writes; it never adds or converts a number. This removed the muddled sums seen in earlier
reports, where the model added weekly and yearly euros together.

Rewrite a saved run's report (only the Report Writer is called, a few seconds):
    python -m green_lean.report --run eval/results/multi/injection_s1
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
from pathlib import Path
from typing import Any

WEEK, YEAR = "per_week", "per_year"


def _period(label: str) -> str | None:
    label = label.lower()
    if "year" in label or "annual" in label:
        return YEAR
    if "week" in label:
        return WEEK
    return None


def split_savings(action: dict) -> dict:
    """Separate an action's figures into weekly savings, yearly savings and other figures (rates)."""
    out: dict[str, Any] = {WEEK: {}, YEAR: {}, "other_figures": []}
    for f in action.get("savings", []):
        unit, value, period = f.get("unit", ""), float(f["value"]), _period(f.get("label", ""))
        if unit == "%" or period is None:
            out["other_figures"].append(f"{f.get('label', '')}: {value:g} {unit}".strip())
            continue
        out[period][unit] = round(out[period].get(unit, 0.0) + value, 2)
    for period in (WEEK, YEAR):
        if "min" in out[period]:
            out[period]["hours"] = round(out[period]["min"] / 60, 1)
    return out


def totals(actions: list[dict]) -> dict:
    """Total weekly and yearly savings of the given actions, per unit."""
    tot: dict[str, dict[str, float]] = {WEEK: {}, YEAR: {}}
    for a in actions:
        s = split_savings(a)
        for period in (WEEK, YEAR):
            for unit, v in s[period].items():
                if unit != "hours":
                    tot[period][unit] = round(tot[period].get(unit, 0.0) + v, 2)
    for period in (WEEK, YEAR):
        if "min" in tot[period]:
            tot[period]["hours"] = round(tot[period]["min"] / 60, 1)
    return tot


def _num(v: float) -> str:
    return f"{v:,.2f}".rstrip("0").rstrip(".") if v % 1 else f"{v:,.0f}"


def totals_line(per_year: dict) -> str:
    """The report's headline sentence, written in code so the model never states a wrong total."""
    parts = [f"{_num(per_year[u])} {u}" for u in ("EUR", "kWh") if per_year.get(u)]
    saves = f"save {' and '.join(parts)} per year" if parts else ""
    hours = f"recover {_num(per_year['hours'])} hours of production time per year" if per_year.get("hours") else ""
    if saves and hours:
        return f"Approved actions {saves}, and {hours.replace(' per year', '')}."
    if saves or hours:
        return f"Approved actions {saves or hours}."
    return "The approved actions have no calculated cost or energy saving; check their effect in next week's data."


def saving_text(per_period: dict) -> str:
    """Savings as the report shows them, e.g. '2,106 EUR, 19,219.2 kWh, 365 hours' (hours replace minutes)."""
    order = ["EUR", "kWh", "kg CO2", "hours"] + [u for u in per_period if u not in ("EUR", "kWh", "kg CO2", "hours", "min")]
    return ", ".join(f"{_num(per_period[u])} {u}" for u in order if per_period.get(u)) or "-"


_NO_COMMENT = {"", "approved", "auto-approved", "rejected", "no decision given"}


def add_manager_comments(report_md: str, approved: list[dict]) -> str:
    """Put the manager's comments on approved actions into the report, in code so none is lost."""
    notes = [f"* Action {i}, {a.get('machine_id', '')}: {a['manager_comment'].strip()}"
             for i, a in enumerate(approved, 1) if str(a.get("manager_comment", "")).strip().lower() not in _NO_COMMENT]
    if not notes:
        return report_md
    block = "## Manager's comments on approved actions\n" + "\n".join(notes) + "\n\n"
    i = report_md.find("## Not approved")
    return report_md[:i] + block + report_md[i:] if i >= 0 else report_md.rstrip() + "\n\n" + block


def _first_sentence(text: str) -> str:
    text = re.sub(r"\b(e\.g|i\.e)\.", lambda m: m.group(0).replace(".", "․"), text or "")
    return re.split(r"(?<=[.!?])\s+(?=[A-Z])", text)[0].replace("․", ".")


def build_brief(*, factory: str, machines: dict[str, str], week_start: str, root_causes: list[dict],
                approved: list[dict], rejected: list[dict], warnings: list[str], co2_available: bool,
                sources: dict) -> dict:
    causes = {r.get("issue", {}).get("finding_id"): r for r in root_causes}

    def issue_entry(n: int, a: dict) -> dict:
        rc = causes.get(a.get("finding_id"), {})
        cause = rc.get("root_cause") or {}
        s = split_savings(a)
        return {
            "number": n,
            "machine": f"{a['machine_id']} ({machines.get(a['machine_id'], a['machine_id'])})",
            "problem": rc.get("issue", {}).get("title", ""),
            "what_the_data_shows": [f"{f['label']}: {f['value']:g} {f['unit']}" for f in rc.get("figures", [])],
            "root_cause": cause.get("root_cause", ""),
            "root_cause_short": _first_sentence(cause.get("root_cause", "")),
            "confidence": cause.get("confidence", ""),
            "action": a.get("action", ""),
            "owner": a.get("owner_role", ""),
            "effort": a.get("effort", ""),
            "kpi": a.get("kpi_to_monitor", ""),
            "saving_per_week": s[WEEK], "saving_per_year": s[YEAR], "other_figures": s["other_figures"],
            "saving_per_year_text": saving_text(s[YEAR]),
            "manager_comment": a.get("manager_comment", ""),
        }

    return {
        "factory": factory, "week_starting": week_start,
        "approved_actions": [issue_entry(i + 1, a) for i, a in enumerate(approved)],
        "not_approved_actions": [issue_entry(i + 1, a) for i, a in enumerate(rejected)],
        "totals_of_approved_actions": totals(approved),
        "totals_line": totals_line(totals(approved)[YEAR]),
        "warnings": warnings, "co2_available": co2_available,
        "data_sources": sources,
    }


# ------------------------------------------------------------------ rerun on a saved run

def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def brief_from_run(run: Path) -> dict:
    from green_lean.data import external
    from green_lean.tools.dataset import load_dataset

    from green_lean.config import DATA_DIR

    summary = _load(run / "summary.json")
    dataset = Path(summary["dataset"])
    if not dataset.exists():  # run folder copied from another machine
        dataset = DATA_DIR / "scenarios" / dataset.name
    ds = load_dataset(str(dataset))
    decisions = _load(run / "decisions.json")
    return build_brief(
        factory=ds.factory["factory"], week_start=ds.start.date().isoformat(),
        machines={k: v.get("name", k) for k, v in ds.factory["machines"].items()},
        root_causes=_load(run / "root_causes.json") or [], approved=decisions["approved"],
        rejected=decisions["rejected"],
        warnings=[w for w in [*(summary.get("analysis_warnings") or []), summary.get("plan_warnings")] if w],
        co2_available=external.hourly_co2_factors() is not None, sources=external.sources())


async def write_report(brief: dict) -> str:
    from google.adk.runners import InMemoryRunner
    from google.genai import types

    from green_lean.agents.definitions import build_agents

    agent = build_agents()["report_writer"]
    runner = InMemoryRunner(agent=agent, app_name="report_writer")
    session = await runner.session_service.create_session(app_name="report_writer", user_id="u")
    msg = types.Content(role="user", parts=[types.Part(text="Write the report from this brief:\n"
                                                             + json.dumps(brief, ensure_ascii=False, indent=1))])
    text = ""
    async for event in runner.run_async(user_id="u", session_id=session.id, new_message=msg):
        if event.content and event.content.parts:
            text += "".join(p.text or "" for p in event.content.parts if not getattr(p, "thought", False))
    return text.strip()


def main() -> None:
    ap = argparse.ArgumentParser(description="Rewrite the report of a saved run with the current Report Writer.")
    ap.add_argument("--run", required=True, help="run folder with decisions.json, root_causes.json, summary.json")
    ap.add_argument("--out", default="report_rewritten.md", help="file name inside the run folder")
    args = ap.parse_args()
    run = Path(args.run)
    report = asyncio.run(write_report(brief_from_run(run)))
    from green_lean import guardrails
    problems = guardrails.check_report_text(report)
    (run / args.out).write_text(report + "\n", encoding="utf-8")
    print(report)
    print(f"\n[saved to {run / args.out}; automatic claim check: {problems or 'passed'}]")


if __name__ == "__main__":
    main()
