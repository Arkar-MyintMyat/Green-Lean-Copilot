"""Build the static website (site/index.html) from one finished run. Deploy the site/ folder as is.

Every number on the page comes from the run's own files: the action plan, the root causes,
the ledger of tool results, the sensor data and the evaluation summary. Only the short headlines
in COPY and the pin positions in PINS are written by hand, from the evidence of the sample run.

Usage: python scripts/build_demo.py [--run eval/results/multi/injection_s1] [--scenario injection_s1]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

# Where each problem shows on the week chart (hours from Monday 00:00), with the moment named
# in the investigator's evidence. Keyed by machine, so a different run can reuse it.
PINS = {
    "CNC-1": (61.7, "Wed 13:40", "Tool T3 changed, scrap jumps from 2.5% to 12%"),
    "PRESS-1": (54.0, "Wed 06:00", "Batch B-17 from a new supplier: unknown stops start"),
    "COMP-1": (147.0, "Sun 03:00", "Factory closed, compressor still drawing power"),
    "CNC-2": (23.0, "Mon 23:00", "CNC-2 left idling after the last shift"),
    "OVEN-1": (32.0, "Tue 08:00", "Oven heats at the morning price peak"),
}


# Short editorial copy per machine for the sample run (the agents' own wording stays in the drawer).
COPY = {
    "CNC-1": {"headline": "Scrap jumped after a tool change",
              "cause_short": "Tool T3 was replaced on Wednesday and production restarted without checking the new setup.",
              "fix": "Check offsets and the first part after every tool change",
              "figure_note": "scrap rate this week, about 2.5% before the change"},
    "PRESS-1": {"headline": "Short stops began with a new supplier's steel",
                "cause_short": "Sheets from batch B-17 stick to the die, and the jams are cleared by hand without a reason code.",
                "fix": "Raise batch B-17 with the supplier and give jams their own stop code"},
    "COMP-1": {"headline": "An air leak keeps the compressor running all week",
               "cause_short": "A leaking hose connection at the press line drains the air network, so the compressor never rests.",
               "fix": "Find and repair the leak at the press-line hose"},
    "CNC-2": {"headline": "A machine is left idling overnight",
              "cause_short": "There is no end-of-shift switch-off routine or auto-off timer for CNC-2.",
              "fix": "Switch off at end of shift and set an auto-off timer"},
    "OVEN-1": {"headline": "The oven heats at the most expensive hour",
               "cause_short": "Batches start at 08:00 out of habit, although the job could run at any time of day.",
               "fix": "Start oven batches in the cheapest night hours"},
}
FAVICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="8" fill="#1e7b46"/>'
           '<path d="M9 23c0-8 5-14 14-14-1 9-6 14-14 14z" fill="#b9e4c9"/></svg>')


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="eval/results/multi/injection_s1")
    ap.add_argument("--scenario", default="injection_s1")
    ap.add_argument("--out", default="site/index.html")
    args = ap.parse_args()
    run, scen = ROOT / args.run, ROOT / "data" / "scenarios" / args.scenario

    plan, decisions, summary = load(run / "plan.json"), load(run / "decisions.json"), load(run / "summary.json")
    triage = {i["finding_id"]: i for i in load(run / "triage.json")["issues"]}
    causes = {r["issue"]["finding_id"]: r["root_cause"] for r in load(run / "root_causes.json")}
    ledger = load(run / "ledger.json")
    factory = load(scen / "factory.json")

    ts = pd.read_csv(scen / "timeseries.csv")
    ts["timestamp"] = pd.to_datetime(ts.timestamp, format="ISO8601", utc=True).dt.tz_convert("Europe/Helsinki")
    ts["hour"] = ts.timestamp.dt.floor("h")
    power = {m: [round(v, 2) for v in g.groupby("hour").power_kw.mean().tolist()] for m, g in ts.groupby("machine_id")}

    notes = pd.read_csv(scen / "operator_notes.csv").fillna("").sort_values("timestamp")
    actions = []
    for a in plan["actions"]:
        t = triage.get(a["finding_id"], {})
        pin = PINS.get(a["machine_id"])
        copy = COPY.get(a["machine_id"], {})
        actions.append({**a, "title": t.get("title", a["machine_id"]), "category": t.get("category", ""),
                        "headline": copy.get("headline", t.get("title", a["machine_id"])),
                        "cause_short": copy.get("cause_short", (causes.get(a["finding_id"]) or {}).get("root_cause", "")),
                        "fix": copy.get("fix", a.get("action", "")), "figure_note": copy.get("figure_note"),
                        "why_it_matters": t.get("why_it_matters", ""), "root": causes.get(a["finding_id"]),
                        "pin": {"h": pin[0], "when": pin[1], "what": pin[2]} if pin else None})

    # A compact copy of the run's trace, so the page can replay the run when no live server is running.
    replay = []
    for line in (run / "trace.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        calls = [{"name": c["name"], "args": {k: v for k, v in (c.get("args") or {}).items() if k == "machine_id"}}
                 for c in r.get("calls", [])]
        if calls or r.get("tokens"):
            replay.append({"t": r["t"], "author": r["author"], "tokens": bool(r.get("tokens")), "calls": calls})

    ev = load(ROOT / "eval" / "results" / "summary.json")["aggregate"]
    data = {
        "factory": factory.get("factory", "Demo Factory"), "week_start": "2026-11-23",
        "machines": {k: v.get("name", k) for k, v in factory["machines"].items()},
        "seconds": summary["seconds"], "llm_calls": summary["llm_calls"], "tool_calls": summary["tool_calls_total"],
        "tokens": summary["tokens_total"], "review_rounds": summary["review_rounds"],
        "totals": decisions["yearly_totals"], "approved": len(decisions["approved"]),
        "actions": actions, "ledger": ledger, "power": power, "replay": replay,
        "notes": notes.to_dict(orient="records"),
        "eval": {k: ev[k] for k in ("multi", "baseline") if k in ev},
        # Prefer the report rewritten by the current Report Writer (python -m green_lean.report --run ...).
        "report": ((run / "report_rewritten.md") if (run / "report_rewritten.md").exists()
                   else (run / "report.md")).read_text(encoding="utf-8"),
    }
    template = (ROOT / "scripts" / "site_template.html").read_text(encoding="utf-8")
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(template.replace("/*__DATA__*/null", blob), encoding="utf-8")
    (out.parent / "favicon.svg").write_text(FAVICON, encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size // 1024} KB, {len(actions)} actions, {len(ledger)} ledger entries)")


if __name__ == "__main__":
    main()
