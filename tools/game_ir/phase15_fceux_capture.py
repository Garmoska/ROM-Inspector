"""Run a reproducible Phase 15 FCEUX reference capture for a scenario.

Frame mapping: FCEUX frame 899 is Game IR tick 0; tick t inputs are applied on
FCEUX frame 899 + t.  Natural boot inputs only (Start 620-623, 820-823); no
RAM/state injection.  Output goes under the requested directory.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
TEMPLATE_PATH = Path(__file__).resolve().parent / "capture_phase15.lua.tmpl"
DEFAULT_FCEUX = REPO_ROOT / "tools/fceux/fceux64.exe"
BOOT_WINDOWS = [(620, 623, ["start"]), (820, 823, ["start"])]
TICK0_FRAME = 899


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_scenario(path: str | Path) -> dict:
    path = Path(path)
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("schema") != "rom-inspector-phase15-scenario/1":
        raise ValueError(f"unsupported Phase 15 scenario schema in {path}")
    if int(doc["ticks"]) < 0:
        raise ValueError("scenario ticks must be >= 0")
    return doc


def lua_literal_string(s: str) -> str:
    return json.dumps(s)


def render_lua(scenario: dict, out_dir: str | Path) -> str:
    base = Path(out_dir).resolve().as_posix() + "/"
    max_frame = TICK0_FRAME + int(scenario["ticks"])
    windows = list(BOOT_WINDOWS)
    for w in scenario.get("windows", []):
        windows.append(
            (TICK0_FRAME + int(w["start_tick"]), TICK0_FRAME + int(w["end_tick"]), list(w["actions"]))
        )
    wlua = ", ".join(
        "{%d,%d,{%s}}" % (s, e, ",".join(lua_literal_string(str(a)) for a in actions))
        for s, e, actions in windows
    )
    shots = ", ".join(str(TICK0_FRAME + int(t)) for t in scenario.get("screenshot_ticks", []))
    snaps = ", ".join(str(TICK0_FRAME + int(t)) for t in scenario.get("snapshot_ticks", []))
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    return (
        template.replace("__BASE__", base)
        .replace("__MAX_FRAME__", str(max_frame))
        .replace("__WINDOWS__", wlua)
        .replace("__SCREENSHOTS__", shots)
        .replace("__SNAPSHOTS__", snaps)
    )


def run_capture(
    scenario_path: str | Path,
    out_dir: str | Path,
    *,
    fceux: str | Path = DEFAULT_FCEUX,
    rom_path: str | Path | None = None,
    timeout: int = 180,
    skip_run: bool = False,
) -> dict:
    scenario_path = Path(scenario_path).resolve()
    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    scenario = load_scenario(scenario_path)
    ticks = int(scenario["ticks"])
    rom = Path(rom_path).resolve() if rom_path else (REPO_ROOT / ROM_REL).resolve()
    exe = Path(fceux).resolve()
    if not rom.is_file():
        raise FileNotFoundError(f"ROM not found: {rom}")
    if sha256_file(rom) != ROM_SHA:
        raise ValueError(f"ROM SHA-256 mismatch: {rom}")
    if not exe.is_file():
        raise FileNotFoundError(f"FCEUX executable not found: {exe}")
    script_path = out / "capture.lua"
    script_path.write_text(render_lua(scenario, out), encoding="utf-8")
    if not skip_run:
        for pattern in (
            "ram_frames.bin", "states.ndjson", "capture_log.txt", "capture_stdout.txt",
            "capture_stderr.txt", "shot_*.png", "snap_*_oam.bin", "snap_*_pal.bin",
            "snap_*_nt.bin", "snap_*_chr.bin",
        ):
            for p in out.glob(pattern):
                p.unlink()
        cmd = [str(exe), "-lua", str(script_path), str(rom)]
        # FCEUX rewrites its portable config next to the executable on start/exit.
        # Preserve the pre-existing config byte-for-byte so validation runs never
        # modify historical project files.
        cfg_path = exe.parent / "fceux.cfg"
        original_cfg = cfg_path.read_bytes() if cfg_path.is_file() else None
        try:
            proc = subprocess.run(cmd, cwd=str(exe.parent), capture_output=True, text=True, timeout=timeout)
        finally:
            if original_cfg is not None and (
                not cfg_path.is_file() or cfg_path.read_bytes() != original_cfg
            ):
                cfg_path.write_bytes(original_cfg)
        (out / "capture_stdout.txt").write_text(proc.stdout or "", encoding="utf-8")
        (out / "capture_stderr.txt").write_text(proc.stderr or "", encoding="utf-8")
        if proc.returncode != 0:
            raise RuntimeError(f"FCEUX exited with code {proc.returncode}: {proc.stderr[:300]}")
    ram = out / "ram_frames.bin"
    expected = (ticks + 1) * 2048
    if not ram.is_file() or ram.stat().st_size != expected:
        got = ram.stat().st_size if ram.is_file() else None
        raise RuntimeError(f"missing/incomplete ram_frames.bin: expected {expected} bytes, got {got}")
    expected_shots = [f"shot_{TICK0_FRAME + int(t):04d}.png" for t in scenario.get("screenshot_ticks", [])]
    missing_shots = [name for name in expected_shots if not (out / name).is_file()]
    if missing_shots:
        raise RuntimeError(f"missing FCEUX screenshots: {missing_shots}")
    artifacts = {}
    for p in sorted(out.iterdir()):
        if p.name in ("manifest.json",):
            continue
        if p.is_file():
            artifacts[p.name] = {"sha256": sha256_file(p), "size_bytes": p.stat().st_size}
    source_info = {}
    src_json = exe.parent / ".source.json"
    if src_json.is_file():
        try:
            source_info = json.loads(src_json.read_text(encoding="utf-8"))
        except Exception:
            source_info = {}
    manifest = {
        "schema": "rom-inspector-phase15-fceux-capture-manifest/1",
        "scenario_id": scenario.get("scenario_id"),
        "scenario_path": scenario_path.name,
        "scenario_sha256": sha256_file(scenario_path),
        "classification": "natural_input_no_state_injection",
        "emulator": {
            "name": "FCEUX",
            "version": source_info.get("version"),
            "exe": exe.name,
            "exe_sha256": sha256_file(exe),
            "command": "fceux64.exe -lua capture.lua <rom>",
        },
        "rom": {"path": ROM_REL, "sha256": ROM_SHA},
        "template": {"path": TEMPLATE_PATH.name, "sha256": sha256_file(TEMPLATE_PATH)},
        "frame_mapping": {
            "tick0_frame": TICK0_FRAME,
            "tick_to_frame": "frame = 899 + tick",
            "boot_windows": [{"start": s, "end": e, "buttons": b} for s, e, b in BOOT_WINDOWS],
            "note": "FCEUX joypad.set uses uppercase A/B; lowercase start/left/right/up/down/select.",
        },
        "ticks": ticks,
        "max_frame": TICK0_FRAME + ticks,
        "ram_frames_bytes": ram.stat().st_size,
        "screenshot_frames": [TICK0_FRAME + int(t) for t in scenario.get("screenshot_ticks", [])],
        "snapshot_frames": [TICK0_FRAME + int(t) for t in scenario.get("snapshot_ticks", [])],
        "artifacts": artifacts,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run Phase 15 FCEUX reference capture for a Room 0 scenario")
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--fceux", default=str(DEFAULT_FCEUX))
    ap.add_argument("--rom", default=None)
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--skip-run", action="store_true")
    args = ap.parse_args(argv)
    manifest = run_capture(
        args.scenario, args.out, fceux=args.fceux, rom_path=args.rom,
        timeout=args.timeout, skip_run=args.skip_run,
    )
    print(json.dumps({
        "scenario_id": manifest["scenario_id"],
        "ticks": manifest["ticks"],
        "artifacts": len(manifest["artifacts"]),
        "out": str(Path(args.out).resolve()),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
