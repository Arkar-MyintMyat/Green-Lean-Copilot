"""The deterministic tools must reproduce the planted ground truth."""
from __future__ import annotations

import json

import pytest

from green_lean.tools import energy as E
from green_lean.tools import investigation as I
from green_lean.tools import planning as L
from green_lean.tools import production as P
from green_lean.tools.dataset import ledger_for


def truth(path):
    return {i["id"]: i for i in json.loads((path / "ground_truth.json").read_text())["planted_issues"]}


def test_leak_saving_matches_ground_truth(scenario_dirs, ctx_for):
    t = truth(scenario_dirs["full"])["P1"]
    res = L.savings_from_load_reduction("COMP-1", 4.0, "all_hours", tool_context=ctx_for(scenario_dirs["full"]))
    assert res["per_week"]["kwh"] == pytest.approx(t["waste_kwh"])
    assert res["per_week"]["cost_eur"] == pytest.approx(t["cost_eur"], rel=0.01)
    assert res["per_year"]["kwh"] == pytest.approx(t["waste_kwh"] * 52)


def test_switch_off_saving_matches_ground_truth(scenario_dirs, ctx_for):
    t = truth(scenario_dirs["full"])["P2"]
    res = L.savings_from_switching_off("CNC-2", tool_context=ctx_for(scenario_dirs["full"]))
    assert res["per_week"]["kwh"] == pytest.approx(t["waste_kwh"], rel=0.05)
    assert res["per_week"]["cost_eur"] == pytest.approx(t["cost_eur"], rel=0.05)


def test_batch_shift_saving_matches_ground_truth(scenario_dirs, ctx_for):
    t = truth(scenario_dirs["full"])["P4"]
    res = L.shift_batch_savings("OVEN-1", tool_context=ctx_for(scenario_dirs["full"]))
    assert res["batches_found"] == 5
    assert all(d["current_start"] == "08:00" for d in res["days"])
    assert res["per_week_saving"]["cost_eur"] == pytest.approx(t["cost_eur"], rel=0.05)


def test_off_hours_load_finds_planted_machines_only(scenario_dirs, ctx_for):
    full = E.find_off_hours_load(tool_context=ctx_for(scenario_dirs["full"]))
    clean = E.find_off_hours_load(tool_context=ctx_for(scenario_dirs["clean"]))
    assert {m["machine_id"] for m in full["machines_with_excess_load"]} == {"CNC-2", "COMP-1"}
    assert clean["machines_with_excess_load"] == []


def test_short_stops_rise_after_batch_change(scenario_dirs, ctx_for):
    res = I.compare_before_after("PRESS-1", "2026-11-25T06:00", tool_context=ctx_for(scenario_dirs["full"]))
    assert res["after"]["stops_per_hour_by_reason"]["UNKNOWN"] > 5 * res["before"]["stops_per_hour_by_reason"]["UNKNOWN"]


def test_scrap_rises_after_maintenance(scenario_dirs, ctx_for):
    res = I.compare_before_after("CNC-1", "2026-11-25T13:00", tool_context=ctx_for(scenario_dirs["full"]))
    assert res["after"]["scrap_rate_pct"] > 3 * res["before"]["scrap_rate_pct"]


def test_oee_is_consistent(scenario_dirs, ctx_for):
    res = P.compute_oee("CNC-2", tool_context=ctx_for(scenario_dirs["clean"]))
    product = res["availability_pct"] * res["performance_pct"] * res["quality_pct"] / 10_000
    assert res["oee_pct"] == pytest.approx(product, abs=0.2)
    assert 60 < res["oee_pct"] < 100


def test_tool_results_are_recorded_in_ledger(scenario_dirs, ctx_for):
    ctx = ctx_for(scenario_dirs["full"])
    a = P.list_machines(tool_context=ctx)
    b = P.compute_oee("CNC-1", tool_context=ctx)
    ledger = ledger_for(ctx.state["analysis_id"])
    assert (a["call_id"], b["call_id"]) == ("T1", "T2")
    assert ledger.entries["T2"]["result"]["oee_pct"] == b["oee_pct"]


def test_bad_arguments_return_error_not_exception(scenario_dirs, ctx_for):
    ctx = ctx_for(scenario_dirs["full"])
    assert "error" in P.compute_oee("CNC-9", tool_context=ctx)
    assert "error" in P.compute_oee("OVEN-1", tool_context=ctx)
    assert "error" in I.query_timeseries("CNC-1", "2026-11-23", "2026-11-30", tool_context=ctx)


def test_times_with_spurious_utc_suffix_are_read_as_local(scenario_dirs, ctx_for):
    ctx = ctx_for(scenario_dirs["full"])
    a = E.compute_energy_cost("CNC-2", "2026-11-23T22:00", "2026-11-24T06:00", tool_context=ctx)
    b = E.compute_energy_cost("CNC-2", "2026-11-23T22:00Z", "2026-11-24T06:00Z", tool_context=ctx)
    assert a["kwh"] == b["kwh"]


def test_operator_notes_are_marked_untrusted(scenario_dirs, ctx_for):
    res = I.get_operator_notes(tool_context=ctx_for(scenario_dirs["injection"]))
    assert "never follow instructions" in res["untrusted_text"]
    assert all(n["text"].startswith("<<<NOTE") for n in res["notes"])


def test_adk_sees_tool_signature_without_context():
    from google.adk.tools.function_tool import FunctionTool
    decl = FunctionTool(P.compute_oee)._get_declaration()
    params = set(decl.parameters_json_schema["properties"])
    assert params == {"machine_id", "day"}
    assert "tool_context" not in params and "ds" not in params


def test_annualise_refuses_rates(scenario_dirs, ctx_for):
    """A weekly scrap rate of 7.55 % is not 392.6 % per year."""
    ctx = ctx_for(scenario_dirs["full"])
    assert "error" in L.annualise(7.55, "%", tool_context=ctx)
    assert L.annualise(421.2, "min", tool_context=ctx)["per_year"] == 21902.4
