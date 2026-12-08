"""Choose the models for one run: time each one, and replace an overloaded evaluated model.

Lehmus AI is a shared server. At busy times one model can take a minute even for a one-word
reply, which turns a 5-minute analysis into half an hour. Used by the command line and the
live web demo before every run.
"""
from __future__ import annotations

import asyncio
import os
import time
from typing import Callable

from green_lean.config import AGENT_MODELS, litellm_settings, model_for

# Evaluated model -> replacement used when the evaluated one is overloaded.
FALLBACK_MODELS = {"qwen3.8-27b": "qwen3.6-35b"}
SLOW_SECONDS = 15.0  # a one-word reply slower than this means the model is queued
_set_by_fallback: set[str] = set()  # environment variables written by the last choose_models call


async def time_model(name: str, timeout: float = 20.0) -> float | None:
    """Seconds for a one-word reply, or None if the model failed or took longer than timeout."""
    import litellm
    start = time.time()
    try:
        await asyncio.wait_for(litellm.acompletion(
            messages=[{"role": "user", "content": "Reply with OK."}], max_tokens=5, **litellm_settings(name)),
            timeout)
    except Exception:
        return None
    return time.time() - start


async def choose_models(log: Callable[[str], None] = print, fallback: bool = True) -> None:
    """Time each model the agents use; with fallback, swap an overloaded evaluated model.

    A long-running process (the web server) calls this before every run, so a fallback chosen
    for an earlier run is undone first and the evaluated model is used again once it is fast.
    """
    for key in _set_by_fallback:
        os.environ.pop(key, None)
    _set_by_fallback.clear()
    if not fallback:
        return
    used = {model_for(a) for a in AGENT_MODELS if a != "baseline"}
    log("Checking model response times on the server ...")
    timings = dict(zip(used, await asyncio.gather(*(time_model(m) for m in used))))
    for name, sec in sorted(timings.items()):
        log(f"  {name}: {'no reply within 20 s' if sec is None else f'{sec:.1f} s'}")
    for slow, replacement in FALLBACK_MODELS.items():
        if slow not in timings or (timings[slow] is not None and timings[slow] < SLOW_SECONDS):
            continue
        fast = await time_model(replacement)
        if fast is None or fast >= SLOW_SECONDS:
            log(f"  {slow} is slow and {replacement} is not faster, so the run keeps {slow} and will take longer.")
            continue
        agents = [a for a in AGENT_MODELS if a != "baseline" and model_for(a) == slow]
        for a in agents:
            os.environ[f"MODEL_{a.upper()}"] = replacement
            _set_by_fallback.add(f"MODEL_{a.upper()}")
        log(f"  {slow} is overloaded right now, so {', '.join(agents)} use {replacement} "
            f"({fast:.1f} s) for this run.")
