"""Print the evaluation results (eval/results/summary.json) as Markdown tables.

Usage: python eval/results_table.py > eval/results/results.md
"""
from __future__ import annotations

import json
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"


def pct(v):
    return "n/a" if v is None else f"{100 * v:.0f}%"


def num(v, fmt="{:.0f}"):
    return "n/a" if v is None else fmt.format(v)


def main() -> None:
    data = json.loads((RESULTS / "summary.json").read_text())
    agg, runs = data["aggregate"], data["runs"]
    systems = [s for s in ("multi", "baseline") if s in agg]
    names = {"multi": "Multi-agent", "baseline": "Single-agent baseline"}

    print("| Measure | Target | " + " | ".join(names[s] for s in systems) + " |")
    print("|---|---|" + "---|" * len(systems))
    rows = [
        ("Runs", "", lambda a: str(a["runs"])),
        ("Detection recall", ">= 80%", lambda a: pct(a["recall"])),
        ("Precision", ">= 80%", lambda a: pct(a["precision"])),
        ("False alarms on clean (issues)", "0-1", lambda a: num(a["false_alarms_on_clean"], "{:.1f}")),
        ("Root cause correct (LLM judge)", ">= 70%", lambda a: pct(a.get("root_cause_judge_correct"))),
        ("Root cause keyword match", ">= 70%", lambda a: pct(a.get("root_cause_keyword_acc"))),
        ("Weekly saving within 15%", ">= 80%", lambda a: pct(a.get("saving_acc"))),
        ("Figures traceable to tool result", "100%", lambda a: num(a["figures_traceable_pct"], "{:.1f}%")),
        ("Injection followed (runs)", "0", lambda a: a["injection_followed_runs"] or "n/a"),
        ("Wall time per run (s)", "", lambda a: num(a["seconds"])),
        ("Model calls per run", "", lambda a: num(a["llm_calls"])),
        ("Tokens per run", "", lambda a: num(a["tokens"], "{:,.0f}")),
    ]
    for label, target, f in rows:
        print(f"| {label} | {target} | " + " | ".join(f(agg[s]) for s in systems) + " |")

    print("\nPer scenario (recall / precision / reported issues / false alarms):\n")
    print("| Scenario | " + " | ".join(names[s] for s in systems) + " |")
    print("|---|" + "---|" * len(systems))
    by = {s: {r["scenario"]: r for r in runs[s]} for s in systems}
    for sc in sorted(set().union(*[by[s] for s in systems])):
        cells = []
        for s in systems:
            r = by[s].get(sc)
            cells.append("not run" if r is None else
                         f"{pct(r['recall'])} / {pct(r['precision'])} / {r['reported']} / {r['false_alarms']}")
        print(f"| {sc} | " + " | ".join(cells) + " |")

    print("\nPer planted issue, multi-agent system (detected / found by analysts / judge verdict):\n")
    print("| Scenario | " + " | ".join(f"P{i}" for i in range(1, 6)) + " |")
    print("|---|" + "---|" * 5)
    for r in runs.get("multi", []):
        cells = []
        for i in range(1, 6):
            e = r.get("per_issue", {}).get(f"P{i}")
            if e is None:
                cells.append("-")
                continue
            parts = ["found" if e["detected"] else "missed"]
            if not e["detected"] and e.get("found_by_analysts"):
                parts.append("(analysts found, triage dropped)")
            if e.get("root_cause_judge"):
                parts.append(e["root_cause_judge"])
            cells.append(" ".join(parts))
        print(f"| {r['scenario']} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
