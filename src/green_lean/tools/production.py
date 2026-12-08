"""Production tools: OEE, stops and scrap. All times are local factory time."""
from __future__ import annotations

from datetime import timedelta

import pandas as pd

from green_lean.tools.core import Dataset, ToolInputError, ledger_tool, r
from green_lean.tools.dataset import in_shift, parse_time

INTERVAL_MIN = 15


@ledger_tool
def list_machines(ds: Dataset) -> dict:
    """List the factory's machines with their type and rated power, plus the shift calendar
    and the data period. Call this first to learn the machine IDs."""
    machines = [{"machine_id": m, "name": s["name"], "type": s["type"],
                 "run_kw": s["run_kw"], "idle_kw": s.get("idle_kw"), "off_kw": s.get("off_kw"),
                 **({"scheduling": s["flexible"]} if "flexible" in s else {})}
                for m, s in ds.machines.items()]
    return {"factory": ds.factory["factory"], "period_start": ds.factory["period_start"],
            "days": ds.factory["days"], "shifts": ds.factory["shifts"], "machines": machines,
            "note": "OEE applies only to machines of type 'production'."}


def _oee(ds: Dataset, machine_id: str, start, end) -> dict:
    spec = ds.machine(machine_id)
    if spec["type"] != "production":
        raise ToolInputError(f"{spec['id']} is a {spec['type']} machine; OEE applies to production machines.")
    rows = ds.rows(spec["id"], start, end)
    shift_rows = rows[in_shift(rows.timestamp)]
    stops = _stops(ds, spec["id"], start, end)
    planned_maint = stops.loc[stops.reason_code == "PLANNED_MAINTENANCE", "duration_min"].sum()
    planned_min = len(shift_rows) * INTERVAL_MIN - planned_maint
    run_min = shift_rows.run_min.sum()
    good, scrap = int(rows.good_count.sum()), int(rows.scrap_count.sum())
    total = good + scrap
    if planned_min <= 0:
        return {"machine_id": spec["id"], "planned_production_min": 0, "note": "no planned production time"}
    availability = min(run_min / planned_min, 1.0)
    performance = min(total / (spec["ideal_rate_per_min"] * run_min), 1.0) if run_min else 0.0
    quality = good / total if total else 0.0
    by_reason = (stops[stops.reason_code != "PLANNED_MAINTENANCE"]
                 .groupby("reason_code").duration_min.agg(["count", "sum"]))
    return {
        "machine_id": spec["id"],
        "planned_production_min": r(planned_min), "run_min": r(run_min),
        "availability_pct": r(100 * availability), "performance_pct": r(100 * performance),
        "quality_pct": r(100 * quality), "oee_pct": r(100 * availability * performance * quality),
        "good_units": good, "scrap_units": scrap,
        "ideal_rate_units_per_min": spec["ideal_rate_per_min"],
        "stops_by_reason": {k: {"count": int(v["count"]), "minutes": r(v["sum"])} for k, v in by_reason.iterrows()},
        "planned_maintenance_min_excluded": r(planned_maint),
    }


def _stops(ds: Dataset, machine_id: str, start, end) -> pd.DataFrame:
    df = ds.stops[ds.stops.machine_id == machine_id]
    if start is not None:
        df = df[df.start >= start]
    if end is not None:
        df = df[df.start < end]
    return df


@ledger_tool
def compute_oee(ds: Dataset, machine_id: str, day: str = "") -> dict:
    """Compute OEE (availability x performance x quality) for one production machine.

    Args:
        machine_id: e.g. "CNC-1".
        day: a date like "2026-11-25" for one day, or empty for the whole week.
    """
    if day:
        start = parse_time(day, ds).replace(hour=0, minute=0)
        result = _oee(ds, machine_id, start, start + timedelta(days=1))
        return {"period": start.date().isoformat(), **result}
    return {"period": "whole week", **_oee(ds, machine_id, None, None)}


@ledger_tool
def compute_oee_by_day(ds: Dataset, machine_id: str) -> dict:
    """OEE and its components for each working day of the week for one production machine.
    Use it to see when a loss started."""
    days = []
    for d in range(ds.factory["days"]):
        start = ds.start + timedelta(days=d)
        if start.weekday() >= 5:
            continue
        o = _oee(ds, machine_id, start, start + timedelta(days=1))
        days.append({"day": start.date().isoformat(), "weekday": start.strftime("%A"),
                     **{k: o.get(k) for k in ("availability_pct", "performance_pct", "quality_pct",
                                              "oee_pct", "good_units", "scrap_units")}})
    return {"machine_id": ds.machine(machine_id)["id"], "days": days}


@ledger_tool
def get_stop_events(ds: Dataset, machine_id: str, reason_code: str = "", group_by: str = "day") -> dict:
    """Summarise stop events of one machine.

    Args:
        machine_id: e.g. "PRESS-1".
        reason_code: optional filter, e.g. "UNKNOWN", "CHANGEOVER", "MATERIAL_WAIT".
        group_by: "day", "reason" or "hour_of_day".
    """
    spec = ds.machine(machine_id)
    df = _stops(ds, spec["id"], None, None)
    if reason_code:
        df = df[df.reason_code == reason_code.strip().upper()]
    if group_by == "reason":
        key = df.reason_code
    elif group_by == "hour_of_day":
        key = df.start.dt.hour
    elif group_by == "day":
        key = df.start.dt.strftime("%Y-%m-%d %a")
    else:
        raise ToolInputError("group_by must be 'day', 'reason' or 'hour_of_day'.")
    g = df.groupby(key).duration_min.agg(["count", "sum"])
    return {"machine_id": spec["id"], "reason_filter": reason_code or "all",
            "total_stops": int(len(df)), "total_minutes": r(df.duration_min.sum()),
            "groups": {str(k): {"count": int(v["count"]), "minutes": r(v["sum"])} for k, v in g.iterrows()}}


@ledger_tool
def get_scrap_summary(ds: Dataset, machine_id: str) -> dict:
    """Scrap units and scrap rate per day for one production machine."""
    spec = ds.machine(machine_id)
    rows = ds.rows(spec["id"])
    g = rows.groupby(rows.timestamp.dt.strftime("%Y-%m-%d %a"))[["good_count", "scrap_count"]].sum()
    g = g[(g.good_count + g.scrap_count) > 0]
    days = {k: {"good": int(v.good_count), "scrap": int(v.scrap_count),
                "scrap_rate_pct": r(100 * v.scrap_count / (v.good_count + v.scrap_count), 2)}
            for k, v in g.iterrows()}
    total = rows.good_count.sum() + rows.scrap_count.sum()
    return {"machine_id": spec["id"], "days": days,
            "week_scrap_rate_pct": r(100 * rows.scrap_count.sum() / total, 2) if total else None}
