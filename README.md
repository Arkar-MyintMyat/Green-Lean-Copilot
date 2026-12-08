# Green Lean Copilot

A multi-agent AI system that turns one week of factory IoT data into a **verified lean, energy and CO2 improvement plan**. Seven specialised agents measure production and energy losses, prioritise them, find their root causes with the "5 Whys", propose improvement actions with savings in EUR, kWh and CO2, and check every number before a human approves the plan.

Built with **Google ADK 2** (graph `Workflow`), open models served by the University of Oulu (Lehmus AI) through **LiteLLM**, and real Finnish electricity data.

```
START -> prepare -> (Production Analyst || Energy & Carbon Analyst) -> join -> merge findings
      -> Triage Lead -> one Root-Cause Investigator per issue (in parallel)
      -> Improvement Planner <-> [number check] -> Reviewer   (revision loop, max 3 rounds)
      -> human approval -> Report Writer -> report.md
```

> [!IMPORTANT]
> **Course deliverables (AI Engineering, University of Oulu)** are in the [`docs/`](docs/) folder:
>
> | Deliverable | File |
> | :--- | :--- |
> | Final project report | [`docs/Final project report - Green Lean Copilot.pdf`](docs/Final%20project%20report%20-%20Green%20Lean%20Copilot.pdf) ([Word](docs/Final%20project%20report%20-%20Green%20Lean%20Copilot.docx)) |
> | Presentation slides | [`docs/AI Engineering - Agents - Green Lean Copilot.pptx`](docs/AI%20Engineering%20-%20Agents%20-%20Green%20Lean%20Copilot.pptx) ([PDF](docs/AI%20Engineering%20-%20Agents%20-%20Green%20Lean%20Copilot.pdf)) |
> | Evaluation method and results | [`docs/EVALUATION.md`](docs/EVALUATION.md) |
> | Specification | [`docs/SPEC.md`](docs/SPEC.md) |

## Why

Small manufacturers install IoT meters but rarely turn the data into action. Lean practice says *waste is anything that adds no value*. That includes energy drawn by a machine nobody uses, and electricity bought at the most expensive hour when the job could wait. Green Lean Copilot applies the lean improvement cycle (measure, analyse, improve, control) to production **and** energy data, and every figure it reports can be traced to a calculation.

Stakeholder: [Green & Lean](https://greennlean.com/), an early-stage startup working on IoT, lean and sustainability.

## Quick start

Requires Python 3.11+. The models are reached through the University of Oulu network or VPN.

```bash
python -m venv .venv
.venv\Scripts\activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # Linux/macOS: cp .env.example .env, then add your key
python -m green_lean.cli --scenario full_s1                 # interactive: you approve each action
python -m green_lean.cli --scenario full_s1 --auto-approve  # no questions asked
```

**How long a run takes.** A full run makes about 50 model calls and usually takes 5-10 minutes. The terminal shows each step (1/5 to 5/5) and prints a "still working" line every 30 s while it waits for a model, so a quiet moment does not mean the program has stopped. Lehmus is a shared server, and at busy times one model can be much slower than usual. Before each run, the CLI times every model with a tiny request; if `qwen3.8-27b` (the evaluated model of the reasoning agents) is overloaded, those agents use `qwen3.6-35b` for that run, and the terminal says so. `--no-fallback` always keeps the evaluated models. All results in `docs/EVALUATION.md` were produced with the evaluated models.

Each run writes `runs/<id>/`: `report.md`, `findings.json`, `triage.json`, `root_causes.json`, `plan.json`, `review_history.json`, `decisions.json`, `ledger.json` (every tool result with its call ID) and `trace.jsonl` (every agent step, tool call and token count).

| Command | What it does |
|---|---|
| `python -m green_lean.cli --scenario NAME [--auto-approve] [--out DIR] [--parallel N]` | Run the system on a generated scenario |
| `python -m green_lean.cli --data DIR` | Run on your own data in the same format |
| `python -m green_lean.data.simulator --all` | Regenerate all scenarios (6 scenarios x 3 seeds) |
| `python eval/run_eval.py [--seeds 1] [--systems multi baseline] [--score-only]` | Evaluation against ground truth |
| `python -m green_lean.server [--port 8000]` | Website with live analyses in the browser |
| `pytest -q` | Offline tests (no model, no network) |
| `python scripts/fetch_prices.py --start 2026-11-23 --days 7` | Refresh the cached electricity prices |
| `python scripts/fetch_co2.py --start 2026-11-23 --days 7` | Fetch CO2 factors (free Fingrid key) |

## The agents

| Agent | Responsibility | Tools |
|---|---|---|
| Production Analyst | OEE losses per machine: availability, performance, quality | `list_machines`, `compute_oee`, `compute_oee_by_day`, `get_stop_events`, `get_scrap_summary` |
| Energy & Carbon Analyst | Energy waste, off-hours load, load shifting, cost and CO2 | `get_energy_overview`, `find_off_hours_load`, `shift_batch_savings`, `get_price_profile`, `get_co2_factors`, ... |
| Triage Lead | Merge and rank findings (Pareto), choose what to investigate | none (reasons over the findings) |
| Root-Cause Investigator | 5 Whys for one issue, each step backed by data; one instance per issue, in parallel | logs, batches, operator notes, `compare_before_after`, `query_timeseries`, ... |
| Improvement Planner | One action per issue, savings copied from calculators | `savings_from_load_reduction`, `savings_from_switching_off`, `shift_batch_savings`, `annualise` |
| Reviewer | Checks figures, logic and environmental claims; approves or sends back | the same calculators (to recompute) |
| Report Writer | One-page A3 report for the factory manager | none |

Calculations (OEE, kWh, EUR, CO2) are deterministic Python tools; the agents decide *what* to look at, *why* it happened and *what* to do.

## Trust and safety

- **Every number is traceable.** Each tool result gets a call ID (T1, T2, ...) in a per-run ledger. Agents must cite it, and a deterministic check rejects any figure that does not appear in the cited result.
- **No overstated green claims.** Phrases such as "carbon neutral" or "net zero" are blocked, and CO2 is only reported when real CO2 data is available.
- **Untrusted text.** Operator notes and logs are delimited and labelled as data; agents are told never to follow instructions inside them. The `injection` scenario tests this.
- **Advice only.** No tool can change anything in the factory; the manager approves each action.
- **Bounded.** Max three review rounds, tool-call limits per agent, retries and timeouts on model calls.
- **Secrets** live in `.env` only.

## Data

- **Simulated factory** (`data/scenarios/`): one week of 15-minute data for five machines, with stop events, maintenance, material batches and operator notes. Each scenario plants known issues and stores them in `ground_truth.json`. Scenarios: `full`, `energy_only`, `production_only`, `mixed`, `clean` (no issues) and `injection`, each with seeds 1-3.
- **Real electricity prices**: Finnish day-ahead prices for 23-29 Nov 2026 from porssisahko.net, cached in `data/cache/`.
- **Real CO2 factors**: Fingrid open data (optional; cached when fetched).

## Evaluation

See [`docs/EVALUATION.md`](docs/EVALUATION.md) for the method and results.

## Website

`site/` is a static, self-contained product page built from one real run (`eval/results/multi/injection_s1`). Every saving on it opens its audit trail: the calculation it came from (checked live in the browser), the 5 Whys and the machine's raw data.

```bash
python -m green_lean.report --run eval/results/multi/injection_s1   # optional: rewrite the run's report with the current Report Writer
python scripts/build_demo.py                                         # rebuild site/index.html
```

### Live demo: the agents working in the browser

```bash
python -m green_lean.server            # then open http://localhost:8000
```

The same page, served by a small FastAPI server (`src/green_lean/server.py`). Pick a test factory and press **Start live analysis**. Each agent step and tool call is streamed to the page as it happens. When the plan is ready you approve or reject each action in the browser, and the Report Writer then writes the final report on the page. The web demo uses a faster *demo mode*: all root-cause investigations run at once, and a plan that fails the automatic number check goes straight back to the planner without a reviewer call. The command line and the evaluation use the standard, evaluated configuration. It needs the API key in `.env` and the university network or VPN. Without the server, for example when `site/index.html` is opened directly in a browser, the page replays a recorded run instead; it works offline except for the web font.

## Repository layout

```
src/green_lean/   config, CLI, runner, workflow, guardrails
  agents/         definitions, instructions (prompts.py), output schemas
  tools/          production, energy, investigation, planning tools + ledger
  data/           factory simulator and external data cache
eval/             evaluation runner, metrics, single-agent baseline, results
tests/            offline pytest suite (runs in GitHub Actions)
docs/             final project report, presentation slides, specification and evaluation
site/             static website built from one run
scripts/          fetch real prices and CO2 factors, build the website
```
