"""The Report Writer's brief: all sums are done in code, never by the model."""
from green_lean import report

LEAK = {"action_id": "A1", "finding_id": "F1", "machine_id": "COMP-1", "savings": [
    {"label": "Cost saved (per week)", "value": 111.08, "unit": "EUR", "call_id": "T1"},
    {"label": "Cost saved (per year)", "value": 5776.16, "unit": "EUR", "call_id": "T1"},
    {"label": "Energy saved (per year)", "value": 37564.8, "unit": "kWh", "call_id": "T1"}]}
PRESS = {"action_id": "A2", "finding_id": "F2", "machine_id": "PRESS-1", "savings": [
    {"label": "Stop minutes recovered (per year)", "value": 21902.4, "unit": "min", "call_id": "T2"},
    {"label": "Scrap rate this week", "value": 7.55, "unit": "%", "call_id": "T3"}]}


def test_weekly_and_yearly_savings_are_kept_apart():
    s = report.split_savings(LEAK)
    assert s["per_week"] == {"EUR": 111.08}
    assert s["per_year"] == {"EUR": 5776.16, "kWh": 37564.8}


def test_minutes_also_in_hours_and_rates_not_summed():
    s = report.split_savings(PRESS)
    assert s["per_year"]["hours"] == 365.0
    assert s["other_figures"] == ["Scrap rate this week: 7.55 %"]


def test_totals_add_only_yearly_values_of_the_same_unit():
    t = report.totals([LEAK, PRESS])
    assert t["per_year"] == {"EUR": 5776.16, "kWh": 37564.8, "min": 21902.4, "hours": 365.0}
    assert t["per_week"] == {"EUR": 111.08}


def test_totals_line_is_written_in_code():
    t = report.totals([LEAK, PRESS])["per_year"]
    assert report.totals_line(t) == ("Approved actions save 5,776.16 EUR and 37,564.8 kWh per year, "
                                     "and recover 365 hours of production time.")
    assert "no calculated" in report.totals_line({})
    assert report.totals_line({"min": 21902.4, "hours": 365.0}) ==         "Approved actions recover 365 hours of production time per year."


def test_findings_with_misnamed_figures_are_salvaged():
    from green_lean.agents.schemas import AnalystReport
    raw = {"machines_checked": ["CNC-1"], "findings": [
        {"category": "quality", "machine_id": "CNC-1", "title": "t", "description": "d",
         "key_figures": [{"call_id": "T10", "label": "Weekly scrap rate", "value": "7.55%"}]},
        {"category": "energy_waste", "machine_id": "CNC-2", "title": "t", "observation": "o",
         "energy_cost_details": {"call_id": "T5", "co2_kg": "null", "cost_eur": 17.29, "kwh": 131.9}}]}
    f1, f2 = AnalystReport.model_validate(raw).findings
    assert f1.category == "quality_loss" and f1.observation == "d"
    assert (f1.figures[0].value, f1.figures[0].unit, f1.figures[0].call_id) == (7.55, "%", "T10")
    assert {(f.value, f.unit) for f in f2.figures} == {(17.29, "EUR"), (131.9, "kWh")}


def test_other_slips_seen_in_live_runs_are_salvaged():
    from green_lean.agents.schemas import AnalystReport
    raw = {"machines_checked": ["CNC-1"], "findings": [
        {"category": "Quality", "machine_id": "CNC-1", "description": "Scrap rises during the week.",
         "key_figures": [{"call_id": "T9", "value": "2026-11-25 Wed: 6.37% scrap_rate_pct"}]},
        {"category": "energy_waste", "machine": "CNC-2", "details": "Idles at night.", "title": "Idle",
         "energy_cost": {"cost_eur": 17.29, "kwh": 131.9}}]}
    f1, f2 = AnalystReport.model_validate(raw).findings
    assert f1.category == "quality_loss" and f1.title == "Scrap rises during the week"
    assert (f1.figures[0].value, f1.figures[0].unit, f1.figures[0].label) == (6.37, "%", "2026-11-25 Wed scrap_rate_pct")
    assert f2.machine_id == "CNC-2" and f2.observation == "Idles at night."
    assert {(f.value, f.call_id) for f in f2.figures} == {(17.29, ""), (131.9, "")}


def test_figures_keyed_by_unit_are_salvaged():
    # Seen live: the energy analyst kept sending figures as {unit: value} and its report was lost.
    from green_lean.agents.schemas import AnalystReport
    raw = {"machines_checked": ["CNC-2"], "findings": [
        {"category": "energy_waste", "machine": "CNC-2", "details": "Idles at night.",
         "figures": {"cost_eur": 17.29, "kwh": 131.9, "co2_kg": None}},
        {"category": "energy_waste", "machine": "OVEN-1", "details": "Batch at peak price.",
         "figures": [{"call_id": "T31", "kwh": 351.4}, {"call_id": "T31", "value": 38.55, "unit": "EUR"}]}]}
    f1, f2 = AnalystReport.model_validate(raw).findings
    assert {(f.value, f.unit) for f in f1.figures} == {(17.29, "EUR"), (131.9, "kWh")}
    assert [(f.value, f.unit, f.call_id) for f in f2.figures] == [(351.4, "kWh", "T31"), (38.55, "EUR", "T31")]


def test_manager_comments_on_approved_actions_are_kept():
    md = "# R\n\n## Approved actions\n| t |\n\n## Not approved\n* None\n"
    out = report.add_manager_comments(md, [{"machine_id": "COMP-1", "manager_comment": "Do it this week"},
                                           {"machine_id": "CNC-2", "manager_comment": "approved"}])
    assert "* Action 1, COMP-1: Do it this week" in out and "CNC-2" not in out
    assert out.index("Manager's comments") < out.index("## Not approved")
    assert report.add_manager_comments(md, []) == md


def test_saving_text_is_ready_to_copy():
    assert report.saving_text({"EUR": 2106.0, "kWh": 19219.2, "min": 21902.4, "hours": 365.0}) ==         "2,106 EUR, 19,219.2 kWh, 365 hours"
    assert report.saving_text({}) == "-"


def test_a_finding_without_figures_is_sent_back():
    # Seen live: findings with no figures were accepted and then dropped by triage as weak evidence.
    import pytest
    from pydantic import ValidationError
    from green_lean.agents.schemas import AnalystReport
    with pytest.raises(ValidationError, match="at least 1"):
        AnalystReport.model_validate({"machines_checked": ["CNC-2"], "findings": [
            {"category": "energy_waste", "machine": "CNC-2", "details": "Idles at night.", "title": "Idle"}]})
    assert AnalystReport.model_validate({"machines_checked": ["CNC-2"], "findings": []}).findings == []
