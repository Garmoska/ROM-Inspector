"""Deterministic builder for the Phase 11 Game IR v0.11.0 document.

Starts from the verified Phase 10 v0.10.0 document and applies additive Phase 11
extensions justified by the extended natural-input route through Room 0x0D and
the right side of Room 0x0E, the generic auxiliary room-script stream, and the
differentially verified bank-8 APU driver register model.
"""
from __future__ import annotations

import copy
import hashlib
import json, re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
from game_ir.systems.audio_driver import ApuDriverCore, CHANNEL_OFFSETS, FIELD_OFFSETS  # noqa: E402

PHASE10_IR = REPO_ROOT / "output/semantic-model-v2/phase-10/vertical_slice/game_ir.json"
PHASE11 = REPO_ROOT / "output/semantic-model-v2/phase-11"
OUT_DIR = PHASE11 / "vertical_slice"
MANIFEST = OUT_DIR / "resource_manifest.json"
ROM = REPO_ROOT / "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"


def jwrite(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=False) + "\n", encoding="utf-8")


def lit(v): return {"lit": int(v)}
def var(v): return {"var": v}
def set_(t, v): return {"op": "set", "target": t, "value": v}
def cmp(l, op, r, width=8, signed=False, ll=None, rl=None):
    left = lit(ll) if ll is not None else var(l)
    right = lit(rl) if rl is not None else var(r)
    return {"kind": "compare", "left": left, "op": op, "right": right, "width": width, "signed": signed}
def if_(cond, then, else_=None):
    d = {"op": "if", "cond": cond, "then": then}
    if else_ is not None: d["else"] = else_
    return d
def call(p): return {"op": "call", "process": p}
def vdef(vid, typ, init, desc, evidence, ram=None, ram_hi=None, ephemeral=False):
    d = {"id": vid, "type": typ, "init": init, "description": desc, "evidence": evidence}
    if ram: d["ram_address"] = ram
    if ram_hi: d["ram_address_high"] = ram_hi
    if ephemeral: d["ephemeral"] = True
    return d


def load_audio_tables_from_assets(assets: Path) -> dict:
    def vals(name):
        return json.loads((assets / "tables" / f"{name}.json").read_text(encoding="utf-8"))["values"]
    t = {}
    for ch in range(4):
        t[f"song_ch{ch}_lo"] = vals(f"audio_song_ch{ch}_lo")
        t[f"song_ch{ch}_hi"] = vals(f"audio_song_ch{ch}_hi")
    t.update({
        "pattern_ptr_lo": vals("audio_pattern_ptr_lo"), "pattern_ptr_hi": vals("audio_pattern_ptr_hi"),
        "tempo": vals("audio_tempo"), "period_low": vals("audio_period_low"), "period_high": vals("audio_period_high"),
        "arp_pointers": vals("audio_arp_pointers"), "arp_sequences": vals("audio_arp_sequences"),
        "music_instruments": vals("audio_music_instruments"), "sfx_instruments": vals("audio_sfx_instruments"),
        "pattern_region": vals("audio_pattern_region"), "sfx_fixed_table": vals("audio_sfx_fixed_table"),
        "sfx_channel_fixed": vals("audio_sfx_channel_fixed"), "sfx_channel_by_song": vals("audio_sfx_channel_by_song"),
        "pattern_region_base_cpu": 0x9CF8, "arp_sequences_base_cpu": 0x9990, "arp_pointers_base_cpu": 0x997A,
        "music_instruments_base_cpu": 0xADB1, "sfx_instruments_base_cpu": 0x9C32, "sfx_fixed_table_base_cpu": 0xFF00,
    })
    return t


def derive_audio_initial_state(tables: dict) -> bytearray:
    """Warm-start the static driver model from the observed boot/song-request timeline.

    Song requests: frame 307 ($EFF0 song 1 title), frame 620 (song 0 transition),
    frame 845 (song 11 Room 0 entry, applied after that frame's driver tick).
    The NMI sound driver first runs at frame 341 and is absent at frame 342
    (observed 93A2 execution timeline); it runs every frame 343..899.
    No SFX is triggered before frame 899.  No capture byte is read.
    """
    d = ApuDriverCore(tables)
    for f in range(1, 900):
        if f == 307:
            d.eff0(1)
        if f == 341 or (f > 341 and f != 342):
            d.tick()
        if f == 620:
            d.eff0(0)
        if f == 845:
            d.eff0(11)
    return bytearray(d.state)


def build() -> dict:
    ir = copy.deepcopy(json.loads(PHASE10_IR.read_text(encoding="utf-8")))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assets = OUT_DIR / "assets"
    res_recs = {r["resource_id"]: r for r in manifest["resources"]}

    ir["ir_version"] = "0.11.0"
    ir["project"]["title"] = "The Fantastic Adventures of Dizzy (NES) — World Graph, Auxiliary Room Scripts and APU Driver Model"
    ir["project"]["reconstruction"].update({
        "phase": 11,
        "slice_id": "room0e_world_graph_room0d_aux_scripts_audio",
        "name": "Room 0/0x0E/0x0D natural route, generic auxiliary scripts and APU register/driver model",
        "generator": "tools/game_ir/build_phase11.py",
        "ir_status": "verified_extension",
    })

    # ---------------------------------------------------------------- state variables
    vars_ = list(ir["state"]["variables"])
    existing = {v["id"]: v for v in vars_}
    def add_var(d):
        if d["id"] not in existing:
            vars_.append(d); existing[d["id"]] = d
    def upd_var(vid, **kw):
        v = existing[vid]
        v.update(kw)

    add_var(vdef("script.flag_word6", "u8", 255,
                 "Room-script T02 visited-flag byte 6 ($077A); $C200[T02 index] selects byte 6 for Room 0x0D entries 49-52 and $F918[index&7] selects bits 1..4.",
                 ["fixed:$C200+49..52 = 6", "fixed:$F918", "bank1:$9167-$918F", "validation:Room 0x0D natural probe frames 2280-2450"], "$077A"))
    for gi in range(8):
        add_var(vdef(f"secret.flag_byte{gi}", "u8", 255,
                     f"Hidden-secret availability bitfield byte {gi} ($074F+{gi}); 1=available, cleared by XOR when collected (bank13 $B31F/$FC53/$FC74).",
                     ["bank13:$B31F-$B3CC", "fixed:$FC53-$FC8C", "fixed:$F920-$F92F new-game init to FF"], f"${0x074F + gi:04X}"))
    add_var(vdef("loader.short_load", "u8", 0,
                 "Semantic flag for an exit-list (player_update-triggered) room load: the blocking $C500 load completes in 13 ticks (one vblank sooner than the 14-tick scripted-transition load). Cleared by scene_load_ready.",
                 ["validation:natural exit loads frames 1979-1993, 2094-2108, 2279-2293"], ephemeral=False))
    add_var(vdef("loader.exit_resume", "u8", 0,
                 "Semantic flag: next normal tick resumes after an exit-list load at the post-player_update point (hidden secrets/T02/decor/script stream run, but input/frame increment/scroll/player_update are skipped for that frame).",
                 ["validation:natural exit resume frame 1993/2108 (T02 dispatch with player unchanged, frame counter frozen)"], ephemeral=False))
    add_var(vdef("loader.nmi_skip", "u8", 0,
                 "Semantic timing flag: on the next exit-load resume tick, suppress NMI-equivalent work (meter tick, deferred song/audio driver/APU writes) for one frame. Set by exit_transition_check when the selected exit record declares resume_nmi_skip_world_x_lt and the commit world_x is below it; cleared on resume. Evidence: original NMI entry $D427 absent and zero APU writes at frame 2108 (Room 0x0D bottom->Room 0x0E at world_x 526) versus normal NMI at frames 1993/2293/2536; see world_graph/discrepancy register for the residual timing-model limitation.",
                 ["fixed:$D427-$D432 NMI entry", "validation:frame 2108 missed NMI after exit load", "phase11:audio differential"], ephemeral=False))
    add_var(vdef("tmp.exit_kind", "u8", 0, "Ephemeral exit-transition kind (1 top, 2 bottom) written by exit_transition_check.", ["tools/game_ir/build_phase11.py"], ephemeral=True))
    add_var(vdef("script.ae0b_timer", "u8", 0,
                 "Room 0x0E auxiliary script $AE0B timer byte ($0748); set only by the unobserved prize branch, 0 in all verified gameplay.",
                 ["bank0:$AE0B-$AE9E", "fixed:$F84C-$F882"], "$0748"))
    for rid in (18, 51):
        add_var(vdef(f"t13.record_{rid:02d}_active", "u8", 1,
                     f"Persistent T13 active flag for Room 0x0D record {rid} (compact RAM byte $05CD+5*{rid}+3 != 0; not restored on room changes).",
                     [f"phase7:t13_object_graphics.records[{rid}]", "bank0:$89CC-$8A62", "bank0:$888D-$8965"], f"${0x05CD + 5*rid + 3:04X}"))
    # handler-6 state bytes ($04EF-$04F2) shared RAM, zero-initialised at boot
    for suffix, off, desc in [
        ("x_lo", 0x04EF, "T02 handler-6 state X low byte ($04EF; state pointer $D5 from $8650)"),
        ("x_hi", 0x04F0, "T02 handler-6 state X high byte ($04F0)"),
        ("dir", 0x04F1, "T02 handler-6 movement direction ($04F1: 1 right, $FF left)"),
        ("timer", 0x04F2, "T02 handler-6 move interval counter ($04F2)"),
    ]:
        add_var(vdef(f"t02.room13.h6_p3.{suffix}", "u8", 0, desc,
                     ["bank1:$8650-$8656 state pointer $04E5", "bank1:$9734-$985F", "validation:Room 0x0D probe $04EF-$04F2"], f"${off:04X}"))
    # T13 records Room 0x0E record 7/11/26/52/60 vars already exist; Room13 additions above.
    # audio driver state
    tables = load_audio_tables_from_assets(assets)
    init_state = derive_audio_initial_state(tables)
    add_var(vdef("audio.driver.tempo_reload", "u8", init_state[0x32],
                 "APU driver tempo reload byte ($0332), reloaded from the song tempo table on new-song init.",
                 ["bank8:$948D-$9490", "bank8:$94A7-$94AA", "phase11:boot warmup derivation frame 899"], "$0332"))
    add_var(vdef("audio.driver.tempo_counter", "u8", init_state[0x33],
                 "APU driver tempo tick counter ($0333): gate for per-channel duration decrement and tempo reload.",
                 ["bank8:$944D-$9452", "bank8:$94A2-$94AA", "phase11:boot warmup derivation frame 899"], "$0333"))
    add_var(vdef("audio.driver.song_request", "u8", init_state[0x00],
                 "APU driver song command byte ($0300): 0 silence, $AB loaded sentinel, other value triggers new-song init on next driver tick.",
                 ["fixed:$EFF0-$F003", "bank8:$93E4-$93F3", "bank8:$945A-$9495", "phase11:boot warmup derivation frame 899"], "$0300"))
    for idx, x in enumerate(CHANNEL_OFFSETS):
        for field, off in FIELD_OFFSETS.items():
            vid = f"audio.ch{idx}.{field}"
            add_var(vdef(vid, "u8", init_state[off + x],
                         f"APU driver channel {idx} (X={x}) {field} ($0300+${off + x:02X}); bank-8 driver state, init derived from static boot warmup to frame 899.",
                         ["bank8:$9302-$93B3", "bank8:$93E4-$9961", "phase11:audio register differential"], f"${0x0300 + off + x:04X}"))
    # check/update existing shared globals to the derived values
    for vid, off in (("audio.current_song", 0xCE), ("last_sfx_id", 0xD5)):
        if existing[vid]["init"] != init_state[off]:
            raise SystemExit(f"derived audio init mismatch for {vid}: IR {existing[vid]['init']} vs derived {init_state[off]}")
    ir["state"]["variables"] = vars_
    var_ids = {v["id"] for v in vars_}

    # ---------------------------------------------------------------- old player_update fixes
    procs = ir["behaviors"]["procedures"]
    pu = procs["player_update"]["steps"]
    # (1) upward ceiling collision: rooms >=8 except 0x13/0x17/0x20/0x21 always probe y-26; room<8 only when y<56
    ceil_patched = False
    def walk_ceiling(steps):
        nonlocal ceil_patched
        for ins in steps:
            if ins.get("op") == "if":
                c = ins.get("cond", {})
                if (c.get("kind") == "compare" and c.get("left") == {"var": "player.screen_y"}
                        and c.get("op") == "lt" and c.get("right") == {"lit": 56}):
                    ins["cond"] = {"kind": "any", "conditions": [
                        {"kind": "compare", "left": {"var": "player.screen_y"}, "op": "lt", "right": {"lit": 56}, "width": 8, "signed": False},
                        {"kind": "all", "conditions": [
                            {"kind": "compare", "left": {"var": "scene.room_id"}, "op": "ge", "right": {"lit": 8}, "width": 8, "signed": False},
                            {"kind": "not", "condition": {"kind": "any", "conditions": [
                                {"kind": "compare", "left": {"var": "scene.room_id"}, "op": "eq", "right": {"lit": v}, "width": 8, "signed": False}
                                for v in (0x13, 0x17, 0x20, 0x21)]}},
                        ]},
                    ]}
                    ceil_patched = True
                    return
                walk_ceiling(ins.get("then", []))
                if ceil_patched: return
                walk_ceiling(ins.get("else", []))
                if ceil_patched: return
            elif ins.get("op") == "while":
                walk_ceiling(ins.get("body", []))
                if ceil_patched: return
    walk_ceiling(pu)
    if not ceil_patched:
        raise SystemExit("player_update ceiling block not found")
    # (2) replace the old unresolved-behaviour + lock reset tail with the real exit-list check
    exit_op = {
        "op": "exit_transition_check",
        "room_id_var": "scene.room_id", "player_world_x_var": "player.world_x",
        "player_screen_y_var": "player.screen_y", "anim_state_var": "player.anim_state",
        "submode_var": "player.submode", "vel_y_var": "player.vel_y", "lock_var": "player.lock",
        "result_var": "tmp.result", "out_exit_kind_var": "tmp.exit_kind",
        "loading_var": "scene.loading", "ticks_left_var": "scene.load_ticks_left",
        "desired_song_var": "audio.desired_song", "countdown_var": "audio.song_countdown",
        "song_table": "table.song_request_by_room", "score_var": "score",
        "visited_vars": [f"progress.visit_byte{i}" for i in range(8)],
        "group_table": "table.room_visit_group", "mask_table": "table.room_visit_bit_masks",
        "score_add": 10, "score_digits": 4, "scroll_fine_var": "scroll.fine",
        "short_load_var": "loader.short_load",
        "nmi_skip_var": "loader.nmi_skip",
    }
    replaced = False
    for i, ins in enumerate(pu):
        if ins.get("op") == "if" and "unresolved_behavior" in json.dumps(ins) and '"lit": 5' in json.dumps(ins):
            pu[i] = exit_op
            replaced = True
            # the following lock=0 set is absorbed by the exit op
            if i + 1 < len(pu) and pu[i + 1].get("op") == "set" and pu[i + 1].get("target") == "player.lock":
                del pu[i + 1]
            break
    if not replaced:
        raise SystemExit("player_update unresolved code 5 tail not found")
    procs["player_update"]["description"] += " Phase 11: room-dependent ceiling probe ($854D-$8595; rooms >=8 always probe y-26) and exit-list transition check ($8385-$83F0)."

    # ---------------------------------------------------------------- instruction-level v0.11 changes
    # scene load apply header: adjust world_x from old/new start_coord when spawn_adjust_flag==0
    for p in procs.values():
        stack = list(p["steps"])
        while stack:
            ins = stack.pop()
            if ins.get("op") == "scene_load_apply_header":
                ins["adjust_world_x"] = True
                ins["world_x_var"] = "player.world_x"
            if ins.get("op") == "scene_load_tick":
                ins["short_load_var"] = "loader.short_load"
            if ins.get("op") == "scene_load_ready":
                ins["short_load_var"] = "loader.short_load"
                ins["exit_resume_var"] = "loader.exit_resume"
            if ins.get("op") == "if": stack += ins.get("then", []) + ins.get("else", [])
            if ins.get("op") == "while": stack += ins.get("body", [])
    # T02 room-enter init-handler scan runs on load step 1 (after header / before C500 stream)
    sls = procs["scene_load_step"]["steps"]
    for ins in sls:
        if ins.get("op") == "if":
            for sub in ins.get("then", []):
                if sub.get("op") == "scene_load_apply_header":
                    ins["then"].append({"op": "t02_init_handlers", "state_byte_vars": [
                        "t02.room0e.param25.y", "t02.room0e.param25.dir",
                        "t02.room0e.param26.y", "t02.room0e.param26.dir",
                        "t02.room0e.param27.y", "t02.room0e.param27.dir",
                        "t02.room0e.param28.y", "t02.room0e.param28.dir",
                        "t02.room0e.param29.y", "t02.room0e.param29.dir"]})
    # ready at step 14 normally, or at step 13 for the one-vblank-shorter exit-load path
    for ins in procs["scene_load_step"]["steps"]:
        if ins.get("op") == "if" and ins.get("then") and ins["then"][0].get("op") == "scene_load_ready":
            c14 = ins["cond"]
            ins["cond"] = {"kind": "any", "conditions": [
                c14,
                {"kind": "all", "conditions": [
                    {"kind": "compare", "left": {"var": "loader.short_load"}, "op": "ne", "right": {"lit": 0}, "width": 8, "signed": False},
                    {"kind": "compare", "left": {"var": "tmp.load_step"}, "op": "eq", "right": {"lit": 13}, "width": 8, "signed": False},
                ]},
            ]}
    procs["scene_load_step"]["description"] += " Step 1 also runs the $868F T02 init-handler scan ($9FA9; handler-6 $969A writes its max-x/dir bytes into the shared $D5 state area when present). Exit-list loads (loader.short_load=1) complete after 13 blocking ticks (ready at step 13)."

    # deferred song: EFF0 also sets $0300 and emits its APU writes
    procs["nmi_tick"]["steps"] = [
        call("meter_tick"),
        {
            "op": "audio_deferred_song_tick",
            "desired_var": "audio.desired_song", "current_var": "audio.current_song",
            "countdown_var": "audio.song_countdown",
            "song_request_var": "audio.driver.song_request",
            "song_resources": {"2": None, "8": None, "11": "audio.music_song_11"},
        },
        {"op": "audio_driver_tick"},
    ]
    procs["nmi_tick"]["description"] = (
        "NMI-equivalent work on every tick including loading ticks: $F374 meter tick (may request SFX 19 via $F98D), "
        "$03D0 deferred song countdown -> $EFF0 (sets $0300 and writes $4011=0/$4015=$0F), then bank-8 $93A2 driver "
        "tick producing deterministic channel state and APU register-write events.")
    procs["nmi_tick"]["evidence"] = ["fixed:$D4CD", "fixed:$D4E9-$D518", "fixed:$EFF0-$F003", "bank8:$93A2-$9961",
                                     "validation:audio capture frames 900-2900"]

    # meter_tick / t02 meter core: last_sfx target already; no signature change needed.
    # Build generic room_scripts procedure from bindings.
    meter_cfg = {
        "value_var": "meter.value", "display_var": "meter.display", "timer_var": "meter.timer",
        "mode_var": "player.mode", "clear_vars": ["accel", "dir.request", "input.left", "input.right"],
        "sound_id": 19, "hud_refresh_event": "hud.refresh", "decor_state_var": "player.b5",
        "decor_state_on_increment": 8, "sound_target_var": "last_sfx_id",
    }
    # Reuse exact Phase 10 b8c5 and world_objects instruction configs
    def find_ins(steps, op):
        st = list(steps)
        while st:
            x = st.pop()
            if x.get("op") == op: return x
            if x.get("op") == "if": st += x.get("then", []) + x.get("else", [])
            if x.get("op") == "while": st += x.get("body", [])
        raise KeyError(op)
    b8c5_ins = find_ins(procs["ambient_b8c5_tick"]["steps"], "b8c5_ambient_tick")
    wo_ins = find_ins(procs["world_objects"]["steps"], "world_objects_tick")
    def strip_op(d, op): return {k: v for k, v in d.items() if k != "op"}
    ambient_cfg = strip_op(b8c5_ins, "b8c5_ambient_tick")
    t13_cfg = strip_op(wo_ins, "world_objects_tick")
    # world_objects procedure uses generic "scene.room_id" binding? check and keep
    room_scripts_proc = {
        "description": "Generic $F482/$F48A auxiliary room-script stream dispatch over scene.room_script_stream entries (F4E1/$87E4 meter objects, $B88B B8C5 ambient, $9390 ambient overlap cooldown + SFX 6, $AE0B region meter effect, $8966 T13 slot scan, $F4B8 OAM priority pass and $BDE3 room-ready banner as presentation-only).",
        "evidence": ["fixed:$F482-$F4B7", "fixed:$F4E1-$F507", "bank0:$87E4-$882C", "bank0:$B88B-$BA4B", "bank0:$9390-$93DC",
                     "bank0:$AE0B-$AEA0", "bank0:$8966-$89CC", "fixed:$F4B8-$F4DA", "bank8:$B8A3-$B8D0", "bank0:$BDE3-$BE04"],
        "steps": [{
            "op": "room_scripts_tick",
            "room_id_var": "scene.room_id", "frame_var": "frame",
            "player_world_x_var": "player.world_x", "player_screen_y_var": "player.screen_y",
            "player_anim_state_var": "player.anim_state", "player_anim_index_var": "player.anim_index",
            "input_raw_var": "input_raw", "left_x_var": "scroll.left_x", "left_x_hi_var": "scroll.left_x_hi",
            "queue_b3_var": "queue.b3", "last_sfx_var": "last_sfx_id", "result_var": "tmp.result",
            "sfx_ambient_resource": "audio.sfx_6",
            "meter": meter_cfg, "ambient": ambient_cfg, "t13": t13_cfg,
            "vars": {
                "ambient_lock_var": "ambient.lock", "ambient_cooldown_var": "ambient.cooldown",
                "ambient_room_var": "ambient.room", "ambient_x_lo_var": "ambient.x_lo",
                "ambient_x_hi_var": "ambient.x_hi", "ambient_y_var": "ambient.y",
                "ambient_effect_var": "ambient.effect", "ae0b_timer_var": "script.ae0b_timer",
            },
        }],
    }
    procs["room_scripts"] = room_scripts_proc
    procs["hidden_secrets"] = {
        "description": "Bank-13 $B31F hidden-secret scan (main loop $EF88-$EF9C, after player_update and before T02 dispatch): checks secret availability bitfield $074F-$0756 via $C200/$F918, screen-space overlap box ((sx-px+$14)<$20, (sy-py+$1E)<$10), clears the bit, adds +10 score ($D3F4 A=1,Y=2) and requests SFX 20 ($F98D A=20). Presentation drawing, popup and $0590 cooldown are not mapped.",
        "evidence": ["fixed:$EF88-$EF9C", "bank13:$B31F-$B3CC", "fixed:$FC53-$FC8C", "fixed:$D3F4", "fixed:$F98D", "validation:SFX20/score+10 frame 1812"],
        "steps": [{"op": "hidden_secrets_tick", "room_id_var": "scene.room_id",
                   "player_screen_x_var": "player.screen_x", "player_screen_y_var": "player.screen_y",
                   "left_x_var": "scroll.left_x", "left_x_hi_var": "scroll.left_x_hi",
                   "secret_flags": [f"secret.flag_byte{i}" for i in range(8)],
                   "group_table": "table.room_visit_group", "mask_table": "table.room_visit_bit_masks",
                   "room_table": "table.secret_rooms", "x_lo_table": "table.secret_x_lo",
                   "x_hi_table": "table.secret_x_hi", "y_table": "table.secret_y",
                   "score_var": "score", "score_add": 10, "score_digits": 4,
                   "sfx_id": 20, "sfx_resource": None}],
    }

    # top-level tick: modify the normal-frame else list (loading branch above stays unchanged)
    tick_steps = ir["behaviors"]["tick"]
    else_list = None
    for ins in tick_steps:
        if ins.get("op") == "if" and len(ins.get("then", [])) == 1 and ins["then"][0].get("process") == "scene_load_step":
            else_list = ins["else"]
            break
    if else_list is None:
        raise SystemExit("tick loading/else structure not found")
    # main-loop order for v0.11 normal frames:
    #   if loader.exit_resume: clear flags (no input sample/frame increment/scroll/player_update)
    #   else: sample_input; frame++; scroll_follow; player_update; if loading: return
    #   hidden_secrets; t02_dispatch; ambient_decor_tick; room_scripts; inventory_and_use
    normals = [
        {"op": "sample_input", "target": "input_raw"},
        {"op": "add", "target": "frame", "value": {"lit": 1}, "width": 8},
        call("scroll_follow"),
        call("player_update"),
        if_(cmp("scene.loading", "ne", None, rl=0), [{"op": "return"}]),
    ]
    resume = [
        # Original resumes post-player_update without re-sampling input (input_raw holds the
        # previous value; observed frame 2536: raw 1 with no buttons, drops to 0 at frame 2537).
        set_("loader.exit_resume", lit(0)),
        set_("loader.nmi_skip", lit(0)),
    ]
    new_else = [
        if_(cmp("loader.exit_resume", "ne", None, rl=0), resume, normals),
        call("hidden_secrets"),
        call("t02_dispatch"),
        call("ambient_decor_tick"),
        call("room_scripts"),
        call("inventory_and_use"),
    ]
    # the previous loop also inserted call hidden_secrets/loading-return at top level in earlier draft; remove any stray top-level calls
    # NMI-equivalent work is suppressed on an exit-resume tick when loader.nmi_skip is set.
    tick_steps[:] = [ins for ins in tick_steps if not (ins.get("op") == "call" and ins.get("process") == "hidden_secrets")]
    for i, ins in enumerate(tick_steps):
        if ins.get("op") == "call" and ins.get("process") == "nmi_tick":
            tick_steps[i] = {"op": "if", "cond": {"kind": "all", "conditions": [
                {"kind": "compare", "left": {"var": "loader.exit_resume"}, "op": "ne", "right": {"lit": 0}, "width": 8, "signed": False},
                {"kind": "compare", "left": {"var": "loader.nmi_skip"}, "op": "ne", "right": {"lit": 0}, "width": 8, "signed": False},
            ]}, "then": [], "else": [{"op": "call", "process": "nmi_tick"}]}
            break
    for ins in tick_steps:
        if ins.get("op") == "if" and len(ins.get("then", [])) == 1 and ins["then"][0].get("process") == "scene_load_step":
            ins["else"] = new_else
    # also make sure no stale top-level loading-return if from draft
    tick_steps[:] = [ins for ins in tick_steps if not (ins.get("op") == "if" and "scene.loading" in json.dumps(ins) and ins.get("then") == [{"op": "return"}])]
    # tidy old procedures that are now superseded for v0.11 (keep definitions for backwards-style reference; not called)
    procs["ambient_b8c5_tick"]["description"] += " (v0.11 executes this logic through room_scripts_tick at the $A790 stream position.)"
    procs["world_objects"]["description"] += " (v0.11 executes this scan through room_scripts_tick at the $8966 stream position.)"

    # ---------------------------------------------------------------- resources additions
    res = ir["resources"]
    def add_table(rid):
        rec = res_recs[rid]
        res["tables"].append({
            "id": rid, "path": rec["destination_path"], "format": "json_object_with_values_array",
            "element_type": "u8", "length": json.loads((OUT_DIR / rec["destination_path"]).read_text(encoding="utf-8"))["length"],
            "evidence": rec["evidence_refs"][:4],
        })
    for rid in sorted(res_recs):
        if rid.startswith("table.") and rid not in {t["id"] for t in res["tables"]}:
            if rid in ("table.t02_handler6_meters",) or rid.startswith("table.audio_") or rid.startswith("table.aux_script_stream_") or rid.startswith("table.secret_"):
                add_table(rid)
    # new audio descriptors and sfx events
    for rid in ("audio.sfx_6", "audio.sfx_19"):
        rec = res_recs[rid]
        res["audio"].append({"id": rid, "kind": "sfx", "path": rec["destination_path"],
                             "format": "json_sfx_descriptor", "evidence": rec["evidence_refs"]})
    for item in ({"resource": "audio.sfx_6", "sfx_id": 6}, {"resource": "audio.sfx_19", "sfx_id": 19}):
        if item not in ir["audio"]["sfx_events"]:
            ir["audio"]["sfx_events"].append(item)
    # file resource placeholder for Room 13 tilemap (CHR not reconstructed)
    res["files"].append({
        "id": "chr.room13_placeholder", "type": "chr_ram_image", "path": "assets/graphics/chr_room0e.bin",
        "format": "nes_2bpp_chr_2_pattern_tables", "sha256": res_recs["chr.room0e"]["sha256"],
        "byte_length": 8192,
        "evidence": ["phase11:Room 13 CHR not reconstructed; placeholder satisfies tilemap resource reference only"],
        "notes": "NOT a Room 13 CHR reconstruction. Rendering checkpoints are excluded while in Room 0x0D; gameplay collision/state use tilemap.room13 collision layer.",
    })
    # tilemap Room13
    tm_ev = res_recs["tilemap.room13.tiles"]["evidence_refs"] + ["phase11:Room 13 collision map"]
    res["tilemaps"].append({
        "id": "tilemap.room13", "kind": "background", "width_tiles": 276, "height_tiles": 24,
        "tiles_path": "assets/tilemaps/room13_tiles.bin", "tiles_format": "u8_tile_ids_row_major",
        "attributes_path": "assets/tilemaps/room13_attributes.bin", "attributes_format": "u8_attribute_bytes",
        "collision_path": "assets/tilemaps/room13_collision.bin", "collision_format": "u8_solid_flags_row_major",
        "tileset_ref": "chr.room13_placeholder", "pattern_table": 1, "palette_ref": "palette.room13_bg",
        "evidence": tm_ev, "notes": "Room 0x0D 276x24 background/collision decoded generically; CHR/presentation not reconstructed, collision verified through natural traversal.",
    })
    for rel, pid, colors_src in [("palettes/bg_room13.json", "palette.room13_bg", "bg"),
                                  ("palettes/sprite_room13.json", "palette.room13_sprites", "sprite")]:
        doc = json.loads((OUT_DIR / "assets" / rel).read_text(encoding="utf-8"))
        res["palettes"].append({
            "id": pid, "path": f"assets/{rel}", "format": doc["format"],
            "evidence": doc["evidence_refs"],
        })

    # ---------------------------------------------------------------- scenes
    scenes = {sc["id"]: sc for sc in ir["scenes"]}
    room0 = scenes["room_0"]; room0e = scenes["room_0e"]
    # exit lists
    room0["exit_lists"] = {
        "top": {"list_pointer_cpu": "$C73C", "records": [
            {"threshold": 65535, "target_room": 255, "record_cpu": "$C73C", "target_scene": None, "modeled": False,
             "evidence": ["phase7:exit_lists[0x00][0]", "fixed:$C713-$C73B"]}],
            "evidence": ["phase7:exit_lists[0x00]", "fixed:$03DB/$03DC header load", "bank0:$83A0-$83C7"]},
        "bottom": {"list_pointer_cpu": "$C73F", "records": [
            {"threshold": 65535, "target_room": 122, "record_cpu": "$C73F", "target_scene": None, "modeled": False,
             "evidence": ["phase7:exit_lists[0x00][1]", "phase7:special_stubs $7A-$7F", "fixed:$C713-$C73B"]}],
            "evidence": ["phase7:exit_lists[0x00]", "fixed:$03DD/$03DE header load", "bank0:$83CA-$83F0"]},
    }
    room0e["exit_lists"] = {
        "top": {"list_pointer_cpu": "$C763", "records": [
            {"threshold": 65535, "target_room": 13, "record_cpu": "$C763", "target_scene": "room_13", "modeled": True, "load_ticks": 13,
             "evidence": ["phase7:exit_lists[0x0E][0]", "fixed:$C713-$C73B", "validation:natural Room 0x0E top exit frame 1979"]}],
            "evidence": ["phase7:exit_lists[0x0E]", "fixed:$03DB/$03DC header load", "bank0:$83A0-$83C7", "validation:frames 1979, 2279"]},
        "bottom": {"list_pointer_cpu": "$C766", "records": [
            {"threshold": 65535, "target_room": 15, "record_cpu": "$C766", "target_scene": None, "modeled": False,
             "evidence": ["phase7:exit_lists[0x0E][1]", "validation:natural Room 0x0E bottom exit frame 1843 (Room 15 reached; scene not reconstructed)"]}],
            "evidence": ["phase7:exit_lists[0x0E]", "fixed:$03DD/$03DE header load", "bank0:$83CA-$83F0", "validation:frames 1843-1858"]},
    }
    # room 0x0E out_of_scope / script stream
    room0e["out_of_scope"] = [
        "Room 0x0E bottom exit to Room 0x0F ($C766 threshold FFFF) is naturally reachable and observed (probe_botexit frames 1843-1858) but Room 0x0F is not reconstructed in v0.11.0; exit record target_scene is null/modeled false.",
        "B8C5 ambient effect sprite drawing ($BA4B-$BAC9), $87E4 two-sprite drawing and T13/ambient decorative OAM groups are presentation-only.",
        "T13 item-use jump table at bank0 $8C3D ($8BC0/$8C80 path when a pickup lands while queue slots 1-3 are all filled) is not reached and not modeled.",
        "T02 handler 1,4,5,7-12 outside Rooms 0, 0x0D, 0x0E are out of scope; handler 6 is modeled only for Room 0x0D param 3.",
        "Room 0x0E collision is exercised through the full tilemap; the original $DF48 9-column screen-map window is represented by direct lookup.",
        "Room 0x0E CHR-RAM T13 tile slot persistence across room changes remains a classified presentation difference (P10-DIFF-08).",
    ]
    # helper to build stream object from metadata
    rmeta = json.loads((OUT_DIR / "assets/metadata/room_scripts_room0_room0e_room13.json").read_text(encoding="utf-8"))["rooms"]
    def stream_obj(key, evidence_extra):
        m = rmeta[key]
        out_entries = []
        for e in m["entries"]:
            kind = e["kind"]
            params = dict(e["parameters"])
            if kind == "meter_bonus_object":
                if not ("world_x" in params and "screen_y" in params):
                    raise SystemExit("bad meter params")
                sem = "$F4E1 shim reads 3 parameter bytes (world_x lo/hi, screen_y) then switches to bank 0 and calls $87E4; visible when (world_x-left) high byte is 0; F81A overlap trigger_y=screen_y+8, half_x=9, y_extent=26; on overlap $F328(+2) meter add."
                pres = False
            elif kind == "ambient_b8c5":
                sem = "$B88B B8C5 ambient state machine executed at this stream position (every normal frame); drawing presentation-only."
                pres = False
            elif kind == "ambient_overlap_cooldown":
                sem = "$9390 checks player state $10, ambient lock/cooldown/queue B3/room/effect<8 and F84C box center (ambient.x+8, ambient.y) half 10x30; on overlap sets cooldown=$1C and calls $F98D(A=6)."
                pres = False
            elif kind == "region_meter_effect":
                sem = "$AE0B fixed region centre (1300,176) half 40x40 via F84C; dx=1300-world_x; for dx<3 calls $F328(+$60) (sets mode=1 in observed natural trigger); drawing and unreached score/prize branch ($C3/$C4==$A7AD) not modeled."
                pres = False
            elif kind == "t13_slot_scan":
                sem = "$8966 T13 slot setup/scan (scans 10 slots by $89CC; collectibles handled by world_objects_tick override)."
                pres = False
            elif kind == "oam_priority_pass":
                sem = "$F4B8 shim reads one priority threshold byte into $34, selects bank 8, runs $B8A3 loop setting OAM attribute bit 5 when bucket threshold < param; presentation-only, verified no mapped state or sound request."
                pres = True
            elif kind == "room_ready_banner":
                sem = "$BDE3 checks $074B room_ready; when not ready draws the banner/text and runs counters via jump table; when ready (v0.11 scenarios) it immediately returns to $F4AF. Presentation-only."
                pres = True
            else:
                raise SystemExit(f"unhandled script kind {kind}")
            out_entries.append({
                "id": f"{key}.script.{e['order']:02d}", "order": e["order"], "stream_offset": e["stream_offset"],
                "handler_shim_cpu": e["handler_shim_cpu"], "handler_cpu": e["handler_cpu"], "handler_bank": e["handler_bank"],
                "kind": kind, "parameters": params, "parameter_bytes_hex": e["parameter_bytes_hex"],
                "trigger": "every_normal_frame", "presentation_only": pres, "semantics": sem,
                "evidence": ["bank1:%s" % m["stream_cpu"], "fixed:$F482-$F4B7", "phase11:room_scripts metadata"] + evidence_extra,
            })
        return {
            "stream_cpu": m["stream_cpu"], "stream_bank": 1, "stream_resource": m["stream_resource"],
            "dispatch_cpu": "$F48A", "dispatch_bank": "fixed", "terminator_hex": "0000", "entries": out_entries,
            "evidence": ["fixed:$F482-$F4B7", "fixed:$F4E1-$F507", "bank1:%s" % m["stream_cpu"], "phase7:room_headers aux_pointer_2",
                         "phase11:room_scripts_room0_room0e_room13.json"] + evidence_extra,
        }
    room0["room_script_stream"] = stream_obj("room_0", ["validation:Room 0 initial BDE3 $074B=1 no-op"])
    room0e["room_script_stream"] = stream_obj("room_14", ["validation:natural frames 1586-2900"])

    # Room 0x0D scene
    room13 = copy.deepcopy(room0e)
    room13.update({
        "id": "room_13", "name": "Room 0x0D: forest, top exit from Room 0x0E", "room_id": 13,
        "width_tiles": 276, "height_tiles": 24,
        "background_tilemap_ref": "tilemap.room13", "collision_map_ref": "tilemap.room13",
        "sprite_palette_ref": "palette.room13_sprites",
        "room_scripts": [],
        "unmodeled_room_scripts": [],
        "load": {
            "loader": "ordinary_room_change", "ticks": 14, "width_blocks": 69, "start_coord": 0x8100,
            "script_table_start_index": 44, "script_table_end_index": 54,
            "stream_columns": 32, "adjust_iterations": 32, "ring_init": 32,
            "column_fine_mask": 7, "left_boundary_fine_mask": 31, "left_limit_map_col": 8,
            "queue_reset_a": [0, 1, 2, 3], "queue_reset_b": [0, 0, 0, 0],
            "t02_init_handlers": [
                {"handler_index": 0, "init_kind": "noop_no_advance", "enumeration_count": 5,
                 "evidence": ["bank1:$9FA9[0]=$9FC3 stub", "bank1:$868F-$86CD"]},
                {"handler_index": 2, "init_kind": "noop_no_advance", "enumeration_count": 2,
                 "evidence": ["bank1:$9FA9[2]=$9FC3 stub", "bank1:$868F-$86CD"]},
                {"handler_index": 3, "init_kind": "noop_no_advance", "enumeration_count": 2,
                 "evidence": ["bank1:$9FA9[3]=$9FC3 stub", "bank1:$868F-$86CD"]},
                {"handler_index": 6, "init_kind": "moving_meter_platform_init",
                 "table_resource": "table.t02_handler6_meters", "table_entry_index": 3, "table_stride": 8,
                 "evidence": ["bank1:$9FA9[6]=$969A", "bank1:$969A-$9723", "validation:Room 0x0D load frame 1980/2280 state $04E5-$04E7"]},
            ],
            "evidence": ["phase7:room_descriptor_inventory.json#room_headers[room_id=13]", "fixed:$C500-$C712",
                         "bank0:$83F2/$845E/$84EC-$852C", "validation:natural capture frames 1979-1994 (Room 0x0E -> Room 0x0D)"],
        },
        "camera": {"mode": "horizontal_follow", "viewport_width": 256, "viewport_height": 192, "follow_center_x": 128,
                   "initial_left_x": 196, "max_left_x": 1952,
                   "bounds_note": "Entry from Room 0x0E top exit yields world_x=452 then $C500 old-start(0x8080)-new-start(0x8100) adjustment -> 324, screen_y=187; 32-iteration centering yields left edge 196, map_col 14, ring_col 32, fine 4 (matches natural frame 1980+). max_left_x = 276*8-256 = 1952."},
        "out_of_scope": [
            "Room 0x0D CHR-RAM/background rendering is not reconstructed; gameplay collision and state are verified, rendering checkpoints exclude Room 0x0D.",
            "A5E1 scripted transition records 6 (source room 13 -> room 2, trigger 1904,136, flag index 6) and 14 (source room 13 -> room 3, trigger 1136,152, flag $FF) are statically present beyond the explored x range and are not modelled in the runtime; they are listed in the world graph as unresolved.",
            "Room 0x0D top exit (list pointer $C75D threshold FFFF -> room 12) is not modelled; bottom exit (list pointer $C760 -> room 0x0E) is modelled and verified.",
            "Room 0x0D T13 records 18 (x1610,y30) and 51 (x2380,y240) are represented generically but not reached; pickup semantics remain NOT_REACHED.",
        ],
    })
    room13["exit_lists"] = {
        "top": {"list_pointer_cpu": "$C75D", "records": [
            {"threshold": 65535, "target_room": 12, "record_cpu": "$C75D", "target_scene": None, "modeled": False,
             "evidence": ["phase7:exit_lists[0x0D][0]", "fixed:$C713-$C73B"]}],
            "evidence": ["phase7:exit_lists[0x0D]", "fixed:$03DB/$03DC header load", "bank0:$83A0-$83C7"]},
        "bottom": {"list_pointer_cpu": "$C760", "records": [
            {"threshold": 65535, "target_room": 14, "record_cpu": "$C760", "target_scene": "room_0e", "modeled": True, "load_ticks": 13,
             "resume_nmi_skip_world_x_lt": 1024,
             "evidence": ["phase7:exit_lists[0x0D][1]", "fixed:$C713-$C73B", "validation:natural Room 0x0D bottom exit frame 2094 and 2522", "validation:missed vblank NMI frame 2108 (commit world_x 526 < 1024); NMI present at frames 1993/2293/2536 and at commit world_x 1326 (frame 2522)", "discrepancy:threshold 1024 inferred from one observed skipped frame; cycle-exact vblank alignment not emulated"]}],
            "evidence": ["phase7:exit_lists[0x0D]", "fixed:$03DD/$03DE header load", "bank0:$83CA-$83F0", "validation:frames 2094, 2522"]},
    }
    room13["room_script_stream"] = stream_obj("room_13", ["validation:Room 0x0D natural probe frames 2280-2450"])
    # Room13 T02 handlers from phase7 inventory & metadata
    rm13 = json.loads((OUT_DIR / "assets/metadata/room13_metadata.json").read_text(encoding="utf-8"))
    h0 = list(json.loads((OUT_DIR / "assets/tables/t02_handler0_oscillating.json").read_text(encoding="utf-8"))["values"])
    h2 = list(json.loads((OUT_DIR / "assets/tables/t02_handler2_toggle.json").read_text(encoding="utf-8"))["values"])
    h3 = list(json.loads((OUT_DIR / "assets/tables/t02_handler3_toggle.json").read_text(encoding="utf-8"))["values"])
    c200 = list(json.loads((OUT_DIR / "assets/tables/room_visit_group.json").read_text(encoding="utf-8"))["values"])
    masks = list(json.loads((OUT_DIR / "assets/tables/room_visit_bit_masks.json").read_text(encoding="utf-8"))["values"])
    room13["script_handlers"] = []
    h0_state = ["t02.room0e.param25", "t02.room0e.param26", "t02.room0e.param27", "t02.room0e.param28", "t02.room0e.param29"]
    h0_idx = 0
    for e in rm13["room_scripts_t02"]:
        idx = e["table_index"]; hi = e["handler_index"]; p = e["parameter"]
        if hi == 0:
            rec = {
                "id": f"room13.h0.p{p}", "kind": "oscillating_meter_object", "entry_index": idx, "handler_index": 0,
                "handler_cpu": "$919E", "parameter": p, "table_cpu": "$8AB3", "table_entry_index": p,
                "table_resource": "table.t02_handler0_oscillating", "table_stride": 4,
                "state_y_var": h0_state[h0_idx] + ".y", "state_dir_var": h0_state[h0_idx] + ".dir", "h0_idx": h0_idx,
                "tile_base_low": 147, "tile_base_high": 151, "tile_base_switch_mask": 4, "chain_tile": 155,
                "sprite_attr": 2, "pattern_table": 0, "draw_chain_y_offset": -8,
                "overlap_y_offset": 20, "overlap_y_half_height": 12, "overlap_x_offset": 8, "overlap_x_half_width": 16,
                "meter_add": 20, "meter_value_var": "meter.value", "meter_display_var": "meter.display",
                "rng_trigger_max": 5, "visibility_margin": 8,
                "evidence": ["phase7:t02_script_table.entries[room_id=13]", "bank1:$919E-$9220", f"bank1:$8AB3+{p}*4",
                             f"shared state record $D5 sequential slot {h0_idx} -> ${0x04E5 + 2*h0_idx:04X}"],
            }
            rec.pop("h0_idx")
            room13["script_handlers"].append(rec); h0_idx += 1
        elif hi in (2, 3):
            group = c200[idx]; mask = masks[idx & 7]; bit = idx & 7
            rec = {
                "id": f"room13.h{hi}.p{p}", "kind": "overlap_toggle_object", "entry_index": idx,
                "handler_index": hi, "handler_cpu": "$9365" if hi == 2 else "$93CA", "parameter": p,
                "table_cpu": "$8BA0" if hi == 2 else "$8C18", "table_entry_index": p,
                "table_resource": "table.t02_handler2_toggle" if hi == 2 else "table.t02_handler3_toggle",
                "table_stride": 3, "tile_base": 0xCF if hi == 2 else 0xD3, "sprite_attr": 1,
                "pattern_table": 0, "draw_y_offset": -8, "overlap_y_offset": 16, "overlap_y_extent": 10,
                "overlap_x_offset": 8, "overlap_x_extent": 12,
                "flag_word_var": "script.flag_word6", "flag_bit": bit, "flag_mask": mask,
                "trigger_pending_var": "pickup.pending",
                "evidence": ["phase7:t02_script_table.entries[room_id=13]", f"fixed:$C200[{idx}]={group}", f"fixed:$F918[{bit}]={mask}",
                             "bank1:$9365-$93C9" if hi == 2 else "bank1:$93CA-$942E"],
            }
            room13["script_handlers"].append(rec)
        elif hi == 6 and p == 3:
            room13["script_handlers"].append({
                "id": "room13.h6.p3", "kind": "moving_meter_platform", "entry_index": idx, "handler_index": 6,
                "handler_cpu": "$9734", "parameter": p, "table_cpu": "$8E94", "table_entry_index": p,
                "table_resource": "table.t02_handler6_meters", "table_stride": 8,
                "state_x_lo_var": "t02.room13.h6_p3.x_lo", "state_x_hi_var": "t02.room13.h6_p3.x_hi",
                "state_dir_var": "t02.room13.h6_p3.dir", "state_timer_var": "t02.room13.h6_p3.timer",
                "meter_value_var": "meter.value", "meter_display_var": "meter.display",
                "evidence": ["phase7:t02_script_table.entries[room_id=13,handler=6,param=3]", "bank1:$8650-$8656 state ptr $04E5",
                             "bank1:$969A-$9734 init", "bank1:$9734-$985F", "bank1:$8E94+3*8", "validation:Room 0x0D probe frames 2280-2460"],
            })
        else:
            raise SystemExit(f"unmodelled Room 13 T02 handler {hi} param {p}")
    # Room13 T13 world objects
    room13["world_objects"] = []
    for o in rm13["t13_objects"]:
        slot = o["object_index"]; rec = o["record_index"]
        tiles = {"top_left": o["tile_base"], "top_right": o["tile_base"] + 1,
                 "bottom_left": o["tile_base"] + 2, "bottom_right": o["tile_base"] + 3}
        room13["world_objects"].append({
            "id": f"room13.t13_record_{rec:02d}", "kind": "t13_object", "record_index": rec, "object_index": slot,
            "world_x": o["world_x"], "screen_y": o["screen_y"], "source_tiles_cpu": o["source_tiles_cpu"],
            "source_tiles_bank": o["source_tiles_bank"],
            "rendering": {"tiles": tiles, "attr": 0, "pattern_table": 0, "palette_ref": "palette.room13_sprites"},
            "interaction": {"kind": "collectible", "active_var": f"t13.record_{rec:02d}_active",
                            "pickup_sfx_id": 12, "pickup_sfx_resource": "audio.sfx_12"},
            "evidence": o["evidence"] + ["bank0:$89CC-$8A62", "fixed:$F2B0-$F2CC", "phase11:Room 13 metadata"],
        })
    room13["scene_transitions"] = []
    room13["item_use_rules"] = []
    ir["scenes"].append(room13)

    # ---------------------------------------------------------------- audio driver configuration
    audio_tables = {
        "pattern_region": "table.audio_pattern_region", "arp_sequences": "table.audio_arp_sequences",
        "arp_pointers": "table.audio_arp_pointers", "music_instruments": "table.audio_music_instruments",
        "sfx_instruments": "table.audio_sfx_instruments", "sfx_fixed_table": "table.audio_sfx_fixed_table",
        "sfx_channel_fixed": "table.audio_sfx_channel_fixed", "sfx_channel_by_song": "table.audio_sfx_channel_by_song",
        "pattern_ptr_lo": "table.audio_pattern_ptr_lo", "pattern_ptr_hi": "table.audio_pattern_ptr_hi",
        "tempo": "table.audio_tempo", "period_low": "table.audio_period_low", "period_high": "table.audio_period_high",
    }
    for ch in range(4):
        audio_tables[f"song_ch{ch}_lo"] = f"table.audio_song_ch{ch}_lo"
        audio_tables[f"song_ch{ch}_hi"] = f"table.audio_song_ch{ch}_hi"
    channels_cfg = []
    for idx, x in enumerate(CHANNEL_OFFSETS):
        channels_cfg.append({
            "index": idx, "offset": x,
            "fields": {field: f"audio.ch{idx}.{field}" for field in FIELD_OFFSETS},
        })
    ir["audio"]["driver"] = {
        "model": "bank8_apu_driver_register_model", "entry_cpu": "$93A2", "state_base_cpu": "$0300",
        "globals": {
            "song_request": "audio.driver.song_request", "tempo_reload": "audio.driver.tempo_reload",
            "tempo_counter": "audio.driver.tempo_counter", "song_current": "audio.current_song",
            "song_pending": "audio.desired_song", "song_countdown": "audio.song_countdown",
            "last_sfx_id": "last_sfx_id",
        },
        "channels": channels_cfg, "tables": audio_tables,
        "pattern_region_base_cpu": "$9CF8", "arp_sequences_base_cpu": "$9990", "arp_pointers_base_cpu": "$997A",
        "music_instruments_base_cpu": "$ADB1", "sfx_instruments_base_cpu": "$9C32", "sfx_fixed_table_base_cpu": "$FF00",
        "apu_write_event": "apu.register_write",
        "notes": "Deterministic register-level semantic model of bank-8 $93A2-$9961 plus fixed $EFF0/$F98D state effects. Exact against natural-input MesenCE APU register writes for frames 900-2900 of the Phase 10 scenario (2,002 frames). Waveform synthesis is NOT implemented.",
        "evidence": ["bank8:$93A2-$9961", "bank8:$9849-$988E", "fixed:$EFF0-$F003", "fixed:$F98D-$F9AD", "fixed:$D4E9-$D518",
                     "phase4:SEMANTIC_RECONSTRUCTION_REPORT.md", "phase11:audio capture frames 900-2900"],
    }
    ir["audio"]["waveform_status"] = (
        "Two layers verified: (1) exact sound/music request event contract (ids, ordering, tick timing; deferred song requests); "
        "(2) deterministic bank-8 APU driver/channel state and APU register-write sequence model ($4000-$4015), matching 2,002 captured "
        "frames of the Phase 10 natural scenario exactly (including Song 8, Song 11, SFX 9, 12, 15, 19, SFX override/restore, arpeggio "
        "and vibrato). APU waveform/sample synthesis is NOT implemented and no waveform-level accuracy is claimed."
    )

    # ---------------------------------------------------------------- provenance/unresolved updates
    ir["provenance"]["phase11_evidence_index"] = "output/semantic-model-v2/phase-11/evidence/evidence_index.json"
    ir["provenance"]["resource_manifest"] = "output/semantic-model-v2/phase-11/vertical_slice/resource_manifest.json"
    ir["provenance"]["world_graph"] = "output/semantic-model-v2/phase-11/evidence/world_graph.json"
    ir["provenance"]["reconstruction_method"] += " Phase 11: additive world graph/exit lists, auxiliary room-script stream, T02 handler-6, audio register model; no capture byte used as reconstruction input (derived audio warmup uses ROM tables + observed song-request frame timeline)."
    # Normalize persistent T13 active variables to their real RAM semantics: the byte at
    # $05CD + 5*record + 3 is the record's screen-Y (nonzero = active); F2B0 clears it to 0.
    t13_y = {}
    for sc in ir["scenes"]:
        for o in sc.get("world_objects", []):
            if o.get("kind") == "t13_object":
                t13_y[int(o["record_index"])] = (int(o["screen_y"]), f"${0x05CD + 5*int(o['record_index']) + 3:04X}")
    for v in ir["state"]["variables"]:
        m = re.match(r"^t13\.record_(\d+)_active$", v["id"])
        if m and int(m.group(1)) in t13_y:
            y, addr = t13_y[int(m.group(1))]
            v["init"] = y
            v["ram_address"] = addr
            v["description"] = (f"Persistent T13 record {int(m.group(1))} byte at {addr} ($05CD+5*{int(m.group(1))}+3): holds the record's screen-Y ({y}) while active; F2B0/$8920 persistence clear it to 0 on pickup (nonzero = active).")
    unresolved = []
    for u in ir["unresolved"]:
        if u["id"] == "U19":
            continue  # resolved by generic auxiliary room-script model
        if u["id"] == "U04":
            continue  # version-0.10 stale item; resolved in v0.11
        if u["id"] in ("U05", "U18"):
            u = dict(u)
            u["description"] = ("APU waveform/sample synthesis is not reconstructed (SFX 9/12/15/19 and Songs 8/11 are exact at the register/event level in v0.11).")
            u["classification"] = "ACCEPTED_LIMITATION"
            u["impact"] = "Register-write streams, channel state, envelopes, arpeggio, vibrato, SFX override/restore and event timing are exact; audible waveform rendering is not claimed."
        unresolved.append(u)
    unresolved += [
        {"id": "U25", "description": "APU waveform/sample synthesis (oscillator/noise/LFSR/envelope clocking at audio rate) is not implemented; v0.11 stops at verified APU register writes and driver/channel state.", "classification": "NOT_IMPLEMENTED", "impact": "No sample-exact audio output is claimed; deterministic APU register event streams are produced by the independent runtime."},
        {"id": "U26", "description": "Room 0x0F (Room 14 bottom exit) is naturally reachable and observed (frames 1843-1858) but its scene/CHR/scripts are not reconstructed in v0.11.0; exit record target_scene is null and not modelled at runtime.", "classification": "NOT_IMPLEMENTED", "impact": "World graph records Room 0x0E -> Room 0x0F as observed edge; runtime scenarios stop before entering Room 0x0F."},
        {"id": "U27", "description": "Room 0x0D CHR-RAM/background rendering is not reconstructed; Room 0x0D rendering checkpoints are excluded. Palettes/tile ids are extracted for completeness only.", "classification": "PRESENTATION_DIFFERENCE", "impact": "Gameplay state/collision/scripts in Room 0x0D are differentially verified; visual output of Room 0x0D is not claimed."},
        {"id": "U28", "description": "Room 0x0D A5E1 scripted transitions 6 (->Room 2 at x1904,y136, flag 6) and 14 (->Room 3 at x1136,y152, flag $FF) are outside the explored natural path and not modelled; Room 0x0D top exit ($C75D -> Room 12) likewise.", "classification": "OUT_OF_SCOPE", "impact": "World graph lists them as unresolved/unobserved static edges; not triggered in verified scenarios."},
        {"id": "U29", "description": "Room 0x0E T13 records 26 (x2372,y104) and 52 (x2380,y240), T02 handler-0 param 28 (x2018) and Room 0x0D T13 records 18/51 are beyond gaps in the explored natural input budget; state verified unchanged/active but interaction not observed.", "classification": "NOT_REACHED", "impact": "Generic T02/T13 implementation covers their static structure; reachability remains NOT_REACHED, not claimed."},
        {"id": "U30", "description": "Room 0x0E script $AE0B prize/score branch ($C3/$C4 == $A7/$AD -> $0748 timer, score +1 at digit 2, sprite 0x75) was not reached; only the dx<3 $F328(+$60) hazard branch is observed/modelled.", "classification": "UNKNOWN", "impact": "Hazard branch verified including immediate mode=1/meter=95 effect; subsequent player mode-1 death/respawn path remains outside the model."},
        {"id": "U31", "description": "Original player mode!=0 (death/respawn) path triggered by $AE0B or meter overflow is not reconstructed beyond the immediate state transition (mode=1, meter=$5F, timer=100, display stepping).", "classification": "NOT_IMPLEMENTED", "impact": "Diagnostic scenario stops/comparison limited at trigger tick; main natural scenario avoids $AE0B trigger."},
        {"id": "U32", "description": "T02 handler 1,4,5,7-12 and T13 item-use jump table $8C3D/$8BC0 remain unmodelled; Room 0x0D handler-6 drawing tiles are presentation-only and not rendered.", "classification": "OUT_OF_SCOPE", "impact": "None for modelled rooms/entries; handler-6 movement/meter semantics verified."},
    ]
    ir["unresolved"] = unresolved
    ir["extensions"] = dict(ir.get("extensions", {}))
    ir["extensions"]["phase11"] = {
        "world_graph_ref": "evidence/world_graph.json",
        "aux_room_script_model": "scene.room_script_stream + room_scripts_tick",
        "audio_driver_model": "banks8_apu_driver_register_model (ApuDriverCore)",
        "audio_initial_state_derivation": "static driver warmup frames 341-899 (absent 342), song requests $EFF0 frames 307 (1), 620 (0), 845 (11); no capture bytes used",
        "preserved_versions": ["0.8.0", "0.9.0", "0.10.0"],
    }
    return ir


def main() -> int:
    ir = build()
    jwrite(OUT_DIR / "game_ir.json", ir)
    h = hashlib.sha256((OUT_DIR / "game_ir.json").read_bytes()).hexdigest()
    print(f"wrote {OUT_DIR / 'game_ir.json'} sha256={h} vars={len(ir['state']['variables'])} scenes={[s['id'] for s in ir['scenes']]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
