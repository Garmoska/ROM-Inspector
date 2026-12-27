from __future__ import annotations
import copy
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PHASE9 = REPO_ROOT / "output/semantic-model-v2/phase-9"
VERTICAL = PHASE9 / "vertical_slice"
IR_PATH = VERTICAL / "game_ir.json"
SCENARIO_PATH = VERTICAL / "scenario.json"
REFERENCE_DIR = PHASE9 / "verification" / "reference"
REPEAT_DIR = PHASE9 / "verification" / "reference-repeat"
VERIFY = PHASE9 / "verification"
PHASE8_IR_PATH = REPO_ROOT / "output/semantic-model-v2/phase-8/vertical_slice/game_ir.json"
PHASE8_SCENARIO_PATH = REPO_ROOT / "output/semantic-model-v2/phase-8/vertical_slice/scenario.json"

for p in (REPO_ROOT / "src", REPO_ROOT / "tools" / "game_ir"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture(scope="session")
def phase9_dir() -> Path:
    return PHASE9


@pytest.fixture(scope="session")
def vertical_dir() -> Path:
    return VERTICAL


@pytest.fixture(scope="session")
def game_ir_path() -> Path:
    return IR_PATH


@pytest.fixture(scope="session")
def scenario_path() -> Path:
    return SCENARIO_PATH


@pytest.fixture(scope="session")
def reference_dir() -> Path:
    return REFERENCE_DIR


@pytest.fixture(scope="session")
def ir_doc():
    from game_ir.loader import load_game_ir
    return load_game_ir(IR_PATH)


@pytest.fixture(scope="session")
def resources(ir_doc):
    from game_ir.systems.resources import ResourceManager
    return ResourceManager(ir_doc.data, IR_PATH.parent)


@pytest.fixture(scope="session")
def scenario():
    return json.loads(SCENARIO_PATH.read_text(encoding="utf-8"))


def mutated_ir(ir_doc, mutate):
    data = copy.deepcopy(ir_doc.data)
    mutate(data)
    return data
