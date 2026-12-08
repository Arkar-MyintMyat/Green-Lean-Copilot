"""Fetch one week of real Finnish day-ahead electricity prices (hourly) into the cache.

Source: porssisahko.net public API (free, no key). One request per hour slot,
spaced one second apart to stay polite. Run once; the result is committed to
data/cache so that nobody needs to call the API again.

Usage: python scripts/fetch_prices.py --start 2026-11-23 --days 7
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

API = "https://api.porssisahko.net/v2/price.json?date={ts}"
HELSINKI = ZoneInfo("Europe/Helsinki")
OUT_DIR = Path(__file__).resolve().parents[1] / "data" / "cache"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", required=True, help="first local date, YYYY-MM-DD")
    parser.add_argument("--days", type=int, default=7)
    args = parser.parse_args()

    start_local = datetime.fromisoformat(args.start).replace(tzinfo=HELSINKI)
    out = OUT_DIR / f"spot_prices_{args.start}_{args.days}d.json"
    saved = json.loads(out.read_text()) if out.exists() else []
    rows = saved["prices"] if isinstance(saved, dict) else saved
    done = {r["start"] for r in rows}

    for hour in range(args.days * 24):
        slot = (start_local + timedelta(hours=hour)).astimezone(timezone.utc)
        key = slot.strftime("%Y-%m-%dT%H:%M:%SZ")
        if key in done:
            continue
        req = Request(API.format(ts=key), headers={"User-Agent": "green-lean-copilot/0.1"})
        with urlopen(req, timeout=20) as resp:
            price = json.load(resp)["price"]  # c/kWh incl. VAT
        rows.append({"start": key, "price_c_per_kwh": price})
        out.write_text(json.dumps(rows, indent=1))  # save progress each step
        time.sleep(1.0)

    rows.sort(key=lambda r: r["start"])
    meta = {"source": "https://api.porssisahko.net (Nord Pool day-ahead, FI area, c/kWh incl. VAT)",
            "resolution": "1h (price of the first 15-min slot of each hour)",
            "fetched": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    out.write_text(json.dumps({"meta": meta, "prices": rows}, indent=1))
    print(f"saved {len(rows)} hourly prices to {out}")


if __name__ == "__main__":
    main()
