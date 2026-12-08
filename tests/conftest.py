from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

# Tests never call a model; dummy settings let modules that read them import.
os.environ.setdefault("LEHMUS_BASE_URL", "http://localhost:9/v1")
os.environ.setdefault("LEHMUS_API_KEY", "test-key")

from green_lean.data.simulator import write_scenario  # noqa: E402


@pytest.fixture(scope="session")
def scenario_dirs(tmp_path_factory) -> dict[str, Path]:
    root = tmp_path_factory.mktemp("scenarios")
    return {name: write_scenario(name, seed=7, out_root=root) for name in ("full", "clean", "injection")}


@pytest.fixture
def ctx_for():
    counter = {"n": 0}

    def make(dataset: Path) -> SimpleNamespace:
        counter["n"] += 1
        return SimpleNamespace(state={"dataset_dir": str(dataset), "analysis_id": f"test-{id(counter)}-{counter['n']}"},
                               agent_name="test")
    return make
