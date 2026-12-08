"""Energy, cost and CO2 tools. Energy comes from the 15-minute power data;
prices and CO2 factors are real Finnish data from the cache."""
from __future__ import annotations

from datetime import timedelta

import pandas as pd

from green_lean.data import external
from green_lean.tools.core import Dataset, ToolInputError, ledger_tool, r
from green_lean.tools.dataset import in_shift, parse_time

HOURS_PER_INTERVAL = 0.25
WEEKS_PER_YEAR = 52


def _with_energy(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["kwh"] = df.power_kw * HOURS_PER_INTERVAL
    hour = df.timestamp.dt.floor("h")
    df["eur"] = df.kwh * hour.map(external.hourly_prices()).astype(float) / 100
    co2 = external.hourly_co2_factors()
    df["co2_kg"] = df.kwh * hour.map(co2).astype(float) / 1000 if co2 is not None else float("nan")
    return df


def _totals(df: pd.DataFrame) -> dict:
    co2 = df.co2_kg.sum(min_count=1)
    return {"kwh": r(df.kwh.sum()), "cost_eur": r(df.eur.sum(), 2),
            "co2_kg": None if pd.isna(co2) else r(co2, 1)}


@ledger_tool
def get_energy_overview(ds: Dataset) -> dict:
    """Weekly energy use, cost and CO2 of every machine, split into production hours
    (weekdays 06-22) and off-hours (nights and weekends)."""
    df = _with_energy(ds.ts)
    out = {}
    for m, g in df.groupby("machine_id"):
        shift = in_shift(g.timestamp)
        out[m] = {"week": _totals(g), "production_hours": _totals(g[shift]), "off_hours": _totals(g[~shift])}
    return {"machines": out, "co2_available": external.hourly_co2_factors() is not None,
            "units": "kWh, EUR incl. VAT (spot price only), kg CO2"}


@ledger_tool
def get_energy_profile(ds: Dataset, machine_id: str, group_by: str = "hour_of_day") -> dict:
    """Energy use of one machine grouped by "hour_of_day", "day" or "state" (RUN/IDLE/OFF)."""
    spec = ds.machine(machine_id)
    df = _with_energy(ds.rows(spec["id"]))
    keys = {"hour_of_day": df.timestamp.dt.hour, "day": df.timestamp.dt.strftime("%Y-%m-%d %a"),
            "state": df.state}
    if group_by not in keys:
        raise ToolInputError("group_by must be 'hour_of_day', 'day' or 'state'.")
    g = df.groupby(keys[group_by]).agg(kwh=("kwh", "sum"), avg_kw=("power_kw", "mean"), eur=("eur", "sum"))
    return {"machine_id": spec["id"], "group_by": group_by,
            "groups": {str(k): {"kwh": r(v.kwh), "avg_kw": r(v.avg_kw, 2), "cost_eur": r(v.eur, 2)}
                       for k, v in g.iterrows()}}


@ledger_tool
def find_off_hours_load(ds: Dataset) -> dict:
    """Find machines that draw more power outside production hours than their rated
    'off' power. Returns the excess power and the excess energy, cost and CO2 for the
    off-hours of the week, and which nights or days it happened."""
    df = _with_energy(ds.ts)
    off = df[~in_shift(df.timestamp)]
    results, scheduled = [], []
    for m, g in off.groupby("machine_id"):
        off_kw = ds.machines[m].get("off_kw", 0.0)
        if ds.machines[m]["type"] == "batch_process":
            # Batch machines may be scheduled at night on purpose (cheap hours): not waste.
            runs = g[g.state == "RUN"]
            if not runs.empty:
                scheduled.append({"machine_id": m, "scheduled_run_hours_off_shift": r(len(runs) * HOURS_PER_INTERVAL)})
            continue
        excess = g[g.power_kw > off_kw * 1.5 + 0.5]
        if excess.empty:
            continue
        ex = excess.copy()
        ratio = ((ex.power_kw - off_kw) / ex.power_kw).clip(lower=0)
        for col in ("kwh", "eur", "co2_kg"):
            ex[col] = ex[col] * ratio
        # Label each off-hours period by the evening it started (02:00 Tue -> "night of Mon 23.11").
        started = (ex.timestamp - pd.Timedelta(hours=6))
        labels = sorted(set(zip(started.dt.date, started.dt.strftime("%a %d.%m"))))
        nights = [f"night/day starting {label}" for _, label in labels]
        results.append({
            "machine_id": m, "rated_off_kw": off_kw,
            "median_kw_when_excess": r(excess.power_kw.median(), 2),
            "excess_hours": r(len(excess) * HOURS_PER_INTERVAL),
            "share_of_off_hours_pct": r(100 * len(excess) / len(g)),
            "states_seen": sorted(set(excess.state)),
            "excess_energy_off_hours": _totals(ex),
            "periods_seen": nights,
        })
    return {"off_hours_definition": "weekdays 22:00-06:00 and all weekend",
            "total_off_hours_in_week": r(len(off) / len(ds.machines) * HOURS_PER_INTERVAL),
            "machines_with_excess_load": results,
            "batch_runs_outside_shifts": scheduled,
            "note": "Batch machines (e.g. ovens) may run outside shifts by schedule; that is not waste. "
                    "Use shift_batch_savings to judge their timing."}


@ledger_tool
def get_price_profile(ds: Dataset, day: str = "") -> dict:
    """Real Finnish day-ahead electricity prices (c/kWh incl. VAT). With a day
    ("2026-11-25"): hourly prices of that day. Without: the average price per hour of day."""
    prices = external.hourly_prices()
    if day:
        start = parse_time(day, ds).replace(hour=0, minute=0)
        s = prices[(prices.index >= start) & (prices.index < start + timedelta(days=1))]
        hourly = {ts.strftime("%H:00"): r(v, 2) for ts, v in s.items()}
    else:
        s = prices
        hourly = {f"{h:02d}:00": r(v, 2) for h, v in prices.groupby(prices.index.hour).mean().items()}
    return {"day": day or "average over the week", "hourly_c_per_kwh": hourly,
            "min": r(s.min(), 2), "max": r(s.max(), 2), "mean": r(s.mean(), 2),
            "source": external.sources()["prices"]["source"]}


@ledger_tool
def get_co2_factors(ds: Dataset, day: str = "") -> dict:
    """Emission factor of electricity consumed in Finland (gCO2/kWh, Fingrid), per hour
    of a day or averaged per hour of day. Returns available=false if not cached."""
    co2 = external.hourly_co2_factors()
    if co2 is None:
        return {"available": False, "note": "CO2 factors not available; report CO2 as not available."}
    if day:
        start = parse_time(day, ds).replace(hour=0, minute=0)
        s = co2[(co2.index >= start) & (co2.index < start + timedelta(days=1))]
        hourly = {ts.strftime("%H:00"): r(v) for ts, v in s.items()}
    else:
        s = co2
        hourly = {f"{h:02d}:00": r(v) for h, v in co2.groupby(co2.index.hour).mean().items()}
    return {"available": True, "hourly_g_per_kwh": hourly, "mean": r(s.mean())}


@ledger_tool
def compute_energy_cost(ds: Dataset, machine_id: str, start: str, end: str) -> dict:
    """Measured energy, cost and CO2 of one machine between two local times
    (e.g. start="2026-11-24T22:00", end="2026-11-25T06:00")."""
    spec = ds.machine(machine_id)
    t0, t1 = parse_time(start, ds), parse_time(end, ds)
    if t1 <= t0:
        raise ToolInputError("end must be after start.")
    df = _with_energy(ds.rows(spec["id"], t0, t1))
    return {"machine_id": spec["id"], "start": t0.isoformat(), "end": t1.isoformat(), **_totals(df),
            "avg_kw": r(df.power_kw.mean(), 2)}
