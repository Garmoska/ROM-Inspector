"""Phase 32-35 bank-0 script handlers: special warp, region shift, PPU packets, overlays, winch."""
from __future__ import annotations
import json
from pathlib import Path
from game_ir.presentation import Room0Session

REPO = Path(__file__).resolve().parents[2]
PKG = REPO / "output/semantic-model-v2/phase-32-35"
IR = PKG / "game_ir.json"
IR_DATA = json.loads(IR.read_text(encoding="utf-8"))
SCENES = {s["room_id"]: s for s in IR_DATA["scenes"] if "room_id" in s}


def controlled_entry(rid: int, wx: int = 64, sy: int = 176) -> Room0Session:
    s = Room0Session(str(IR))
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
    e.vars["player.anim_state"] = 0
    e.vars["player.anim_index"] = 0
    e.vars["player.lock"] = 0
    e.vars["queue.f2"] = 0
    e.vars["player.vel_y"] = 0
    e.vars["player.grounded"] = 1
    e.vars["room.width_blocks"] = int(scene["load"]["width_blocks"])
    return s


def set_left(e, left: int) -> None:
    fine = left % 8; x8 = left // 8; ring = x8 % 4; mapc = (x8 // 4) + 8
    e.vars["scroll.pending"] = 0
    e.vars["scroll.map_col"] = mapc & 0xFF
    e.vars["scroll.ring_col"] = ring
    e.vars["scroll.fine"] = fine
    e.vars["scroll.left_x"] = left & 0xFF
    e.vars["scroll.left_x_hi"] = (left >> 8) & 0xFF


def new_events(e, prev: int):
    return [ev for ev in e.events[prev:] if isinstance(ev.get("event"), str)]


def test_special_warp_bb7e_left_and_right_table_paths():
    # room 0x24 entry: left -> room 0x20/wx240/y144; right -> room 0x1D/wx0x424? read table from IR.
    tab = next(t for t in IR_DATA["resources"]["tables"] if t["id"] == "table.special_warp_bb7e")
    import json as _j
    vals = _j.loads((PKG / tab["path"]).read_text(encoding="utf-8"))["values"]
    rid = 0x24
    idx = ((rid + 0xDC) & 0xFF) * 8
    # Pinned independent ROM table check for room 0x24-0x2C integration.
    assert len(vals) == 72
    s = controlled_entry(rid)
    e = s.engine
    e.vars["player.world_x"] = 5
    e.vars["player.screen_x"] = 5
    set_left(e, 0)
    prev = len(e.events)
    e.step(set())
    assert int(e.vars["scene.room_id"]) == vals[idx]
    assert int(e.vars["player.world_x"]) == (vals[idx + 1] | (vals[idx + 2] << 8))
    assert int(e.vars["player.screen_y"]) == vals[idx + 3]
    evs = new_events(e, prev)
    assert any(ev["event"] == "scene.special_warp" for ev in evs)
    # Right edge path uses +4 record offset.
    s2 = controlled_entry(rid)
    e2 = s2.engine
    e2.vars["player.world_x"] = 250
    e2.vars["player.screen_x"] = 0xF5
    set_left(e2, 0)
    e2.step(set())
    assert int(e2.vars["scene.room_id"]) == vals[idx + 4]
    assert int(e2.vars["player.world_x"]) == (vals[idx + 5] | (vals[idx + 6] << 8))
    assert int(e2.vars["player.screen_y"]) == vals[idx + 7]


def test_region_screen_shift_f50a_room13():
    s = controlled_entry(0x13)
    e = s.engine
    e.vars["player.world_x"] = 200
    e.vars["player.screen_y"] = 180
    e.vars["player.screen_y_prev"] = 180
    prev = len(e.events)
    e.step(set())
    assert int(e.vars["player.submode"]) == 2
    assert int(e.vars["script.decor_state_b1"]) == 156
    assert int(e.vars["player.mode"]) == 1  # meter add $61 saturates
    evs = new_events(e, prev)
    sh = [ev for ev in evs if ev["event"] == "script.region_screen_shift"]
    assert sh and sh[0]["values"]["new_b1"] == 156
    # Outside the x window no shift occurs.
    s2 = controlled_entry(0x13)
    e2 = s2.engine
    e2.vars["player.world_x"] = 50
    e2.vars["player.screen_y"] = 180
    e2.step(set())
    assert int(e2.vars["script.decor_state_b1"]) != 156


def test_ppu_chr_packet_animation_f9f5_tiles_b8_to_bb():
    addrs = set()
    tiles = set()
    for frame_phase in (0, 1, 2, 3):
        s = controlled_entry(0x13)
        e = s.engine
        e.vars["frame"] = frame_phase
        prev = len(e.events)
        e.step(set())
        writes = [ev for ev in e.events[prev:] if ev.get("event") == "ppu.chr_write"]
        for w in writes:
            addr = int(w["values"]["addr"]); data = w["values"]["data"]
            addrs.add(addr); tiles.add((addr - 0x1000) // 16)
            assert len(data) == 16
        assert len(writes) >= 2
    # F9F5 writes two 16-byte packets into pattern table 1, tiles BA/BB on even frames and B8/B9 on odd.
    assert {0xB8, 0xB9, 0xBA, 0xBB} <= tiles
    assert 0x1B80 in addrs or 0x1B90 in addrs


def test_overlay_bbc8_and_rug_and_winch_events_are_deterministic():
    def run(rid):
        s = controlled_entry(rid)
        e = s.engine
        evs = []
        hashes = []
        for t in range(1, 31):
            prev = len(e.events)
            e.step(set())
            hashes.append(e.state_hash())
            evs.extend(ev["event"] for ev in new_events(e, prev))
        return hashes, evs, s.presentation_state_hash()
    h1, ev1, p1 = run(0x13)
    h2, ev2, p2 = run(0x13)
    assert h1 == h2 and ev1 == ev2 and p1 == p2
    assert "oam.bank0_draw" in ev1 and "ppu.chr_write" in ev1
    # Room 0x1D winch/portcullis script handler kind exists and runs without error.
    s = controlled_entry(0x1D)
    e = s.engine
    kinds = {x.get("kind") for x in (SCENES[0x1D].get("room_script_stream") or {}).get("entries", [])}
    assert {"winch_8e75", "portcullis_draw_8fef", "region_screen_shift"} <= kinds
    prev = len(e.events); e.step(set())
    assert any(ev["event"] in ("oam.bank0_draw", "script.region_screen_shift", "ppu.patch_applied")
               for ev in new_events(e, prev))


def test_all_bank0_new_kinds_are_modeled_and_no_unmodeled_stream_entries():
    new_kinds = set(IR_DATA["extensions"]["phase32_35"]["new_script_entry_kinds"])
    assert len(new_kinds) == 49
    stream_kinds = {e.get("kind") for s in IR_DATA["scenes"] for e in (s.get("room_script_stream") or {}).get("entries", [])}
    assert new_kinds <= stream_kinds
    for s in IR_DATA["scenes"]:
        for e in (s.get("room_script_stream") or {}).get("entries", []):
            assert "unmodeled" not in str(e.get("kind", ""))
