"""Real external data: Finnish electricity prices and grid CO2 emission factors.

Both are read from files in data/cache so that the system runs offline and
without API keys. The scripts in scripts/ refresh the cache.
"""
from __future__ import annotations

import json
from functools import lru_cache

import pandas as pd

from green_lean.config import CACHE_DIR, TZ

PRICE_FILE = CACHE_DIR / "spot_prices_2026-11-23_7d.json"
CO2_FILE = CACHE_DIR / "co2_factors_2026-11-23_7d.json"


@lru_cache(maxsize=1)
def hourly_prices() -> pd.Series:
    """Day-ahead electricity price in c/kWh (incl. VAT), indexed by local hour."""
    data = json.loads(PRICE_FILE.read_text())
    s = pd.Series({pd.Timestamp(r["start"]).tz_convert(TZ): r["price_c_per_kwh"] for r in data["prices"]})
    return s.sort_index()


@lru_cache(maxsize=1)
def hourly_co2_factors() -> pd.Series | None:
    """Emission factor of electricity consumed in Finland, gCO2/kWh, by local hour.

    Returns None when the Fingrid cache has not been fetched yet; callers then
    report CO2 as unavailable instead of guessing.
    """
    if not CO2_FILE.exists():
        return None
    data = json.loads(CO2_FILE.read_text())
    s = pd.Series({pd.Timestamp(r["start"]).tz_convert(TZ): r["g_co2_per_kwh"] for r in data["factors"]})
    return s.sort_index()


def sources() -> dict:
    out = {"prices": json.loads(PRICE_FILE.read_text())["meta"]}
    out["co2"] = json.loads(CO2_FILE.read_text())["meta"] if CO2_FILE.exists() else "not available"
    return out
