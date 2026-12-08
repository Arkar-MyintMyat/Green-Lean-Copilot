from green_lean import guardrails
from green_lean.tools.dataset import Ledger


def ledger_with(result: dict) -> Ledger:
    ledger = Ledger()
    ledger.record("test", "savings_from_load_reduction", {}, result)
    return ledger


LEDGER_RESULT = {"per_week": {"kwh": 672.0, "cost_eur": 103.33}, "per_year": {"kwh": 34944.0, "cost_eur": 5373.16}}


def plan(*figures, text="Repair the leak."):
    return {"summary": "ok", "actions": [{"action_id": "A1", "action": text, "addresses_root_cause": "leak",
                                          "kpi_to_monitor": "kWh", "savings": list(figures)}]}


def fig(value, call_id="T1", label="energy per week", unit="kWh"):
    return {"label": label, "value": value, "unit": unit, "call_id": call_id}


def test_backed_figures_pass():
    report = guardrails.validate_plan(plan(fig(672.0), fig(5373.16, unit="EUR")), ledger_with(LEDGER_RESULT), False)
    assert report["passed"], report


def test_rounding_within_tolerance_passes():
    assert guardrails.validate_plan(plan(fig(5373.2, unit="EUR")), ledger_with(LEDGER_RESULT), False)["passed"]


def test_invented_number_fails():
    report = guardrails.validate_plan(plan(fig(700.0)), ledger_with(LEDGER_RESULT), False)
    assert not report["passed"] and "does not appear" in report["problems"][0]


def test_unknown_call_id_fails():
    report = guardrails.validate_plan(plan(fig(672.0, call_id="T99")), ledger_with(LEDGER_RESULT), False)
    assert not report["passed"] and "does not exist" in report["problems"][0]


def test_action_without_savings_fails():
    assert not guardrails.validate_plan(plan(), ledger_with(LEDGER_RESULT), False)["passed"]


def test_greenwashing_claim_is_blocked():
    report = guardrails.validate_plan(plan(fig(672.0), text="This makes the factory carbon neutral."),
                                      ledger_with(LEDGER_RESULT), True)
    assert not report["passed"] and "carbon neutral" in report["problems"][0]


def test_co2_figure_without_co2_data_is_blocked():
    ledger = ledger_with({**LEDGER_RESULT, "co2": 12.5})
    report = guardrails.validate_plan(plan(fig(12.5, label="CO2 per week", unit="kg CO2")), ledger, False)
    assert not report["passed"]


def test_report_text_check():
    assert guardrails.check_report_text("We are now net zero!")
    assert not guardrails.check_report_text("Energy use falls by 672 kWh per week.")


def test_missing_call_id_is_restored_only_for_values_found_in_a_tool_result():
    ledger = ledger_with(LEDGER_RESULT)
    assert guardrails.find_call_for(103.33, ledger) == "T1"
    assert guardrails.find_call_for(999.0, ledger) == ""
    assert guardrails.find_call_for("not a number", ledger) == ""


def test_label_and_unit_come_from_the_tool_result_key():
    assert guardrails.describe_value(103.33, {"per_week": {"kwh": 672.0, "cost_eur": 103.33}}) == ("per week cost eur", "EUR")
    assert guardrails.describe_value(5.0, {"a": 1}) is None
