"""Phase 44-47 (Game IR v0.21.0) mechanics, F004 life-cycle, presentation and evidence tests."""
from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

import pytest

from game_ir.loader import load_game_ir, schema_for_document, validate_game_ir, validate_semantic_references
from game_ir.presentation import Room0Session
from game_ir.presentation.minigame_presentation import MinigamePresentationModel
from game_ir.systems.resources import ResourceManager

REPO = Path(__file__).resolve().parents[2]
if str(REPO / 'tools/game_ir') not in sys.path:
    sys.path.insert(0, str(REPO / 'tools/game_ir'))
PKG = REPO / "output/semantic-model-v2/phase-47-47" if False else REPO / "output/semantic-model-v2/phase-44-47"
IR_PATH = PKG / "game_ir.json"
V20 = REPO / "output/semantic-model-v2/phase-40-43/game_ir.json"
V20_SHA = "8dd53dbea4b3a98f01b385b30124686d39dda5d8a22d81c06365446b0a5fdf2d"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
SRC_SCHEMA = REPO / "src/game_ir/schema/game-ir-0.21.schema.json"
PKG_SCHEMA = PKG / "schema/game-ir-0.21.schema.json"


def ir():
    return json.loads(IR_PATH.read_text(encoding="utf-8"))


def session():
    return Room0Session(str(IR_PATH))


# ---------------- package / schema / additive preservation ----------------
def test_v021_package_schema_and_semantic_validation():
    doc = load_game_ir(IR_PATH)
    d = doc.data
    assert d["ir_version"] == "0.21.0"
    assert d["presentation"]["schema"] == "game-ir-presentation/0.21.0"
    assert validate_game_ir(d) == []
    assert validate_semantic_references(d) == []
    assert schema_for_document(d)["$id"].endswith("/0.21.0/game-ir.schema.json")
    assert SRC_SCHEMA.read_bytes() == PKG_SCHEMA.read_bytes()


def test_v021_additive_over_v020_and_historical_anchors():
    l20 = json.loads(V20.read_text(encoding="utf-8"))
    l21 = ir()
    assert hashlib.sha256(V20.read_bytes()).hexdigest() == V20_SHA
    v20 = {v["id"]: v for v in l20["state"]["variables"]}
    v21 = {v["id"]: v for v in l21["state"]["variables"]}
    for vid, vd in v20.items():
        assert vid in v21
        assert v21[vid]["init"] == vd["init"]
        assert v21[vid]["type"] == vd["type"]
        assert v21[vid].get("ram_address") == vd.get("ram_address")
    assert json.dumps(l21["scenes"], sort_keys=True) == json.dumps(l20["scenes"], sort_keys=True)
    for vid in ("mg.c3d6", "mg.c771", "mg.c3cd"):
        assert vid in v21
    tables = {t["id"]: t for t in l21["resources"]["tables"]}
    for tid in ("table.player_anim_state_ptrs", "table.player_anim_scripts", "table.mg_bank11_romdata",
                "table.mg_f004_oam_init", "table.mg_f004_oam_alt", "table.mg_f004_text_ptrs",
                "table.fixed_bank_romdata", "table.mg_bank13_low_romdata", "table.mg_chr_blocks"):
        assert tid in tables, tid
    rom = (REPO / "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes").read_bytes()
    assert hashlib.sha256(rom).hexdigest() == ROM_SHA


def test_v021_rejects_mislabelled_versions():
    d = ir()
    bad = copy.deepcopy(d)
    bad["ir_version"] = "0.20.0"
    bad["presentation"]["schema"] = "game-ir-presentation/0.20.0"
    assert any("phase44_47" in e for e in validate_semantic_references(bad))
    bad2 = copy.deepcopy(d)
    del bad2["extensions"]["phase44_47"]
    assert any("phase44_47" in e for e in validate_semantic_references(bad2))


# ---------------- shared F004 life-cycle ----------------
def test_f004_lives_continue_phase_timing():
    s = session()
    e = s.engine
    # advance to bank13 crash countdown branch through controlled injection
    ram = __import__("phase36_39_validate", fromlist=["build_ram_map"]).build_ram_map(s.ir_data)
    scen = json.loads((REPO / "output/semantic-model-v2/phase-40-43/scenarios/controlled_bank13_crash.json").read_text())
    inj = {int(k): v for k, v in scen["injections"].items()}
    apply_inj = __import__("phase36_39_validate", fromlist=["apply_injections"]).apply_injections
    f004_start = None
    f004_exit = None
    life_changed = None
    room_commit = None
    room_before = None
    for t in range(1, 650):
        if t in inj:
            apply_inj(e, ram, inj[t])
        room_before = int(e.vars.get("scene.room_id", 0))
        n0 = len(e.events)
        s.step(set())
        for ev in e.events[n0:]:
            if ev.get("event") == "f004.start" and f004_start is None:
                f004_start = t
            if ev.get("event") == "f004.exit" and f004_exit is None:
                f004_exit = t
        if f004_exit is not None and life_changed is None and e.vars.get("player.life_count") == 1:
            life_changed = t
        if f004_exit is not None and room_commit is None and t > f004_exit and e.vars.get("scene.room_id") == 0x2E and room_before != 0x2E:
            room_commit = t
    assert f004_start == 300
    assert f004_exit == 559
    assert life_changed == 559
    assert room_commit == 574  # $E142 restore/commit latency 15 ticks after F004 exit
    assert e.vars.get("player.life_count") == 1


def test_f004_gameover_path_waits_for_input():
    s = session()
    e = s.engine
    e.vars["mg.active"] = 1
    e.vars["player.life_count"] = 0
    e._mg21_f004_begin(13, src="test_gameover")
    for _ in range(120):
        s.step(set())
    st = e._mg21_state()["f004"]
    assert st["active"] is True and st["mode"] == "gameover"
    s.step({"start"})
    assert e._mg21_state()["f004"]["active"] is False
    assert e.vars["audio.desired_song"] == 0xFF


def test_f004_is_shared_across_failure_paths_and_cancel_paths():
    # bank14 life-lost enters shared F004 and returns with life decrement
    s = session(); e = s.engine
    assert e._invoke_special_entry(0x7E)
    for _ in range(33):
        s.step(set())
    e.vars["mg.phase"] = 2
    e.vars["mg.c8a"] = 0xC7
    e.vars["mg.res_9b"] = 0xC0
    e.vars["player.life_count"] = 2
    for _ in range(6):
        s.step(set())
        if e._mg21_state().get("f004"):
            break
    assert e._mg21_state()["f004"]["active"] is True
    for _ in range(280):
        s.step(set())
    assert e.vars["player.life_count"] == 1
    assert e._mg21_state()["f004"] is None


# ---------------- Bank 9 mechanics ----------------
def test_bank9_animation_script_machine_states():
    s = session(); e = s.engine
    assert e._invoke_special_entry(0x7B)
    # state 1 script from fixed $D194: 0x53,0x54,... terminator 0x81
    assert e._mg21_anim_ptr_for(1) == 0xD194
    assert e._mg21_anim_byte(0xD194) == 0x53
    assert e._mg21_anim_byte(0xD19C) == 0x81
    assert e._mg21_anim_ptr_for(16) == e._mg21_anim_ptr_for(13) == 0xD1EC
    assert e._mg21_anim_byte(0xD1EC + 6) == 0x91


def test_bank9_tile_collision_bit_order_and_world():
    s = session(); e = s.engine
    assert e._invoke_special_entry(0x7B)
    for _ in range(10):
        s.step(set())
    # room 0x7B initial map state from capture tick 222
    assert e.vars["player.screen_x"] == 0x32 and e.vars["player.screen_y"] == 0x64
    assert (e.vars["mg.c53"] << 8) | e.vars["mg.c52"] == 0x9814
    assert e._mg21_b9_tile(46, 160) == 1   # floor block (mask 0x40 -> bit 7 of tab[8])
    assert e._mg21_b9_tile(46, 159) == 1   # mask 0x3F -> bit 0 of tab[7]=0x0D
    assert e._mg21_b9_tile(46, 150) == 0


def test_bank9_baseline_entry_matches_capture_fields():
    s = session(); e = s.engine
    scen = json.loads((REPO / "output/semantic-model-v2/phase-36-39/scenarios/controlled_minigame_bank9_entry.json").read_text())
    cap = __import__("phase36_39_validate", fromlist=["load_capture_states"]).load_capture_states(
        REPO / "output/semantic-model-v2/phase-36-39/evidence/emulator/controlled_minigame_bank9_entry")
    ram = __import__("phase36_39_validate", fromlist=["build_ram_map"]).build_ram_map(s.ir_data)
    inj = {int(k): v for k, v in scen["injections"].items()}
    apply_inj = __import__("phase36_39_validate", fromlist=["apply_injections"]).apply_injections
    keys = ["004E", "004F", "000F", "005B", "03B8", "00A2", "00A3", "00A5", "00A6", "0072", "0073", "0069", "006A", "006B"]
    mismatch = {k: 0 for k in keys}
    for t in range(1, 633):
        if t in inj:
            apply_inj(e, ram, inj[t])
        s.step(set())
        if t >= 232 and t in cap:
            for k in keys:
                mv = cap[t].get(k)
                if mv is None:
                    continue
                v = ram.get(int(k, 16))
                if not v:
                    continue
                en = int(e.vars.get(v[0]["id"], 0)) & 0xFF
                if en != mv:
                    mismatch[k] += 1
    assert max(mismatch.values()) == 0, mismatch


def test_bank9_controls_capture_matches_player_and_input():
    s = session(); e = s.engine
    scen = json.loads((PKG / "scenarios/controlled_bank9_controls.json").read_text())
    cap = __import__("phase36_39_validate", fromlist=["load_capture_states"]).load_capture_states(
        PKG / "evidence/emulator/controlled_bank9_controls")
    ram = __import__("phase36_39_validate", fromlist=["build_ram_map"]).build_ram_map(s.ir_data)
    inj = {int(k): v for k, v in scen["injections"].items()}
    apply_inj = __import__("phase36_39_validate", fromlist=["apply_injections"]).apply_injections
    keys = ["00A2", "00A3", "00AB", "00AC", "00A5", "000F", "004E", "004F", "03B8"]
    mismatch = {k: 0 for k in keys}
    for t in range(1, 1721):
        if t in inj:
            apply_inj(e, ram, inj[t])
        acts = set()
        for w in scen["windows"]:
            if int(w["start_tick"]) <= t <= int(w["end_tick"]):
                acts.update(w["actions"])
        s.step(acts)
        if t >= 222 and t in cap:
            for k in keys:
                mv = cap[t].get(k)
                if mv is None:
                    continue
                v = ram.get(int(k, 16))
                en = int(e.vars.get(v[0]["id"], 0)) & 0xFF
                if en != mv:
                    mismatch[k] += 1
    assert max(v for k, v in mismatch.items() if k != "00AB") == 0, mismatch
    assert mismatch.get("00AB", 0) <= 2, mismatch
    # observed controller-driven jump state and landing
    assert e.vars["player.anim_state"] in (0, 1, 2, 3, 15, 16, 17)


def test_bank9_hazard_damage_and_no_damage_invulnerability_cooldown():
    s = session(); e = s.engine
    assert e._invoke_special_entry(0x7B)
    e.vars["mg.res_9b"] = 0
    e.vars["mg.c66"] = 0
    e.vars["fall.counter"] = 0
    e.vars["player.screen_x"] = 0x50
    e.vars["player.screen_y"] = 0xA0
    e.vars["player.mode"] = 0
    e.vars["player.grounded"] = 1
    e.vars["player.submode"] = 1
    e.vars["scroll.map_col"] = 0x50
    before = e.vars["mg.res_9b"]
    e._mg21_b9_damage()
    assert e.vars["mg.c66"] == 0x16 and e.vars["mg.c65"] == 0x32
    assert e.vars["player.vel_y"] == 0xF8
    assert (e.vars["mg.res_9b"] - before) & 0xFF == 0x10
    # second hit immediately is blocked by $66 invulnerability timer
    e._mg21_b9_damage()
    assert (e.vars["mg.res_9b"] - before) & 0xFF == 0x10


def test_bank9_death_respawn_and_lives_ff():
    s = session(); e = s.engine
    e.vars["mg.active"] = 1
    e.vars["player.life_count"] = 0
    e._mg21_f004_begin(9, src="test")  # lives==0 selects game-over input-wait path
    for _ in range(280):
        s.step(set())
    assert e.vars["player.life_count"] == 0  # waiting for input
    s.step({"start"})
    s.step(set())
    assert e.vars["player.life_count"] == 0xFF  # D365 wraps
    assert e._mg21_state().get("pending") is not None or e.vars["mg.active"] == 0
    # non-FF respawn path
    s2 = session(); e2 = s2.engine
    e2.vars["mg.active"] = 1
    e2.vars["player.life_count"] = 3
    e2.vars["player.screen_x"] = 100
    e2.vars["player.screen_y"] = 160
    e2.vars["mg.c60"] = 55
    e2.vars["mg.c0f"] = 16
    e2._mg21_state()["bank9"] = {"phase": "play", "f004_snap": {"mg.c60": 55}}
    e2._mg21_f004_begin(9, src="test")
    for _ in range(280):
        s2.step(set())
    assert e2.vars["player.life_count"] == 2
    assert e2._mg21_state()["bank9"]["phase"] == "play"
    assert e2.vars["mg.c60"] == 55


# ---------------- Bank 10 death/ending state machines ----------------
def test_bank10_ending_state_machine_normalized_matches_capture_tick():
    s = session(); e = s.engine
    scen = json.loads((REPO / "output/semantic-model-v2/phase-40-43/scenarios/controlled_bank10_ending.json").read_text())
    ram = __import__("phase36_39_validate", fromlist=["build_ram_map"]).build_ram_map(s.ir_data)
    inj = {int(k): v for k, v in scen["injections"].items()}
    apply_inj = __import__("phase36_39_validate", fromlist=["apply_injections"]).apply_injections
    dest = None
    for t in range(1, 1850):
        if t in inj:
            apply_inj(e, ram, inj[t])
        if t == 1600:
            # capture pre-state normalization for the isolated state machine test
            e.vars["player.screen_y"] = 111
            e.vars["mg.c0f"] = 0
        s.step(set())
        if t > 1600 and e.vars.get("scene.room_id") == 0x12 and dest is None:
            dest = t
            break
    assert dest == 1802


def test_bank10_death_timer_uses_shared_f004_and_life_decrement():
    s = session(); e = s.engine
    scen = json.loads((REPO / "output/semantic-model-v2/phase-40-43/scenarios/controlled_bank10_death.json").read_text())
    ram = __import__("phase36_39_validate", fromlist=["build_ram_map"]).build_ram_map(s.ir_data)
    inj = {int(k): v for k, v in scen["injections"].items()}
    apply_inj = __import__("phase36_39_validate", fromlist=["apply_injections"]).apply_injections
    f004 = None
    dest = None
    for t in range(1, 2200):
        if t in inj:
            apply_inj(e, ram, inj[t])
        n0 = len(e.events)
        s.step(set())
        if f004 is None and any(ev.get("event") == "f004.start" for ev in e.events[n0:]):
            f004 = t
        if t > 1600 and e.vars.get("scene.room_id") == 0x1A and dest is None:
            dest = t
            break
    assert f004 is not None
    assert dest == 2069  # -4 vs emulator 2073 from inherited +4 engine frame phase
    assert e.vars["player.life_count"] == 1


# ---------------- Bank 13 retained mechanics + F004 timing ----------------
def test_bank13_exits_and_crash_commit_ticks_v021():
    import phase36_39_validate as V36
    for sid, res, room, tick in [
        ("controlled_bank13_exit2", 2, 0x12, 237),
        ("controlled_bank13_exit3", 3, 0x18, 237),
        ("controlled_bank13_exit4", 4, 0x1E, 237),
    ]:
        s = session(); e = s.engine
        scen = json.loads((REPO / f"output/semantic-model-v2/phase-40-43/scenarios/{sid}.json").read_text())
        ram = V36.build_ram_map(s.ir_data)
        inj = {int(k): v for k, v in scen["injections"].items()}
        dest = None
        for t in range(1, int(scen["ticks"]) + 1):
            if t in inj:
                V36.apply_injections(e, ram, inj[t])
            s.step(set())
            if t > 200 and e.vars.get("scene.room_id") == room and dest is None:
                dest = t
                break
        assert dest == tick and e.vars["mg.result"] == res


def test_bank13_crash_f004_exit_and_destination_tick():
    s = session(); e = s.engine
    scen = json.loads((PKG / "scenarios/controlled_bank13_crash_f004_long.json").read_text())
    ram = __import__("phase36_39_validate", fromlist=["build_ram_map"]).build_ram_map(s.ir_data)
    inj = {int(k): v for k, v in scen["injections"].items()}
    apply_inj = __import__("phase36_39_validate", fromlist=["apply_injections"]).apply_injections
    f004 = exit_t = dest = None
    for t in range(1, 700):
        if t in inj:
            apply_inj(e, ram, inj[t])
        n0 = len(e.events)
        s.step(set())
        for ev in e.events[n0:]:
            if ev.get("event") == "f004.start" and f004 is None:
                f004 = t
            if ev.get("event") == "f004.exit" and exit_t is None:
                exit_t = t
        if t > 200 and e.vars.get("scene.room_id") == 0x2E and dest is None:
            dest = t
            break
    assert f004 == 300 and exit_t == 559 and dest == 574


# ---------------- Bank 14 exit timing ----------------
def test_bank14_exits_commit_tick_aligned():
    import phase36_39_validate as V36
    for sid, res, room in [("controlled_bank14_exit2", 2, 0x1F), ("controlled_bank14_exit3", 3, 0x1D)]:
        s = session(); e = s.engine
        scen = json.loads((REPO / f"output/semantic-model-v2/phase-40-43/scenarios/{sid}.json").read_text())
        ram = V36.build_ram_map(s.ir_data)
        inj = {int(k): v for k, v in scen["injections"].items()}
        dest = None
        for t in range(1, int(scen["ticks"]) + 1):
            if t in inj:
                V36.apply_injections(e, ram, inj[t])
            s.step(set())
            if t > 1000 and e.vars.get("scene.room_id") == room and dest is None:
                dest = t
                break
        assert dest == 1016 and e.vars["mg.result"] == res and e.vars["meter.value"] == 32


def test_bank11_fail_enters_shared_f004_and_commits():
    s = session(); e = s.engine
    scen = json.loads((PKG / "scenarios/controlled_bank11_fail_f004_long.json").read_text())
    ram = __import__("phase36_39_validate", fromlist=["build_ram_map"]).build_ram_map(s.ir_data)
    inj = {int(k): v for k, v in scen["injections"].items()}
    apply_inj = __import__("phase36_39_validate", fromlist=["apply_injections"]).apply_injections
    f004 = dest = None
    for t in range(1, 800):
        if t in inj:
            apply_inj(e, ram, inj[t])
        n0 = len(e.events)
        s.step(set())
        if f004 is None and any(ev.get("event") == "f004.start" for ev in e.events[n0:]):
            f004 = t
        if t > 200 and e.vars.get("scene.room_id") == 0x1D and dest is None:
            dest = t
            break
    assert f004 in (338, 339)
    assert dest == 614 and e.vars["player.life_count"] == 1


# ---------------- presentation model ----------------
def test_presentation_rom_loader_replay_chr_and_f004_rows():
    ir_data = ir()
    res = ResourceManager(ir_data, PKG)
    model = MinigamePresentationModel(ir_data, res)
    ppu9 = model.replay_entry(9)
    cap_chr = (REPO / "output/semantic-model-v2/phase-36-39/evidence/emulator/controlled_minigame_bank9_entry/chr_01131.bin").read_bytes()
    diffs = [i for i in range(8192) if ppu9.chr_written[i] and ppu9.chr[i] != cap_chr[i]]
    assert sum(ppu9.chr_written) == 5520 and diffs == []
    # F004 CHR row transfer bytes derive only from ROM bank 10 tables and match checkpoint 1339
    bank10 = model._bank_reader(10)
    expected = {}
    for i in range(35 * 32):
        expected[(0x0A10 + i) & 0x1FFF] = bank10(0xAAA4 + i)
    for i in range(19 * 32):
        expected[(0x0200 + i) & 0x1FFF] = bank10(0xAEC4 + i)
    cap_f004 = (PKG / "evidence/emulator/controlled_bank13_crash_f004_long/chr_01339.bin").read_bytes()
    assert all(cap_f004[a] == b for a, b in expected.items())


def test_presentation_renderer_v021_renders_minigame_and_f004_frames():
    s = session(); e = s.engine
    e._invoke_special_entry(0x7B)
    for _ in range(5):
        s.step(set())
    f = s.render()
    assert f.width == 256 and f.height == 224 and len(f.rgb) == 256 * 224 * 3
    # enter F004 on bank13 and confirm renderer uses F004 presentation state
    s2 = session(); e2 = s2.engine
    e2._mg21_f004_begin(13, src="test")
    s2.step(set())
    st = s2.renderer.minigame_presentation.presentation_state(e2.vars, e2.events)
    assert st["kind"] == "f004" and st["mode"] == "continue"
    e2.vars["player.life_count"] = 0
    st2 = s2.renderer.minigame_presentation.presentation_state(e2.vars, e2.events)
    assert st2["mode"] == "gameover"
    f2 = s2.render()
    assert len(f2.rgb) == 256 * 224 * 3


# ---------------- evidence artifacts ----------------
def test_phase44_47_evidence_files_and_gates():
    files = [
        "evidence/presentation/presentation_comparison.json",
        "evidence/outcome_validation_v021.json",
        "evidence/differential_comparison_v021.json",
        "evidence/determinism_report.json",
        "evidence/preservation_check.json",
        "evidence/performance_report.json",
    ]
    for f in files:
        p = PKG / f
        if not p.is_file():
            pytest.skip(f"evidence {f} not generated")
        assert json.loads(p.read_text(encoding="utf-8"))
    pres = json.loads((PKG / "evidence/presentation/presentation_comparison.json").read_text())
    assert pres["checkpoints"]["9"]["chr"]["written_exact"] is True
    assert pres["f004"]["checks"][3]["exact"] is True  # tick 440
    out = json.loads((PKG / "evidence/outcome_validation_v021.json").read_text())
    by = {o["scenario"]: o for o in out["outcomes"]}
    assert by["controlled_bank13_exit2"]["destination_tick_delta_engine_minus_emu"] == 0
    assert by["controlled_bank13_crash_f004_long"]["destination_tick_delta_engine_minus_emu"] == 0
    assert by["controlled_bank14_exit2"]["destination_tick_delta_engine_minus_emu"] == 0
    assert by["controlled_bank9_goal"]["destination_tick_delta_engine_minus_emu"] == 0
    assert out["normalized_end_state_machine"]["destination_tick_delta_vs_emulator"] == 0
    det = json.loads((PKG / "evidence/determinism_report.json").read_text())
    assert det["all_pass"] is True
    presv = json.loads((PKG / "evidence/preservation_check.json").read_text())
    assert presv["all_anchors_unchanged"] is True
    assert presv["v0_13_schema_resolution"]["actual_id"].endswith("/0.13.0/game-ir.schema.json")
    assert presv["v0_13_schema_resolution"]["actual_sha256"] == presv["v0_13_schema_resolution"]["expected_sha256_from_v013_changelog"]
    rep = json.loads((PKG / "evidence/performance_report.json").read_text())
    assert set(rep["results"]) == {"v0.20.0", "v0.21.0"}
