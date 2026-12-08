"""Fetch hourly CO2 emission factors of electricity consumed in Finland (Fingrid open data).

Needs a free API key from https://data.fingrid.fi (register, then copy the key)
in .env as FINGRID_API_KEY. Run once; the result is cached in data/cache.

Usage: python scripts/fetch_co2.py --start 2026-11-23 --days 7 [--dataset 265]
"""
from __future__ import annotations

import argparse
import json
import os
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
API = "https://data.fingrid.fi/api"
HELSINKI = ZoneInfo("Europe/Helsinki")


def get(url: str, key: str) -> dict:
    req = Request(url, headers={"x-api-key": key, "User-Agent": "green-lean-copilot/0.1"})
    with urlopen(req, timeout=30) as resp:
        return json.load(resp)


def main() -> None:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", required=True)
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--dataset", type=int, default=265,
                        help="Fingrid dataset ID (265: emission factor for electricity consumed in Finland)")
    args = parser.parse_args()
    key = os.environ.get("FINGRID_API_KEY")
    if not key:
        raise SystemExit("Set FINGRID_API_KEY in .env (free key from https://data.fingrid.fi).")

    meta = get(f"{API}/datasets/{args.dataset}", key)
    print(f"dataset {args.dataset}: {meta.get('nameEn')} ({meta.get('unitEn')})")
    start = datetime.fromisoformat(args.start).replace(tzinfo=HELSINKI).astimezone(timezone.utc)
    end = start + timedelta(days=args.days)
    hourly: dict[str, list[float]] = defaultdict(list)
    page = 1
    while True:
        query = urlencode({"startTime": start.strftime("%Y-%m-%dT%H:%M:%SZ"), "endTime": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                           "format": "json", "pageSize": 20000, "page": page, "sortOrder": "asc"})
        data = get(f"{API}/datasets/{args.dataset}/data?{query}", key)
        for row in data.get("data", []):
            t = datetime.fromisoformat(row["startTime"].replace("Z", "+00:00")).replace(minute=0, second=0)
            hourly[t.strftime("%Y-%m-%dT%H:%M:%SZ")].append(float(row["value"]))
        if page >= data.get("pagination", {}).get("lastPage", 1):
            break
        page += 1
        time.sleep(2)  # Fingrid allows about one request per 2 seconds
    rows = [{"start": k, "g_co2_per_kwh": round(sum(v) / len(v), 1)} for k, v in sorted(hourly.items())]
    out = ROOT / "data" / "cache" / f"co2_factors_{args.start}_{args.days}d.json"
    out.write_text(json.dumps({"meta": {"source": f"Fingrid open data, dataset {args.dataset}: {meta.get('nameEn')}",
                                        "unit": "gCO2/kWh, hourly mean",
                                        "fetched": datetime.now(timezone.utc).isoformat(timespec="seconds")},
                               "factors": rows}, indent=1))
    print(f"saved {len(rows)} hourly factors to {out}")


if __name__ == "__main__":
    main()
