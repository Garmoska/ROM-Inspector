"""Run the deterministic Phase 10 natural-input MesenCE reference capture (twice for repeatability).

The Phase 10 capture extends the Phase 9 natural-input prefix (frames 1..1585, identical
controller windows) with natural Room 0x0E exploration and the natural return door to Room 0.
No state/RAM injection is used.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
DEFAULT_MESEN = REPO_ROOT.parent / "mesence-recon" / "dist" / "mesen-nightly" / "Mesen.exe"
PHASE10 = REPO_ROOT / "output/semantic-model-v2/phase-10"
TEMPLATE_PATH = REPO_ROOT / "tools/game_ir/capture_phase10.lua.tmpl"

FRAME0 = 899
MAX_FRAMES = 2900

# (start_frame, end_frame, buttons, role) - absolute endFrame indices, natural input only.
WINDOWS = [
    (620, 623, ["start"], "natural boot: leave title/intro"),
    (820, 823, ["start"], "natural boot: advance narration"),
    (900, 956, ["right"], "Room 0: climb toward beam"),
    (957, 981, ["a", "right"], "Room 0: jump right"),
    (982, 1010, ["a", "left"], "Room 0: jump left"),
    (1011, 1042, ["left"], "Room 0: walk left"),
    (1043, 1100, ["a"], "Room 0: climb furniture"),
    (1108, 1150, ["left"], "Room 0: walk on beam"),
    (1152, 1174, ["a", "left"], "Room 0: jump left on beam"),
    (1175, 1205, ["left"], "Room 0: walk to key object"),
    (1207, 1208, ["b"], "Room 0: pick up T13 key"),
    (1237, 1431, ["right"], "Room 0: walk/fall to door"),
    (1453, 1454, ["b"], "Room 0: use key at door"),
    (1549, 1550, ["b"], "Room 0: open door / transition to Room 0x0E"),
    (1590, 1660, ["right"], "Room 0x0E: walk right to T02 handler-3 object"),
    (1672, 1673, ["a"], "Room 0x0E: jump into T02 handler-3 object"),
    (1785, 1960, ["left"], "Room 0x0E: walk left to T13 record-60 object"),
    (1972, 1973, ["b"], "Room 0x0E: B action -> T13 record-60 pickup"),
    (2070, 2186, ["left"], "Room 0x0E: climb left slope to platform"),
    (2200, 2201, ["b"], "Room 0x0E: B action -> T13 record-11 pickup"),
    (2300, 2352, ["right"], "Room 0x0E: walk to platform edge"),
    (2362, 2363, ["a"], "Room 0x0E: jump into T02 handler-2 object"),
    (2490, 2670, ["right"], "Room 0x0E: walk right to return door"),
    (2680, 2681, ["b"], "Room 0x0E: B action at door -> return transition to Room 0"),
]

CHECKPOINTS = sorted(set([
    899, 900, 901, 948, 952, 971, 987, 994, 1019, 1101, 1149, 1231, 1475, 1570, 1571, 1575,
    1584, 1585, 1586, 1590, 1619, 1649, 1660, 1664, 1668, 1672, 1673, 1674, 1691, 1699, 1709,
    1712, 1716, 1733, 1749, 1760, 1773, 1800, 1900, 1941, 1960, 1978, 1990, 1993, 1994, 2016,
    2040, 2064, 2130, 2135, 2136, 2140, 2150, 2156, 2160, 2192, 2200, 2220, 2221, 2222, 2290,
    2310, 2330, 2360, 2362, 2364, 2368, 2401, 2404, 2405, 2408, 2420, 2450, 2470, 2490, 2500,
    2520, 2600, 2680, 2700, 2701, 2702, 2710, 2714, 2716, 2717, 2718, 2750, 2820, 2821, 2822,
    2850, 2900,
]))


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def lua_windows() -> str:
    return "{" + ",".join("{%d,%d,{%s}}" % (s, e, ",".join('"%s"' % b for b in bs)) for s, e, bs, _ in WINDOWS) + "}"


def lua_checkpoints() -> str:
    return "{" + ",".join(str(c) for c in CHECKPOINTS) + "}"


def render_template() -> str:
    return (TEMPLATE_PATH.read_text(encoding="utf-8")
            .replace("__MAX_FRAMES__", str(MAX_FRAMES))
            .replace("__WINDOWS__", lua_windows())
            .replace("__CHECKPOINTS__", lua_checkpoints()))


def run_once(mesen: Path, out: Path, timeout: int) -> None:
    out.mkdir(parents=True, exist_ok=True)
    script = out / "capture.lua"
    script.write_text(render_template().replace("__OUT__", out.as_posix()), encoding="utf-8")
    for name in list(out.glob("states.ndjson")) + list(out.glob("events.ndjson")) + list(out.glob("stdout.txt")) + list(out.glob("reference_manifest.json")):
        if name.exists():
            name.unlink()
    for pat in ("oam_*.hex", "pal_*.hex", "ntphys_*.hex", "ntppu_*.hex", "ram_*.bin", "chr_*.bin"):
        for p in out.glob(pat):
            p.unlink()
    cmd = [str(mesen), "--testRunner", f"--timeout={timeout}", "--doNotSaveSettings", "--enableStdout",
           "--debug.scriptWindow.allowIoOsAccess=true", str(script), str(REPO_ROOT / ROM_REL)]
    proc = subprocess.run(cmd, cwd=str(mesen.parent), env=os.environ.copy(), capture_output=True, text=True, timeout=timeout + 60)
    (out / "stdout.txt").write_text((proc.stdout or "") + (proc.stderr or ""), encoding="utf-8")
    if proc.returncode != 0:
        raise SystemExit(f"Mesen exited {proc.returncode}")


def manifest(out: Path, mesen: Path) -> dict:
    artifacts = {}
    for p in sorted(out.iterdir()):
        if p.name in ("reference_manifest.json", "capture.lua"):
            continue
        artifacts[p.name] = {"sha256": sha256_file(p), "size_bytes": p.stat().st_size}
    return {
        "schema": "rom-inspector-phase10-reference-capture-manifest/1",
        "description": "MesenCE natural-input reference capture: Room 0 key/door -> Room 0x0E T02/T13 exploration, meter, return door -> Room 0 re-entry. Validation evidence only; no capture byte is used as reconstruction input.",
        "classification": "natural_input_no_state_injection",
        "emulator": {"name": "MesenCE", "exe": mesen.name, "exe_sha256": sha256_file(mesen),
                     "command": "Mesen.exe --testRunner --timeout=<N> --doNotSaveSettings --enableStdout --debug.scriptWindow.allowIoOsAccess=true capture.lua <rom>"},
        "rom": {"path": ROM_REL, "sha256": ROM_SHA},
        "script_template": {"path": str(TEMPLATE_PATH.relative_to(REPO_ROOT)).replace("\\", "/"), "sha256": sha256_file(TEMPLATE_PATH)},
        "input_windows": [
            {"start": s, "end": e, "buttons": bs, "role": role} for s, e, bs, role in WINDOWS
        ],
        "max_frames": MAX_FRAMES,
        "scenario_reference_frame_0": FRAME0,
        "checkpoint_frames": CHECKPOINTS,
        "artifacts": artifacts,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mesen", default=str(DEFAULT_MESEN))
    ap.add_argument("--out-dir", default=str(PHASE10 / "verification" / "reference"))
    ap.add_argument("--repeat-dir", default=str(PHASE10 / "verification" / "reference-repeat"))
    ap.add_argument("--timeout", type=int, default=240)
    ap.add_argument("--skip-run", action="store_true")
    ap.add_argument("--single", action="store_true")
    args = ap.parse_args()
    mesen = Path(args.mesen).resolve()
    if not mesen.is_file():
        print(f"Mesen executable not found: {mesen}", file=sys.stderr)
        return 2
    out = Path(args.out_dir).resolve()
    repeat = Path(args.repeat_dir).resolve()
    if not args.skip_run:
        run_once(mesen, out, args.timeout)
        if not args.single:
            run_once(mesen, repeat, args.timeout)
    m = manifest(out, mesen)
    (out / "reference_manifest.json").write_text(json.dumps(m, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"reference capture complete: {len(m['artifacts'])} artifacts in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
