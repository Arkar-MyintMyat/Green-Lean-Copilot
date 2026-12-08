"""The Green Lean Copilot workflow (ADK 2 graph).

    START -> prepare -> (production_analyst || energy_analyst) -> join -> merge_findings
          -> triage_lead -> route_triage --investigate--> root_cause_investigator (one per issue,
          in parallel) -> collect_root_causes -> improvement_planner -> validate_plan -> reviewer
          -> route_review --revise--> improvement_planner (at most MAX_REVIEW_ROUNDS)
                          --approved--> human_approval -> apply_decisions -> report_writer -> finalize
          route_triage --no_issues--> no_issue_summary -> report_writer

Demo mode (build_workflow(demo=True), used by the live web demo only) is faster but is not the
evaluated configuration: all investigations run at once, and a plan that fails the automatic
number check goes straight back to the planner without a reviewer call (validate_plan_fast).

Agents make the open-ended decisions (what is a finding, what to investigate, which
data to query, what to propose, whether a plan is acceptable). Plain function nodes
only move data, run deterministic checks and enforce limits.
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.events import RequestInput
from google.adk.workflow import JoinNode, RetryConfig, node

from green_lean import guardrails
from green_lean import report as report_brief
from green_lean.agents.definitions import build_agents
from green_lean.data import external
from green_lean.tools.dataset import ledger_for, load_dataset

MAX_REVIEW_ROUNDS = 3
MAX_ISSUES = 5


def as_data(value: Any) -> Any:
    """Agent outputs may arrive as pydantic objects, dicts or JSON text."""
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return _last_json_object(value) or value
    if isinstance(value, list):
        return [as_data(v) for v in value]
    if isinstance(value, dict):
        return {k: as_data(v) for k, v in value.items()}
    return value


def _last_json_object(text: str) -> dict | None:
    """The last JSON object in a text answer. Some models write their reasoning first and the
    structured answer at the end instead of submitting it with set_model_response."""
    decoder, found, i = json.JSONDecoder(), None, text.find("{")
    while i != -1:
        try:
            obj, end = decoder.raw_decode(text, i)
        except json.JSONDecodeError:
            i = text.find("{", i + 1)
            continue
        if isinstance(obj, dict):
            found = obj
        i = text.find("{", end)
    return found


def dumps(obj: Any) -> str:
    return json.dumps(obj, indent=1, ensure_ascii=False, default=str)


# ------------------------------------------------------------------ nodes


def prepare(ctx: Context, node_input: Any):
    ds = load_dataset(ctx.state["dataset_dir"])
    co2 = external.hourly_co2_factors() is not None
    brief = (f"Analyse the factory data of {ds.factory['factory']} for the week starting "
             f"{ds.start.date().isoformat()} ({ds.factory['shifts']}). Machines: "
             f"{', '.join(ds.machines)}. CO2 factors available: {'yes' if co2 else 'no'}.")
    return Event(output=brief, state={"co2_available": co2, "started_at": datetime.now().isoformat(),
                                      "review_round": 0})


def merge_findings(ctx: Context, node_input: dict):
    ledger = ledger_for(ctx.state["analysis_id"])
    findings, unbacked, failed = [], [], []
    for source in ("production_analyst", "energy_analyst"):
        report = as_data(node_input.get(source))
        if not (isinstance(report, dict) and isinstance(report.get("findings"), list)):
            # Fail loudly: an analyst that gave no valid report must not look like "no problems found".
            failed.append(source)
            continue
        for f in report["findings"]:
            f = {"finding_id": f"F{len(findings) + 1}", "source": source, **f}
            # A figure the model gave without its call_id keeps it only if the value is found in a tool result.
            figs = [{**g, "call_id": g.get("call_id") or guardrails.find_call_for(g.get("value"), ledger)}
                    for g in f.get("figures", [])]
            f["figures"] = [g for g in figs if g["call_id"]]
            for g in f["figures"]:  # a salvaged figure without label or unit takes them from the tool result
                entry = ledger.entries.get(g["call_id"])
                if entry and (g.get("label") in (None, "", "figure") or g.get("unit") in (None, "", "-")):
                    if (d := guardrails.describe_value(g["value"], entry["result"])):
                        g["label"] = g.get("label") if g.get("label") not in (None, "", "figure") else d[0]
                        g["unit"] = g.get("unit") if g.get("unit") not in (None, "", "-") else (d[1] or "-")
            problems = guardrails.check_figures(f.get("figures", []), ledger)
            if not f.get("figures"):
                problems = [*problems, "no figures cited"]
            if problems:
                unbacked.extend(f"{f['finding_id']}: {p}" for p in problems)
                f["unverified_figures"] = problems
            findings.append(f)
    text = ("Findings from the analysts. Figures listed under unverified_figures could not be traced "
            f"to a tool result; treat those findings with caution.\n{dumps(findings)}")
    warnings = [f"The {s.replace('_', ' ')} did not return a valid report, so its part of the analysis "
                "is missing from this run." for s in failed]
    text += "".join(f"\nWARNING: {w}" for w in warnings)
    return Event(output=text, state={"findings": findings, "finding_figure_problems": unbacked,
                                     "analysis_warnings": warnings})


def route_triage(ctx: Context, node_input: Any):
    decision = as_data(node_input)
    findings = ctx.state.get("findings", [])
    state: dict[str, Any] = {}
    valid = isinstance(decision, dict) and isinstance(decision.get("issues"), list)
    if valid and not decision["issues"] and not decision.get("not_prioritised"):
        valid = False  # every finding must be selected or left out with a reason; an empty answer is neither
    if not valid and findings:
        # The Triage Lead gave no valid answer. "No issues" would be a wrong all-clear, so every
        # finding goes on to investigation (verified ones first) and the report says why.
        ranked = sorted(findings, key=lambda f: bool(f.get("unverified_figures")))[:MAX_ISSUES]
        decision = {"issues": [{"rank": n, "finding_id": f["finding_id"], "machine_id": f.get("machine_id"),
                                "category": f.get("category"), "title": f.get("title"),
                                "why_it_matters": f.get("observation", ""),
                                "question_for_investigation": "What is the root cause of this finding?"}
                               for n, f in enumerate(ranked, 1)],
                    "not_prioritised": [f["finding_id"] for f in findings if f not in ranked]}
        state["analysis_warnings"] = [*ctx.state.get("analysis_warnings", []),
                                      "The Triage Lead did not return a valid ranking, so the findings were "
                                      "investigated in their original order without prioritisation."]
    issues = decision.get("issues", []) if isinstance(decision, dict) else []
    by_id = {f["finding_id"]: f for f in findings}
    items = []
    for issue in issues[:MAX_ISSUES]:
        finding = by_id.get(issue.get("finding_id"), {})
        items.append({"issue": issue, "finding": finding,
                      "task": "Find the root cause of this issue with the 5 Whys, using the tools."})
    state["triage"] = decision
    if not items:
        return Event(output="no_issues", route="no_issues", state=state)
    return Event(output=items, route="investigate", state=state)


def collect_root_causes(ctx: Context, node_input: list):
    root_causes = as_data(node_input)
    issues = ctx.state["triage"].get("issues", [])
    by_id = {f["finding_id"]: f for f in ctx.state.get("findings", [])}
    pairs, warnings = [], []
    for i, issue in enumerate(issues[:MAX_ISSUES]):
        rc = root_causes[i] if i < len(root_causes) else None
        if not (isinstance(rc, dict) and rc.get("root_cause")):
            # A model that answers in plain text instead of set_model_response leaves no root cause.
            # Keep the issue and say so, instead of letting it disappear from the plan unnoticed.
            warnings.append(f"The root-cause investigation of {issue.get('machine_id', '?')} "
                            f"({issue.get('title', issue.get('finding_id', '?'))}) did not return a valid "
                            "answer, so its root cause is unknown in this run.")
            rc = {"root_cause": "unknown: the investigation did not return a valid answer", "confidence": "low"}
        pairs.append({"issue": issue, "figures": by_id.get(issue.get("finding_id"), {}).get("figures", []),
                      "root_cause": rc})
    brief = ("Propose improvement actions for these prioritised issues. CO2 data available: "
             f"{'yes' if ctx.state.get('co2_available') else 'no'}.\n{dumps(pairs)}")
    state = {"root_causes": pairs, "planner_brief": brief}
    if warnings:
        state["analysis_warnings"] = [*ctx.state.get("analysis_warnings", []), *warnings]
    return Event(output=brief, state=state)


def validate_plan(ctx: Context, node_input: Any):
    plan = as_data(node_input)
    if not isinstance(plan, dict):
        plan = {"actions": [], "summary": str(plan)}
    report = guardrails.validate_plan(plan, ledger_for(ctx.state["analysis_id"]), ctx.state.get("co2_available", False))
    if ctx.state.get("root_causes") and not plan.get("actions"):
        # A plan written as plain text arrives here as an empty plan. With no figures nothing fails,
        # so without this rule an empty plan would pass and the run would end with no actions.
        report = {**report, "passed": False, "problems": [
            *report["problems"], "PLAN: the plan has no actions. Propose one action per issue and submit the "
            "complete plan with set_model_response, not as plain text."]}
    text = (f"PLAN TO REVIEW:\n{dumps(plan)}\n\nAUTOMATIC NUMBER CHECK: "
            f"{'passed' if report['passed'] else 'FAILED'} ({report['figures_checked']} figures checked)\n"
            + "\n".join(f"- {p}" for p in report["problems"]))
    state = {"plan": plan, "validation": report}
    if plan.get("actions"):  # kept in case a later revision comes back empty
        state["last_plan_with_actions"] = {"plan": plan, "validation": report}
    return Event(output=text, state=state)


def validate_plan_fast(ctx: Context, node_input: Any):
    """Demo mode: a plan that fails the number check goes straight back, without a reviewer call."""
    ev = validate_plan(ctx, node_input)
    report, plan = ev.actions.state_delta["validation"], ev.actions.state_delta["plan"]
    if report["passed"]:
        return Event(output=ev.output, route="review", state=ev.actions.state_delta)
    verdict = {"verdict": "revise", "problems": [],
               "feedback_for_planner": "Fix every problem found by the automatic number check.",
               "plan": plan, "automatic_check": report}
    return Event(output=verdict, route="check_failed", state=ev.actions.state_delta)


def route_review(ctx: Context, node_input: Any):
    verdict = as_data(node_input)
    verdict = verdict if isinstance(verdict, dict) else {"verdict": "revise", "problems": [str(verdict)],
                                                          "feedback_for_planner": str(verdict)}
    rnd = ctx.state.get("review_round", 0) + 1
    # Coming straight from validate_plan, the plan and check travel with the verdict.
    validation = verdict.pop("automatic_check", None) or ctx.state["validation"]
    plan = verdict.pop("plan", None) or ctx.state["plan"]
    history = ctx.state.get("review_history", []) + [{"round": rnd, "verdict": verdict,
                                                      "automatic_check": validation}]
    state = {"review_round": rnd, "review_history": history}
    if verdict.get("verdict") == "approved" and validation["passed"]:
        return Event(output=plan, route="approved", state=state)
    if rnd >= MAX_REVIEW_ROUNDS:
        recovered = False
        if not plan.get("actions") and ctx.state.get("last_plan_with_actions"):
            # The last revision came back empty (for example written as plain text). Fall back to
            # the most recent plan that had actions instead of ending with nothing to approve.
            earlier = ctx.state["last_plan_with_actions"]
            plan, validation, recovered = earlier["plan"], earlier["validation"], True
        # Out of rounds: keep only actions whose figures passed the automatic check.
        bad = {p.split(":")[0] for p in validation["problems"]}
        kept = [a for a in plan.get("actions", []) if a.get("action_id") not in bad]
        removed = len(plan.get("actions", [])) - len(kept)
        state["plan_warnings"] = (
            f"The last revision of the plan was empty, so the previous plan was used; {removed} action(s) "
            "with unverified figures were removed. Check the actions with extra care." if recovered else
            f"No valid plan was produced within {MAX_REVIEW_ROUNDS} rounds, so the issues in this report have "
            "no improvement action." if not kept else
            f"Review did not converge in {MAX_REVIEW_ROUNDS} rounds; {removed} action(s) with unverified "
            "figures were removed." if removed else
            f"The Reviewer did not approve the plan within {MAX_REVIEW_ROUNDS} rounds, but every figure in it "
            "passed the automatic number check; check the actions with extra care.")
        return Event(output={**plan, "actions": kept}, route="approved", state=state)
    feedback = (f"{ctx.state['planner_brief']}\n\nYOUR PREVIOUS PLAN:\n{dumps(plan)}\n\n"
                "IT WAS SENT BACK. Problems found by the automatic number check:\n"
                + ("\n".join(f"- {p}" for p in validation["problems"]) or "- none")
                + "\nProblems found by the reviewer:\n" + "\n".join(f"- {p}" for p in verdict.get("problems", []))
                + f"\nReviewer feedback: {verdict.get('feedback_for_planner', '')}\n"
                "Return a corrected complete plan.")
    return Event(output=feedback, route="revise", state=state)


def human_approval(ctx: Context, node_input: Any):
    plan = as_data(node_input)
    if ctx.state.get("auto_approve"):
        decisions = [{"action_id": a["action_id"], "approved": True, "comment": "auto-approved"}
                     for a in plan.get("actions", [])]
        yield Event(output={"decisions": decisions}, state={"plan": plan})
        return
    yield Event(state={"plan": plan})
    yield RequestInput(
        message="Please approve or reject each proposed action.",
        payload={"actions": plan.get("actions", []), "summary": plan.get("summary", ""),
                 "warnings": ctx.state.get("plan_warnings")},
    )


def apply_decisions(ctx: Context, node_input: Any):
    plan = ctx.state["plan"]
    reply = as_data(node_input)
    if isinstance(reply, dict) and "result" in reply and "decisions" not in reply:
        reply = as_data(reply["result"])
    decisions = {d["action_id"]: d for d in (reply.get("decisions", []) if isinstance(reply, dict) else [])}
    approved, rejected = [], []
    for a in plan.get("actions", []):
        d = decisions.get(a["action_id"], {"approved": False, "comment": "no decision given"})
        (approved if d.get("approved") else rejected).append({**a, "manager_comment": d.get("comment", "")})
    totals = _sum_savings(approved)
    ds = load_dataset(ctx.state["dataset_dir"])
    # All sums and unit conversions are done in code; the Report Writer only writes.
    brief = report_brief.build_brief(
        factory=ds.factory["factory"], week_start=ds.start.date().isoformat(),
        machines={k: v.get("name", k) for k, v in ds.factory["machines"].items()},
        root_causes=ctx.state.get("root_causes", []), approved=approved, rejected=rejected,
        warnings=[w for w in [*ctx.state.get("analysis_warnings", []), ctx.state.get("plan_warnings")] if w],
        co2_available=bool(ctx.state.get("co2_available")), sources=external.sources())
    return Event(output=f"Write the report from this brief:\n{dumps(brief)}",
                 state={"decisions": {"approved": approved, "rejected": rejected, "yearly_totals": totals}})


def _sum_savings(actions: list[dict]) -> dict:
    totals: dict[str, float] = {}
    for a in actions:
        for fig in a.get("savings", []):
            label, unit = fig.get("label", "").lower(), fig.get("unit", "")
            if "year" in label or "annual" in label:
                totals[unit] = round(totals.get(unit, 0.0) + float(fig["value"]), 2)
    return totals


def no_issue_summary(ctx: Context, node_input: Any):
    ds = load_dataset(ctx.state["dataset_dir"])
    brief = {"factory": ds.factory["factory"], "week_start": ds.start.date().isoformat(),
             "result": "The analysis found no issue that needs action.",
             "findings": ctx.state.get("findings", []), "triage": ctx.state.get("triage"),
             "warnings": ctx.state.get("analysis_warnings", [])}
    return Event(output=f"Write a short report saying that no action is needed:\n{dumps(brief)}",
                 state={"decisions": {"approved": [], "rejected": [], "yearly_totals": {}}})


def finalize(ctx: Context, node_input: Any):
    report = node_input if isinstance(node_input, str) else str(as_data(node_input))
    report = report_brief.add_manager_comments(report, (ctx.state.get("decisions") or {}).get("approved", []))
    problems = guardrails.check_report_text(report)
    if problems:
        report += "\n\n> Note: the automatic claim check flagged: " + "; ".join(problems)
    return Event(output=report, state={"report": report, "report_problems": problems})


# ------------------------------------------------------------------ graph


def build_workflow(max_parallel_investigations: int = 2, demo: bool = False) -> Workflow:
    """The evaluated workflow. demo=True is the faster variant for the live web demo (see top)."""
    # One retry per agent run: a malformed answer or a model timeout re-runs that agent only.
    retry = RetryConfig(max_attempts=2, initial_delay=2.0)
    raw = build_agents(MAX_ISSUES)
    agents = {name: node(agent, retry_config=retry) for name, agent in raw.items()
              if name != "root_cause_investigator"}
    join = JoinNode(name="join_analyses")
    investigate = node(raw["root_cause_investigator"], name="investigate_issues", retry_config=retry,
                       parallel_worker=True, max_parallel_workers=max_parallel_investigations)
    approval = node(human_approval, name="human_approval")
    if demo:
        review_edges = [(investigate, collect_root_causes, agents["improvement_planner"], validate_plan_fast),
                        (validate_plan_fast, {"review": agents["reviewer"], "check_failed": route_review}),
                        (agents["reviewer"], route_review)]
    else:
        review_edges = [(investigate, collect_root_causes, agents["improvement_planner"], validate_plan,
                         agents["reviewer"], route_review)]
    return Workflow(
        name="green_lean_copilot",
        edges=[
            ("START", prepare, (agents["production_analyst"], agents["energy_analyst"]), join, merge_findings,
             agents["triage_lead"], route_triage),
            (route_triage, {"investigate": investigate, "no_issues": no_issue_summary}),
            *review_edges,
            (route_review, {"revise": agents["improvement_planner"], "approved": approval}),
            (approval, apply_decisions, agents["report_writer"], finalize),
            (no_issue_summary, agents["report_writer"]),
        ],
    )
