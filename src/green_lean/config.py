"""Central configuration: paths, time zone and model settings.

Secrets and endpoints come from the environment (.env); nothing secret is in code.
"""
from __future__ import annotations

import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
CACHE_DIR = DATA_DIR / "cache"
RUNS_DIR = ROOT / "runs"
TZ = ZoneInfo("Europe/Helsinki")

load_dotenv(ROOT / ".env")

# Lehmus AI model IDs (University of Oulu). Friendly name -> API model ID.
LEHMUS_MODELS = {
    "gemma4-26b-moe": "wnofibsjlomanbprgbdp",
    "gemma4-31b": "jwwqblcgkizlhxjjbkcp",
    "gpt-oss-120b": "azsydsttjnlbfjbgqnwd",
    "qwen3.6-35b": "ctraxdkjuwfrlivzrhgt",
    "qwen3.8-27b": "Qwen3.8-27B",
    "qwen3.8-flash": "Qwen3.8-Flash-Next-NVFP4",
}

# Which model each agent uses. Override any entry with an environment variable,
# e.g. MODEL_REVIEWER=qwen3.8-flash. Values are friendly names from LEHMUS_MODELS
# or any full LiteLLM model string (e.g. "ollama_chat/qwen3:8b").
AGENT_MODELS = {
    "production_analyst": "gemma4-26b-moe",
    "energy_analyst": "gemma4-26b-moe",
    "triage_lead": "qwen3.8-27b",
    "root_cause_investigator": "qwen3.8-27b",
    "improvement_planner": "qwen3.8-27b",
    "reviewer": "qwen3.8-27b",
    "report_writer": "gemma4-26b-moe",
    "baseline": "qwen3.8-27b",
}


# Lowest temperature for "thinking" models. Qwen advises against greedy decoding (temperature 0)
# in thinking mode, because the model can repeat itself until the call times out. Only the
# fallback model is listed, so the evaluated setup (Qwen 3.8) keeps its temperatures.
MIN_TEMPERATURE = {"qwen3.6-35b": 0.6}


def temperature_for(model_name: str, wanted: float) -> float:
    return max(wanted, MIN_TEMPERATURE.get(model_name, wanted))


def model_for(agent: str) -> str:
    return os.environ.get(f"MODEL_{agent.upper()}", AGENT_MODELS[agent])


def litellm_settings(model_name: str) -> dict:
    """Arguments for google.adk.models.lite_llm.LiteLlm for a friendly or full model name."""
    if model_name in LEHMUS_MODELS:
        return {
            "model": f"openai/{LEHMUS_MODELS[model_name]}",
            "api_base": os.environ["LEHMUS_BASE_URL"],
            "api_key": os.environ["LEHMUS_API_KEY"],
        }
    return {"model": model_name}  # provider reads its own key from the environment
