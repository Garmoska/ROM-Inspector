"""Run deterministic Phase 12 natural-input MesenCE reference captures (A integrated, B Room 0x0F lift).

Writes into output/semantic-model-v2/phase-12/verification/reference_a and reference_b.
Reconstruction never reads these capture bytes.
"""
from __future__ import annotations
import argparse, hashlib, json, os, subprocess, sys
from pathlib import Path
REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools/game_ir"))
ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
DEFAULT_MESEN = REPO_ROOT.parent / "mesence-recon" / "dist" / "mesen-nightly" / "Mesen.exe"
PHASE12 = REPO_ROOT / "output/semantic-model-v2/phase-12"
TEMPLATE_PATH = REPO_ROOT / "tools/game_ir/capture_phase12.lua.tmpl"
FRAME0 = 899


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def render(scenario: dict) -> str:
    wins = []
    for w in scenario["input_script"]["windows"]:
        s = w["source_frames"][0]; e = w["source_frames"][1]
        wins.append((s, e, w["actions"]))
    # include boot windows from initial_state or explicit boot frames
    boot = [(620, 623, ["start"]), (820, 823, ["start"])]
    allw = boot + wins
    lua_w = "{" + ",".join("{%d,%d,{%s}}" % (s, e, ",".join('"%s"' % b for b in bs)) for s, e, bs in allw) + "}"
    max_frame = FRAME0 + int(scenario["ticks"])
    cps = "{" + ",".join(str(c) for c in scenario["comparison"]["checkpoints"]) + "}"
    return (TEMPLATE_PATH.read_text(encoding="utf-8")
            .replace("__MAX_FRAMES__", str(max_frame))
            .replace("__WINDOWS__", lua_w)
            .replace("__CHECKPOINTS__", cps))


def run_once(mesen: Path, scen_path: Path, out: Path, timeout: int) -> None:
    scen = json.loads(scen_path.read_text(encoding="utf-8"))
    out.mkdir(parents=True, exist_ok=True)
    script = out / "capture.lua"
    script.write_text(render(scen).replace("__OUT__", out.as_posix()), encoding="utf-8")
    for pat in ("states.ndjson", "events.ndjson", "apu_writes.ndjson", "audio_state.ndjson", "stdout.txt", "reference_manifest.json"):
        p = out / pat
        if p.exists(): p.unlink()
    for pat in ("oam_*.hex", "pal_*.hex", "ntphys_*.hex", "ntppu_*.hex", "ram_*.bin", "chr_*.bin"):
        for p in out.glob(pat): p.unlink()
    cmd = [str(mesen), "--testRunner", f"--timeout={timeout}", "--doNotSaveSettings", "--enableStdout",
           "--debug.scriptWindow.allowIoOsAccess=true", str(script), str(REPO_ROOT / ROM_REL)]
    proc = subprocess.run(cmd, cwd=str(mesen.parent), env=os.environ.copy(), capture_output=True, text=True, timeout=timeout + 60)
    (out / "stdout.txt").write_text((proc.stdout or "") + (proc.stderr or ""), encoding="utf-8")
    if proc.returncode != 0:
        raise SystemExit(f"Mesen exited {proc.returncode} for {scen_path}")
    # manifest
    artifacts = {}
    for p in sorted(out.iterdir()):
        if p.name in ("reference_manifest.json", "capture.lua"): continue
        artifacts[p.name] = {"sha256": sha256_file(p), "size_bytes": p.stat().st_size}
    manifest = {
        "schema": "rom-inspector-phase12-reference-capture-manifest/1",
        "scenario_id": scen["scenario_id"], "scenario_path": str(scen_path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "classification": "natural_input_no_state_injection",
        "emulator": {"name": "MesenCE", "exe": mesen.name, "exe_sha256": sha256_file(mesen),
                     "command": "Mesen.exe --testRunner --timeout=<N> --doNotSaveSettings --enableStdout --debug.scriptWindow.allowIoOsAccess=true capture.lua <rom>"},
        "rom": {"path": ROM_REL, "sha256": ROM_SHA},
        "script_template": {"path": str(TEMPLATE_PATH.relative_to(REPO_ROOT)).replace("\\", "/"), "sha256": sha256_file(TEMPLATE_PATH)},
        "max_frames": FRAME0 + int(scen["ticks"]), "artifact_count": len(artifacts), "artifacts": artifacts,
    }
    (out / "reference_manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mesen", default=str(DEFAULT_MESEN))
    ap.add_argument("--which", choices=["a", "b", "both"], default="both")
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--out-a", default=str(PHASE12 / "verification/reference_a"))
    ap.add_argument("--out-b", default=str(PHASE12 / "verification/reference_b"))
    args = ap.parse_args()
    mesen = Path(args.mesen).resolve()
    if not mesen.is_file():
        print(f"Mesen not found: {mesen}", file=sys.stderr); return 2
    if args.which in ("a", "both"):
        run_once(mesen, PHASE12 / "scenarios/scenario_a_integrated.json", Path(args.out_a).resolve(), args.timeout)
    if args.which in ("b", "both"):
        run_once(mesen, PHASE12 / "scenarios/scenario_b_room0f_lift.json", Path(args.out_b).resolve(), args.timeout)
    print("phase12 reference capture complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
