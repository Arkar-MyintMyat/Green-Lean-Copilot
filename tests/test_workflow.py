"""Graph structure and the deterministic routing nodes, without calling a model."""
from __future__ import annotations

from types import SimpleNamespace

from green_lean import workflow as W
from green_lean.tools.dataset import ledger_for


def ctx(**state):
    return SimpleNamespace(state={"analysis_id": "wf-test", **state})


def test_graph_builds_with_all_agents():
    wf = W.build_workflow()
    names = {n.name for n in wf.graph.nodes}
    for expected in ("production_analyst", "energy_analyst", "triage_lead", "investigate_issues",
                     "improvement_planner", "reviewer", "human_approval", "report_writer"):
        assert expected in names


def test_route_triage_without_issues_goes_to_summary():
    ev = W.route_triage(ctx(findings=[]), {"issues": [], "not_prioritised": []})
    assert ev.actions.route == "no_issues"


def test_route_triage_fans_out_one_item_per_issue():
    findings = [{"finding_id": "F1", "machine_id": "CNC-1"}, {"finding_id": "F2", "machine_id": "COMP-1"}]
    issues = [{"finding_id": "F2", "title": "leak"}, {"finding_id": "F1", "title": "scrap"}]
    ev = W.route_triage(ctx(findings=findings), {"issues": issues, "not_prioritised": []})
    assert ev.actions.route == "investigate"
    assert [item["finding"]["machine_id"] for item in ev.output] == ["COMP-1", "CNC-1"]


def _review_state(passed: bool, rnd: int = 0):
    plan = {"actions": [{"action_id": "A1"}, {"action_id": "A2"}], "summary": ""}
    problems = [] if passed else ["A2: 'x' = 1.0 does not appear in T3"]
    return ctx(plan=plan, validation={"passed": passed, "problems": problems}, review_round=rnd, planner_brief="brief")


def test_review_approved_only_when_automatic_check_passes():
    approved = {"verdict": "approved", "problems": [], "feedback_for_planner": ""}
    assert W.route_review(_review_state(True), approved).actions.route == "approved"
    assert W.route_review(_review_state(False), approved).actions.route == "revise"


def test_review_loop_is_bounded_and_drops_unverified_actions():
    revise = {"verdict": "revise", "problems": ["p"], "feedback_for_planner": "f"}
    ev = W.route_review(_review_state(False, rnd=W.MAX_REVIEW_ROUNDS - 1), revise)
    assert ev.actions.route == "approved"
    assert [a["action_id"] for a in ev.output["actions"]] == ["A1"]
    assert "removed" in ev.actions.state_delta["plan_warnings"]


def test_auto_approval_approves_every_action():
    events = list(W.human_approval(ctx(auto_approve=True), {"actions": [{"action_id": "A1"}], "summary": ""}))
    assert events[0].output["decisions"][0]["approved"] is True


def test_merge_findings_flags_untraceable_figures(scenario_dirs):
    state = {"analysis_id": "wf-merge", "dataset_dir": str(scenario_dirs["full"])}
    ledger_for("wf-merge").record("t", "tool", {}, {"kwh": 131.9})
    reports = {"production_analyst": {"findings": []},
               "energy_analyst": {"findings": [{"machine_id": "CNC-2", "category": "energy_waste", "title": "t",
                                                "observation": "o", "figures": [
                                                    {"label": "a", "value": 131.9, "unit": "kWh", "call_id": "T1"},
                                                    {"label": "b", "value": 999, "unit": "kWh", "call_id": "T1"}]}]}}
    ev = W.merge_findings(SimpleNamespace(state=state), reports)
    findings = ev.actions.state_delta["findings"]
    assert findings[0]["finding_id"] == "F1"
    assert len(findings[0]["unverified_figures"]) == 1


def test_merge_findings_warns_when_an_analyst_fails(scenario_dirs):
    """An analyst that returns no valid report must not look like 'no problems found'."""
    state = {"analysis_id": "wf-fail", "dataset_dir": str(scenario_dirs["full"])}
    reports = {"production_analyst": {"findings": [{"machine_id": "CNC-1", "category": "quality_loss",
                                                    "title": "t", "observation": "o"}]},
               "energy_analyst": "<tool_call|>"}  # what the failed agent returned in the evaluation
    ev = W.merge_findings(SimpleNamespace(state=state), reports)
    delta = ev.actions.state_delta
    assert delta["analysis_warnings"] == [
        "The energy analyst did not return a valid report, so its part of the analysis is missing from this run."]
    assert "WARNING" in ev.output
    assert delta["findings"][0]["unverified_figures"] == ["no figures cited"]


def test_collect_root_causes_warns_when_an_investigation_fails():
    """An investigator that answers in plain text (output None) must not drop its issue silently."""
    issues = [{"finding_id": "F1", "machine_id": "PRESS-1", "title": "stops"},
              {"finding_id": "F2", "machine_id": "CNC-1", "title": "scrap"}]
    good = {"finding_id": "F1", "machine_id": "PRESS-1", "whys": [], "root_cause": "material", "confidence": "high"}
    ev = W.collect_root_causes(ctx(triage={"issues": issues}, findings=[], analysis_warnings=["earlier"]),
                               [good, None])
    delta = ev.actions.state_delta
    assert delta["root_causes"][0]["root_cause"] == good
    assert delta["root_causes"][1]["root_cause"]["confidence"] == "low"
    assert delta["analysis_warnings"][0] == "earlier"
    assert "CNC-1" in delta["analysis_warnings"][1]


def test_collect_root_causes_adds_no_warning_when_all_succeed():
    issues = [{"finding_id": "F1", "machine_id": "PRESS-1", "title": "stops"}]
    good = {"finding_id": "F1", "machine_id": "PRESS-1", "whys": [], "root_cause": "material", "confidence": "high"}
    ev = W.collect_root_causes(ctx(triage={"issues": issues}, findings=[]), [good])
    assert "analysis_warnings" not in ev.actions.state_delta


def test_demo_mode_skips_the_reviewer_when_the_number_check_fails(monkeypatch):
    monkeypatch.setattr(W, "ledger_for", lambda _id: None)
    monkeypatch.setattr(W.guardrails, "validate_plan",
                        lambda plan, ledger, co2: {"passed": False, "figures_checked": 0, "problems": ["A1: no savings figure"]})
    plan = {"actions": [{"action_id": "A1"}], "summary": ""}
    assert W.validate_plan(ctx(analysis_id="x"), plan).actions.route is None  # evaluated mode: always reviewed
    ev = W.validate_plan_fast(ctx(analysis_id="x"), plan)
    assert ev.actions.route == "check_failed"
    back = W.route_review(ctx(review_round=0, planner_brief="brief"), ev.output)
    assert back.actions.route == "revise" and "A1: no savings figure" in back.output
    assert back.actions.state_delta["review_history"][0]["automatic_check"]["passed"] is False


def test_failed_triage_is_not_reported_as_no_issues():
    """A Triage Lead that answers in plain text must not turn real findings into an all-clear."""
    findings = [{"finding_id": "F1", "machine_id": "CNC-1", "category": "quality_loss", "title": "scrap",
                 "observation": "o", "unverified_figures": ["no figures cited"]},
                {"finding_id": "F2", "machine_id": "COMP-1", "category": "energy_waste", "title": "leak",
                 "observation": "o"}]
    ev = W.route_triage(ctx(findings=findings), "Here's a thinking process: 1. Understand the role ...")
    assert ev.actions.route == "investigate"
    assert [i["finding_id"] for i in ev.actions.state_delta["triage"]["issues"]] == ["F2", "F1"]
    assert "Triage Lead" in ev.actions.state_delta["analysis_warnings"][0]


def test_answer_after_reasoning_text_is_recovered():
    text = 'Thinking... {"draft": 1} so the answer is:\n{"issues": [], "not_prioritised": ["F1: normal"]}'
    assert W.as_data(text) == {"issues": [], "not_prioritised": ["F1: normal"]}
    ev = W.route_triage(ctx(findings=[{"finding_id": "F1"}]), text)
    assert ev.actions.route == "no_issues"  # a valid, deliberate "nothing needs action" is respected


def test_empty_triage_without_reasons_is_treated_as_failed():
    findings = [{"finding_id": "F1", "machine_id": "CNC-1", "title": "scrap"}]
    ev = W.route_triage(ctx(findings=findings), {"issues": [], "not_prioritised": []})
    assert ev.actions.route == "investigate"
    assert ev.actions.state_delta["analysis_warnings"]


def test_empty_plan_fails_the_check_when_there_are_issues(monkeypatch):
    """A planner that answers in plain text leaves an empty plan; it must go back, not be approved."""
    monkeypatch.setattr(W, "ledger_for", lambda _id: None)
    monkeypatch.setattr(W.guardrails, "validate_plan",
                        lambda plan, ledger, co2: {"passed": True, "figures_checked": 0, "problems": []})
    state = dict(analysis_id="x", root_causes=[{"issue": {"finding_id": "F1"}}], planner_brief="brief")
    ev = W.validate_plan(ctx(**state), "Now let me structure the response: 1. F2 (PRESS-1) ...")
    report = ev.actions.state_delta["validation"]
    assert report["passed"] is False and report["problems"][0].startswith("PLAN:")
    back = W.route_review(ctx(**state, **ev.actions.state_delta, review_round=0),
                          {"verdict": "approved", "problems": [], "feedback_for_planner": ""})
    assert back.actions.route == "revise"


def test_empty_plan_after_last_round_is_reported(monkeypatch):
    state = dict(analysis_id="x", plan={"actions": []}, planner_brief="brief", review_round=W.MAX_REVIEW_ROUNDS - 1,
                 validation={"passed": False, "figures_checked": 0, "problems": ["PLAN: the plan has no actions."]})
    ev = W.route_review(ctx(**state), {"verdict": "approved", "problems": [], "feedback_for_planner": ""})
    assert ev.actions.route == "approved"
    assert ev.actions.state_delta["plan_warnings"].startswith("No valid plan was produced")


def test_empty_last_revision_falls_back_to_the_previous_plan():
    """Round 3 written as plain text must not throw away the good actions of round 2."""
    earlier = {"actions": [{"action_id": "A1"}, {"action_id": "A2"}], "summary": ""}
    state = dict(analysis_id="x", plan={"actions": []}, planner_brief="brief",
                 review_round=W.MAX_REVIEW_ROUNDS - 1,
                 validation={"passed": False, "figures_checked": 0, "problems": ["PLAN: the plan has no actions."]},
                 last_plan_with_actions={"plan": earlier, "validation": {
                     "passed": False, "figures_checked": 4, "problems": ["A1: 392.6 % does not appear in T53"]}})
    ev = W.route_review(ctx(**state), {"verdict": "approved", "problems": [], "feedback_for_planner": ""})
    assert ev.actions.route == "approved"
    assert [a["action_id"] for a in ev.output["actions"]] == ["A2"]
    assert "previous plan was used" in ev.actions.state_delta["plan_warnings"]
