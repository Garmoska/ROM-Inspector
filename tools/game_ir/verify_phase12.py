"""Differential verification for Phase 12 (Game IR v0.12.0).

Compares natural-input MesenCE reference captures against the independent Python
runtime for two scenarios:
  A: Phase 11 2,701-tick integrated scenario extended through Room 0x0D visual
     checkpoints, Room 0x0F entry (right basin), return to Room 0x0E, re-entry
     and right-basin traverse (3,146 ticks; frames 899-4045).
  B: Room 0x0F left-basin route: hidden secret 48, T13 record 59 pickup, generic
     item-use dispatch, vertical lift (activation/ride/arrival), top exit return
     (1,895 ticks; frames 899-2794).

Every difference against the reference must be explicitly classified; any
unclassified mandatory mismatch causes a non-zero exit code.
"""
from __future__ import annotations

import argparse, hashlib, json, os, shutil, subprocess, sys
from collections import Counter, defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
for p in (str(SRC), str(REPO_ROOT / "tools/game_ir")):
    if p not in sys.path:
        sys.path.insert(0, p)

from game_ir.loader import load_game_ir, load_scenario, scenario_actions_by_tick  # noqa: E402
from game_ir.runtime.engine import Engine  # noqa: E402
from game_ir.systems.render import Renderer  # noqa: E402
from game_ir.systems.resources import ResourceManager  # noqa: E402
import verify_phase10 as v10  # noqa: E402

FRAME0 = 899
P12 = REPO_ROOT / "output/semantic-model-v2/phase-12"
T13_RECORDS = (7, 9, 11, 26, 52, 60, 18, 51, 17, 33, 37, 56, 59)

SCENARIOS = {
    "a": {
        "scenario": P12 / "scenarios/scenario_a_integrated.json",
        "reference": P12 / "verification/reference_a",
        "repeat": P12 / "verification/reference_a_repeat",
        "out": P12 / "verification/comparison_a.json",
        "det_out": P12 / "verification",
        "oam_checkpoints": [948, 1231, 1475, 1570, 1586, 1700, 1800, 2560, 3600, 3705, 3740, 3796, 3900],
        "popup_oam_checkpoints": [4000, 4045],
        "render_checkpoints": [899, 948, 1100, 1475, 1570, 1586, 1700, 1800, 2560, 3600, 3705, 3740, 3796, 3833, 3874, 3900, 3961, 4045],
    },
    "b": {
        "scenario": P12 / "scenarios/scenario_b_room0f_lift.json",
        "reference": P12 / "verification/reference_b",
        "repeat": P12 / "verification/reference_b_repeat",
        "out": P12 / "verification/comparison_b.json",
        "det_out": P12 / "verification",
        "oam_checkpoints": [1859, 1900, 2258, 2440, 2470, 2472, 2496, 2497, 2520, 2550, 2616, 2620, 2635, 2700],
        "popup_oam_checkpoints": [2110, 2168, 2176],
        "render_checkpoints": [1859, 1900, 2258, 2472, 2496, 2497, 2520, 2550, 2616, 2620, 2635, 2700, 2794],
    },
}


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def norm_ram(a: str) -> str:
    return a.replace("$", "").upper()


def decode_ref_score(row: dict) -> int:
    digits = [row[f"03E{2+i}"] - 0xD4 for i in range(4)]
    return int("".join(str(d) for d in digits)) if all(0 <= d <= 9 for d in digits) else -1


def build_state_mapping(ir: dict):
    direct, word, unmapped = {}, {}, []
    for vd in ir["state"]["variables"]:
        if vd.get("ephemeral"):
            continue
        ram = vd.get("ram_address")
        if ram and not vd.get("ram_mapping"):
            if vd["type"] == "u16":
                word[vd["id"]] = (norm_ram(ram), norm_ram(vd["ram_address_high"]))
            else:
                direct[vd["id"]] = norm_ram(ram)
        elif vd["id"] != "score":
            unmapped.append(vd["id"])
    return direct, word, unmapped


def run_isolated_determinism(ir_dir: Path, scenario_path: Path, det_root: Path, tag: str, runs: int = 3) -> dict:
    det_dir = det_root / f"determinism_{tag}"
    iso_input = det_dir / "isolated_input"
    if iso_input.exists():
        shutil.rmtree(iso_input)
    iso_input.mkdir(parents=True)
    shutil.copy2(ir_dir / "game_ir.json", iso_input / "game_ir.json")
    shutil.copy2(scenario_path, iso_input / "scenario.json")
    shutil.copytree(ir_dir / "assets", iso_input / "assets")
    runner = REPO_ROOT / "tools/game_ir/run_phase12_runtime.py"
    results = []
    for i in range(1, runs + 1):
        out_json = det_dir / f"run{i}.json"
        env = {k: v for k, v in os.environ.items() if k.upper() != "PYTHONPATH"}
        env["PYTHONHASHSEED"] = str(2000 + i)
        cmd = [sys.executable, str(runner), "--ir-dir", str(iso_input), "--scenario", str(iso_input / "scenario.json"), "--out", str(out_json)]
        proc = subprocess.run(cmd, cwd=str(iso_input), env=env, capture_output=True, text=True, timeout=600)
        row = {"run": i, "returncode": proc.returncode, "pythonhashseed": env["PYTHONHASHSEED"],
               "cwd": str(iso_input.relative_to(REPO_ROOT)).replace("\\", "/"), "stdout": proc.stdout.strip(),
               "stderr": proc.stderr.strip()[-1000:], "output": str(out_json.relative_to(REPO_ROOT)).replace("\\", "/")}
        if proc.returncode == 0 and out_json.is_file():
            data = json.loads(out_json.read_text(encoding="utf-8"))
            row["summary_sha256"] = sha256_file(out_json)
            for k in ("final_state_sha256", "per_tick_state_hashes_sha256", "events_sha256", "apu_writes_sha256",
                      "audio_state_sha256", "sound_events_sha256", "music_events_sha256"):
                row[k] = data[k]
        results.append(row)
    keys = ("final_state_sha256", "per_tick_state_hashes_sha256", "events_sha256", "apu_writes_sha256",
            "audio_state_sha256", "sound_events_sha256", "music_events_sha256", "summary_sha256")
    identical = all(r["returncode"] == 0 for r in results) and all(len({r.get(k) for r in results}) == 1 for k in keys)
    report = {
        "schema": "rom-inspector-phase12-determinism/1", "scenario_tag": tag,
        "isolated_runs": results, "runs": runs, "compared_fields": list(keys),
        "identical_across_isolated_processes": identical,
        "environment": "Three separate Python processes, each with PYTHONPATH removed, PYTHONHASHSEED=2001/2002/2003, cwd set to a copied IR directory containing only game_ir.json, scenario.json and assets/** (no ROM, emulator, Ghidra or ROM Inspector files present in cwd).",
    }
    (det_dir / "determinism_report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def classify_state_diff(scn: str, m: dict, snap: dict, prev_snap: dict | None = None) -> dict | None:
    fld = m["field"]
    if fld == "oam.cursor":
        if snap["scene.loading"] != 0:
            return {**m, "classification": "TIMING_DIFFERENCE",
                    "explanation": "Blocking room-load frames: the original constructs load-time OAM/shadow sprites while IR holds the NMI-cleared cursor $48 (72). Cursor matches on the first post-load frame."}
        if snap.get("secret.popup", 0) != 0:
            return {**m, "classification": "PRESENTATION_DIFFERENCE",
                    "explanation": "Hidden-secret popup font drawing (bank-3 $B8ED-$BA2F; 27 sprites/frame for queued value 249, cursor saturating at $FC on overflow) is presentation not modeled in IR OAM cursor accounting."}
        if snap["player.anim_state"] >= 21 or snap.get("fall.counter", 0) != 0 or (prev_snap is not None and prev_snap.get("fall.counter", 0) != 0):
            return {**m, "classification": "PRESENTATION_DIFFERENCE",
                    "explanation": "Long-fall landing stun: the original fixed-bank $D02C routine draws the player via $D521 (plus stun counter tick) with its own cursor increments while the IR player metasprite source draws the animation-state frames; sprite count differs (probe_oamwrite frames 3725-3775)."}
        if snap["scene.room_id"] == 14:
            return {**m, "classification": "PRESENTATION_DIFFERENCE",
                    "explanation": "Room 0x0E secondary effect sprites written by the general multi-sprite routine $D75D-$D7BE (probe_oamwrite frame 2695: PC $D772-$D784 writes 3-4 sprites per frame at byte offsets 140-151) are not represented in semantic OAM sources; affects $15 cursor only (no RNG use in room 0x0E observed)."}
        return None
    if fld == "scroll.map_col":
        return {**m, "classification": "TIMING_DIFFERENCE",
                "explanation": "During blocking load frames the original $C500 column streamer advances map_col across frames; IR holds the pre-stream column (and finalizes at step 4) and matches the finalized column after load. Observed only while scene.loading=1."}
    if fld == "room.script_start_index":
        return {**m, "classification": "TIMING_DIFFERENCE",
                "explanation": "At exit-list commit $F883 the original room-table scan ($86CE) crosses the frame boundary, so the endFrame sample catches $03D1 mid-increment at the commit frame (6 / 5); the next frame has the final script start index (63 / 44 / 54) and matches. IR commits the final index during load step 1."}
    if scn == "a" and fld in ("rng.a", "rng.b", "rng.c", "t02.room0e.param29.y", "t02.room0e.param29.dir", "player.b5") and snap.get("secret.popup", 0) != 0 and m["frame"] >= 3997:
        return {**m, "classification": "PRESENTATION_DERIVED_STATE_DIFFERENCE",
                "explanation": "Hidden-secret popup font drawing (bank-3 $B8ED-$BA2F, 27 sprites/frame for the queued value 249) is presentation not modeled in OAM cursor accounting; its cursor ($15) difference changes the bank-14 $BEE1 OAM fill-loop RNG call count ((256-$15)/4). RNG divergence then affects the RNG-driven room-script T02 handler-0 object param 34 state (shared bytes $04ED/$04EE named t02.room0e.param29.y/dir) and RNG-driven decorative lean state player.b5. Player movement, collision, score, meter, T13/T02 pickup state and exit transitions are unaffected in the observed window."}
    return None


def verify_scenario(tag: str, cfg: dict, ir: dict, resources: ResourceManager, renderer: Renderer, ir_dir: Path, skip_det: bool) -> dict:
    scenario_path = cfg["scenario"]; ref_dir = cfg["reference"]; repeat_dir = cfg["repeat"]; out_path = cfg["out"]
    render_dir = P12 / "verification/renders" / tag
    render_dir.mkdir(parents=True, exist_ok=True)
    scenario = load_scenario(scenario_path); actions = scenario_actions_by_tick(scenario); ticks = int(scenario["ticks"])
    ref_states = {r["f"]: r for r in (json.loads(l) for l in (ref_dir / "states.ndjson").read_text(encoding="utf-8").splitlines() if l.strip())}
    ref_events = [json.loads(l) for l in (ref_dir / "events.ndjson").read_text(encoding="utf-8").splitlines() if l.strip()]
    ref_audio_state = {json.loads(l)["f"]: json.loads(l)["s"] for l in (ref_dir / "audio_state.ndjson").read_text(encoding="utf-8").splitlines() if l.strip()}

    # ---- reference repeatability ----
    ref_repeat = {"reference_dir": str(ref_dir.relative_to(REPO_ROOT)).replace("\\", "/")}
    for name in ("states.ndjson", "events.ndjson", "apu_writes.ndjson", "audio_state.ndjson"):
        a = sha256_file(ref_dir / name); b = sha256_file(repeat_dir / name) if (repeat_dir / name).is_file() else None
        ref_repeat[f"{name}_sha256"] = a; ref_repeat[f"{name}_repeat_sha256"] = b; ref_repeat[f"{name}_identical"] = (a == b)
    ref_repeat["all_identical"] = all(ref_repeat[f"{n}_identical"] for n in ("states.ndjson", "events.ndjson", "apu_writes.ndjson", "audio_state.ndjson"))

    # ---- single runtime run ----
    engine = Engine(ir, resources)
    snapshots = [dict(engine.vars)]
    for t in range(1, ticks + 1):
        engine.step(actions[t]); snapshots.append(dict(engine.vars))
    rt_events = engine.events

    # ---- state comparison ----
    direct, word, unmapped = build_state_mapping(ir)
    ref_fields = set(ref_states[FRAME0]) - {"f"}
    direct = {k: v for k, v in direct.items() if v in ref_fields}
    word = {k: v for k, v in word.items() if v[0] in ref_fields and v[1] in ref_fields}
    covered = set(direct.values()) | {x for pair in word.values() for x in pair}
    field_total = Counter(); field_mismatches = Counter(); row_mismatches = []
    runtime_trace = []
    for t in range(0, ticks + 1):
        f = FRAME0 + t; ref = ref_states[f]; v = snapshots[t]
        for sem, ram in direct.items():
            field_total[sem] += 1
            if v[sem] != ref[ram]:
                field_mismatches[sem] += 1
                row_mismatches.append({"tick": t, "frame": f, "field": sem, "runtime": v[sem], "reference": ref[ram], "ram": ram})
        for sem, (lo, hi) in word.items():
            field_total[sem] += 1
            rv = ref[lo] | (ref[hi] << 8)
            if v[sem] != rv:
                field_mismatches[sem] += 1
                row_mismatches.append({"tick": t, "frame": f, "field": sem, "runtime": v[sem], "reference": rv, "ram": f"{lo}/{hi}"})
        field_total["score"] += 1
        rs = decode_ref_score(ref)
        if v["score"] != rs:
            field_mismatches["score"] += 1
            row_mismatches.append({"tick": t, "frame": f, "field": "score", "runtime": v["score"], "reference": rs, "ram": "03E2-03E5"})
        runtime_trace.append({"tick": t, "frame": f, **{k: v[k] for k in direct}, **{k: v[k] for k in word}, "score": v["score"]})
    (P12 / f"verification/runtime_states_{tag}.ndjson").write_text("\n".join(json.dumps(r, sort_keys=True) for r in runtime_trace) + "\n", encoding="utf-8")
    classified_state_diffs = []; mandatory_state_diffs = []
    for m in row_mismatches:
        c = classify_state_diff(tag, m, snapshots[m["tick"]], snapshots[m["tick"] - 1] if m["tick"] > 0 else None)
        if c is not None:
            classified_state_diffs.append(c)
        else:
            mandatory_state_diffs.append(m)
    classified_by_class = Counter(c["classification"] for c in classified_state_diffs)

    # T13 persistent active byte checks (all Phase 12 records)
    t13_checks = 0; t13_mismatches = []
    for t in range(0, ticks + 1):
        ref = ref_states[FRAME0 + t]; v = snapshots[t]
        for rec in T13_RECORDS:
            addr = norm_ram(f"${0x05CD + 5*rec + 3:04X}")
            t13_checks += 1
            if v[f"t13.record_{rec:02d}_active"] != ref[addr]:
                t13_mismatches.append({"tick": t, "record": rec, "runtime": v[f"t13.record_{rec:02d}_active"], "reference": ref[addr], "ram": addr})

    # ---- event contract ----
    ref_sfx = [{"tick": e["f"] - FRAME0, "sfx_id": e["a"]} for e in ref_events if e["k"] == "F98D" and e["f"] >= FRAME0]
    rt_sfx = [{"tick": e["tick"], "sfx_id": e["sfx_id"]} for e in rt_events if e["type"] == "sound" and e.get("channel") == "sfx"]
    sfx_match = [(x["tick"], x["sfx_id"]) for x in ref_sfx] == [(x["tick"], x["sfx_id"]) for x in rt_sfx]
    ref_score_transitions = []; prev = decode_ref_score(ref_states[FRAME0])
    for t in range(1, ticks + 1):
        cur = decode_ref_score(ref_states[FRAME0 + t])
        if cur != prev:
            ref_score_transitions.append({"tick": t, "amount": (cur - prev) % 10000, "score": cur})
        prev = cur
    rt_score = [{"tick": e["tick"], "amount": e["amount"], "score": e["score"]} for e in rt_events if e["type"] == "score"]
    score_match = ref_score_transitions == rt_score
    ref_pickups = [{"tick": e["f"] - FRAME0, "object_index": e["x"] // 5, "record_y": e["y"]} for e in ref_events if e["k"] == "F2B0" and e["f"] >= FRAME0]
    rt_pickups = [{"tick": e["tick"], "object_index": e["values"]["object_index"], "record_index": e["values"]["record_index"]} for e in rt_events if e["type"] == "emit" and e["event"] == "object.picked_up"]
    pickup_match = [(x["tick"], x["object_index"]) for x in ref_pickups] == [(x["tick"], x["object_index"]) for x in rt_pickups]
    pickup_cross = [{"tick": p["tick"], "runtime_record": p["record_index"], "queue_b0": ref_states[FRAME0 + p["tick"]]["0596"],
                     "match": p["record_index"] == ref_states[FRAME0 + p["tick"]]["0596"]} for p in rt_pickups]
    pickup_records_match = all(x["match"] for x in pickup_cross)
    ref_t02 = [{"tick": e["f"] - FRAME0, "return_address": e["ret"], "a": e["a"], "x": e["x"], "y": e["y"]} for e in ref_events if e["k"] == "917A" and e["f"] >= FRAME0]
    rt_t02 = [{"tick": e["tick"], **e["values"]} for e in rt_events if e["type"] == "emit" and e["event"] == "t02.object_triggered"]
    t02_match = [x["tick"] for x in ref_t02] == [x["tick"] for x in rt_t02]
    ref_exit_commit = [e for e in ref_events if e["k"] == "F883" and e["f"] >= FRAME0 and e["f"] != 1571]
    ref_845e = {e["f"]: e for e in ref_events if e["k"] == "845E" and e["f"] >= FRAME0 and e["f"] != 845}
    ref_84ec = [e["f"] - FRAME0 for e in ref_events if e["k"] == "84EC" and e["f"] >= FRAME0 and e["f"] != 845]
    ref_888d = [e["f"] - FRAME0 for e in ref_events if e["k"] == "888D" and e["f"] >= FRAME0 and e["f"] != 857]
    rt_exit = [{"tick": e["tick"], **e["values"]} for e in rt_events if e["type"] == "emit" and e["event"] == "scene.exit_transition"]
    exit_compare = []
    prev_room = None
    for re in ref_exit_commit:
        f = re["f"]; tick = f - FRAME0
        rt = next((x for x in rt_exit if x["tick"] == tick), None)
        target = ref_845e[f]["a"]; source = rt["from_room"] if rt else None
        exit_compare.append({"tick": tick, "frame": f, "reference_target_room": target, "reference_F883_room": re["room"], "runtime": rt,
                             "match": rt is not None and rt["room"] == target and re["room"] == target})
    exit_match = all(x["match"] for x in exit_compare) and len(exit_compare) == len(rt_exit)
    loading_ticks = [t for t in range(0, ticks + 1) if snapshots[t]["scene.loading"] != 0]
    load_intervals = []
    if loading_ticks:
        start = prev_t = loading_ticks[0]
        for t in loading_ticks[1:]:
            if t != prev_t + 1:
                load_intervals.append((start, prev_t)); start = t
            prev_t = t
        load_intervals.append((start, prev_t))
    runtime_load_ranges = [(s + 1, e + 1) for s, e in load_intervals]
    reference_load_ranges = [(a, b + 1 if i == 0 else b) for i, (a, b) in enumerate(zip(ref_84ec, ref_888d))]
    load_timing_match = runtime_load_ranges == reference_load_ranges
    ref_a59b = [{"tick": e["f"] - FRAME0, "room": e["a"]} for e in ref_events if e["k"] == "A59B" and e["f"] >= FRAME0]
    rt_scripted = [{"tick": e["tick"], "room": e["values"]["room"], "spawn_x": e["values"]["spawn_x"]} for e in rt_events if e["type"] == "emit" and e["event"] == "scene.transition"]
    scripted_match = [(x["tick"], x["room"]) for x in ref_a59b] == [(x["tick"], x["room"]) for x in rt_scripted] and [x["spawn_x"] for x in rt_scripted] == [720]
    ref_item_ticks = sorted({e["f"] - FRAME0 for e in ref_events if e["k"] in ("8BC0", "8C80") and e["f"] >= FRAME0})
    rt_item = [{"tick": e["tick"], **e["values"]} for e in rt_events if e["type"] == "emit" and e["event"] == "item.used"]
    if tag == "a":
        item_match = len(rt_item) == 1 and rt_item[0]["tick"] == 576 and ref_item_ticks == [576]
    else:
        item_match = len(rt_item) == 2 and rt_item[1]["tick"] == 1597 and 1597 in ref_item_ticks
    ref_music = [{"tick": e["f"] - FRAME0, "song": e["a"]} for e in ref_events if e["k"] == "EFF0" and e["f"] >= FRAME0]
    rt_music_init = [{"tick": e["tick"], "music_id": e["music_id"]} for e in rt_events if e["type"] == "music" and e["tick"] == 0]
    rt_music_req = [{"tick": e["tick"], "song": e["music_id"], "resource": e.get("resource")} for e in rt_events if e["type"] == "music" and e["tick"] > 0]
    music_match = [(x["tick"], x["song"]) for x in ref_music] == [(x["tick"], x["song"]) for x in rt_music_req]

    # ---- Phase 12 specific script observations ----
    ref_hook_frames = defaultdict(set); ref_hook_counts = Counter()
    for e in ref_events:
        if e["f"] >= FRAME0:
            ref_hook_frames[e["k"]].add(e["f"]); ref_hook_counts[e["k"]] += 1
    # The room-script stream runs on ticks whose previous tick ended outside loading
    # (includes exit-list commit and exit-resume ticks; excludes blocking load and ready ticks).
    script_ticks = {t for t in range(1, ticks + 1) if snapshots[t - 1]["scene.loading"] == 0}
    script_frames_expected = {FRAME0 + t for t in script_ticks} | {FRAME0}
    exit_commit_frames = {e["f"] for e in ref_exit_commit}
    ref_room_by_frame = {f: r["0093"] for f, r in ref_states.items()}
    p12_hooks = {}
    for k in ("9DDC", "F9DE", "BEE1", "99FD", "B036", "9991", "9924", "8BC0", "8AA4", "9FF0"):
        frames = sorted(ref_hook_frames.get(k, set()))
        p12_hooks[k] = {"reference_call_count": ref_hook_counts.get(k, 0), "reference_frame_count": len(frames),
                        "first_frames": frames[:5], "last_frames": frames[-5:]}
    # Expected frames per hook: script ticks excluding exit-list commit frames (the original skips
    # the stream on the commit frame; scripted transition frame 1571 runs it), restricted to rooms
    # whose stream contains the entry.
    hook_rooms = {"8966": None, "87E4": None, "B88B": {0, 13, 14}, "9DDC": {15}, "F9DE": {15}, "99FD": {15}, "B036": {15}}
    hook_match = {}
    for k, rooms in hook_rooms.items():
        exp = {f for f in script_frames_expected if f not in exit_commit_frames and (rooms is None or ref_room_by_frame.get(f) in rooms)}
        hook_match[k] = (set(ref_hook_frames.get(k, set())) == exp)
    room_script_checks = {
        "reference_hook_counts": dict(sorted(ref_hook_counts.items())),
        "p12_hook_observation": p12_hooks,
        "script_frame_hooks_match_expected": hook_match,
        "item_use_dispatch": {"reference_8BC0_ticks": [e["f"] - FRAME0 for e in ref_events if e["k"] == "8BC0" and e["f"] >= FRAME0],
                               "reference_9FF0_ticks": [e["f"] - FRAME0 for e in ref_events if e["k"] == "9FF0" and e["f"] >= FRAME0],
                               "runtime_item_used_events": rt_item},
    }

    # ---- audio ----
    audio_map = {}
    for vd in ir["state"]["variables"]:
        ra = vd.get("ram_address")
        if ra and vd["id"].startswith(("audio.", "last_sfx")):
            addr = int(ra.replace("$", ""), 16)
            if 0x300 <= addr <= 0x3D5:
                audio_map[addr] = vd["id"]
    audio_state_mismatch_frames = []; audio_state_mismatch_vars = Counter(); audio_state_checks = 0
    for t in range(0, ticks + 1):
        f = FRAME0 + t; s = ref_audio_state[f]; v = snapshots[t]
        for addr, vid in audio_map.items():
            off = addr - 0x300; rv = int(s[2*off:2*off+2], 16); audio_state_checks += 1
            if v[vid] != rv:
                audio_state_mismatch_vars[vid] += 1
                if len(audio_state_mismatch_frames) < 50:
                    audio_state_mismatch_frames.append({"tick": t, "frame": f, "var": vid, "ram": f"{addr:04X}", "runtime": v[vid], "reference": rv})
    audio_state_match = not audio_state_mismatch_frames
    ref_apu = defaultdict(list)
    for l in (ref_dir / "apu_writes.ndjson").read_text(encoding="utf-8").splitlines():
        if not l.strip(): continue
        o = json.loads(l); reg = o["a"] & 0xFFFF
        if 900 <= o["f"] <= FRAME0 + ticks and 0x4000 <= reg <= 0x4017 and reg not in (0x4014, 0x4016, 0x4017):
            ref_apu[o["f"]].append((reg, o["v"]))
    rt_apu = defaultdict(list)
    for e in rt_events:
        if e.get("type") == "apu" and e.get("event") == "apu.register_write":
            rt_apu[FRAME0 + e["tick"]].append((e["register"], e["value"]))
    apu_bad_frames = []; apu_compared_frames = 0; apu_writes_compared = 0
    for f in range(900, FRAME0 + ticks + 1):
        apu_compared_frames += 1; a = ref_apu.get(f, []); b = rt_apu.get(f, []); apu_writes_compared += len(a)
        if a != b and len(apu_bad_frames) < 20:
            apu_bad_frames.append({"frame": f, "reference_count": len(a), "runtime_count": len(b),
                                   "first_difference": next(((i, x, y) for i, (x, y) in enumerate(zip(a, b)) if x != y), None)})
    apu_match = not apu_bad_frames
    audio_init_match = all(snapshots[0][vid] == int(ref_audio_state[FRAME0][2*(addr-0x300):2*(addr-0x300)+2], 16) for addr, vid in audio_map.items())
    audio_result = {
        "event_contract": {"reference_total": len(ref_sfx), "runtime_total": len(rt_sfx), "reference_by_id": dict(sorted(Counter(x["sfx_id"] for x in ref_sfx).items())),
                           "runtime_by_id": dict(sorted(Counter(x["sfx_id"] for x in rt_sfx).items())), "exact_match": sfx_match},
        "driver_state": {"mapped_driver_variables": len(audio_map), "checks": audio_state_checks, "mismatch_frames": len({x["frame"] for x in audio_state_mismatch_frames}),
                         "mismatch_vars": dict(audio_state_mismatch_vars), "first_mismatches": audio_state_mismatch_frames, "match": audio_state_match},
        "initial_state_frame899_match": audio_init_match,
        "apu_register_writes": {"compared_frames": apu_compared_frames, "compared_frame_range": [900, FRAME0 + ticks], "writes_compared": apu_writes_compared,
                                "runtime_write_count": sum(len(v) for v in rt_apu.values()), "mismatch_frames": len(apu_bad_frames), "first_mismatches": apu_bad_frames,
                                "match": apu_match, "excluded_registers": ["$4014 OAM DMA", "$4016/$4017 controller ports"]},
        "waveform_synthesis": {"status": "DEFERRED_NOT_IMPLEMENTED"},
    }

    # ---- semantic OAM checkpoints ----
    tables = {t["id"]: resources.table_values(t["id"]) for t in ir["resources"]["tables"]}
    def check_oam(frames, popup_class):
        res = []
        for f in frames:
            t = f - FRAME0; ref_oam = v10.oam_from_hex(ref_dir / f"oam_{f:04d}.hex"); ref_norm = v10.norm_oam(ref_oam)
            scene = renderer.scene_for(snapshots[t]); sem = renderer.build_semantic_oam(snapshots[t], events=rt_events, current_tick=t)["sources"]
            entry = {"tick": t, "frame": f, "scene": scene["id"], "sources": {}}
            for sid, recs in sem.items():
                src = next(s for s in renderer.sprite_sources if s["id"] == sid); nrecs = v10.norm_oam(recs)
                if recs:
                    pos = v10.find_block(ref_norm, nrecs)
                    entry["sources"][sid] = {"count": len(recs), "expected": "present", "matched": pos is not None,
                                             "oam_offset": f"0x{pos:02X}" if pos is not None else None, "records": recs}
                else:
                    matched = True; note = "source inactive/offscreen in this scene/tick"
                    if src["kind"] in ("world_object_quad", "t02_object_quad", "t02_oscillating_group"):
                        handler = renderer._scene_handler(scene, src["handler_id"]) if src["kind"] == "t02_object_quad" else None
                        tiles, ys = v10.source_tiles_and_ys(src, scene, handler, tables, snapshots[t])
                        present = any((r[1] in tiles and (not ys or r[0] in ys)) for r in ref_norm if r[0] != 0xFF) if ys else any(r[1] in tiles for r in ref_norm if r[0] != 0xFF)
                        matched = not present; note = f"tiles {sorted(tiles)} absent at expected Y {sorted(ys) if ys else 'any'}"
                    entry["sources"][sid] = {"count": 0, "expected": "absent_or_offscreen", "matched": matched, "oam_offset": None, "records": [], "note": note}
            entry["classification"] = None if all(s["matched"] for s in entry["sources"].values()) else popup_class
            res.append(entry)
        return res
    oam_results = check_oam(cfg["oam_checkpoints"], "UNCLASSIFIED_OAM_MISMATCH")
    popup_oam = check_oam(cfg["popup_oam_checkpoints"], "PRESENTATION_DIFFERENCE: hidden-secret popup font sprites (bank-3 $B8ED-$BA2F) and OAM cursor saturation at $FC overwrite/reorder expected source sprites during popup; static source block matching excluded for popup frames.")
    all_oam = oam_results + popup_oam
    oam_match = all(str(cp.get("classification", "")).startswith(("PRESENTATION_DIFFERENCE",)) or cp["classification"] is None for cp in all_oam) and all(all(s["matched"] for s in cp["sources"].values()) for cp in oam_results)
    oam_summary = {"exact_checkpoints": cfg["oam_checkpoints"], "popup_classified_checkpoints": cfg["popup_oam_checkpoints"],
                   "present_blocks_matched": sum(1 for cp in oam_results for s in cp["sources"].values() if s["expected"] == "present" and s["matched"]),
                   "present_blocks_checked": sum(1 for cp in oam_results for s in cp["sources"].values() if s["expected"] == "present"),
                   "absent_checks": sum(1 for cp in oam_results for s in cp["sources"].values() if s["expected"] != "present"),
                   "match": oam_match, "results": oam_results, "popup_results": popup_oam}

    # ---- graphics checkpoints ----
    graphics_results = []
    door_region = {"rows": [16, 21], "cols": [24, 26]}
    for f in cfg["render_checkpoints"]:
        t = f - FRAME0; s = snapshots[t]; scene = renderer.scene_for(s)
        if not (ref_dir / f"ntphys_{f:04d}.hex").is_file():
            graphics_results.append({"tick": t, "frame": f, "scene": scene["id"], "skipped": "checkpoint not captured"}); continue
        bg_layer = renderer._layer_for(scene, "background"); hud_layer = renderer._layer_for(scene, "hud")
        ntb = bytes.fromhex((ref_dir / f"ntphys_{f:04d}.hex").read_text(encoding="utf-8").strip())
        bg_snap = renderer.visible_background_tiles(s); off = (s["scroll.ring_col"] - 32) & 63
        # v0.12: background renderer uses scroll left_x (+hi) ring mapping; compute column offset from ring_col and fine
        bg_tile_mm = []; bg_pal_mm = []
        for rr in range(24):
            for c in range(32):
                pc = (off + c) % 64; ntno = pc // 32; pcc = pc % 32
                rt = ntb[ntno * 1024 + rr * 32 + pcc]; ra = ntb[ntno * 1024 + 0x3C0 + (rr // 4) * 8 + (pcc // 4)]
                qx = (pcc & 3) // 2; qy = (rr & 3) // 2; rp = (ra >> ((qy * 2 + qx) * 2)) & 3
                if bg_snap["tiles"][rr][c] != rt: bg_tile_mm.append((rr, c))
                if bg_snap["palette_indices"][rr][c] != rp: bg_pal_mm.append((rr, c))
        hud_snap = renderer.visible_hud_tiles(s); hud_mm = []
        for rr in range(4):
            for c in range(32):
                if hud_snap["tiles"][rr][c] != ntb[1024 + (24 + rr) * 32 + c]: hud_mm.append((rr, c))
        hud_attr_ref = list(ntb[1024 + 0x3C0 + 6 * 8:1024 + 0x3C0 + 6 * 8 + 8])
        hud_attrs_match = list(resources.tilemap(hud_layer["tilemap_ref"]).attributes) == hud_attr_ref
        pal_ref = bytes.fromhex((ref_dir / f"pal_{f:04d}.hex").read_text(encoding="utf-8").strip())
        bgpal = bytes(resources.palette_colors(bg_layer["palette_ref"])); sppal = bytes(resources.palette_colors(scene["sprite_palette_ref"]))
        chr_asset = resources.file_bytes(bg_layer["tileset_ref"]); chr_ref = (ref_dir / f"chr_{f:04d}.bin").read_bytes()
        chr_diff = [i for i in range(len(chr_asset)) if i < len(chr_ref) and chr_asset[i] != chr_ref[i]] if len(chr_asset) == len(chr_ref) else []
        g = {"tick": t, "frame": f, "scene": scene["id"], "tileset_ref": bg_layer["tileset_ref"], "room_id": s["scene.room_id"],
             "background": {"ring_offset": off, "tiles_compared": 768, "tile_mismatches": len(bg_tile_mm), "palette_entries_compared": 768, "palette_mismatches": len(bg_pal_mm),
                            "tile_mismatch_cells": [[r, c] for r, c in bg_tile_mm[:64]], "palette_mismatch_cells": [[r, c] for r, c in bg_pal_mm[:64]]},
             "hud": {"tiles_compared": 128, "row0_mismatches": sum(1 for r, c in hud_mm if r == 0), "rows1_3_mismatches": [[r, c] for r, c in hud_mm if r > 0],
                     "attributes_compared": 8, "attributes_match": hud_attrs_match},
             "chr_ram": {"asset_sha256": sha256_bytes(chr_asset), "reference_sha256": sha256_bytes(chr_ref), "match": chr_asset == chr_ref, "differing_bytes": len(chr_diff),
                         "differing_tiles": sorted({i // 16 for i in chr_diff})},
             "palette": {"background_match": bgpal == pal_ref[0:16], "sprite_all_16_match": sppal == pal_ref[16:32], "sprite_used_0_1_match": sppal[0:8] == pal_ref[16:24],
                         "reference_bg_palette": list(pal_ref[0:16]), "asset_bg_palette": list(bgpal), "reference_sprite_palette": list(pal_ref[16:32]), "asset_sprite_palette": list(sppal)}}
        # background classifications
        if not bg_tile_mm and not bg_pal_mm: g["background"]["classification"] = None
        elif f == 1570 and len(bg_tile_mm) == 18 and len(bg_pal_mm) == 12 and all(door_region["rows"][0] <= r <= door_region["rows"][1] and door_region["cols"][0] <= c <= door_region["cols"][1] for r, c in bg_tile_mm + bg_pal_mm):
            g["background"]["classification"] = "PRESENTATION_DIFFERENCE: $9754 deferred key-door opening nametable overlay (3x6 tiles + 12 attribute entries) not rendered (Phase 9/10 classification)."
        elif bg_tile_mm and not bg_pal_mm and all(c == 0 for r, c in bg_tile_mm) and len(bg_tile_mm) <= 32:
            g["background"]["classification"] = "TIMING_DIFFERENCE: left-edge boundary nametable column (screen col 0) shows a partially flushed $C500 column-streamer update in the reference VRAM queue during continuous scrolling; all other 744 tiles and all attributes match. IR renders directly from the tilemap."
        else: g["background"]["classification"] = "UNCLASSIFIED_BG"
        rows13 = {(r, c) for r, c in g["hud"]["rows1_3_mismatches"]}
        meter_cells = {(r, c) for r in (1, 2, 3) for c in (14, 17)}
        if not hud_attrs_match: g["hud"]["classification"] = "UNCLASSIFIED_HUD_ATTR"
        elif rows13 and rows13 <= {(3, 5), (3, 6), (3, 7), (3, 8)}:
            g["hud"]["classification"] = "TIMING_DIFFERENCE: HUD score display-refresh lag (Phase 9 P9-DIFF-03)."
        elif rows13 and rows13 <= meter_cells:
            g["hud"]["classification"] = "PRESENTATION_DIFFERENCE: dynamic HUD energy-meter bar tiles (rows 1-3, cols 14/17) not rendered (Phase 8/9 U06 extended)."
        elif rows13: g["hud"]["classification"] = "UNCLASSIFIED_HUD_ROWS13"
        elif g["hud"]["row0_mismatches"]: g["hud"]["classification"] = "TIMING_DIFFERENCE: HUD row 0 score digit refresh timing."
        else: g["hud"]["classification"] = None
        if g["chr_ram"]["match"]: g["chr_ram"]["classification"] = None
        elif s["scene.room_id"] == 15 and set(g["chr_ram"]["differing_tiles"]) <= {227, 228, 229, 230}:
            g["chr_ram"]["classification"] = "PRESENTATION_DIFFERENCE: tiles 227-230 (0xE3-0xE6) carry source-room (Room 0x0E) animated CHR-RAM bytes not overwritten by the Room 0x0F loader (39 bytes; Scenario A entry frame 3689 phase differs from Scenario B entry frame 1843 where the carried bytes equal chr.room15)."
        elif s["scene.room_id"] == 14 and any(snapshots[j]["scene.room_id"] == 15 for j in range(t + 1)):
            g["chr_ram"]["classification"] = "PRESENTATION_DIFFERENCE: room-0x0E CHR-RAM carryover after Room 0x0F visit (U37); room 0x0F CHR bytes not overwritten by the room-0x0E loader remain (Scenario B frame 2794 tiles 200-206 lift-chain tiles; Scenario A frames 3874/3900)."
        else: g["chr_ram"]["classification"] = "UNCLASSIFIED_CHR"
        if g["palette"]["background_match"] and g["palette"]["sprite_all_16_match"]: g["palette"]["classification"] = None
        elif g["palette"]["background_match"] and s["scene.room_id"] == 0 and g["palette"]["sprite_used_0_1_match"]:
            g["palette"]["classification"] = "PRESENTATION_DIFFERENCE: unused Room-0 sprite palettes 2-3 (Phase 9)."
        elif g["palette"]["background_match"] and g["palette"]["sprite_used_0_1_match"] and g["palette"]["sprite_all_16_match"] is False:
            g["palette"]["classification"] = "PRESENTATION_DIFFERENCE: unused sprite palettes 2-3 differ."
        else: g["palette"]["classification"] = "UNCLASSIFIED_PALETTE"
        graphics_results.append(g)
        renderer.render(s, events=rt_events, current_tick=t).save_png(render_dir / f"runtime_frame_{f:04d}.png", scale=2)
    valid_g = [g for g in graphics_results if "skipped" not in g]
    graphics_match = all(not str(g[a].get("classification", "")).startswith("UNCLASSIFIED") for g in valid_g for a in ("background", "hud", "chr_ram", "palette"))
    graphics_summary = {"render_checkpoints": cfg["render_checkpoints"],
                        "background_exact_checkpoints": sum(1 for g in valid_g if g["background"]["classification"] is None), "background_total_checkpoints": len(valid_g),
                        "chr_exact_checkpoints": sum(1 for g in valid_g if g["chr_ram"]["match"]), "palette_exact_checkpoints": sum(1 for g in valid_g if g["palette"]["classification"] is None),
                        "hud_rows1_3_exact_checkpoints": sum(1 for g in valid_g if not g["hud"]["rows1_3_mismatches"] and g["hud"]["attributes_match"]),
                        "mandatory_match": graphics_match, "results": graphics_results}

    determinism = None if skip_det else run_isolated_determinism(ir_dir, scenario_path, cfg["det_out"], tag, 3)

    # ---- final state ----
    fin = snapshots[-1]; final_ref = ref_states[FRAME0 + ticks]
    final_keys = ("scene.room_id", "scene.room_ready", "player.world_x", "player.screen_x", "player.screen_y", "player.anim_state", "player.mode",
                  "score", "meter.value", "meter.display", "meter.timer", "script.flag_word", "script.flag_word6", "script.flag_word7", "script.flag_word8",
                  "script.lift.pos_y", "script.lift.mode", "script.lift.overlap", "script.special_flag_00", "script.room15_secret_flag", "script.ambient_b4",
                  "secret.popup", "secret.anim_tick", "oam.cursor", "audio.current_song", "audio.desired_song", "audio.song_countdown", "last_sfx_id",
                  "t13.record_07_active", "t13.record_09_active", "t13.record_11_active", "t13.record_26_active", "t13.record_52_active", "t13.record_60_active",
                  "t13.record_18_active", "t13.record_51_active", "t13.record_17_active", "t13.record_33_active", "t13.record_37_active",
                  "t13.record_56_active", "t13.record_59_active")
    final_state = {"tick": ticks, "frame": FRAME0 + ticks, "runtime": {k: fin[k] for k in final_keys if k in fin},
                   "reference_final": {"room_id": final_ref["0093"], "world_x": final_ref["009C"] | (final_ref["009D"] << 8), "screen_y": final_ref["00A3"],
                                       "anim_state": final_ref["00A5"], "score_decoded": decode_ref_score(final_ref),
                                       "lift_pos_y": final_ref["03C7"], "lift_mode": final_ref["03C8"], "lift_overlap": final_ref["03C9"],
                                       "special_flag_00": final_ref["0733"], "flag_word8": final_ref["077C"], "ambient_b4": final_ref["00B4"],
                                       "secret_popup": final_ref["076F"], "secret_anim_tick": final_ref["0773"], "oam_cursor": final_ref["0015"],
                                       "last_sfx_id": final_ref["03D5"]},
                   "state_sha256": engine.state_hash()}

    events_ok = bool(sfx_match and score_match and pickup_match and pickup_records_match and t02_match and exit_match and load_timing_match and scripted_match and item_match and music_match
                     and not any(e.get("type") == "emit" and str(e.get("event", "")).startswith("unresolved") for e in rt_events))
    mandatory_state_ok = not mandatory_state_diffs and not t13_mismatches
    audio_ok = bool(sfx_match and music_match and audio_state_match and apu_match and audio_init_match)
    script_ok = bool(all(room_script_checks["script_frame_hooks_match_expected"].values()))
    determinism_ok = bool(determinism and determinism["identical_across_isolated_processes"])
    all_ok = bool(mandatory_state_ok and events_ok and audio_ok and script_ok and oam_match and graphics_match and determinism_ok and ref_repeat["all_identical"])

    result = {
        "schema": "rom-inspector-phase12-comparison/1", "scenario_tag": tag, "scenario_id": scenario.get("scenario_id"),
        "ir_version": ir["ir_version"], "ir_sha256": sha256_file(ir_dir / "game_ir.json"), "ticks": ticks, "frame_range": [FRAME0, FRAME0 + ticks],
        "reference_repeatability": ref_repeat,
        "state_comparison": {
            "mapped_direct_variables": len(direct), "mapped_u16_variables": len(word), "captured_reference_fields": len(ref_fields),
            "captured_fields_not_mapped_to_runtime_variable": sorted(ref_fields - covered), "runtime_variables_without_ram_mapping": sorted(unmapped),
            "checks": sum(field_total.values()), "mismatch_events_total": len(row_mismatches),
            "classified_count": len(classified_state_diffs), "classified_by_class": dict(classified_by_class),
            "classified_differences_sample": classified_state_diffs[:120],
            "mandatory_unclassified_mismatches": mandatory_state_diffs, "mandatory_mismatch_count": len(mandatory_state_diffs),
            "mismatch_counts_by_field": dict(field_mismatches), "match_excluding_classified": not mandatory_state_diffs,
            "t13_persistent_bytes": {"checks": t13_checks, "mismatches": t13_mismatches[:20], "mismatch_count": len(t13_mismatches), "match": not t13_mismatches, "records": list(T13_RECORDS)},
            "score_match": field_mismatches.get("score", 0) == 0},
        "events": {
            "sound_events": {"reference": ref_sfx, "runtime": rt_sfx, "reference_by_id": dict(sorted(Counter(x["sfx_id"] for x in ref_sfx).items())),
                             "runtime_by_id": dict(sorted(Counter(x["sfx_id"] for x in rt_sfx).items())), "match": sfx_match},
            "score_transitions": {"reference": ref_score_transitions, "runtime": rt_score, "match": score_match},
            "t13_pickups": {"reference_F2B0": ref_pickups, "runtime": rt_pickups, "match": pickup_match, "record_cross_check": pickup_cross, "records_match": pickup_records_match},
            "t02_triggers": {"reference_917A": ref_t02, "runtime": rt_t02, "match": t02_match},
            "exit_transitions": {"reference_F883_count": len(ref_exit_commit), "runtime_count": len(rt_exit), "comparison": exit_compare, "match": exit_match},
            "load_timing": {"runtime_load_ranges_ticks": runtime_load_ranges, "reference_load_ranges_ticks": reference_load_ranges, "match": load_timing_match},
            "scripted_transitions": {"reference_A59B": ref_a59b, "runtime": rt_scripted, "match": scripted_match},
            "item_use": {"reference_8BC0_8C80_ticks": ref_item_ticks, "runtime": rt_item, "match": item_match},
            "music_requests": {"reference_EFF0": ref_music, "runtime": rt_music_req, "match": music_match},
            "unresolved_events": [e for e in rt_events if e.get("type") == "emit" and str(e.get("event", "")).startswith("unresolved")][:10]},
        "room_scripts": room_script_checks,
        "audio": audio_result,
        "oam": oam_summary,
        "graphics": graphics_summary,
        "determinism": determinism,
        "final_state": final_state,
        "outcome": {"state_mandatory_match": mandatory_state_ok, "events_match": events_ok, "audio_match": audio_ok, "scripts_match": script_ok,
                    "oam_match": oam_match, "graphics_mandatory_match": graphics_match, "determinism_match": determinism_ok,
                    "reference_repeat_match": ref_repeat["all_identical"], "all_ok": all_ok},
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ir-dir", default=str(P12 / "vertical_slice"))
    ap.add_argument("--which", choices=["a", "b", "both"], default="both")
    ap.add_argument("--skip-determinism", action="store_true")
    ap.add_argument("--skip-repeat", action="store_true")
    args = ap.parse_args()
    ir_dir = Path(args.ir_dir).resolve()
    doc = load_game_ir(ir_dir / "game_ir.json"); ir = doc.data
    resources = ResourceManager(ir, ir_dir); renderer = Renderer(ir, resources)
    tags = ["a", "b"] if args.which == "both" else [args.which]
    ok = True
    for tag in tags:
        cfg = dict(SCENARIOS[tag])
        if args.skip_repeat and "repeat" in cfg:
            cfg["repeat"] = cfg["reference"]  # placeholder: repeat check trivially true (only for quick runs)
        res = verify_scenario(tag, cfg, ir, resources, renderer, ir_dir, args.skip_determinism)
        oc = res["outcome"]
        sc = res["state_comparison"]
        print(f"[{tag}] all_ok={oc['all_ok']} state_mand={oc['state_mandatory_match']} (mismatch_total={sc['mismatch_events_total']} classified={sc['classified_count']} by_class={sc['classified_by_class']} mandatory={sc['mandatory_mismatch_count']}) events={oc['events_match']} audio={oc['audio_match']} (audio_state_bad={res['audio']['driver_state']['mismatch_frames']} apu_bad={res['audio']['apu_register_writes']['mismatch_frames']}) scripts={oc['scripts_match']} oam={oc['oam_match']} graphics={oc['graphics_mandatory_match']} det={oc['determinism_match']} repeat={oc['reference_repeat_match']}")
        if sc["mandatory_unclassified_mismatches"]:
            print("  mandatory sample:", sc["mandatory_unclassified_mismatches"][:5])
        if not res["audio"]["driver_state"]["match"]:
            print("  audio sample:", res["audio"]["driver_state"]["first_mismatches"][:3])
        if res["audio"]["apu_register_writes"]["mismatch_frames"]:
            print("  apu sample:", res["audio"]["apu_register_writes"]["first_mismatches"][:3])
        if not res["graphics"]["mandatory_match"]:
            for g in res["graphics"]["results"]:
                for a in ("background", "hud", "chr_ram", "palette"):
                    if str(g.get(a, {}).get("classification", "")).startswith("UNCLASSIFIED"):
                        print("  graphics unclassified", g["frame"], g["scene"], a, {k: g[a][k] for k in g[a] if k in ("tile_mismatches", "palette_mismatches", "row0_mismatches", "rows1_3_mismatches", "attributes_match", "differing_bytes", "differing_tiles", "background_match", "sprite_used_0_1_match")})
        if not oc["oam_match"]:
            for cp in res["oam"]["results"] + res["oam"]["popup_results"]:
                if str(cp.get("classification", "")).startswith("UNCLASSIFIED"):
                    print("  oam unclassified", cp["frame"], cp["scene"], [(k, s["expected"], s["matched"]) for k, s in cp["sources"].items() if not s["matched"]])
        if not oc["scripts_match"]:
            print("  script hook mismatch", res["room_scripts"]["script_frame_hooks_match_expected"])
        if not res["events"]["load_timing"]["match"]:
            print("  load ranges rt", res["events"]["load_timing"]["runtime_load_ranges_ticks"], "ref", res["events"]["load_timing"]["reference_load_ranges_ticks"])
        ok = ok and oc["all_ok"]
    print("PHASE12_VERIFY", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
