"""Run the deterministic natural-input MesenCE reference capture for Phase 8."""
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
PHASE8 = REPO_ROOT / "output/semantic-model-v2/phase-8"


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mesen", default=str(DEFAULT_MESEN))
    ap.add_argument("--out-dir", default=str(PHASE8 / "verification" / "reference"))
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--skip-run", action="store_true")
    args = ap.parse_args()
    out = Path(args.out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    template = (REPO_ROOT / "tools/game_ir/capture_reference.lua.tmpl").read_text(encoding="utf-8")
    out_posix = out.as_posix()
    script = out / "capture.lua"
    script.write_text(template.replace("__OUT__", out_posix), encoding="utf-8")
    if not args.skip_run:
        # clean previous run artifacts (only within dedicated verification/reference dir)
        for name in list(out.glob("states.ndjson")) + list(out.glob("events.ndjson")) + list(out.glob("stdout.txt")):
            name.unlink()
        for pat in ("oam_*.hex", "pal_*.hex", "ntphys_*.hex", "ntppu_*.hex", "ram_*.bin", "chr_*.bin"):
            for p in out.glob(pat):
                p.unlink()
        mesen = Path(args.mesen).resolve()
        if not mesen.is_file():
            print(f"Mesen executable not found: {mesen}", file=sys.stderr)
            return 2
        cmd = [str(mesen), "--testRunner", f"--timeout={args.timeout}", "--doNotSaveSettings", "--enableStdout",
               "--debug.scriptWindow.allowIoOsAccess=true", str(script), str(REPO_ROOT / ROM_REL)]
        env = os.environ.copy()
        proc = subprocess.run(cmd, cwd=str(mesen.parent), env=env, capture_output=True, text=True, timeout=args.timeout + 60)
        (out / "stdout.txt").write_text((proc.stdout or "") + (proc.stderr or ""), encoding="utf-8")
        if proc.returncode != 0:
            print(f"Mesen exited {proc.returncode}", file=sys.stderr)
            return proc.returncode
    # verify artifacts and build manifest
    required = ["states.ndjson", "events.ndjson"]
    for f in required:
        if not (out / f).is_file():
            print(f"missing reference artifact {f}", file=sys.stderr)
            return 3
    artifacts = {}
    for p in sorted(out.iterdir()):
        if p.name in ("reference_manifest.json",):
            continue
        if p.name == "capture.lua":
            continue
        artifacts[p.name] = {"sha256": sha256_file(p), "size_bytes": p.stat().st_size}
    manifest = {
        "schema": "rom-inspector-phase8-reference-capture-manifest/1",
        "description": "MesenCE natural-input reference capture for the room-0 vertical slice. Validation evidence only; no capture byte is used as reconstruction input.",
        "classification": "natural_input_no_state_injection",
        "emulator": {
            "name": "MesenCE", "exe": str(Path(args.mesen).name),
            "exe_sha256": sha256_file(Path(args.mesen)) if Path(args.mesen).is_file() else None,
            "command": "Mesen.exe --testRunner --timeout=<N> --doNotSaveSettings --enableStdout --debug.scriptWindow.allowIoOsAccess=true capture.lua <rom>",
        },
        "rom": {"path": ROM_REL, "sha256": ROM_SHA},
        "script": {"path": "capture.lua", "sha256": sha256_file(script)},
        "input_windows": [
            {"start": 620, "end": 623, "buttons": ["start"], "role": "natural boot"},
            {"start": 820, "end": 823, "buttons": ["start"], "role": "natural boot"},
            {"start": 900, "end": 952, "buttons": ["left"], "role": "slice input"},
            {"start": 948, "end": 952, "buttons": ["a"], "role": "slice input"},
        ],
        "max_frames": 1150,
        "scenario_reference_frame_0": 899,
        "checkpoint_frames": [899, 900, 901, 948, 952, 971, 987, 991, 994, 1019, 1059, 1093, 1101, 1149],
        "artifacts": artifacts,
    }
    (out / "reference_manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"reference capture complete: {len(artifacts)} artifacts in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
