"""Phase 20-23 real desktop-window end-to-end interaction test (Game IR v0.15.0).

Launches the actual prototype window with a real SDL video driver (not dummy),
focuses it, drives gameplay through genuine OS keyboard events via
``user32.keybd_event``, and schedules inputs adaptively from the running
window's NDJSON state log (authoritative simulation tick/room/player state),
not from blind fixed sleeps.  Covers Room 0 move, jump, key pickup,
inventory/HUD key icon movement, door use, door visual patch update,
score/world change, room transition to Room 0x0E, restart, and clean exit.

Outputs screenshots (client-area captured with PIL.ImageGrab, asynchronously
so capture latency never blocks input scheduling), input log, state
checkpoints, hashes, window info and exit status under
``output/semantic-model-v2/phase-20-23/evidence/real_window/``.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import queue
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

from PIL import Image, ImageChops, ImageGrab

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "output/semantic-model-v2/phase-20-23/evidence/real_window"
SCENARIO = REPO_ROOT / "output/semantic-model-v2/phase-20-23/scenarios/s5_room_transition.json"
TITLE_SUBSTR = "Dizzy multi-room prototype"

user32 = ctypes.windll.user32
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass

VK = {
    "left": 0x25, "right": 0x27, "up": 0x26, "down": 0x28,
    "z": 0x5A, "x": 0x58, "r": 0x52, "f3": 0x72, "esc": 0x1B, "space": 0x20,
}
EXTENDED_VK = {0x25, 0x26, 0x27, 0x28}
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_EXTENDEDKEY = 0x0001
_FOCUS_HWND: int | None = None


def _ensure_focus() -> None:
    if _FOCUS_HWND:
        user32.SetForegroundWindow(_FOCUS_HWND)
        user32.SetFocus(_FOCUS_HWND)


def key_down(name: str) -> None:
    _ensure_focus()
    vk = VK[name.lower()]
    scan = user32.MapVirtualKeyW(vk, 0)
    flags = KEYEVENTF_EXTENDEDKEY if vk in EXTENDED_VK else 0
    user32.keybd_event(vk, scan, flags, 0)


def key_up(name: str) -> None:
    _ensure_focus()
    vk = VK[name.lower()]
    scan = user32.MapVirtualKeyW(vk, 0)
    flags = KEYEVENTF_KEYUP | (KEYEVENTF_EXTENDEDKEY if vk in EXTENDED_VK else 0)
    user32.keybd_event(vk, scan, flags, 0)


def tap(name: str, hold: float = 0.06) -> None:
    key_down(name)
    time.sleep(hold)
    key_up(name)


def find_window_for_pid(pid: int) -> int | None:
    result: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def enum_proc(hwnd, lparam):
        proc_id = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(proc_id))
        if proc_id.value == pid and user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if TITLE_SUBSTR in buf.value:
                result.append(int(hwnd))
                return False
        return True

    user32.EnumWindows(enum_proc, 0)
    return result[0] if result else None


def window_title(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def client_rect_on_screen(hwnd: int) -> tuple[int, int, int, int]:
    rect = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    pt = wintypes.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    w = rect.right - rect.left
    h = rect.bottom - rect.top
    return pt.x, pt.y, pt.x + w, pt.y + h


class ScreenshotWorker(threading.Thread):
    """Captures window screenshots off the input-scheduling thread."""

    def __init__(self, hwnd: int, out_dir: Path):
        super().__init__(daemon=True)
        self.hwnd = hwnd
        self.out_dir = out_dir
        self.jobs: "queue.Queue[tuple[str, Path]]" = queue.Queue()
        self.results: dict[str, dict] = {}
        self.done = threading.Event()

    def submit(self, name: str, path: Path) -> None:
        self.jobs.put((name, path))

    def run(self) -> None:
        while True:
            try:
                name, path = self.jobs.get(timeout=0.2)
            except queue.Empty:
                if self.done.is_set():
                    return
                continue
            if name == "__stop__":
                return
            try:
                bbox = client_rect_on_screen(self.hwnd)
                img = ImageGrab.grab(bbox=bbox, all_screens=True)
                path.parent.mkdir(parents=True, exist_ok=True)
                img.save(path)
                self.results[name] = {
                    "path": str(path.relative_to(REPO_ROOT)).replace("\\", "/"),
                    "size": list(img.size), "bbox": list(bbox),
                    "captured_wall": round(time.time(), 6),
                }
            except Exception as exc:  # pragma: no cover - desktop capture failure
                self.results[name] = {"path": str(path), "error": repr(exc)}
            finally:
                self.jobs.task_done()


def load_actions() -> tuple[int, dict[int, set[str]]]:
    doc = json.loads(SCENARIO.read_text(encoding="utf-8"))
    acts: dict[int, set[str]] = {}
    for w in doc.get("windows", []):
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            acts.setdefault(t, set()).update(w["actions"])
    return int(doc["ticks"]), acts


def _pair_diff(a_path: Path, b_path: Path) -> int:
    if not a_path.is_file() or not b_path.is_file():
        return -2
    a = Image.open(a_path).convert("RGB")
    b = Image.open(b_path).convert("RGB")
    if a.size != b.size:
        return -1
    return sum(1 for px in ImageChops.difference(a, b).getdata() if px != (0, 0, 0))


def _region_diff(a_path: Path, b_path: Path, box: tuple[int, int, int, int]) -> int:
    if not a_path.is_file() or not b_path.is_file():
        return -2
    a = Image.open(a_path).convert("RGB").crop(box)
    b = Image.open(b_path).convert("RGB").crop(box)
    if a.size != b.size:
        return -1
    return sum(1 for px in ImageChops.difference(a, b).getdata() if px != (0, 0, 0))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Phase 20-23 real-window adaptive end-to-end test")
    ap.add_argument("--out", default=str(OUT_DIR))
    ap.add_argument("--scale", type=int, default=2)
    args = ap.parse_args(argv)
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    log_lines: list[str] = []
    input_log: list[dict] = []

    def log(msg: str) -> None:
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        log_lines.append(line)
        print(line, flush=True)

    max_tick, acts = load_actions()
    STATE_LOG = out / "state_log.ndjson"
    if STATE_LOG.exists():
        STATE_LOG.unlink()
    exit_shot = out / "exit_window_surface.png"
    cmd = [sys.executable, str(REPO_ROOT / "runtime/run_room0_prototype.py"),
           "--no-audio", "--scale", str(args.scale), "--screenshot", str(exit_shot),
           "--state-log", str(STATE_LOG)]
    env = dict(os.environ)
    env.pop("SDL_VIDEODRIVER", None)
    env.pop("SDL_AUDIODRIVER", None)
    log(f"launch: {' '.join(cmd)}")
    proc = subprocess.Popen(cmd, cwd=str(REPO_ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, env=env)

    result: dict = {
        "schema": "rom-inspector-phase20-23-real-window/1",
        "command": cmd, "pid": proc.pid, "scenario": str(SCENARIO.relative_to(REPO_ROOT)).replace("\\", "/"),
        "input_method": "user32.keybd_event genuine OS keyboard events + real SDL desktop window",
        "scheduling": "adaptive: runtime tick/state read from NDJSON state log every ~3 ms; desired key set from "
                      "authoritative scenario window at current_tick+1; key diffs injected through OS queue; "
                      "state-predicate waits for milestones/restart/exit",
    }
    shots: dict[str, dict] = {}
    checkpoints: dict[str, dict] = {}
    worker: ScreenshotWorker | None = None
    held: set[str] = set()
    key_map = {"left": "left", "right": "right", "a": "z", "b": "x"}
    stage_restart_sent = False
    restart_tick_before = None
    seen_restart = False
    last_state: dict | None = None
    first_state_tick: int | None = None
    max_tick_seen = 0
    records_seen = 0
    milestones_done: set[str] = set()

    def record_input(key: str, action: str, state: dict | None) -> None:
        entry = {
            "wall_time": round(time.time(), 6),
            "tick": int(state.get("tick", -1)) if state else -1,
            "frame": int(state.get("frame", -1)) if state else -1,
            "action": action, "key": key,
            "room": state.get("room_id") if state else None,
            "world_x": state.get("world_x") if state else None,
            "screen_y": state.get("screen_y") if state else None,
        }
        input_log.append(entry)

    def set_held(desired: set[str], state: dict | None) -> None:
        nonlocal held
        want = {key_map[a] for a in desired if a in key_map}
        for k in sorted(held - want):
            key_up(k)
            record_input(k, "key_up", state)
        for k in sorted(want - held):
            key_down(k)
            record_input(k, "key_down", state)
        held = want

    def trigger_shot(name: str, state: dict | None) -> None:
        if name in milestones_done:
            return
        milestones_done.add(name)
        if worker is not None:
            worker.submit(name, out / f"{name}.png")
        checkpoints[name] = {
            "tick": state.get("tick") if state else None,
            "frame": state.get("frame") if state else None,
            "state_sha256": state.get("state_sha256") if state else None,
            "pres_sha256": state.get("pres_sha256") if state else None,
            "frame_sha256": state.get("frame_sha256") if state else None,
            "room_id": state.get("room_id") if state else None,
            "loading": state.get("loading") if state else None,
            "world_x": state.get("world_x") if state else None,
            "screen_y": state.get("screen_y") if state else None,
            "score": state.get("score") if state else None,
            "queue_b0": state.get("queue_b0") if state else None,
            "queue_b3": state.get("queue_b3") if state else None,
            "key_active": state.get("key_active") if state else None,
            "door_patches": state.get("door_patches") if state else None,
            "screenshot": f"{name}.png",
        }
        log(f"checkpoint {name}: tick={checkpoints[name]['tick']} room={checkpoints[name]['room_id']} "
            f"wx={checkpoints[name]['world_x']} score={checkpoints[name]['score']} "
            f"key={checkpoints[name]['key_active']} b3={checkpoints[name]['queue_b3']} "
            f"patches={checkpoints[name]['door_patches']}")

    try:
        hwnd = None
        deadline = time.time() + 25
        while time.time() < deadline:
            if proc.poll() is not None:
                break
            hwnd = find_window_for_pid(proc.pid)
            if hwnd:
                break
            time.sleep(0.05)
        if not hwnd:
            raise RuntimeError("prototype window was not found")
        global _FOCUS_HWND
        result["hwnd"] = int(hwnd)
        _FOCUS_HWND = int(hwnd)
        result["window_title"] = window_title(hwnd)
        user32.ShowWindow(hwnd, 5)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)
        worker = ScreenshotWorker(int(hwnd), out)
        worker.start()
        log(f"window found hwnd={hwnd} title={result['window_title']!r}")
        # wait briefly only until the app has written its first state record, then
        # start adaptive OS key scheduling immediately (no fixed startup delay).
        t_wait = time.time() + 3
        while time.time() < t_wait and (not STATE_LOG.exists() or STATE_LOG.stat().st_size < 10):
            time.sleep(0.002)
        result["client_rect"] = list(client_rect_on_screen(int(hwnd)))
        result["foreground_matches"] = bool(user32.GetForegroundWindow() == int(hwnd))

        # Incremental NDJSON tail reader.
        offset = 0
        pending = ""
        meta_rec = None
        start_time = time.time()
        last_poll = 0.0
        sched_stopped = False
        while True:
            # read new complete lines
            if STATE_LOG.exists():
                size = STATE_LOG.stat().st_size
                if size > offset:
                    with STATE_LOG.open("rb") as fh:
                        fh.seek(offset)
                        chunk = fh.read().decode("utf-8", errors="replace")
                        offset = fh.tell()
                    pending += chunk
                    while "\n" in pending:
                        line, pending = pending.split("\n", 1)
                        if not line.strip():
                            continue
                        try:
                            rec = json.loads(line)
                        except Exception:
                            continue
                        if rec.get("type") == "meta":
                            meta_rec = rec
                            result["window_info"] = rec.get("window")
                            result["ir_version_logged"] = rec.get("ir_version")
                            result["game_ir_logged"] = rec.get("game_ir")
                            continue
                        records_seen += 1
                        max_tick_seen = max(max_tick_seen, int(rec.get("tick", 0)))
                        if first_state_tick is None:
                            first_state_tick = int(rec.get("tick", -1))
                        last_state = rec
                        if worker is not None and "initial" not in milestones_done:
                            trigger_shot("initial", rec)
            st = last_state
            now = time.time()
            if proc.poll() is not None:
                break
            if st is not None and now - start_time > 45:
                break
            if st is not None:
                tick = int(st.get("tick", 0))
                room = int(st.get("room_id", 0))
                loading = int(st.get("loading", 0))
                key_active = int(st.get("key_active", 0))
                wx = int(st.get("world_x", 0))
                sy = int(st.get("screen_y", 0))
                grounded = int(st.get("grounded", 0))
                qb0 = int(st.get("queue_b0", 0))
                qb3 = int(st.get("queue_b3", 0))
                score = int(st.get("score", 0))
                patches = int(st.get("door_patches", 0))
                # Milestone screenshots (triggered adaptively from live runtime state)
                if wx >= 205 and tick > 10:
                    trigger_shot("move_right", st)
                if grounded == 0 and tick >= 50 and "jump_air" not in milestones_done:
                    trigger_shot("jump_air", st)
                if key_active > 0 and wx <= 118 and sy <= 62:
                    trigger_shot("key_before", st)
                if key_active == 0 and qb0 == 9:
                    trigger_shot("key_pickup", st)
                if qb3 == 9:
                    trigger_shot("inventory_slot3", st)
                if room == 0 and wx >= 425 and qb3 == 9:
                    trigger_shot("door_before", st)
                if patches >= 2 and score >= 2 and room == 0:
                    trigger_shot("door_patch_after", st)
                if room == 14 and loading == 1:
                    trigger_shot("room0e_loading", st)
                if room == 14 and loading == 0:
                    trigger_shot("room0e_arrived", st)
                # Input control loop (adaptive from authoritative tick window + state predicates)
                if not sched_stopped:
                    if room == 14 and loading == 0:
                        set_held(set(), st)
                        sched_stopped = True
                        log(f"room 0x0E arrived at tick {tick}; stopping input schedule")
                    else:
                        # baseline schedule from natural scenario windows at next tick
                        desired = set(acts.get(tick + 1, set()))
                        # state-aware fallback if the short second-B window was skipped by
                        # an OS scheduling hiccup: retry once the patched door is present.
                        b2_seen = any(e["key"] == "x" and e["action"] == "key_down" and e["tick"] >= 640
                                      for e in input_log)
                        if (not b2_seen and room == 0 and patches >= 2 and score >= 2
                                and 655 <= tick <= 665):
                            desired = {"b"}
                        if tick >= 700 and room == 0:
                            desired = set()
                        # only pulse keys without hammering the scheduler
                        if now - last_poll >= 0.002:
                            set_held(desired, st)
                            last_poll = now
                else:
                    if not stage_restart_sent and "room0e_arrived" in milestones_done and \
                            worker is not None and "room0e_arrived" in worker.results:
                        if held:
                            set_held(set(), st)
                        restart_tick_before = tick
                        record_input("r", "key_down", st)
                        key_down("r")
                        time.sleep(0.06)
                        key_up("r")
                        record_input("r", "key_up", st)
                        stage_restart_sent = True
                        log(f"restart key sent at tick {tick} room {room}")
                    elif stage_restart_sent and not seen_restart:
                        if restart_tick_before is not None and tick < restart_tick_before - 50 and room == 0:
                            seen_restart = True
                            time.sleep(0.12)
                            trigger_shot("restarted", st)
                            log(f"restart observed: tick={tick} room={room} score={score}")
                    elif seen_restart and worker is not None and "restarted" in worker.results:
                        break
            time.sleep(0.003)
        # cleanup keys before exit
        if held:
            for k in sorted(held):
                key_up(k)
                record_input(k, "key_up", last_state)
            held = set()
        if not stage_restart_sent:
            # best-effort restart if room arrival wasn't captured, to still test restart path
            pass
        result["milestones_done"] = sorted(milestones_done)
        # focus + Esc clean exit
        if proc.poll() is None:
            tap("esc")
            try:
                stdout, stderr = proc.communicate(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                stdout, stderr = proc.communicate()
                result["forced_kill"] = True
        else:
            stdout, stderr = proc.communicate()
        result["returncode"] = proc.returncode
        result["stdout"] = stdout
        result["stderr"] = stderr
        result["summary"] = None
        for idx, line in enumerate(stdout.splitlines()):
            if line.strip().startswith("{"):
                try:
                    result["summary"] = json.loads(stdout[stdout.index("{"):])
                    break
                except Exception:
                    pass
        log(f"process exited rc={proc.returncode}")
    except Exception as exc:
        result["error"] = repr(exc)
        log(f"ERROR: {exc!r}")
        if held:
            for k in sorted(held):
                key_up(k)
            held = set()
        if proc.poll() is None:
            proc.kill()
            try:
                stdout, stderr = proc.communicate(timeout=5)
            except Exception:
                stdout, stderr = "", ""
            result["stdout"] = stdout
            result["stderr"] = stderr
    finally:
        if worker is not None:
            worker.done.set()
            worker.submit("__stop__", out / "_unused.png")
            worker.join(timeout=5)
            shots = worker.results
        if proc.poll() is None:
            proc.kill()
            try:
                proc.wait(timeout=5)
            except Exception:
                pass

    result["state_records_logged"] = records_seen
    result["first_state_record_tick"] = first_state_tick
    result["max_state_tick_seen"] = max_tick_seen
    result["state_log"] = str(STATE_LOG.relative_to(REPO_ROOT)).replace("\\", "/") if STATE_LOG.exists() else None
    result["window_info"] = result.get("window_info") or (meta_rec.get("window") if isinstance(meta_rec, dict) else None)
    result["screenshots"] = shots
    result["checkpoints"] = checkpoints
    result["input_log"] = input_log
    (out / "input_log.ndjson").write_text(
        "\n".join(json.dumps(e, sort_keys=True) for e in input_log) + ("\n" if input_log else ""),
        encoding="utf-8")
    # pixel comparisons (client-area screenshots; scale app -> window)
    def spath(name: str) -> Path:
        return out / f"{name}.png"
    pd = {
        "initial_vs_move_right": _pair_diff(spath("initial"), spath("move_right")),
        "key_before_vs_key_pickup": _pair_diff(spath("key_before"), spath("key_pickup")),
        "initial_vs_inventory_slot3_hud": _region_diff(spath("initial"), spath("inventory_slot3"),
                                                       (0, int(189 * args.scale), int(256 * args.scale), int(224 * args.scale)))
        if spath("initial").is_file() else -2,
        "door_before_vs_door_patch_after": _pair_diff(spath("door_before"), spath("door_patch_after")),
        "room0_vs_room0e_arrived": _pair_diff(spath("inventory_slot3"), spath("room0e_arrived")),
        "room0e_loading_vs_room0e_arrived": _pair_diff(spath("room0e_loading"), spath("room0e_arrived")),
        "room0e_arrived_vs_restarted": _pair_diff(spath("room0e_arrived"), spath("restarted")),
    }
    result["pixel_diffs"] = pd
    summary = result.get("summary") or {}
    cps = checkpoints
    checks = {
        "window_found": "hwnd" in result,
        "window_title_v015": "v0.15.0" in str(result.get("window_title", "")),
        "real_sdl_window_info": isinstance(result.get("window_info"), dict)
        and result["window_info"].get("caption") == result.get("window_title"),
        "client_size_matches_scale": result.get("client_rect") is not None
        and (result["client_rect"][2] - result["client_rect"][0]) == 256 * args.scale
        and (result["client_rect"][3] - result["client_rect"][1]) == 224 * args.scale,
        "initial_state_tick0_room0_logged": first_state_tick == 0 and "initial" in cps
        and cps["initial"].get("room_id") == 0,
        "move_state_observed": "move_right" in cps and int(cps["move_right"].get("world_x", 0)) > 200,
        "jump_state_observed": "jump_air" in cps,
        "key_pickup_observed": "key_pickup" in cps and cps["key_pickup"].get("key_active") == 0
        and cps["key_pickup"].get("queue_b0") == 9,
        "key_before_pickup_observed": "key_before" in cps and int(cps["key_before"].get("key_active", 0)) > 0,
        "inventory_slot3_observed": "inventory_slot3" in cps and cps["inventory_slot3"].get("queue_b3") == 9,
        "door_patch_update_observed": "door_patch_after" in cps
        and int(cps["door_patch_after"].get("door_patches", 0)) >= 2,
        "score_change_observed": "door_patch_after" in cps and int(cps["door_patch_after"].get("score", 0)) >= 2,
        "room_transition_observed": "room0e_arrived" in cps
        and cps["room0e_arrived"].get("room_id") == 14 and cps["room0e_arrived"].get("loading") == 0,
        "restart_observed": "restarted" in cps and cps["restarted"].get("room_id") == 0
        and int(cps["restarted"].get("score", 1)) == 0,
        "restart_count_summary_1": summary.get("restart_count") == 1,
        "visual_change_move": pd["initial_vs_move_right"] > 100,
        "visual_change_key_pickup_hud": pd["initial_vs_inventory_slot3_hud"] > 50,
        "visual_change_door_patch": pd["door_before_vs_door_patch_after"] > 50,
        "visual_change_room_transition": pd["room0_vs_room0e_arrived"] > 500,
        "visual_change_restart": pd["room0e_arrived_vs_restarted"] > 500,
        "all_milestone_screenshots_present": all(
            (out / f"{n}.png").is_file() for n in
            ("initial", "move_right", "jump_air", "key_before", "key_pickup", "inventory_slot3",
             "door_before", "door_patch_after", "room0e_loading", "room0e_arrived", "restarted")),
        "clean_exit_code_0": result.get("returncode") == 0,
        "ticks_covered_pre_restart": max_tick_seen >= 650,
        "no_forced_kill": not result.get("forced_kill", False),
        "state_log_present": STATE_LOG.is_file() and records_seen > 100,
        "input_log_nonempty": len(input_log) > 10,
    }
    result["checks"] = checks
    result["all_pass"] = all(checks.values())
    result["log"] = log_lines
    (out / "real_window_result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "real_window_log.txt").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    print(json.dumps({"all_pass": result["all_pass"], "checks": checks, "pixel_diffs": pd,
                      "window_title": result.get("window_title"), "returncode": result.get("returncode"),
                      "milestones": sorted(milestones_done)}, indent=2))
    return 0 if result["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
