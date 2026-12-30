"""Phase 36-39 residual investigation tests (hidden-star cooldown, OAM cursor, CHR)."""
from __future__ import annotations

import json
from pathlib import Path

from game_ir.presentation import Room0Session

REPO = Path(__file__).resolve().parents[2]
V19 = REPO / "output/semantic-model-v2/phase-36-39/game_ir.json"
IR = json.loads(V19.read_text(encoding="utf-8"))
SCENES = {s["room_id"]: s for s in IR["scenes"] if "room_id" in s}
TABLES = {}
for t in IR["resources"]["tables"]:
    p = REPO / "output/semantic-model-v2/phase-36-39" / t["path"]
    if p.is_file() and t.get("format", "").endswith("values_array"):
        TABLES[t["id"]] = json.loads(p.read_text())["values"]


def controlled_entry(rid: int, wx: int = 128, sy: int = 176) -> Room0Session:
    s = Room0Session(str(V19))
    e = s.engine
    scene = SCENES[rid]
    e.scene = scene
    e.vars["scene.room_id"] = rid
    e.vars["scene.loading"] = 1
    e.vars["scene.room_ready"] = 0
    e.vars["scene.load_ticks_left"] = 14
    e.vars["loader.short_load"] = 0
    e.vars["loader.exit_load"] = 0
    e.vars["loader.exit_resume"] = 0
    e.vars["loader.spawn_adjust_flag"] = 1
    e.vars["player.world_x"] = wx
    e.vars["player.screen_y"] = sy
    for _ in range(24):
        e.step(set())
        if e.vars["scene.loading"] == 0:
            break
    assert e.vars["scene.loading"] == 0
    e.vars["room.width_blocks"] = int(scene["load"]["width_blocks"])
    e.vars["player.anim_state"] = 0
    e.vars["player.anim_index"] = 0
    e.vars["player.lock"] = 0
    e.vars["queue.f2"] = 0
    e.vars["player.vel_y"] = 0
    e.vars["player.grounded"] = 1
    return s


def set_left(e, left: int) -> None:
    fine = left % 8
    x8 = left // 8
    ring = x8 % 4
    mapc = (x8 // 4) + 8
    e.vars["scroll.pending"] = 0
    e.vars["scroll.map_col"] = mapc & 0xFF
    e.vars["scroll.ring_col"] = ring
    e.vars["scroll.fine"] = fine
    e.vars["scroll.left_x"] = left & 0xFF
    e.vars["scroll.left_x_hi"] = (left >> 8) & 0xFF


def test_hidden_star_cooldown_gating_exact_ef88_semantics():
    s = controlled_entry(0x2E)
    e = s.engine
    e.vars["secret.cooldown"] = 3
    e.vars["secret.anim_tick"] = 10
    e.vars["secret.popup"] = 0
    e.vars["secret.flag_byte23"] = 0  # no hidden stars available -> scan has no side effects
    s.step(set()); assert e.vars["secret.cooldown"] == 2 and e.vars["secret.anim_tick"] == 10
    s.step(set()); assert e.vars["secret.cooldown"] == 1 and e.vars["secret.anim_tick"] == 10
    s.step(set()); assert e.vars["secret.cooldown"] == 0 and e.vars["secret.anim_tick"] == 11
    s.step(set()); assert e.vars["secret.anim_tick"] == 12


def test_hidden_star_cooldown_freeze_links_to_oam_cursor_residual():
    # Room 0x2E hidden secrets at wx 416 and 552 are both visible with left=350.
    rooms = TABLES["table.secret_rooms"]
    xlo = TABLES["table.secret_x_lo"]
    xhi = TABLES["table.secret_x_hi"]
    entries = [i for i, r in enumerate(rooms) if r == 0x2E]
    visible = [i for i in entries if 300 <= (xlo[i] | (xhi[i] << 8)) <= 300 + 255]
    assert len(visible) == 2

    def run(cooldown):
        s = controlled_entry(0x2E, wx=552, sy=49)
        e = s.engine
        set_left(e, 300)
        for i in range(8):
            vid = f"secret.flag_byte{i}"
            e.vars[vid] = 0xFF
        # place player so the second visible secret (i190: wx 552, y 29) overlaps
        e.vars["player.screen_x"] = (552 - 300) & 0xFF
        e.vars["player.screen_y"] = 49
        e.vars["secret.popup"] = 0
        e.vars["secret.cooldown"] = cooldown
        e.vars["secret.anim_tick"] = 5
        s.step(set())
        return e.vars["oam.cursor"], e.vars["secret.anim_tick"], e.vars["secret.cooldown"], e.vars["score"]

    cur0, anim0, cd0, score0 = run(0)
    cur5, anim5, cd5, score5 = run(5)
    # With cooldown=5 the scan is skipped: cursor has no +4 per visible secret,
    # anim_tick stays frozen, and no pickup occurs; cooldown decrements.
    assert cd5 == 4 and cd0 == 0
    assert anim5 == 5 and anim0 == 6
    assert score5 == 0 and score0 == 10
    assert ((cur0 - cur5) & 0xFF) == 4 * len(visible)


def test_chr_predecessor_timeline_status_documented():
    # v0.19 presentation schema is additive; the existing Phase 32-35 room 0x13
    # CHR replay evidence (exact dynamic F9F5/CFF9 windows) remains applicable.
    ev = json.loads((REPO / "output/semantic-model-v2/phase-32-35/evidence/dynamic_chr_ppu_validation.json").read_text())
    checks = ev["room0x13_chr_checks"]
    assert len(checks) == 3 and all(c["exact"] and c["engine_presentation_vs_emulator_diff_bytes"] == 0 for c in checks)
    assert IR["extensions"]["phase36_39"]["residuals"]["chr_predecessor_path"]["status"]
    # v0.19 preserves the room 0x13 scene bytes/tables identically.
    ir18 = json.loads((REPO / "output/semantic-model-v2/phase-32-35/game_ir.json").read_text())
    sc19 = {s["room_id"]: s for s in IR["scenes"]}[0x13]
    sc18 = {s["room_id"]: s for s in ir18["scenes"]}[0x13]
    assert json.dumps(sc19, sort_keys=True) == json.dumps(sc18, sort_keys=True)


def test_residuals_declared_in_ir():
    res = IR["extensions"]["phase36_39"]["residuals"]
    assert res["hidden_star_cooldown"]["status"].startswith("root_cause_identified")
    assert res["oam_cursor"]["status"].startswith("root_cause_linked")
    assert "cooldown" in res["hidden_star_cooldown"]["root_cause"]
    assert "0719" not in json.dumps(res)  # decompressor scratch documented in evidence, not here
