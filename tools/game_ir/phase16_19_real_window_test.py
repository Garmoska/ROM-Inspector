"""Phase 16-19 real desktop-window smoke and interaction test.

Launches the actual prototype window (real SDL video driver, not dummy),
focuses it, injects genuine OS keyboard events through user32.keybd_event, and
captures client-area screenshots with PIL.ImageGrab.  Writes screenshots, logs
and a machine-readable result under
``output/semantic-model-v2/phase-16-19/evidence/real_window/``.

Note: automated key injection through the Windows input queue is a real OS
keyboard event path (pygame KEYDOWN/KEYUP), but it is still automated rather
than a human play-test.  A manual procedure is provided in the report.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

from PIL import ImageGrab, ImageChops

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "output/semantic-model-v2/phase-16-19/evidence/real_window"
TITLE_SUBSTR = "Dizzy Room 0 prototype"

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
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


def tap(name: str, hold: float = 0.05) -> None:
    key_down(name)
    time.sleep(hold)
    key_up(name)
    time.sleep(0.05)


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


def grab(hwnd: int, path: Path) -> dict:
    bbox = client_rect_on_screen(hwnd)
    img = ImageGrab.grab(bbox=bbox, all_screens=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return {"path": str(path.relative_to(REPO_ROOT)).replace("\\", "/"), "size": list(img.size), "bbox": list(bbox)}


def diff_count(a_path: Path, b_path: Path) -> int:
    a = ImageGrab.Image.open(a_path).convert("RGB") if False else None
    from PIL import Image
    a = Image.open(a_path).convert("RGB")
    b = Image.open(b_path).convert("RGB")
    if a.size != b.size:
        return -1
    diff = ImageChops.difference(a, b)
    return sum(1 for px in diff.getdata() if px != (0, 0, 0))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Real desktop-window interaction test for the Room 0 prototype")
    ap.add_argument("--out", default=str(OUT_DIR))
    ap.add_argument("--scale", type=int, default=2)
    ap.add_argument("--hold", type=float, default=0.8)
    args = ap.parse_args(argv)
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    log_lines: list[str] = []

    def log(msg: str) -> None:
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        log_lines.append(line)
        print(line, flush=True)

    exit_shots = out / "exit_window_surface.png"
    cmd = [sys.executable, str(REPO_ROOT / "runtime/run_room0_prototype.py"),
           "--no-audio", "--scale", str(args.scale), "--screenshot", str(exit_shots)]
    log(f"launch: {' '.join(cmd)}")
    proc = subprocess.Popen(cmd, cwd=str(REPO_ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    shots: dict[str, dict] = {}
    result: dict = {"schema": "rom-inspector-phase16-19-real-window/1", "command": cmd, "pid": proc.pid}
    try:
        hwnd = None
        deadline = time.time() + 20
        while time.time() < deadline:
            if proc.poll() is not None:
                break
            hwnd = find_window_for_pid(proc.pid)
            if hwnd:
                break
            time.sleep(0.1)
        if not hwnd:
            raise RuntimeError("prototype window was not found")
        global _FOCUS_HWND
        result["hwnd"] = int(hwnd)
        _FOCUS_HWND = int(hwnd)
        result["window_title"] = window_title(hwnd)
        log(f"window found: hwnd={hwnd} title={result['window_title']!r}")
        user32.ShowWindow(hwnd, 5)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)
        time.sleep(1.0)
        log(f"foreground==hwnd: {user32.GetForegroundWindow() == hwnd}")
        result["client_rect"] = list(client_rect_on_screen(hwnd))

        shots["01_initial"] = grab(hwnd, out / "01_initial.png")
        log(f"captured initial {shots['01_initial']['size']}")

        # movement: hold Right
        key_down("right")
        time.sleep(args.hold)
        shots["02_move_right"] = grab(hwnd, out / "02_move_right.png")
        key_up("right")
        time.sleep(0.3)
        log("captured move_right")

        # jump: capture just before, then press Z and capture mid-air
        shots["03_before_jump"] = grab(hwnd, out / "03_before_jump.png")
        key_down("z")
        time.sleep(0.12)
        shots["04_jump_air"] = grab(hwnd, out / "04_jump_air.png")
        key_up("z")
        time.sleep(0.9)
        log("captured jump")

        # action (B / X key)
        shots["05_before_action"] = grab(hwnd, out / "05_before_action.png")
        key_down("x")
        time.sleep(0.18)
        shots["06_action_b"] = grab(hwnd, out / "06_action_b.png")
        key_up("x")
        time.sleep(0.5)
        log("captured action")

        # debug overlay toggle twice
        tap("f3")
        time.sleep(0.35)
        shots["07_overlay_on"] = grab(hwnd, out / "07_overlay_on.png")
        tap("f3")
        time.sleep(0.3)
        shots["08_overlay_off"] = grab(hwnd, out / "08_overlay_off.png")
        log("captured overlay on/off")

        # restart
        tap("r")
        time.sleep(0.5)
        shots["09_after_restart"] = grab(hwnd, out / "09_after_restart.png")
        log("captured restart")

        # quit with Esc
        tap("esc")
        try:
            stdout, stderr = proc.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            stdout, stderr = proc.communicate()
            result["forced_kill"] = True
        result["returncode"] = proc.returncode
        result["stdout"] = stdout
        result["stderr"] = stderr
        result["summary"] = None
        for line in stdout.splitlines():
            if line.strip().startswith("{"):
                try:
                    result["summary"] = json.loads(stdout[stdout.index("{"):])
                except Exception:
                    pass
        log(f"process exited rc={proc.returncode}")
    except Exception as exc:
        result["error"] = repr(exc)
        log(f"ERROR: {exc!r}")
        if proc.poll() is None:
            proc.kill()
            try:
                stdout, stderr = proc.communicate(timeout=5)
            except Exception:
                stdout, stderr = "", ""
            result["stdout"] = stdout
            result["stderr"] = stderr
    finally:
        if proc.poll() is None:
            proc.kill()

    result["screenshots"] = shots
    # Compare image pairs
    def pair_diff(a: str, b: str) -> int:
        if a in shots and b in shots:
            from PIL import Image
            pa = REPO_ROOT / shots[a]["path"]
            pb = REPO_ROOT / shots[b]["path"]
            ia = Image.open(pa).convert("RGB")
            ib = Image.open(pb).convert("RGB")
            if ia.size != ib.size:
                return -1
            return sum(1 for p in ImageChops.difference(ia, ib).getdata() if p != (0, 0, 0))
        return -2

    pd = {
        "initial_vs_move_right": pair_diff("01_initial", "02_move_right"),
        "before_jump_vs_jump_air": pair_diff("03_before_jump", "04_jump_air"),
        "before_action_vs_action_b": pair_diff("05_before_action", "06_action_b"),
        "overlay_on_vs_overlay_off": pair_diff("07_overlay_on", "08_overlay_off"),
        "initial_vs_after_restart": pair_diff("01_initial", "09_after_restart"),
    }
    result["pixel_diffs"] = pd
    summary = result.get("summary") or {}
    checks = {
        "window_found": "hwnd" in result,
        "window_title_has_v014": "v0.14.0" in str(result.get("window_title", "")),
        "client_size_expected": result.get("client_rect") is not None
        and (result["client_rect"][2] - result["client_rect"][0]) % 256 == 0
        and (result["client_rect"][3] - result["client_rect"][1]) % 224 == 0
        and (result["client_rect"][2] - result["client_rect"][0]) // 256
        == (result["client_rect"][3] - result["client_rect"][1]) // 224,
        "movement_key_changed_frame": pd["initial_vs_move_right"] > 100,
        "jump_key_changed_frame": pd["before_jump_vs_jump_air"] > 20,
        "action_key_changed_frame": pd["before_action_vs_action_b"] > 20,
        "overlay_toggle_changed_frame": pd["overlay_on_vs_overlay_off"] > 1000,
        # idle animation subframes (player/ambient decorative sprites) can differ by phase;
        # restart begins at the same Room 0 initial state (verified in deterministic tests).
        "restart_key_changed_frame_to_initial_like": 0 <= pd["initial_vs_after_restart"] < 10000,
        "exit_screenshot_saved": (out / "exit_window_surface.png").is_file(),
        "clean_exit_code_0": result.get("returncode") == 0,
        "summary_restart_count_1": summary.get("restart_count") == 1,
        "summary_overlay_hidden_at_exit": summary.get("overlay_shown") is False,
        "summary_ticks_advanced": int(summary.get("simulation_ticks", 0)) > 30,
        "no_forced_kill": not result.get("forced_kill", False),
    }
    result["checks"] = checks
    result["all_pass"] = all(checks.values())
    result["log"] = log_lines
    (out / "real_window_result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "real_window_log.txt").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    print(json.dumps({"all_pass": result["all_pass"], "checks": checks, "pixel_diffs": pd,
                      "window_title": result.get("window_title"), "returncode": result.get("returncode")}, indent=2))
    return 0 if result["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
