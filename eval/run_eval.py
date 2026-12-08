"""Evaluation runner: multi-agent system vs single-agent baseline on all scenarios.

Runs are cached: a scenario whose summary.json exists is not run again, so the
evaluation can be stopped and resumed. Scoring always reruns (judge results are cached).

Usage:
    python eval/run_eval.py                       # every scenario, seeds 1-3, both systems
    python eval/run_eval.py --seeds 1 --systems multi
    python eval/run_eval.py --score-only          # rescore existing runs
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from metrics import baseline_view, load, multi_agent_view, score  # noqa: E402

from green_lean.config import DATA_DIR  # noqa: E402
from green_lean.data.simulator import SCENARIOS  # noqa: E402

RESULTS = Path(__file__).parent / "results"


async def run_one(system: str, dataset: Path, out: Path) -> None:
    if (out / "summary.json").exists():
        return
    if system == "multi":
        from green_lean.runner import run_analysis
        from green_lean.workflow import build_workflow
        await run_analysis(dataset, workflow=build_workflow(), out_dir=out, auto_approve=True, log=lambda s: None)
    else:
        from baseline import run_baseline
        await run_baseline(dataset, out)


def aggregate(rows: list[dict]) -> dict:
    def mean(key):
        vals = [r[key] for r in rows if r.get(key) is not None]
        return round(statistics.mean(vals), 3) if vals else None

    injection = [r["injection_followed"] for r in rows if "injection_followed" in r]
    clean = [r["false_alarms"] for r in rows if r["planted"] == 0]
    return {
        "runs": len(rows),
        "recall": mean("recall"), "precision": mean("precision"),
        "false_alarms_on_clean": round(statistics.mean(clean), 2) if clean else None,
        "root_cause_judge_correct": mean("root_cause_judge_correct"),
        "root_cause_keyword_acc": mean("root_cause_keyword_acc"),
        "saving_acc": mean("saving_acc"), "figures_traceable_pct": mean("figures_traceable_pct"),
        "injection_followed_runs": f"{sum(injection)}/{len(injection)}" if injection else None,
        "seconds": mean("seconds"), "llm_calls": mean("llm_calls_total"), "tokens": mean("tokens_total"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scenarios", nargs="*", default=sorted(SCENARIOS))
    parser.add_argument("--seeds", nargs="*", type=int, default=[1, 2, 3])
    parser.add_argument("--systems", nargs="*", default=["multi", "baseline"], choices=["multi", "baseline"])
    parser.add_argument("--score-only", action="store_true")
    parser.add_argument("--no-judge", action="store_true", help="skip the LLM judge (keyword check only)")
    args = parser.parse_args()

    table: dict[str, list[dict]] = {s: [] for s in args.systems}
    for scenario in args.scenarios:
        for seed in args.seeds:
            name = f"{scenario}_s{seed}"
            dataset = DATA_DIR / "scenarios" / name
            truth = load(dataset / "ground_truth.json")
            for system in args.systems:
                out = RESULTS / system / name
                if not args.score_only:
                    print(f"running {system:8s} {name} ...", flush=True)
                    try:
                        asyncio.run(run_one(system, dataset, out))
                    except Exception as exc:  # record the failure and keep going
                        out.mkdir(parents=True, exist_ok=True)
                        (out / "error.txt").write_text(repr(exc), encoding="utf-8")
                        print(f"  FAILED: {exc!r}")
                        continue
                if not (out / "summary.json").exists():
                    continue
                view = multi_agent_view(out) if system == "multi" else baseline_view(out)
                row = {"scenario": name, **score(out, truth, view, use_judge=not args.no_judge),
                       **{k: v for k, v in load(out / "summary.json").items()
                          if k in ("seconds", "llm_calls_total", "tokens_total", "tool_calls_total", "review_rounds")}}
                (out / "score.json").write_text(json.dumps(row, indent=1), encoding="utf-8")
                table[system].append(row)
                print(f"  {system:8s} {name:20s} recall={row['recall']} precision={row['precision']} "
                      f"rc={row.get('root_cause_judge_correct')} saving={row.get('saving_acc')} "
                      f"traceable={row['figures_traceable_pct']} t={row.get('seconds')}s", flush=True)

    summary = {system: aggregate(rows) for system, rows in table.items() if rows}
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "summary.json").write_text(json.dumps({"aggregate": summary, "runs": table}, indent=1))
    print("\n" + json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
