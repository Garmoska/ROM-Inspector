"""Run the deterministic Phase 9 natural-input MesenCE reference capture (twice for repeatability)."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
DEFAULT_MESEN = REPO_ROOT.parent / "mesence-recon" / "dist" / "mesen-nightly" / "Mesen.exe"
PHASE9 = REPO_ROOT / "output/semantic-model-v2/phase-9"


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run_once(mesen: Path, out: Path, template: str, timeout: int) -> None:
    out.mkdir(parents=True, exist_ok=True)
    script = out / "capture.lua"
    script.write_text(template.replace("__OUT__", out.as_posix()), encoding="utf-8")
    for name in list(out.glob("states.ndjson")) + list(out.glob("events.ndjson")) + list(out.glob("stdout.txt")):
        if name.exists(): name.unlink()
    for pat in ("oam_*.hex", "pal_*.hex", "ntphys_*.hex", "ntppu_*.hex", "ram_*.bin", "chr_*.bin"):
        for p in out.glob(pat): p.unlink()
    cmd = [str(mesen), "--testRunner", f"--timeout={timeout}", "--doNotSaveSettings", "--enableStdout",
           "--debug.scriptWindow.allowIoOsAccess=true", str(script), str(REPO_ROOT / ROM_REL)]
    proc = subprocess.run(cmd, cwd=str(mesen.parent), env=os.environ.copy(), capture_output=True, text=True, timeout=timeout + 60)
    (out / "stdout.txt").write_text((proc.stdout or "") + (proc.stderr or ""), encoding="utf-8")
    if proc.returncode != 0:
        raise SystemExit(f"Mesen exited {proc.returncode}")


def manifest(out: Path, mesen: Path, template_path: Path) -> dict:
    artifacts = {}
    for p in sorted(out.iterdir()):
        if p.name in ("reference_manifest.json", "capture.lua"):
            continue
        artifacts[p.name] = {"sha256": sha256_file(p), "size_bytes": p.stat().st_size}
    return {
        "schema": "rom-inspector-phase9-reference-capture-manifest/1",
        "description": "MesenCE natural-input reference capture for Room 0 key/door -> Room 0x0E. Validation evidence only; no capture byte is used as reconstruction input.",
        "classification": "natural_input_no_state_injection",
        "emulator": {"name": "MesenCE", "exe": mesen.name, "exe_sha256": sha256_file(mesen),
                     "command": "Mesen.exe --testRunner --timeout=<N> --doNotSaveSettings --enableStdout --debug.scriptWindow.allowIoOsAccess=true capture.lua <rom>"},
        "rom": {"path": ROM_REL, "sha256": ROM_SHA},
        "script_template": {"path": str(template_path.relative_to(REPO_ROOT)).replace("\\", "/"), "sha256": sha256_file(template_path)},
        "input_windows": [
            {"start": 620, "end": 623, "buttons": ["start"], "role": "natural boot"},
            {"start": 820, "end": 823, "buttons": ["start"], "role": "natural boot"},
            {"start": 900, "end": 956, "buttons": ["right"]},
            {"start": 957, "end": 981, "buttons": ["a", "right"]},
            {"start": 982, "end": 1010, "buttons": ["a", "left"]},
            {"start": 1011, "end": 1042, "buttons": ["left"]},
            {"start": 1043, "end": 1100, "buttons": ["a"]},
            {"start": 1108, "end": 1150, "buttons": ["left"]},
            {"start": 1152, "end": 1174, "buttons": ["a", "left"]},
            {"start": 1175, "end": 1205, "buttons": ["left"]},
            {"start": 1207, "end": 1208, "buttons": ["b"]},
            {"start": 1237, "end": 1431, "buttons": ["right"]},
            {"start": 1453, "end": 1454, "buttons": ["b"]},
            {"start": 1549, "end": 1550, "buttons": ["b"]},
        ],
        "max_frames": 1749,
        "scenario_reference_frame_0": 899,
        "checkpoint_frames": [899,900,901,948,952,971,987,994,1019,1101,1149,1231,1475,1570,1571,1575,1584,1585,1586,1590,1619,1649,1699,1749],
        "artifacts": artifacts,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mesen", default=str(DEFAULT_MESEN))
    ap.add_argument("--out-dir", default=str(PHASE9 / "verification" / "reference"))
    ap.add_argument("--repeat-dir", default=str(PHASE9 / "verification" / "reference-repeat"))
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--skip-run", action="store_true")
    ap.add_argument("--single", action="store_true")
    args = ap.parse_args()
    mesen = Path(args.mesen).resolve()
    if not mesen.is_file():
        print(f"Mesen executable not found: {mesen}", file=sys.stderr); return 2
    template_path = REPO_ROOT / "tools/game_ir/capture_phase9.lua.tmpl"
    template = template_path.read_text(encoding="utf-8")
    out = Path(args.out_dir).resolve(); repeat = Path(args.repeat_dir).resolve()
    if not args.skip_run:
        run_once(mesen, out, template, args.timeout)
        if not args.single:
            run_once(mesen, repeat, template, args.timeout)
    (out / "reference_manifest.json").write_text(json.dumps(manifest(out, mesen, template_path), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"reference capture complete: {len(manifest(out, mesen, template_path)['artifacts'])} artifacts in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
