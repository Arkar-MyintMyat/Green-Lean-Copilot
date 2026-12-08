"""Savings calculators used by the Improvement Planner and the Reviewer.

The planner must take every figure in its plan from these tools (and cite the
call ID), so that the arithmetic is never done by the language model.
"""
from __future__ import annotations

from datetime import timedelta

import pandas as pd

from green_lean.data import external
from green_lean.tools.core import Dataset, ToolInputError, ledger_tool, r
from green_lean.tools.dataset import in_shift

WEEKS_PER_YEAR = 52


def _cost_co2(hours: list[pd.Timestamp], kw: float) -> tuple[float, float | None]:
    prices, co2 = external.hourly_prices(), external.hourly_co2_factors()
    eur = sum(kw * prices[h] / 100 for h in hours)
    kg = None if co2 is None else sum(kw * co2[h] / 1000 for h in hours)
    return eur, kg


def _per_year(week: dict) -> dict:
    return {k: (None if v is None else r(v * WEEKS_PER_YEAR, 2 if k == "cost_eur" else 1)) for k, v in week.items()}


@ledger_tool
def savings_from_load_reduction(ds: Dataset, machine_id: str, kw_reduction: float, scope: str = "all_hours") -> dict:
    """Weekly and yearly savings if a machine's power draw is reduced by kw_reduction kW.

    Args:
        machine_id: e.g. "COMP-1".
        kw_reduction: power that would no longer be drawn, in kW (e.g. a leak of 4.0 kW).
        scope: "all_hours" (every hour of the week, e.g. fixing a leak), "off_hours"
            (nights and weekends only, e.g. switching a machine off) or "production_hours".
    """
    spec = ds.machine(machine_id)
    if kw_reduction <= 0:
        raise ToolInputError("kw_reduction must be positive.")
    idx = pd.Series(external.hourly_prices().index)
    masks = {"all_hours": idx == idx, "off_hours": ~in_shift(idx), "production_hours": in_shift(idx)}
    if scope not in masks:
        raise ToolInputError("scope must be 'all_hours', 'off_hours' or 'production_hours'.")
    hours = list(idx[masks[scope]])
    eur, kg = _cost_co2(hours, kw_reduction)
    week = {"kwh": r(kw_reduction * len(hours)), "cost_eur": r(eur, 2), "co2_kg": r(kg, 1)}
    return {"machine_id": spec["id"], "kw_reduction": kw_reduction, "scope": scope, "hours_per_week": len(hours),
            "per_week": week, "per_year": _per_year(week),
            "method": "kW x hours; cost from the real hourly spot prices of the analysed week; yearly = weekly x 52"}


@ledger_tool
def savings_from_switching_off(ds: Dataset, machine_id: str) -> dict:
    """Weekly and yearly savings if a machine that was found drawing more than its rated
    'off' power outside production hours is switched off properly every night."""
    spec = ds.machine(machine_id)
    rows = ds.rows(spec["id"])
    off = rows[~in_shift(rows.timestamp)]
    off_kw = spec.get("off_kw", 0.0)
    excess = off[off.power_kw > off_kw * 1.5 + 0.5]
    if excess.empty:
        return {"machine_id": spec["id"], "note": "no excess off-hours load found", "per_week": None}
    prices, co2 = external.hourly_prices(), external.hourly_co2_factors()
    kwh = (excess.power_kw - off_kw) * 0.25
    hour = excess.timestamp.dt.floor("h")
    week = {"kwh": r(kwh.sum()), "cost_eur": r((kwh * hour.map(prices) / 100).sum(), 2),
            "co2_kg": None if co2 is None else r((kwh * hour.map(co2) / 1000).sum(), 1)}
    return {"machine_id": spec["id"], "excess_hours_per_week": r(len(excess) * 0.25),
            "per_week": week, "per_year": _per_year(week),
            "method": "measured excess over rated off power in the analysed week; yearly = weekly x 52"}


@ledger_tool
def shift_batch_savings(ds: Dataset, machine_id: str, earliest_start_hour: int = 0, latest_end_hour: int = 24) -> dict:
    """For a batch machine (e.g. OVEN-1): find each day's batch in the data and the
    cheapest window of the same length on the same day between earliest_start_hour and
    latest_end_hour. Returns current vs best cost and CO2 per day, and weekly and yearly savings."""
    spec = ds.machine(machine_id)
    if spec["type"] != "batch_process":
        raise ToolInputError("shift_batch_savings applies to batch_process machines.")
    if not 0 <= earliest_start_hour < latest_end_hour <= 24:
        raise ToolInputError("Need 0 <= earliest_start_hour < latest_end_hour <= 24.")
    rows = ds.rows(spec["id"])
    running = rows[rows.state == "RUN"]
    prices = external.hourly_prices()
    days, week_now, week_best, co2_now, co2_best = [], 0.0, 0.0, 0.0, 0.0
    for day, g in running.groupby(running.timestamp.dt.date):
        hours = sorted(set(g.timestamp.dt.floor("h")))
        kw = float(g.power_kw.mean())
        n = len(hours)
        day_start = hours[0].normalize()
        options = [day_start + timedelta(hours=h) for h in range(earliest_start_hour, latest_end_hour - n + 1)]
        if not options:
            raise ToolInputError("The window is shorter than the batch.")
        best = min(options, key=lambda s: sum(prices[s + timedelta(hours=k)] for k in range(n)))
        best_hours = [best + timedelta(hours=k) for k in range(n)]
        eur_now, kg_now = _cost_co2(hours, kw)
        eur_best, kg_best = _cost_co2(best_hours, kw)
        week_now, week_best = week_now + eur_now, week_best + eur_best
        if kg_now is not None:
            co2_now, co2_best = co2_now + kg_now, co2_best + kg_best
        days.append({"day": day_start.strftime("%a %Y-%m-%d"), "current_start": hours[0].strftime("%H:00"),
                     "current_cost_eur": r(eur_now, 2), "best_start": best.strftime("%H:00"),
                     "best_cost_eur": r(eur_best, 2)})
    co2_ok = external.hourly_co2_factors() is not None
    week = {"kwh": 0.0, "cost_eur": r(week_now - week_best, 2), "co2_kg": r(co2_now - co2_best, 1) if co2_ok else None}
    return {"machine_id": spec["id"], "batches_found": len(days), "days": days,
            "per_week_saving": week, "per_year_saving": _per_year(week),
            "note": "Shifting time does not save kWh; it saves cost and, when the grid is cleaner then, CO2.",
            "method": "real hourly prices of the analysed week; yearly = weekly x 52"}


@ledger_tool
def annualise(ds: Dataset, weekly_value: float, unit: str) -> dict:
    """Convert a weekly figure (kWh, EUR, kg CO2, units, minutes) into a yearly figure (x 52).

    Rates and shares (%, OEE, scrap rate) are not amounts and cannot be added up over weeks."""
    if unit.strip().lower() in {"%", "percent", "pct", "percentage", "percentage points", "pp", "rate", "ratio"}:
        return {"error": f"A rate in '{unit}' cannot be annualised: 7.55 % per week is not 392.6 % per year. "
                         "Annualise an amount instead, such as lost units, scrap units or lost minutes per week, "
                         "or report the rate as a KPI target without a yearly figure."}
    return {"weekly": weekly_value, "unit": unit, "per_year": r(weekly_value * WEEKS_PER_YEAR, 2)}
