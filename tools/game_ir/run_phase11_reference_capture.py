"""Run the deterministic Phase 11 natural-input MesenCE reference capture (twice for repeatability)."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools/game_ir"))
import build_phase11_scenario as scen  # noqa: E402

ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
DEFAULT_MESEN = REPO_ROOT.parent / "mesence-recon" / "dist" / "mesen-nightly" / "Mesen.exe"
PHASE11 = REPO_ROOT / "output/semantic-model-v2/phase-11"
TEMPLATE_PATH = REPO_ROOT / "tools/game_ir/capture_phase11.lua.tmpl"
FRAME0 = 899
MAX_FRAMES = 3600


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def all_windows():
    return [(s, e, bs, role) for s, e, bs, role in scen.BOOT + scen.WINDOWS]


def lua_windows() -> str:
    return "{" + ",".join("{%d,%d,{%s}}" % (s, e, ",".join('"%s"' % b for b in bs)) for s, e, bs, _ in all_windows()) + "}"


def lua_checkpoints() -> str:
    return "{" + ",".join(str(c) for c in scen.CHECKPOINTS) + "}"


def render_template() -> str:
    return (TEMPLATE_PATH.read_text(encoding="utf-8")
            .replace("__MAX_FRAMES__", str(MAX_FRAMES))
            .replace("__WINDOWS__", lua_windows())
            .replace("__CHECKPOINTS__", lua_checkpoints()))


def run_once(mesen: Path, out: Path, timeout: int) -> None:
    out.mkdir(parents=True, exist_ok=True)
    script = out / "capture.lua"
    script.write_text(render_template().replace("__OUT__", out.as_posix()), encoding="utf-8")
    for pat in ("states.ndjson", "events.ndjson", "apu_writes.ndjson", "audio_state.ndjson", "stdout.txt", "reference_manifest.json"):
        p = out / pat
        if p.exists():
            p.unlink()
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
        "schema": "rom-inspector-phase11-reference-capture-manifest/1",
        "description": "MesenCE natural-input reference capture: Room 0 prefix -> Room 0x0E -> Room 0x0D excursions -> Room 0x0E right-side T13/T02 objects, scripts and audio. Validation evidence only; no capture byte is used as reconstruction input.",
        "classification": "natural_input_no_state_injection",
        "emulator": {"name": "MesenCE", "exe": mesen.name, "exe_sha256": sha256_file(mesen),
                     "command": "Mesen.exe --testRunner --timeout=<N> --doNotSaveSettings --enableStdout --debug.scriptWindow.allowIoOsAccess=true capture.lua <rom>"},
        "rom": {"path": ROM_REL, "sha256": ROM_SHA},
        "script_template": {"path": str(TEMPLATE_PATH.relative_to(REPO_ROOT)).replace("\\", "/"), "sha256": sha256_file(TEMPLATE_PATH)},
        "input_windows": [{"start": s, "end": e, "buttons": bs, "role": role} for s, e, bs, role in all_windows()],
        "max_frames": MAX_FRAMES, "scenario_reference_frame_0": FRAME0,
        "checkpoint_frames": scen.CHECKPOINTS, "artifacts": artifacts,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mesen", default=str(DEFAULT_MESEN))
    ap.add_argument("--out-dir", default=str(PHASE11 / "verification/reference"))
    ap.add_argument("--repeat-dir", default=str(PHASE11 / "verification/reference-repeat"))
    ap.add_argument("--timeout", type=int, default=360)
    ap.add_argument("--skip-run", action="store_true")
    ap.add_argument("--single", action="store_true")
    args = ap.parse_args()
    mesen = Path(args.mesen).resolve()
    if not mesen.is_file():
        print(f"Mesen executable not found: {mesen}", file=sys.stderr); return 2
    out = Path(args.out_dir).resolve(); repeat = Path(args.repeat_dir).resolve()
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
