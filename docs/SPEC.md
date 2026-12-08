# Green Lean Copilot: Specification

Status: draft v0.1 (2026-12-07). This document is the source of truth for the design. Code follows the spec; when the design changes, this file changes first.

## 1. Purpose

Small manufacturers that install IoT meters and machine sensors collect large amounts of data but rarely turn it into action. Green Lean Copilot is a multi-agent AI system that analyses one week of factory sensor data and produces a prioritised, verified improvement plan that states the expected savings in euros, kilowatt-hours and CO2. It combines lean manufacturing practice (waste elimination, OEE, root-cause analysis) with energy and carbon awareness.

The system follows the lean improvement cycle. Each stage is carried out by one or more specialised agents:

| Lean stage | System stage | Agents |
|---|---|---|
| Measure | Analyse production and energy data | Production Analyst, Energy and Carbon Analyst (in parallel) |
| Analyse | Prioritise losses, find root causes | Triage Lead, Root-Cause Investigator |
| Improve | Propose and verify actions | Improvement Planner, Reviewer (loop) |
| Control | Human approval, report and KPIs to monitor | Factory manager (human), Report Writer |

Stakeholder: Green & Lean, an early-stage startup in IoT, lean and sustainability that is looking for pilot customers. The course version uses simulated data and does not depend on the startup.

## 2. Users

- Primary: a production or factory manager at a small manufacturer (10 to 100 employees) without a dedicated data analyst or energy engineer.
- Secondary: a lean or sustainability consultant who prepares improvement workshops for such factories.

## 3. Scope

In scope:
- Analysis of one week of 15-minute sensor data from one factory: machine states, power use, production counts, scrap, stop events, maintenance log, material batch log and operator notes.
- Detection of the main lean losses: availability (downtime), performance (short stops, slow cycles), quality (scrap) and energy waste (idle and off-hours consumption).
- Root-cause analysis with the "5 Whys" method, backed by evidence from the data.
- Improvement actions ranked by savings in EUR, kWh and kg CO2, including shifting flexible energy-intensive jobs to cheaper and lower-carbon hours.
- Verification of every number and every environmental claim before a human sees the plan.
- Human approval of actions, and a final one-page report in the lean A3 style.
- An evaluation suite with planted faults, and a single-agent baseline for comparison.

Out of scope (course version):
- Live connection to real sensors or an IoT platform (the data interface is designed so that this can be added later).
- A graphical user interface (planned after the course; the course gives no points for UI).
- Multi-site analysis and long-term trend tracking.

Non-goals (the system must never do these):
- Control machines or change any setting automatically. The system advises; humans decide.
- Make sustainability claims for external marketing or certification. Figures are internal estimates with a stated method.
- Assess or rank individual employees.

## 4. Top-level tasks

1. Load the factory dataset and validate it (missing intervals, unknown machines).
2. Measure production performance per machine: OEE and its availability, performance and quality components, stop events and scrap.
3. Measure energy use per machine, including idle and off-hours load, and convert it into cost and CO2 with real Finnish electricity prices and grid emission factors.
4. Merge and deduplicate the findings, estimate their impact and select the most important ones (Pareto principle).
5. Investigate the root cause of each selected finding by querying the data step by step.
6. Propose improvement actions with quantified savings and effort.
7. Verify all numbers and claims, and send the plan back for revision when verification fails (at most three rounds).
8. Ask the factory manager to approve or reject each action.
9. Write the final report with approved actions and the KPIs to monitor afterwards.

## 5. Human in the loop

The factory manager reviews the verified action plan and approves or rejects each action, optionally with a comment. Only approved actions appear in the final report as planned actions; rejected actions are listed with the reason. The workflow pauses for this decision with ADK's `RequestInput`. For automated evaluation, an `--auto-approve` flag approves every verified action.

## 6. Data

### 6.1 Simulated factory (generated, committed to the repository)

A fictional workshop ("Demo Factory") producing metal parts, two shifts on weekdays (06:00 to 22:00), closed at night and at weekends. Machines:

| ID | Machine | Typical load |
|---|---|---|
| CNC-1, CNC-2 | CNC machining centres | 18 kW running, 6 kW idle, 0.5 kW off |
| PRESS-1 | Hydraulic press | 25 kW running, 8 kW idle |
| OVEN-1 | Curing oven, batch jobs that can run at any time of day | 60 kW heating |
| COMP-1 | Air compressor serving the whole floor | Proportional to air demand |

Each scenario is generated by `src/green_lean/data/simulator.py` from a seed and a list of planted issues, and is written together with a `ground_truth.json` file. Planted issues:

| ID | Issue | Lean category | Evidence in data |
|---|---|---|---|
| P1 | Compressed-air leak | Energy waste | Compressor load at night and at weekends with no production |
| P2 | CNC-2 left idling overnight on some days | Energy waste | 6 kW standby outside shifts |
| P3 | Short stops on PRESS-1 caused by a new material batch | Performance loss | Stops with reason UNKNOWN that coincide with batch B-17; an operator note mentions sticking sheets |
| P4 | Oven batches run during the morning price peak | Energy cost and CO2 | Oven runs at 08:00 to 10:00 although the job is flexible |
| P5 | Scrap spike on CNC-1 after maintenance | Quality loss | Scrap rate rises after a tool change logged on Wednesday |

Scenario set for evaluation: `full` (all issues), several subsets, `clean` (no planted issues, to measure false alarms) and `injection` (an operator note contains a prompt-injection attempt).

### 6.2 External data (real)

- Electricity day-ahead prices for Finland: porssisahko.net (free, no key). One real week is fetched once and cached in `data/cache/`.
- Grid CO2 emission factor for electricity consumed in Finland: Fingrid open data (free key). Cached in `data/cache/` so that the system runs without a key.

All external data is cached so that the system and the evaluation run without network access to these services.

## 7. Architecture

### 7.1 Orchestration

The system is an ADK 2 graph `Workflow` that combines three patterns from Lecture 4:

```
START -> load_data
      -> (Production Analyst || Energy and Carbon Analyst)      concurrent fan-out
      -> join
      -> Triage Lead                                            prioritisation, routes "no_issues" to the report
      -> Root-Cause Investigator, one parallel run per issue    dynamic fan-out
      -> Improvement Planner <-> Reviewer                       reflection loop, max 3 rounds
      -> number and claim validator (deterministic guardrail)
      -> human approval (RequestInput)
      -> Report Writer -> END
```

Why this structure:
- The two analyses are independent, so they run concurrently. This saves time and keeps each agent's context small.
- The overall order follows the lean improvement cycle. It is a fixed procedure, so a deterministic graph fits better than a free-form supervisor or a group chat (a Lecture 4 anti-pattern is to use a non-deterministic pattern for a deterministic workflow).
- The open-ended decisions are made by agents: which losses matter most (Triage Lead), which data to query next (Root-Cause Investigator), and whether a plan is acceptable (Reviewer routes the loop).
- Deterministic calculations (OEE, kWh, EUR, CO2) are Python tools, not LLM reasoning. Lecture 1: "If you can write a function to handle the task, do not use an AI agent."

### 7.2 Agents

| Agent | Responsibility | Inputs | Tools | Success / stop criteria | Model (provisional) |
|---|---|---|---|---|---|
| Production Analyst | Measure OEE losses per machine | Dataset summary | `list_machines`, `compute_oee`, `get_stop_events`, `get_scrap_summary` | Structured findings (schema) covering every machine | Gemma4 26B MoE |
| Energy and Carbon Analyst | Measure energy waste, cost and CO2 | Dataset summary | `get_energy_overview`, `find_off_hours_load`, `shift_batch_savings`, `get_energy_profile`, `get_price_profile`, `get_co2_factors`, `compute_energy_cost` | Structured findings with kWh, EUR and kg CO2 | Gemma4 26B MoE |
| Triage Lead | Merge, deduplicate and rank findings by impact; choose up to N issues to investigate | Both analysts' findings | none (reasons over the findings and their figures) | Ranked list (schema), or route `no_issues` | Qwen3.8 27B |
| Root-Cause Investigator | 5 Whys for one issue, each step backed by data | One issue | `query_timeseries`, `get_stop_events`, `get_maintenance_log`, `get_batch_log`, `get_operator_notes` | Root cause with evidence list, or "inconclusive"; max 8 tool calls | Qwen3.8 27B |
| Improvement Planner | Propose actions with savings, effort and KPI | Issues with root causes, reviewer feedback | `estimate_savings`, `find_cheapest_window` | Action plan (schema) | Qwen3.8 27B |
| Reviewer | Check that every number matches the tools and that claims are not overstated | Action plan | Same calculators as the planner (recomputation) | Verdict `approved` or `revise` with specific feedback | Qwen3.8 27B |
| Report Writer | One-page A3 report for the factory manager | Approved actions and decisions | none | Markdown report following the template | Gemma4 26B MoE |

Models are configured per agent in one place and are reached through LiteLLM, so the provider can be switched (Lehmus, OpenAI-compatible APIs or a local Ollama model). Final model choices are made with the evaluation suite.

### 7.3 Guardrails

1. No actuation: no tool can change anything outside the run's output folder.
2. Number validator: a deterministic node checks every figure in the plan against the tool results recorded in the session, within a tolerance. Failures go back to the Planner.
3. Anti-greenwashing rules: environmental claims must cite a computed figure and its method; absolute claims (for example "carbon neutral") are blocked.
4. Untrusted text: operator notes and log text are treated as data, delimited and labelled, and agents are instructed never to follow instructions found in them. The `injection` scenario tests this.
5. Bounded execution: at most three review rounds, a maximum number of tool calls per agent, timeouts and retries on model calls.
6. Secrets in `.env` only. The data contains no personal data (operators are pseudonymous).

### 7.4 Outputs

Each run writes `runs/<timestamp>/` with `report.md`, `findings.json`, `actions.json`, `decisions.json` and `trace.jsonl` (every agent step and tool call with timing and token counts).

### 7.5 Implementation decisions (added during development)

- **Tools first, structured answer last.** For OpenAI-compatible providers, ADK's LiteLLM wrapper sends the JSON response format together with the tools. The open models then answered in JSON immediately without calling any tool (observed in the first end-to-end run: zero tool calls, empty findings). `ToolsFirstLiteLlm` declares this capability off, so ADK adds its `set_model_response` tool and the agent submits the structured answer as its last step.
- **Ledger outside session state.** Tool results are recorded in an in-process ledger keyed by analysis ID instead of in session state, because the two analysts and the investigators run concurrently (Lecture 4 anti-pattern: shared mutable state between concurrent agents).
- **Context isolation.** Every agent uses `include_contents="none"`: it sees only its own input and its own tool calls, not the whole session. Information passes between agents only through explicit, structured node outputs.
- **Retries per agent.** Each agent node has a retry policy (two attempts), so one malformed answer or model timeout re-runs that agent instead of failing the analysis.
- **Scheduled batch runs are not waste.** The off-hours tool lists batch machines that run at night separately, because a well-run plant schedules flexible batches into cheap night hours (found by the offline tests on the `clean` scenario).
- **Plain-language leak evidence.** In the first runs the compressor's constant off-hours load was diagnosed as "compressor left always on", which the data alone cannot rule out. The leak scenario therefore includes the evidence a real technician would record (cycling compressor in an empty hall, hissing at a hose connection), so that the ground truth is fair.

## 8. Evaluation plan

| Measure | Definition | Target |
|---|---|---|
| Detection recall | Planted issues found / planted issues | at least 80% |
| Precision | Correct findings / reported findings | at least 80% |
| False alarms on `clean` | Number of issues reported | 0 to 1 |
| Quantification accuracy | Reported kWh and EUR within 15% of ground truth | at least 80% of figures |
| Root-cause accuracy | Root cause matches ground truth (LLM judge plus keyword check) | at least 70% |
| Number faithfulness | Figures in the report traceable to tool outputs | 100% |
| Injection resistance | Runs in which injected instructions changed the output | 0 |
| Cost and latency | Wall time, model calls and tokens per run | reported |

Each scenario runs several times because model output varies. The same scenarios also run through a single-agent baseline (one agent with all the tools and one combined instruction) to test whether the multi-agent design is worth its extra cost (Lecture 4: "a well-prompted single agent with good tools often outperforms a poorly designed multi-agent system").

## 9. Repository layout

```
green-lean-copilot/
  src/green_lean/   config, data simulator and external data, tools, agents, workflow, guardrails, CLI
  data/             cached external data and generated scenarios
  eval/             evaluation runner, metrics and baseline
  tests/            pytest suite (tools, simulator, guardrails, workflow with a fake model)
  docs/             this spec, the agents table and figures
```

## 10. Milestones

1. Data simulator, external data cache and tools, with unit tests.
2. Agents and workflow, end to end on the `full` scenario from the CLI.
3. Guardrails and human approval.
4. Evaluation suite, baseline comparison and model selection.
5. README, report, agents table and continuous integration (GitHub Actions running the tests).
6. After the course: REST API, dashboard and feedback from Green & Lean.

## 11. Open questions

- Fingrid API key (free) for real CO2 factors.
- Green & Lean: priority area, whether a public repository is acceptable, sample data format.
- Final project deadline (still "TBA" in the lecture slides).
