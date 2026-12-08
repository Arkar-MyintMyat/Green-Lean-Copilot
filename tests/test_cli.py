"""Model fallback (command line and web demo), with fake timings instead of network calls."""
from __future__ import annotations

import asyncio

from green_lean import models as cli
from green_lean.config import model_for


def fake_timings(monkeypatch, timings: dict):
    async def time_model(name, timeout=20.0):
        return timings[name]
    monkeypatch.setattr(cli, "time_model", time_model)
    for agent in cli.AGENT_MODELS:
        monkeypatch.delenv(f"MODEL_{agent.upper()}", raising=False)


def test_overloaded_model_is_replaced_for_its_agents(monkeypatch):
    fake_timings(monkeypatch, {"gemma4-26b-moe": 0.6, "qwen3.8-27b": 52.0, "qwen3.6-35b": 1.7})
    asyncio.run(cli.choose_models())
    assert model_for("reviewer") == "qwen3.6-35b"
    assert model_for("root_cause_investigator") == "qwen3.6-35b"
    assert model_for("production_analyst") == "gemma4-26b-moe"


def test_no_reply_counts_as_overloaded(monkeypatch):
    fake_timings(monkeypatch, {"gemma4-26b-moe": 0.6, "qwen3.8-27b": None, "qwen3.6-35b": 1.7})
    asyncio.run(cli.choose_models())
    assert model_for("triage_lead") == "qwen3.6-35b"


def test_fast_models_are_kept(monkeypatch):
    fake_timings(monkeypatch, {"gemma4-26b-moe": 0.6, "qwen3.8-27b": 2.0, "qwen3.6-35b": 1.7})
    asyncio.run(cli.choose_models())
    assert model_for("reviewer") == "qwen3.8-27b"


def test_slow_fallback_keeps_the_evaluated_model(monkeypatch):
    fake_timings(monkeypatch, {"gemma4-26b-moe": 0.6, "qwen3.8-27b": 52.0, "qwen3.6-35b": None})
    asyncio.run(cli.choose_models())
    assert model_for("reviewer") == "qwen3.8-27b"



def test_fallback_is_undone_when_the_model_recovers(monkeypatch):
    """The web server stays up between runs: a recovered model must be used again."""
    fake_timings(monkeypatch, {"gemma4-26b-moe": 0.6, "qwen3.8-27b": 52.0, "qwen3.6-35b": 1.7})
    asyncio.run(cli.choose_models(log=lambda _l: None))
    assert model_for("reviewer") == "qwen3.6-35b"
    fake_timings(monkeypatch, {"gemma4-26b-moe": 0.6, "qwen3.8-27b": 2.0, "qwen3.6-35b": 1.7})
    asyncio.run(cli.choose_models(log=lambda _l: None))
    assert model_for("reviewer") == "qwen3.8-27b"


def test_fallback_model_gets_a_safe_temperature(monkeypatch):
    """The Reviewer runs at 0.0; on the thinking fallback model it must run at 0.6 or more."""
    from green_lean.agents.definitions import build_agents
    fake_timings(monkeypatch, {"gemma4-26b-moe": 0.6, "qwen3.8-27b": 52.0, "qwen3.6-35b": 1.7})
    asyncio.run(cli.choose_models(log=lambda _l: None))
    agents = build_agents()
    assert agents["reviewer"].generate_content_config.temperature == 0.6
    assert agents["improvement_planner"].generate_content_config.temperature == 0.6
    assert agents["production_analyst"].generate_content_config.temperature == 0.2  # Gemma unchanged


def test_evaluated_models_keep_their_temperatures(monkeypatch):
    from green_lean.agents.definitions import build_agents
    fake_timings(monkeypatch, {"gemma4-26b-moe": 0.6, "qwen3.8-27b": 2.0, "qwen3.6-35b": 1.7})
    asyncio.run(cli.choose_models(log=lambda _l: None))
    agents = build_agents()
    assert agents["reviewer"].generate_content_config.temperature == 0.0
    assert agents["improvement_planner"].generate_content_config.temperature == 0.3
