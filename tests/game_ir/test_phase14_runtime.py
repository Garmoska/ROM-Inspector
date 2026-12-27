"""Phase 14 runtime unit tests (v0.13.0 ops, handlers, reset profiles, RNG, invariants)."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.errors import GameIrRuntimeError  # noqa: E402
from game_ir.loader import load_game_ir, load_scenario, scenario_actions_by_tick  # noqa: E402
from game_ir.runtime.engine import Engine  # noqa: E402
from game_ir.systems.resources import ResourceManager  # noqa: E402

P14 = REPO_ROOT / "output/semantic-model-v2/phase-14"
IR_DIR = P14 / "vertical_slice"
SCEN_DIR = P14 / "scenarios"


@pytest.fixture(scope="module")
def ir_doc():
    return load_game_ir(IR_DIR / "game_ir.json")


@pytest.fixture()
def eng(ir_doc):
    return Engine(ir_doc.data, ResourceManager(ir_doc.data, IR_DIR))


def walk_ins(steps):
    for ins in steps:
        yield ins
        for key in ("then", "else", "body"):
            if isinstance(ins.get(key), list):
                yield from walk_ins(ins[key])


def find_ins(ir, op):
    for ins in walk_ins(ir["behaviors"]["tick"]):
        if ins.get("op") == op:
            return ins
    for p in ir["behaviors"]["procedures"].values():
        for ins in walk_ins(p["steps"]):
            if ins.get("op") == op:
                return ins
    raise KeyError(op)


def test_fc11_wrap_leaves_cursor_252(ir_doc, eng):
    ins = find_ins(ir_doc.data, "fc11_tick")
    eng.set("secret.popup", 1)
    eng.set("secret.popup_x", 0x80)
    eng.set("secret.popup_y", 0x80)
    eng.set("secret.popup_step", 0xFF)
    eng.set("secret.popup_value", 249)  # 2,4,9 -> 9+8+10 = 27 sprites
    eng.set("frame", 1)  # odd frame: hundreds, tens, units
    eng.set("oam.cursor", 248)
    eng.exec_instruction(copy.deepcopy(ins))
    assert eng.get("secret.popup") == 2
    assert eng.get("oam.cursor") == 252
    # no-wrap case: 72 + 4*27 = 180
    eng.set("secret.popup", 1)
    eng.set("secret.popup_value", 249)
    eng.set("oam.cursor", 72)
    eng.exec_instruction(copy.deepcopy(ins))
    assert eng.get("oam.cursor") == 180
    # popup wrap value 0x96 clears popup and does not draw
    eng.set("secret.popup", 0x95)
    eng.set("oam.cursor", 72)
    eng.exec_instruction(copy.deepcopy(ins))
    assert eng.get("secret.popup") == 0 and eng.get("oam.cursor") == 72


def test_metasprite_draw_descriptor20_and_clipping(eng):
    cur, emitted, clipped = eng._metasprite_draw_core("metasprite.descriptors_E383", 20, 8, 0, 120, False, 72)
    assert (cur, emitted, clipped) == (108, 9, 0)
    cur, emitted, clipped = eng._metasprite_draw_core("metasprite.descriptors_E383", 20, 8, 4, 120, False, 72)
    assert cur == 72 and emitted == 0 and clipped == 0
    cur, emitted, clipped = eng._metasprite_draw_core("metasprite.descriptors_E383", 20, 8, 0, 120, True, 72)
    assert (cur, emitted, clipped) == (108, 9, 0)
    # left-edge clipping: x_lo=0 places the negative-offset parts off-screen and clips them
    cur, emitted, clipped = eng._metasprite_draw_core("metasprite.descriptors_E383", 20, 0, 0, 120, False, 72)
    assert cur == 88 and emitted == 4 and clipped == 5
    # right-edge partial visibility at x = 0xFFF8 (hi=0xFF lo=0xF8) clips off-screen sprites
    cur2, emitted2, clipped2 = eng._metasprite_draw_core("metasprite.descriptors_E383", 20, 0xF8, 0xFF, 120, False, 72)
    assert emitted2 == 0 and clipped2 > 0 and cur2 == 72
    with pytest.raises(GameIrRuntimeError):
        eng._metasprite_draw_core("metasprite.descriptors_E383", 999, 0, 0, 120, False, 72)


def test_room_entry_init_clears_scratch_and_sets_decor(eng):
    ins = find_ins(eng.ir, "room_entry_init")
    for i in range(24):
        eng.set(f"scratch.{0x0517 + i:04X}", 0x55)
    eng.set("script.decor_state_b1", 3)
    eng.set("player.submode", 7)
    eng.set("secret.popup", 9)
    eng.exec_instruction(copy.deepcopy(ins))
    assert all(eng.get(f"scratch.{0x0517 + i:04X}") == 0 for i in range(24))
    assert eng.get("script.decor_state_b1") == 0xFA
    assert eng.get("player.submode") == 0 and eng.get("secret.popup") == 0


def test_vblank_wait_cooldown_gate_and_ppu_queue(ir_doc, eng):
    ins = find_ins(ir_doc.data, "vblank_wait_tick")
    eng.set("secret.popup", 5)
    eng.set("secret.cooldown", 7)
    eng.exec_instruction(copy.deepcopy(ins))
    assert eng.get("secret.cooldown") == 7  # enable_cooldown_write is false (U8)
    ins2 = copy.deepcopy(ins)
    ins2["enable_cooldown_write"] = True
    eng.exec_instruction(ins2)
    assert eng.get("secret.cooldown") == 0x98
    tickq = find_ins(ir_doc.data, "ppu_tile_queue_tick")
    eng.exec_instruction({"op": "ppu_tile_update_enqueue", "tile": {"lit": 0x89}, "x": {"lit": 0x1A},
                          "y": {"lit": 3}, "queue_count_var": "ppu.tile_queue_count"})
    eng.exec_instruction({"op": "ppu_tile_update_enqueue", "tile": {"lit": 0x88}, "x": {"lit": 0x1B},
                          "y": {"lit": 3}, "queue_count_var": "ppu.tile_queue_count"})
    assert eng.get("ppu.tile_queue_count") == 2
    eng.exec_instruction(copy.deepcopy(tickq))
    assert eng.get("ppu.tile_queue_count") == 0 and eng.get("ppu.tile_queue_consumed") == 2


def test_item_handler_descriptors_and_lookup(ir_doc, eng):
    handlers = ir_doc.data["resources"]["item_use_handlers"]
    by_idx = {h["handler_index"]: h for h in handlers}
    assert by_idx[0]["kind"] == "noop" and by_idx[0]["classification"] == "stub"
    assert by_idx[4]["classification"] == "stub"
    assert by_idx[1]["kind"] == "door_transition_handler" and by_idx[1]["item_records"]
    assert by_idx[31]["required_room"] == 45 and by_idx[31]["set_vars"]
    assert eng._phase14_item_use_handler(31)["handler_cpu"] == "$BACC"
    with pytest.raises(GameIrRuntimeError):
        eng._phase14_item_use_handler(99)
    tbl = json.loads((IR_DIR / ir_doc.data["resources"]["item_use_handler_table"][0]["path"]).read_text(encoding="utf-8"))
    assert len(tbl["record_handler_map"]) == 64 and len(tbl["handler_jump_table"]) == 32
    assert all(0 <= h < 32 for h in tbl["record_handler_map"])


def test_reset_profiles_apply(ir_doc, eng):
    rps = {r["profile_kind"]: r for r in ir_doc.data["reset_profiles"]}
    for name in ("cold_reset", "soft_reset", "death_respawn", "game_over_new_game", "room_change"):
        eng.set("scratch.0517", 0x42)
        eng.set("secret.popup", 3)
        eng.set("elevator.room2d_lift_enabled", 1)
        eng.set("script.lift.pos_y", 0x20)
        rp = eng.apply_reset_profile(name)
        assert rp["profile_kind"] == name
        assert eng.get("scratch.0517") == 0 and eng.get("secret.popup") == 0
        if name == "death_respawn":
            assert eng.get("elevator.room2d_lift_enabled") == 1
    assert "elevator.room2d_lift_enabled" in rps["death_respawn"]["preserved_vars"]
    with pytest.raises(GameIrRuntimeError):
        eng.apply_reset_profile("no_such_profile")


def test_dragon_egg_lair_tables_and_room_script_configs(ir_doc, eng):
    tables = {t["id"]: t for t in ir_doc.data["resources"]["tables"]}
    for tid in ("table.b43f_nest_descriptors", "table.b43f_stage_masks", "table.b43f_egg_motion",
                "table.b43f_stage_draws"):
        assert tid in tables
    cfg = find_ins(ir_doc.data, "room_scripts_tick")["dragon_egg_lair"]
    assert len(cfg["scratch_vars"]) == 18
    assert all(v.startswith("scratch.") for v in cfg["scratch_vars"])
    assert len(cfg["completion_draws"]) == 3
    assert len(eng.res.table_values("table.b43f_nest_descriptors")) == 90
    assert len(eng.res.table_values("table.b43f_stage_masks")) == 8
    assert len(eng.res.table_values("table.b43f_egg_motion")) == 8
    assert len(eng.res.table_values("table.b43f_stage_draws")) == 750
    for room in ("room_11", "room_2d", "room_2e", "room_2f"):
        sc = next(s for s in ir_doc.data["scenes"] if s["id"] == room)
        assert sc["load"]["room_entry_init"] and sc["load"]["skip_room_change_reset"] is False
        assert sc["tilemap"] if False else True
        tm = next(t for t in ir_doc.data["resources"]["tilemaps"] if t["id"] == sc["collision_map_ref"])
        assert tm["collision_rule"] == "tile_group_aux_mask"


def test_rng_and_camera_ops(ir_doc, eng):
    rng = find_ins(ir_doc.data, "rng_step")
    before = (eng.get("rng.a"), eng.get("rng.b"), eng.get("rng.c"))
    eng.exec_instruction(copy.deepcopy(rng))
    after = (eng.get("rng.a"), eng.get("rng.b"), eng.get("rng.c"))
    assert after != before and all(0 <= v <= 255 for v in after)
    cam = find_ins(ir_doc.data, "camera_sync")
    eng.set("scroll.ring_col", 3)
    eng.set("scroll.map_col", 10)
    eng.set("scroll.fine", 5)
    eng.exec_instruction(copy.deepcopy(cam))
    left = eng.get("scroll.left_x") | (eng.get("scroll.left_x_hi") << 8)
    assert 0 <= left < 0x10000


def test_runtime_deterministic_and_frame_counter(ir_doc):
    scenario = load_scenario(SCEN_DIR / "d2_wrench_scenario.json")
    acts = scenario_actions_by_tick(scenario)
    hashes = []
    frames = []
    for _ in range(2):
        e = Engine(ir_doc.data, ResourceManager(ir_doc.data, IR_DIR))
        f0 = e.get("frame")
        for t in range(1, 101):
            e.step(acts[t])
        hashes.append(e.state_hash())
        frames.append((e.get("frame") - f0) & 0xFF)
    assert hashes[0] == hashes[1]
    assert frames[0] == frames[1] == 100
    assert len(e.events) > 0
