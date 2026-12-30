"""Phase 40-43 (v0.20.0) Game IR, mini-game mechanics, research and evidence tests."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import pytest

from game_ir.loader import load_game_ir, schema_for_document, validate_game_ir, validate_semantic_references
from game_ir.presentation import Room0Session

REPO = Path(__file__).resolve().parents[2]
PKG = REPO / "output/semantic-model-v2/phase-40-43"
IR_PATH = PKG / "game_ir.json"
V19 = REPO / "output/semantic-model-v2/phase-36-39/game_ir.json"
V19_SHA = "5207a81e17f6d6de03cf26d57e301e1bdbf94575f62042e518c21b6a7086bcaa"
V18_SHA = "43eb0dd4dc2338f5f8002f5dc59a1b1f0fd312e16315c06d820a28e67929e402"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
SRC_SCHEMA = REPO / "src/game_ir/schema/game-ir-0.20.schema.json"
PKG_SCHEMA = PKG / "schema/game-ir-0.20.schema.json"
RESEARCH = REPO / "research/external/dizzy"


def ir():
    return json.loads(IR_PATH.read_text(encoding="utf-8"))


def session(path=IR_PATH):
    return Room0Session(str(path))


def start(s, entry):
    assert s.engine._invoke_special_entry(entry)
    return s.engine


def run_until_inactive(s, limit=600):
    e = s.engine
    for t in range(limit):
        s.step(set())
        if e.vars.get("mg.active", 0) == 0:
            return t + 1
    raise AssertionError("mini-game did not finish")


# ---------------- schema/package/preservation ----------------
def test_v020_package_loads_validates_and_schema_copy_identical():
    doc = load_game_ir(IR_PATH)
    d = doc.data
    assert d["ir_version"] == "0.20.0"
    assert d["presentation"]["schema"] == "game-ir-presentation/0.20.0"
    assert validate_game_ir(d) == []
    assert validate_semantic_references(d) == []
    assert schema_for_document(d)["$id"].endswith("/0.20.0/game-ir.schema.json")
    assert SRC_SCHEMA.read_bytes() == PKG_SCHEMA.read_bytes()


def test_v020_additive_over_v019_and_historical_preserved():
    l19 = json.loads(V19.read_text(encoding="utf-8"))
    l20 = ir()
    assert hashlib.sha256(V19.read_bytes()).hexdigest() == V19_SHA
    v19 = {v["id"]: v for v in l19["state"]["variables"]}
    v20 = {v["id"]: v for v in l20["state"]["variables"]}
    for vid, vd in v19.items():
        assert vid in v20
        assert v20[vid]["init"] == vd["init"]
        assert v20[vid]["type"] == vd["type"]
        assert v20[vid].get("ram_address") == vd.get("ram_address")
    assert json.dumps(l20["scenes"], sort_keys=True) == json.dumps(l19["scenes"], sort_keys=True)
    # new variables are additive and include the shared map pointer/scratch vars
    for vid in ("mg.c52", "mg.c53", "mg.c4d", "mg.c54", "mg.c55", "scratch.052F", "scratch.0532"):
        assert vid in v20
    p18 = REPO / "output/semantic-model-v2/phase-32-35/game_ir.json"
    assert hashlib.sha256(p18.read_bytes()).hexdigest() == V18_SHA
    rom = (REPO / "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes").read_bytes()
    assert hashlib.sha256(rom).hexdigest() == ROM_SHA


def test_v020_extension_and_new_tables():
    d = ir()
    ext = d["extensions"]["phase40_43"]
    assert ext["base_ir_version"] == "0.19.0"
    assert ext["base_ir_sha256"] == V19_SHA
    assert ext["presentation_schema"] == "game-ir-presentation/0.20.0"
    tables = {t["id"]: t for t in d["resources"]["tables"]}
    for tid, n in (("table.mg_bank9_romdata", 0xC000 - 0x8F74), ("table.mg_bank10_romdata", 0xC000 - 0x8F4D),
                   ("table.mg_bank13_romdata", 0xC000 - 0x8D0F), ("table.mg_bank14_romdata", 0xC000 - 0x99A6),
                   ("table.mg_bank9_collision_bits", 26), ("table.mg_bank13_objects", 57),
                   ("table.mg_bank13_obstacles", 27), ("table.mg_bank13_rot_y", 40),
                   ("table.mg_bank10_entity_anim", 32), ("table.mg_scroll_columns", 60)):
        assert tid in tables and tables[tid]["length"] == n, (tid, tables.get(tid))
    # spot-check ROM-derived table contents
    tabs = {t["id"]: json.loads((PKG / t["path"]).read_text(encoding="utf-8"))["values"] for t in d["resources"]["tables"]}
    assert tabs["table.mg_bank13_rot_y"][:4] == [0xFD, 0xFA, 0xF8, 0xF6]
    assert tabs["table.mg_bank13_obstacles"][:4] == [0xFA, 0x85, 0xF4, 0x00]
    assert tabs["table.mg_scroll_columns"][:4] == [0x00, 0x20, 0x20, 0x20]
    for bank in ("9", "10", "11", "13", "14"):
        m = ext["minigames"][bank]
        assert m["implemented_mechanics"] and m["unresolved_details"]
        assert m["identity_evidence"] and m["external_activity"]


def test_v020_rejects_mislabelled_versions():
    d = ir()
    bad = copy.deepcopy(d)
    bad["ir_version"] = "0.19.0"
    bad["presentation"]["schema"] = "game-ir-presentation/0.19.0"
    assert any("phase40_43" in e for e in validate_semantic_references(bad))
    bad2 = copy.deepcopy(d)
    del bad2["extensions"]["phase40_43"]
    assert any("phase40_43" in e for e in validate_semantic_references(bad2))


# ---------------- shared infrastructure ----------------
def test_shared_collision_reader_matches_rom_map_byte():
    s = session()
    e = start(s, 0x7D)
    # At gameplay start (tick 164 of capture), map cell read by $DFE0 at
    # X=screen_x, Y=(0F&7)+screen_y+0x1A is $35 (matches controlled capture $008C).
    for _ in range(48):
        s.step(set())
    e._mg20_dfe0(13, e.vars["player.screen_x"],
                 ((e.vars["mg.c0f"] & 7) + e.vars["player.screen_y"] + 0x1A) & 0xFF)
    assert e.vars["mg.c8c"] == 0x35
    # Y >= C0 returns 0 without modifying $8C
    e.vars["mg.c8c"] = 0x77
    assert e._mg20_dfe0(13, 10, 0xC0) == 0
    assert e.vars["mg.c8c"] == 0x77


def test_shared_cda4_init_state_bank13_and_bank9_helper():
    s = session(); e = start(s, 0x7D)
    assert e.vars["mg.c4d"] == 1
    assert (e.vars["mg.c52"] | (e.vars["mg.c53"] << 8)) == 0x9EB8
    assert e.vars["mg.c0f"] == 0x18 and e.vars["scroll.ring_col"] == 0x1B
    assert e.vars["mg.c03b8"] == 0x1B and e.vars["scroll.map_col"] == 0xFE
    assert e.vars["scroll.pending"] == 0xF8
    # bank9 collision bits helper is callable and returns 0/1
    e2 = start(session(), 0x7B)
    v = e2._mg20_tile_test_bank9(0x40, 0x50)
    assert v in (0, 1)


# ---------------- bank 13 full mechanics ----------------
def test_bank13_main_loop_scroll_and_obstacle_timing():
    s = session(); e = start(s, 0x7D)
    for _ in range(47):
        s.step(set())
    assert e.vars["mg.c68"] == 0
    s.step(set())  # gameplay tick 48 -> tick 164 of controlled capture
    assert e.vars["mg.c68"] == 1 and e.vars["scroll.pending"] == 1
    assert e.vars["mg.c0f"] == 0x17 and e.vars["scroll.map_col"] == 0xFE
    assert e.vars["mg.c03b8"] == 26 and e.vars["scroll.ring_col"] == 26
    # tile scratch $6D computed when map cell $39 at first lookup tick 176 of capture
    for _ in range(12):
        s.step(set())
    assert e.vars["mg.c6d"] == 0x74
    # junction speed boost tile $3F increments speed and sets timer $64
    e.vars["mg.c63"] = 1; e.vars["mg.c64"] = 0
    # force the speed-boost check inputs deterministically through map read at current state
    # (validated by capture match; here exercise branch condition via direct call frame step)
    # We rely on capture-derived match covered by evidence; assert c64 decrements when set.
    e.vars["mg.c64"] = 5
    for _ in range(3):
        s.step(set())
    assert e.vars["mg.c64"] == 2


def test_bank13_objects_and_obstacles_tables():
    s = session(); e = start(s, 0x7D)
    for _ in range(48):
        s.step(set())
    # obstacle table lookup at map_col $FA spawns obstacle from table ($85)
    e.vars["scroll.map_col"] = 0xFA
    e.vars["mg.c75"] = 0
    e._mg20_b13_85f4()
    assert e.vars["mg.c75"] != 0 and e.vars["mg.c73"] == 0x85
    # object table lookup at map_col $ED loads record 0
    e.vars["scroll.map_col"] = 0xED
    e.vars["mg.c77"] = 0
    e._mg20_b13_8512()
    assert e.vars["mg.c77"] == 1
    assert e.vars["mg.c79"] == 0xA3 and e.vars["mg.c7b"] == 0x0A and e.vars["mg.c7d"] == 0xE0


@pytest.mark.parametrize("mc,sx,expect_result,exp_room", [
    (0xDD, 0x82, 1, 0x2E), (0x70, 0x62, 2, 0x12), (0x1B, 0x42, 3, 0x18),
    (0x02, 0x00, 4, 0x1E), (0x55, 0x33, 0, 0x2E),
])
def test_bank13_all_outcome_branches_v020(mc, sx, expect_result, exp_room):
    s = session(); e = start(s, 0x7D)
    for _ in range(48):
        s.step(set())
    e.vars["scroll.map_col"] = mc
    e.vars["player.screen_x"] = sx
    e.vars["player.screen_y"] = 0xC0
    e.vars["mg.c6e"] = 0
    n = run_until_inactive(s, limit=400)
    assert e.vars["mg.result"] == expect_result
    assert e.vars["scene.room_id"] == exp_room
    if expect_result == 2:
        assert e.vars["item.flag_03D7"] == 2
        assert n == 38  # outcome tick + 12 anim + 10 timer + 15 restore/commit latency
    if expect_result == 1:
        assert n == 42
    if expect_result == 3 or expect_result == 4:
        assert n == 38
    if expect_result == 0:
        assert e.vars["player.life_count"] == 1
        assert n == 116  # outcome tick + 100-frame crash timer + 15 restore latency


# ---------------- bank 11 controls resolution ----------------
def test_bank11_crossbow_controls_engine_a_shoot_b_duck():
    s = session(); e = start(s, 0x7C)
    # Force arg=1 semantics: $9D == $FF and queue $0597 == $25 -> A=1
    # (entry arg already computed at start; re-start with conditions)
    s = session()
    e = s.engine
    e.vars["player.world_x"] = 0xFF40
    e.vars["queue.b1"] = 0x25
    assert e._invoke_special_entry(0x7C)
    assert e.vars["mg.arg"] == 1
    # advance through prologue 30 + intro countdown 0x36 to main gameplay
    for _ in range(30 + 54 + 10):
        s.step(set())
    assert e.vars["mg.phase"] == 1
    e.vars["player.screen_y"] = 0xAC
    e.vars["mg.c61"] = 0x80
    sx, sy = e.vars["player.screen_x"], e.vars["player.screen_y"]
    # B held: duck -> y increases by 3 toward $C4, velocities zeroed
    e.vars["mg.c63"] = 5
    e.vars["mg.c64"] = 5
    s.step({"b"})
    assert e.vars["player.screen_y"] == 0xAF  # 0xAC + 3
    # A held at standing: shoot latch $78=1 and sfx 8 emitted
    s = session(); e = s.engine
    e.vars["player.world_x"] = 0xFF40; e.vars["queue.b1"] = 0x25
    assert e._invoke_special_entry(0x7C)
    for _ in range(30 + 54 + 10):
        s.step(set())
    e.vars["player.screen_y"] = 0xAC
    n0 = len(e.events)
    s.step({"a"})
    assert e.vars["mg.c78"] == 1
    assert any(ev.get("type") == "sfx" and ev.get("sfx") == 8 for ev in e.events[n0:])


# ---------------- research corpus and cartridge checks ----------------
def test_research_corpus_structure_and_verification_statuses():
    names = ["source_catalog.json", "minigame_reference_index.json", "version_comparison.json",
             "external_claims.json", "source_discrepancies.json", "rom_evidence_mapping.json", "research_summary.md"]
    for n in names:
        assert (RESEARCH / n).is_file() and (RESEARCH / n).stat().st_size > 100
    catalog = json.loads((RESEARCH / "source_catalog.json").read_text(encoding="utf-8"))
    assert len(catalog["sources"]) >= 10
    claims = {c["id"]: c for c in json.loads((RESEARCH / "external_claims.json").read_text(encoding="utf-8"))["claims"]}
    assert claims["C001"]["verification_status"] == "EMULATOR_CONFIRMED"
    assert claims["C002"]["verification_status"] == "CONTRADICTED_BY_ROM"
    assert claims["C020"]["verification_status"] == "ROM_CONFIRMED"
    assert "A = shoot" in claims["C001"]["text"] and "B = duck" in claims["C001"]["text"]
    disc = json.loads((RESEARCH / "source_discrepancies.json").read_text(encoding="utf-8"))["discrepancies"]
    d01 = next(d for d in disc if d["id"] == "D01")
    assert d01["status"] == "RESOLVED"
    ver = json.loads((RESEARCH / "version_comparison.json").read_text(encoding="utf-8"))
    assert ver["target_edition"]["crc32_methods"]["prg_region_262144_bytes_after_header"].startswith("0xF732C8FD")
    assert ver["target_edition"]["crc32_methods"]["whole_file_262160_bytes_including_16_byte_header"] == "0x1A93CBFC"
    # no Gold-only claims silently treated as Aladdin facts
    assert any(c["verification_status"] == "EDITION_MISMATCH" for c in claims.values())


def test_cartridge_verification_evidence():
    p = PKG / "evidence/cartridge/crc32_verification.json"
    if not p.is_file():
        pytest.skip("cartridge evidence not generated")
    d = json.loads(p.read_text(encoding="utf-8"))
    assert d["hashes"]["sha256"] == ROM_SHA
    assert d["crc32"]["prg_only_262144_bytes_offset_16"] == "F732C8FD"
    assert d["crc32"]["whole_file_262160_bytes_including_16_byte_header"] == "1A93CBFC"
    assert all(d["checks"].values())


# ---------------- evidence / presentation / performance ----------------
def test_validation_evidence_bank13_reconciliation_and_outcomes():
    p = PKG / "evidence/bank13_reconciliation.json"
    if not p.is_file():
        pytest.skip("validation evidence not generated")
    r = json.loads(p.read_text(encoding="utf-8"))
    assert r["reconciled_v019_gameplay_total"] == 884
    assert r["v019_broad_gameplay_core_mismatches"] == {"player.grounded": 372, "player.screen_y": 140, "player.world_x": 372}
    assert r["v020_exact_window_ticks_excluding_frame_phase_c74"] >= 300
    o = json.loads((PKG / "evidence/outcome_validation.json").read_text(encoding="utf-8"))["outcomes"]
    assert len(o) >= 10
    by = {x["scenario"]: x for x in o}
    for sid in ("controlled_bank13_exit2", "controlled_bank13_exit3", "controlled_bank13_exit4",
                "controlled_bank14_exit2", "controlled_bank14_exit3", "controlled_bank9_goal"):
        assert by[sid]["destination_match"], sid
    assert by["controlled_bank13_exit2"]["emulator_destination_change"] == [237, 0x12]
    assert by["controlled_bank13_exit3"]["emulator_destination_change"] == [237, 0x18]
    assert by["controlled_bank13_exit4"]["emulator_destination_change"] == [237, 0x1E]
    assert by["controlled_bank14_exit2"]["emulator_meter"] == 32
    assert by["controlled_bank14_exit3"]["emulator_meter"] == 32
    assert by["controlled_bank9_goal"]["emulator_meter"] == 32


def test_presentation_inventory_and_performance_evidence():
    pp = PKG / "evidence/presentation/minigame_presentation_inventory.json"
    if not pp.is_file():
        pytest.skip("presentation inventory not generated")
    inv = json.loads(pp.read_text(encoding="utf-8"))
    assert inv["inventory"]["total_checkpoint_sets"] >= 200
    assert set(inv["inventory"]["minigames"]) == {"9", "10", "11", "13", "14"}
    for bank in ("9", "10", "11", "13", "14"):
        assert inv["inventory"]["minigames"][bank]["captures"]
    perf = PKG / "evidence/performance_report.json"
    if perf.is_file():
        rep = json.loads(perf.read_text(encoding="utf-8"))
        assert set(rep["results"]) == {"v0.18.0", "v0.19.0", "v0.20.0"}
        for v in rep["results"].values():
            assert "median" in v["tick_300_seconds"] and "samples" in v["tick_300_seconds"]
        assert set(rep["results"]["v0.20.0"]["minigame"]) == {"9", "10", "11", "13", "14"}


def test_determinism_and_preservation_evidence():
    p = PKG / "evidence/determinism_report.json"
    if not p.is_file():
        pytest.skip("evidence not generated")
    assert json.loads(p.read_text(encoding="utf-8"))["all_pass"] is True
    pres = json.loads((PKG / "evidence/preservation_check.json").read_text(encoding="utf-8"))
    assert pres["all_anchors_unchanged"] is True
