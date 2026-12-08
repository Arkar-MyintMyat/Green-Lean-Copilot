"""Command-line interface.

Examples:
    python -m green_lean.cli --scenario full_s1              # interactive approval
    python -m green_lean.cli --scenario full_s1 --auto-approve
    python -m green_lean.cli --data path/to/my_factory_week   # your own data in the same format

A full run takes about 5-10 minutes. Before it starts, the models are timed with a tiny request;
if the shared Lehmus server is overloaded for one of them, a faster model takes its place (see
FALLBACK_MODELS; --no-fallback keeps the evaluated models).
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from green_lean.config import DATA_DIR, RUNS_DIR

def ask_manager(payload: dict) -> dict:
    """Show each proposed action in the terminal and ask for a decision."""
    print("\n" + "=" * 70 + "\nAPPROVAL NEEDED: proposed improvement actions\n" + "=" * 70)
    if payload.get("warnings"):
        print(f"Warning: {payload['warnings']}")
    print(payload.get("summary", ""))
    decisions = []
    for a in payload.get("actions", []):
        print(f"\n{a['action_id']} [{a['machine_id']}] {a['action']}")
        print(f"   root cause: {a.get('addresses_root_cause', '')}")
        for fig in a.get("savings", []):
            print(f"   saving: {fig['label']}: {fig['value']} {fig['unit']} (from {fig['call_id']})")
        print(f"   effort: {a.get('effort')}, owner: {a.get('owner_role')}, KPI: {a.get('kpi_to_monitor')}")
        answer = input("   Approve? [y/n] ").strip().lower()
        comment = input("   Comment (optional): ").strip()
        decisions.append({"action_id": a["action_id"], "approved": answer.startswith("y"), "comment": comment})
    return {"decisions": decisions}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--scenario", help="name of a generated scenario in data/scenarios, e.g. full_s1")
    group.add_argument("--data", type=Path, help="folder with a factory dataset")
    parser.add_argument("--auto-approve", action="store_true", help="approve every verified action")
    parser.add_argument("--out", type=Path, help=f"output folder (default: {RUNS_DIR}/<id>)")
    parser.add_argument("--parallel", type=int, default=2, help="parallel root-cause investigations")
    parser.add_argument("--no-fallback", action="store_true",
                        help="always use the evaluated models, even when the server is slow for them")
    args = parser.parse_args()

    dataset = args.data or DATA_DIR / "scenarios" / args.scenario
    if not (dataset / "timeseries.csv").exists():
        parser.error(f"no dataset found in {dataset} (generate scenarios with "
                     "`python -m green_lean.data.simulator --all`)")

    from green_lean.runner import run_analysis  # heavy imports after argument parsing
    from green_lean.workflow import build_workflow

    from green_lean.models import choose_models

    if not args.no_fallback:  # before build_workflow: the agents read their model then
        asyncio.run(choose_models(lambda line: print(line, flush=True)))
        print("  (use --no-fallback to always keep the evaluated models)")
    print(f"\nAnalysing {dataset.name}. A full run usually takes 5-10 minutes; each step is shown below,\n"
          "and a line appears every 30 s while the program waits for a model reply.", flush=True)
    summary = asyncio.run(run_analysis(
        dataset, workflow=build_workflow(args.parallel), out_dir=args.out,
        decide=None if args.auto_approve else ask_manager, auto_approve=args.auto_approve, heartbeat=30))
    report = Path(summary["out_dir"]) / "report.md"
    print("\n" + report.read_text(encoding="utf-8"))
    print("\n" + json.dumps({k: summary[k] for k in ("seconds", "models", "llm_calls_total", "tokens_total",
                                                       "tool_calls_total", "review_rounds", "out_dir")}, indent=1))


if __name__ == "__main__":
    main()
