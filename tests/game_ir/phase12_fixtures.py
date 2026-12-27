from __future__ import annotations
import json, sys
from pathlib import Path
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
P12 = REPO_ROOT / "output/semantic-model-v2/phase-12"
VERTICAL = P12 / "vertical_slice"
SCEN_DIR = P12 / "scenarios"
VERIFY_DIR = P12 / "verification"
EVIDENCE_DIR = P12 / "evidence"
QG_DIR = P12 / "quality-gates"
PHASE11 = REPO_ROOT / "output/semantic-model-v2/phase-11"
PHASE10 = REPO_ROOT / "output/semantic-model-v2/phase-10"
PHASE9 = REPO_ROOT / "output/semantic-model-v2/phase-9"
PHASE8 = REPO_ROOT / "output/semantic-model-v2/phase-8"
ROM_PATH = REPO_ROOT / "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"


def load_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def ir_doc():
    from game_ir.loader import load_game_ir
    return load_game_ir(VERTICAL / "game_ir.json")


def _replay(scenario_path):
    from game_ir.loader import load_game_ir, load_scenario, scenario_actions_by_tick
    from game_ir.runtime.engine import Engine
    from game_ir.systems.resources import ResourceManager
    ir = load_game_ir(VERTICAL / "game_ir.json").data
    resources = ResourceManager(ir, VERTICAL)
    engine = Engine(ir, resources)
    scenario = load_scenario(scenario_path)
    actions = scenario_actions_by_tick(scenario)
    snaps = [dict(engine.vars)]
    for t in range(1, int(scenario["ticks"]) + 1):
        engine.step(actions[t]); snaps.append(dict(engine.vars))
    return {"engine": engine, "snapshots": snaps, "events": engine.events, "scenario": scenario}


@pytest.fixture(scope="session")
def replay_a():
    return _replay(SCEN_DIR / "scenario_a_integrated.json")


@pytest.fixture(scope="session")
def replay_b():
    return _replay(SCEN_DIR / "scenario_b_room0f_lift.json")
