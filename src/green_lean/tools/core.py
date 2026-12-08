"""Decorator that turns a dataset function into an ADK tool with a ledger entry."""
from __future__ import annotations

import functools
import inspect
from typing import Any, Callable

from green_lean.tools.dataset import Dataset, ToolInputError, context_parts


def ledger_tool(fn: Callable[..., dict]) -> Callable[..., dict]:
    """Wrap ``fn(ds, **params)`` as ``tool(**params, tool_context)``.

    The wrapper loads the run's dataset, records the result in the run ledger
    and adds its ``call_id`` so that agents can cite it. Bad arguments come back
    as ``{"error": ...}`` for the model to correct instead of raising.
    """
    sig = inspect.signature(fn)
    params = [p for name, p in sig.parameters.items() if name != "ds"]
    params.append(inspect.Parameter("tool_context", inspect.Parameter.KEYWORD_ONLY))

    @functools.wraps(fn)
    def wrapper(*args: Any, tool_context: Any, **kwargs: Any) -> dict:
        bound = inspect.Signature(params[:-1]).bind(*args, **kwargs)
        bound.apply_defaults()
        ds, ledger, agent = context_parts(tool_context)
        try:
            result = fn(ds, **bound.arguments)
        except ToolInputError as exc:
            return {"error": str(exc)}
        call_id = ledger.record(agent, fn.__name__, dict(bound.arguments), result)
        return {"call_id": call_id, **result}

    wrapper.__signature__ = sig.replace(parameters=params, return_annotation=dict)  # type: ignore[attr-defined]
    del wrapper.__wrapped__  # ADK must see the tool signature, not the inner one
    return wrapper


def r(x: float | None, digits: int = 1) -> float | None:
    return None if x is None else round(float(x), digits)


__all__ = ["Dataset", "ToolInputError", "ledger_tool", "r"]
