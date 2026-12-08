"""The seven agents of Green Lean Copilot (plus the single-agent baseline)."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from google.adk import Agent
from google.adk.models._capabilities import LlmCapabilities
from google.adk.models.lite_llm import LiteLlm
from google.genai import types

from green_lean.agents import prompts
from green_lean.agents.schemas import ActionPlan, AnalystReport, ReviewVerdict, RootCause, TriageDecision
from green_lean.config import litellm_settings, model_for, temperature_for
from green_lean.tools import energy as E
from green_lean.tools import investigation as I
from green_lean.tools import planning as L
from green_lean.tools import production as P

# Upper bound of tool calls per agent run (one run = one node execution).
TOOL_CALL_LIMITS = {
    "production_analyst": 15, "energy_analyst": 12, "root_cause_investigator": 8,
    "improvement_planner": 12, "reviewer": 6, "baseline": 40,
}
_tool_calls: dict[tuple, int] = defaultdict(int)


def limit_tool_calls(tool: Any, args: dict, tool_context: Any) -> dict | None:
    """before_tool_callback: stop an agent that keeps calling tools."""
    if getattr(tool, "name", "") == "set_model_response":  # submitting the answer is always allowed
        return None
    agent = tool_context.agent_name
    key =(tool_context.state.get("analysis_id"), agent, tool_context.node_path, tool_context.run_id)
    _tool_calls[key] += 1
    if _tool_calls[key] > TOOL_CALL_LIMITS.get(agent, 10):
        return {"error": "Tool call limit reached. Give your final answer now with the evidence you have."}
    return None


class ToolsFirstLiteLlm(LiteLlm):
    """LiteLlm that never sends a JSON response format together with tools.

    For OpenAI-compatible providers ADK would send both at once, and open models
    then answer in JSON straight away without calling a single tool. Declaring the
    capability off makes ADK add its ``set_model_response`` tool instead: the agent
    uses its tools first and submits the structured answer as its last step.
    """

    @property
    def capabilities(self) -> LlmCapabilities:
        return LlmCapabilities(**super().capabilities.model_dump() | {"output_schema_and_tools": False})


def _model(agent: str) -> LiteLlm:
    return ToolsFirstLiteLlm(**litellm_settings(model_for(agent)), num_retries=2, timeout=180)


def _agent(name: str, instruction: str, tools: list, output_schema: Any = None, temperature: float = 0.2) -> Agent:
    return Agent(
        name=name,
        model=_model(name),
        instruction=instruction,
        tools=tools,
        output_schema=output_schema,
        include_contents="none",  # each agent sees only its own input, not the whole session
        generate_content_config=types.GenerateContentConfig(temperature=temperature_for(model_for(name), temperature)),
        before_tool_callback=limit_tool_calls,
    )


PRODUCTION_TOOLS = [P.list_machines, P.compute_oee, P.compute_oee_by_day, P.get_stop_events, P.get_scrap_summary]
ENERGY_TOOLS = [P.list_machines, L.shift_batch_savings, E.get_energy_overview, E.find_off_hours_load, E.get_energy_profile, E.get_price_profile,
                E.get_co2_factors, E.compute_energy_cost]
INVESTIGATION_TOOLS = [P.compute_oee_by_day, P.get_stop_events, P.get_scrap_summary, I.query_timeseries,
                       I.get_maintenance_log, I.get_batch_log, I.get_operator_notes, I.compare_before_after,
                       E.get_energy_profile]
PLANNING_TOOLS = [L.savings_from_load_reduction, L.savings_from_switching_off, L.shift_batch_savings, L.annualise]


def build_agents(max_issues: int = 5) -> dict[str, Agent]:
    return {
        "production_analyst": _agent("production_analyst", prompts.PRODUCTION_ANALYST, PRODUCTION_TOOLS,
                                     AnalystReport),
        "energy_analyst": _agent("energy_analyst", prompts.ENERGY_ANALYST, ENERGY_TOOLS, AnalystReport),
        "triage_lead": _agent("triage_lead", prompts.TRIAGE_LEAD.replace("MAX_ISSUES", str(max_issues)), [],
                              TriageDecision),
        "root_cause_investigator": _agent("root_cause_investigator", prompts.ROOT_CAUSE_INVESTIGATOR,
                                          INVESTIGATION_TOOLS, RootCause),
        "improvement_planner": _agent("improvement_planner", prompts.IMPROVEMENT_PLANNER, PLANNING_TOOLS,
                                      ActionPlan, temperature=0.3),
        "reviewer": _agent("reviewer", prompts.REVIEWER, PLANNING_TOOLS, ReviewVerdict, temperature=0.0),
        "report_writer": _agent("report_writer", prompts.REPORT_WRITER, [], None, temperature=0.3),
    }
