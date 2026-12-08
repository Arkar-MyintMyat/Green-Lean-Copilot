"""Structured outputs exchanged between agents (validated by ADK via output_schema)."""
from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

_NUMBER = re.compile(r"-?\d[\d,]*\.?\d*")
# Units implied by key names the models sometimes use instead of a figures list.
_KEY_UNITS = {"cost_eur": "EUR", "eur": "EUR", "kwh": "kWh", "co2_kg": "kg CO2", "minutes": "min", "min": "min",
              "units": "units", "percent": "%", "pct": "%", "kg_co2": "kg CO2", "co2": "kg CO2",
              "hours": "h", "kw": "kW"}
_FINDING_FIELDS = {"machine_id", "category", "title", "observation", "figures"}
_ALIASES = {"machine_id": ("machine", "machine_name", "asset"),
            "observation": ("description", "details", "summary", "evidence", "what_the_data_shows")}
_CATEGORY_WORDS = {"quality": "quality_loss", "scrap": "quality_loss", "availability": "availability_loss",
                   "downtime": "availability_loss", "performance": "performance_loss", "speed": "performance_loss",
                   "cost": "energy_cost", "price": "energy_cost", "energy": "energy_waste", "power": "energy_waste"}


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _salvage_figures(data: dict) -> list[dict]:
    """Recover figures a model put under another key (e.g. key_figures, energy_cost_details).

    Salvage is safe: every recovered value must still pass the ledger check against the tool
    result it cites (a figure without call_id gets one only if its exact value is found in a
    tool result of this run), so a wrongly recovered number is flagged, never trusted."""
    found: list[dict] = []
    for key, val in data.items():
        if key in _FINDING_FIELDS:
            continue
        if isinstance(val, list) and val and all(isinstance(v, dict) and "value" in v for v in val):
            found += val
        elif isinstance(val, dict):
            for k, v in val.items():
                if k in _KEY_UNITS and _is_number(v) and v:
                    found.append({"label": f"{k} ({key})", "value": v, "unit": _KEY_UNITS[k],
                                  "call_id": val.get("call_id", "")})
    return found


def _unit_keyed(item: dict) -> list[dict]:
    """{"call_id": "T4", "cost_eur": 17.29, "kwh": 131.9} -> one figure per unit-named key."""
    return [{"label": "figure", "value": v, "unit": _KEY_UNITS[k], "call_id": item.get("call_id", "")}
            for k, v in item.items() if k in _KEY_UNITS and _is_number(v)]


def _normalise_figures(figs: Any) -> Any:
    """Accept a figures dict instead of a list, and items that use unit names as keys instead of value."""
    if isinstance(figs, dict):
        figs = [figs]
    if not isinstance(figs, list):
        return figs
    out: list = []
    for item in figs:
        if isinstance(item, dict) and "value" not in item:
            out += _unit_keyed(item)
        elif isinstance(item, str):
            out.append({"value": item})
        else:
            out.append(item)
    return out


def _category(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    v = value.strip().lower().replace(" ", "_")
    if v in {"energy_waste", "energy_cost", "availability_loss", "performance_loss", "quality_loss", "other"}:
        return v
    return next((c for w, c in _CATEGORY_WORDS.items() if w in v), "other")


Category = Literal["energy_waste", "energy_cost", "availability_loss", "performance_loss", "quality_loss", "other"]


class Figure(BaseModel):
    """A number taken from a tool result. call_id says which tool call produced it."""
    label: str = Field(default="figure", description="What the number is, e.g. 'excess off-hours energy per week'")
    value: float
    unit: str = Field(default="-", description="e.g. kWh, EUR, kg CO2, %, units, min")
    call_id: str = Field(default="", description="call_id of the tool result the value was copied from, e.g. 'T7'")

    @model_validator(mode="before")
    @classmethod
    def _value_from_text(cls, data: Any) -> Any:
        # "7.55%", "421.2 min" or "2026-11-25 Wed: 6.37% scrap_rate_pct" -> a number, a unit and a label.
        if not (isinstance(data, dict) and isinstance(data.get("value"), str)):
            return data
        prefix, _, text = data["value"].rpartition(":")
        m = _NUMBER.search(text)
        if not m:
            return data
        after = text[m.end():].strip()
        unit = "%" if after.startswith("%") else (after.split(" ")[0].strip("(),") if after else "")
        rest = after.lstrip("%").strip()
        label = data.get("label") or " ".join(x for x in (prefix.strip(), rest) if x) or "figure"
        return {**data, "value": float(m.group().replace(",", "")), "unit": data.get("unit") or unit or "-",
                "label": label}


class Finding(BaseModel):
    machine_id: str
    category: Category
    title: str = Field(description="Short name of the loss, e.g. 'CNC-2 left idling overnight'")
    observation: str = Field(description="What the data shows, in one or two sentences")
    # At least one: a finding without numbers is sent back to the model instead of reaching triage as "weak".
    figures: list[Figure] = Field(min_length=1, description="At least one key number backing the finding, "
                                  "each as {label, value, unit, call_id} copied from a tool result")

    @model_validator(mode="before")
    @classmethod
    def _tolerate_known_slips(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        data = dict(data)
        for field, names in _ALIASES.items():
            if not data.get(field):
                data[field] = next((data[n] for n in names if isinstance(data.get(n), str) and data[n]), data.get(field))
        if not data.get("title") and isinstance(data.get("observation"), str):
            data["title"] = " ".join(data["observation"].split()[:8]).rstrip(".,")
        data["category"] = _category(data.get("category"))
        data["figures"] = _normalise_figures(data.get("figures"))
        if not data.get("figures"):
            data["figures"] = _salvage_figures(data)
        return data


class AnalystReport(BaseModel):
    machines_checked: list[str]
    findings: list[Finding] = Field(description="Only clear deviations; can be empty")


class PrioritisedIssue(BaseModel):
    rank: int
    finding_id: str = Field(description="ID of the finding, e.g. 'F3'")
    machine_id: str
    category: Category
    title: str
    why_it_matters: str = Field(description="Impact in plain words, using the finding's figures")
    question_for_investigation: str = Field(description="What the root-cause investigator should find out")


class TriageDecision(BaseModel):
    issues: list[PrioritisedIssue] = Field(description="Most important first; empty if nothing needs action")
    not_prioritised: list[str] = Field(description="Finding IDs left out, each with a short reason")


class WhyStep(BaseModel):
    why: str = Field(description="The 'why' question asked at this step")
    answer: str
    evidence_call_ids: list[str]


class RootCause(BaseModel):
    finding_id: str
    machine_id: str
    whys: list[WhyStep] = Field(description="3 to 5 steps of the 5 Whys")
    root_cause: str
    confidence: Literal["high", "medium", "low"]


class Action(BaseModel):
    action_id: str = Field(description="A1, A2, ...")
    finding_id: str
    machine_id: str
    action: str = Field(description="Concrete step a factory team can take")
    addresses_root_cause: str
    effort: Literal["low", "medium", "high"]
    savings: list[Figure] = Field(description="Expected savings, each copied from a calculator tool result")
    kpi_to_monitor: str = Field(description="Measure that shows whether the action worked")
    owner_role: str = Field(description="e.g. maintenance, production supervisor")


class ActionPlan(BaseModel):
    actions: list[Action]
    summary: str = Field(description="Two or three sentences for the factory manager")


class ReviewVerdict(BaseModel):
    verdict: Literal["approved", "revise"]
    problems: list[str] = Field(description="Specific problems; empty when approved")
    feedback_for_planner: str = Field(description="What to change; empty when approved")
