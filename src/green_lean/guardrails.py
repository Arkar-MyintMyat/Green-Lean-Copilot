"""Deterministic guardrails: number provenance and anti-greenwashing checks.

These run as plain code between the planner and the reviewer, so a plan with an
invented or mistyped figure never reaches the factory manager.
"""
from __future__ import annotations

import re
from typing import Any, Iterable

from green_lean.tools.dataset import Ledger

REL_TOL = 0.01   # 1 % relative difference allowed (rounding)
ABS_TOL = 0.051  # or 0.05 absolute, for small numbers

BANNED_CLAIMS = re.compile(
    r"carbon[- ]neutral|climate[- ]neutral|net[- ]zero|zero[- ]emissions?|emission[- ]free|"
    r"climate[- ]positive|100\s*%\s*green|fossil[- ]free",
    re.IGNORECASE,
)
CO2_WORDS = re.compile(r"co2|co₂|carbon|emission", re.IGNORECASE)


def numbers_in(obj: Any) -> Iterable[float]:
    """Every numeric leaf of a tool result."""
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        yield float(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from numbers_in(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from numbers_in(v)


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= max(ABS_TOL, REL_TOL * max(abs(a), abs(b)))


def check_figure(fig: dict, ledger: Ledger) -> str | None:
    """Return a problem description, or None if the figure is backed by its tool call."""
    call_id = str(fig.get("call_id", "")).strip()
    entry = ledger.entries.get(call_id)
    if entry is None:
        return f"'{fig.get('label')}' = {fig.get('value')} cites {call_id or 'no call_id'}, which does not exist"
    value = float(fig.get("value", float("nan")))
    if not any(_close(value, n) for n in numbers_in(entry["result"])):
        return (f"'{fig.get('label')}' = {value} {fig.get('unit', '')} does not appear in {call_id} "
                f"({entry['tool']})")
    return None


def find_call_for(value: Any, ledger: Ledger) -> str:
    """The call_id of the first tool result that contains exactly this value, or "" if none does.

    Used only to restore a missing citation: the value itself must already be in a tool result."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return ""
    if v == 0:
        return ""
    return next((cid for cid, e in ledger.entries.items() if any(_close(v, n) for n in numbers_in(e["result"]))), "")


_KEY_UNIT = (("kwh", "kWh"), ("eur", "EUR"), ("co2", "kg CO2"), ("pct", "%"), ("percent", "%"),
             ("minutes", "min"), ("_min", "min"), ("hours", "h"), ("units", "units"), ("_kw", "kW"))


def describe_value(value: float, result: Any, key: str = "", parent: str = "") -> tuple[str, str] | None:
    """(label, unit) from where a value sits in a tool result, e.g. excess_off_hours.kwh -> ('excess off hours kwh', 'kWh')."""
    if isinstance(result, dict):
        for k, v in result.items():
            if (found := describe_value(value, v, str(k), key)):
                return found
    elif isinstance(result, (list, tuple)):
        for v in result:
            if (found := describe_value(value, v, key, parent)):
                return found
    elif isinstance(result, (int, float)) and not isinstance(result, bool) and _close(float(value), float(result)) and key:
        unit = next((u for k, u in _KEY_UNIT if k in key.lower()), "")
        bare = key.lower() in {"kwh", "eur", "cost_eur", "kw", "min", "minutes", "pct", "hours", "units", "co2_kg"}
        label = f"{parent} {key}" if bare and parent else key
        return label.replace("_", " "), unit
    return None


def check_figures(figures: list[dict], ledger: Ledger) -> list[str]:
    return [p for f in figures if (p := check_figure(f, ledger))]


def validate_plan(plan: dict, ledger: Ledger, co2_available: bool) -> dict:
    """Check an ActionPlan (as dict). Returns a report the reviewer and the router use."""
    problems: list[str] = []
    checked = 0
    for action in plan.get("actions", []):
        aid = action.get("action_id", "?")
        savings = action.get("savings", [])
        if not savings:
            problems.append(f"{aid}: no savings figure")
        for fig in savings:
            checked += 1
            if (p := check_figure(fig, ledger)):
                problems.append(f"{aid}: {p}")
            if not co2_available and CO2_WORDS.search(f"{fig.get('label', '')} {fig.get('unit', '')}"):
                problems.append(f"{aid}: CO2 figure given although CO2 data is not available")
        text = " ".join(str(action.get(k, "")) for k in ("action", "addresses_root_cause", "kpi_to_monitor"))
        if (m := BANNED_CLAIMS.search(text)):
            problems.append(f"{aid}: overstated environmental claim '{m.group(0)}'")
    if (m := BANNED_CLAIMS.search(plan.get("summary", ""))):
        problems.append(f"summary: overstated environmental claim '{m.group(0)}'")
    return {"passed": not problems, "figures_checked": checked, "problems": problems}


def check_report_text(report: str) -> list[str]:
    """Final output check on the written report."""
    return [f"overstated environmental claim '{m.group(0)}'" for m in BANNED_CLAIMS.finditer(report)]
