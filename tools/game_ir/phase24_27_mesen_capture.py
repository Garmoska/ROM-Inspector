"""Run deterministic natural-input MesenCE captures for Phase 24-27.

Uses tools/game_ir/capture_phase24_27.lua.tmpl (Phase 13 static template plus
PNG screenshot export at each checkpoint via emu.takeScreenshot). Natural
controller input only; no state/RAM injection.

Scenario schema: rom-inspector-phase24-27-scenario/1 with `ticks`, `windows`
(start_tick/end_tick/actions), `snapshot_ticks` (tick offsets; frame =
899 + tick) and optional `screenshot_ticks`.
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
TEMPLATE_PATH = REPO_ROOT / "tools/game_ir/capture_phase24_27.lua.tmpl"
FRAME0 = 899


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def render(scenario: dict) -> str:
    wins = []
    for w in scenario["windows"]:
        s, e = w["start_tick"], w["end_tick"]
        wins.append((FRAME0 + int(s), FRAME0 + int(e), w["actions"]))
    boot = [(620, 623, ["start"]), (820, 823, ["start"])]
    allw = boot + wins
    lua_w = "{" + ",".join("{%d,%d,{%s}}" % (s, e, ",".join('"%s"' % b for b in bs)) for s, e, bs in allw) + "}"
    max_frame = FRAME0 + int(scenario["ticks"])
    snap_ticks = sorted(set(int(t) for t in scenario.get("snapshot_ticks", scenario.get("screenshot_ticks", []))))
    cps = "{" + ",".join(str(FRAME0 + t) for t in snap_ticks) + "}"
    return (TEMPLATE_PATH.read_text(encoding="utf-8")
            .replace("__MAX_FRAMES__", str(max_frame))
            .replace("__WINDOWS__", lua_w)
            .replace("__CHECKPOINTS__", cps))


def run_once(mesen: Path, scen_path: Path, out: Path, timeout: int) -> None:
    scen = json.loads(scen_path.read_text(encoding="utf-8"))
    out.mkdir(parents=True, exist_ok=True)
    script = out / "capture.lua"
    script.write_text(render(scen).replace("__OUT__", out.as_posix()), encoding="utf-8")
    for pat in ("states.ndjson", "events.ndjson", "apu_writes.ndjson", "audio_state.ndjson",
                "capture_stdout.txt", "capture_stderr.txt", "capture_log.txt", "capture_manifest.json"):
        p = out / pat
        if p.exists():
            p.unlink()
    for pat in ("oam_*.hex", "pal_*.hex", "ntphys_*.hex", "ntppu_*.hex", "ram_*.bin", "chr_*.bin", "shot_*.png"):
        for p in out.glob(pat):
            p.unlink()
    cmd = [str(mesen), "--testRunner", f"--timeout={timeout}", "--doNotSaveSettings", "--enableStdout",
           "--debug.scriptWindow.allowIoOsAccess=true", str(script), str(REPO_ROOT / ROM_REL)]
    proc = subprocess.run(cmd, cwd=str(mesen.parent), env=os.environ.copy(), capture_output=True, text=True,
                          timeout=timeout + 120)
    (out / "capture_stdout.txt").write_text((proc.stdout or "") + (proc.stderr or ""), encoding="utf-8")
    if proc.returncode != 0:
        raise SystemExit(f"Mesen exited {proc.returncode} for {scen_path}; see {out/'capture_stdout.txt'}")
    artifacts = {}
    for p in sorted(out.iterdir()):
        if p.name in ("capture_manifest.json", "capture.lua"):
            continue
        artifacts[p.name] = {"sha256": sha256_file(p), "size_bytes": p.stat().st_size}
    manifest = {
        "schema": "rom-inspector-phase24-27-mesen-capture-manifest/1",
        "scenario_id": scen.get("scenario_id"),
        "scenario_path": str(scen_path.resolve().relative_to(REPO_ROOT)).replace("\\", "/") if scen_path.resolve().is_relative_to(REPO_ROOT) else str(scen_path),
        "scenario_sha256": sha256_file(scen_path),
        "classification": "natural_input_no_state_injection",
        "emulator": {"name": "MesenCE", "exe": mesen.name, "exe_sha256": sha256_file(mesen),
                     "command": "Mesen.exe --testRunner --timeout=<N> --doNotSaveSettings --enableStdout --debug.scriptWindow.allowIoOsAccess=true capture.lua <rom>"},
        "rom": {"path": ROM_REL, "sha256": ROM_SHA},
        "script_template": {"path": str(TEMPLATE_PATH.relative_to(REPO_ROOT)).replace("\\", "/"), "sha256": sha256_file(TEMPLATE_PATH)},
        "tick0_frame": FRAME0,
        "frame_mapping": "frame = 899 + tick; boot Start windows 620-623 and 820-823",
        "ticks": int(scen["ticks"]),
        "max_frames": FRAME0 + int(scen["ticks"]),
        "checkpoint_frames": sorted(FRAME0 + int(t) for t in scen.get("snapshot_ticks", [])),
        "artifact_count": len(artifacts), "artifacts": artifacts,
    }
    (out / "capture_manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mesen", default=str(DEFAULT_MESEN))
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=1500)
    args = ap.parse_args()
    mesen = Path(args.mesen).resolve()
    if not mesen.is_file():
        print(f"Mesen not found: {mesen}", file=sys.stderr)
        return 2
    run_once(mesen, Path(args.scenario).resolve(), Path(args.out).resolve(), args.timeout)
    print("phase24_27 MesenCE capture complete:", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
