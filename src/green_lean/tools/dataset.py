"""Access to one factory dataset, plus the per-run ledger of tool results.

Tools receive an ADK ``ToolContext``; they read ``state["dataset_dir"]`` and
``state["analysis_id"]`` from it. Any object with a ``state`` mapping works, which
keeps the tools easy to unit-test without ADK.
"""
from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from green_lean.config import TZ


@dataclass
class Dataset:
    root: Path
    factory: dict
    ts: pd.DataFrame
    stops: pd.DataFrame
    maintenance: pd.DataFrame
    batches: pd.DataFrame
    notes: pd.DataFrame

    @property
    def machines(self) -> dict[str, dict]:
        return self.factory["machines"]

    @property
    def start(self) -> datetime:
        return datetime.fromisoformat(self.factory["period_start"])

    @property
    def end(self) -> datetime:
        return self.start + timedelta(days=self.factory["days"])

    def machine(self, machine_id: str) -> dict:
        key = machine_id.strip().upper()
        if key not in self.machines:
            raise ToolInputError(f"Unknown machine '{machine_id}'. Known machines: {', '.join(self.machines)}")
        return {"id": key, **self.machines[key]}

    def rows(self, machine_id: str, start: datetime | None = None, end: datetime | None = None) -> pd.DataFrame:
        df = self.ts[self.ts.machine_id == self.machine(machine_id)["id"]]
        if start is not None:
            df = df[df.timestamp >= start]
        if end is not None:
            df = df[df.timestamp < end]
        return df


class ToolInputError(ValueError):
    """Raised for bad tool arguments; tools turn it into an error message for the model."""


@lru_cache(maxsize=16)
def load_dataset(path: str) -> Dataset:
    root = Path(path)
    if not (root / "timeseries.csv").exists():
        raise FileNotFoundError(f"No dataset in {root}")

    def read(name: str, time_cols: tuple[str, ...]) -> pd.DataFrame:
        df = pd.read_csv(root / f"{name}.csv", keep_default_na=False)
        for col in time_cols:
            if col in df:
                df[col] = pd.to_datetime(df[col], utc=True, format="ISO8601").dt.tz_convert(TZ)
        return df

    ts = read("timeseries", ("timestamp",))
    return Dataset(
        root=root,
        factory=json.loads((root / "factory.json").read_text()),
        ts=ts,
        stops=read("stop_events", ("start", "end")),
        maintenance=read("maintenance_log", ("timestamp",)),
        batches=read("batch_log", ("start", "end")),
        notes=read("operator_notes", ("timestamp",)),
    )


def parse_time(value: str | None, ds: Dataset, default: datetime | None = None) -> datetime | None:
    """Parse a local wall-clock time. Accepts 'YYYY-MM-DD', 'YYYY-MM-DDTHH:MM' and
    ignores any UTC offset or 'Z' the model may add: factory times are always local."""
    if value in (None, ""):
        return default
    text = str(value).strip().replace(" ", "T")
    for suffix in ("Z", "+00:00", "+02:00", "+03:00"):
        if text.endswith(suffix):
            text = text[: -len(suffix)]
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ToolInputError(f"Cannot read time '{value}'. Use local time like 2026-11-25T08:00.") from exc
    return dt.replace(tzinfo=TZ) if dt.tzinfo is None else dt.astimezone(TZ)


def in_shift(ts: pd.Series) -> pd.Series:
    return (ts.dt.day_of_week < 5) & (ts.dt.hour >= 6) & (ts.dt.hour < 22)


# ---------------------------------------------------------------- ledger


@dataclass
class Ledger:
    """Every tool result of one run, keyed by call ID (T1, T2, ...).

    Kept in process memory rather than in session state so that agents running
    in parallel never write to the same mutable state object.
    """
    entries: dict[str, dict] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def record(self, agent: str, tool: str, args: dict, result: dict) -> str:
        with self._lock:
            call_id = f"T{len(self.entries) + 1}"
            self.entries[call_id] = {"agent": agent, "tool": tool, "args": args, "result": result}
        return call_id


_LEDGERS: dict[str, Ledger] = {}


def ledger_for(analysis_id: str) -> Ledger:
    return _LEDGERS.setdefault(analysis_id, Ledger())


def context_parts(tool_context: Any) -> tuple[Dataset, Ledger, str]:
    state = tool_context.state
    ds = load_dataset(str(state["dataset_dir"]))
    agent = getattr(tool_context, "agent_name", None) or "unknown"
    return ds, ledger_for(str(state["analysis_id"])), agent
