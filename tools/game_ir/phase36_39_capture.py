"""Phase 36-39 reproducible MesenCE capture runner (v0.19.0 IR field map).

Same capture contract as Phase 32-35: scenarios declare validation_type,
capture RAM fields (all v0.19 IR RAM-mapped variables incl. minigame cells),
events, OAM/palette/NT/CHR snapshots and screenshots at checkpoints, and write
a hash manifest.  Existing capture artifacts are never overwritten unless the
caller explicitly passes an existing phase-36-39 path.
"""
from __future__ import annotations
import argparse, hashlib, json, os, subprocess, sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ROM_REL = "input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
DEFAULT_MESEN = REPO_ROOT.parent / "mesence-recon" / "dist" / "mesen-nightly" / "Mesen.exe"
TEMPLATE_PATH = REPO_ROOT / "tools/game_ir/capture_phase36_39.lua.tmpl"
IR_PATH = REPO_ROOT / "output/semantic-model-v2/phase-36-39/game_ir.json"
FRAME0 = 899
DEFAULT_EVENT_ADDRS = [
    "929A", "9462", "985F", "9DF6", "BB7E", "F50A", "F9F5", "CFF9", "D7DD",
    "D7BF", "D8D8", "D931", "D63F", "D522", "DA5A", "DA92", "D0C8", "F328",
    "F2CD", "9754", "976C", "96E5", "F3BD", "E11F", "E129", "E142", "8782",
    "84C2", "84D2", "84D7", "A845", "A996", "A4B6", "9C0C", "9AFE", "952E",
    "9793", "9850", "9906", "AEEE", "B0F2", "AAF2", "8E75", "8FEF", "BBC8",
    "AA2B", "9A7D", "9C92", "9311", "949C", "E190", "E1A0", "E1B0", "E1C0",
    "E25D", "E268", "E2F6", "E322", "E1E7", "E1F2", "E1AE", "E1B9", "E350",
    "E35B", "8013", "8001",
]


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def lua_field_addrs(ir_path: Path = IR_PATH) -> list[int]:
    ir = json.loads(ir_path.read_text(encoding="utf-8"))
    addrs: set[int] = set()
    for v in ir["state"]["variables"]:
        for key in ("ram_address", "ram_address_high"):
            a = v.get(key)
            if isinstance(a, str) and a.startswith("$"):
                try:
                    addrs.add(int(a[1:], 16) & 0xFFFF)
                except ValueError:
                    pass
    for a in list(range(0x04E5, 0x04F7)) + list(range(0x0517, 0x0547)) + list(range(0x0722, 0x0771)):
        addrs.add(a)
    return sorted(a for a in addrs if a < 0x0800)


def render(scenario: dict, ir_path: Path = IR_PATH) -> str:
    wins = [(FRAME0 + int(w["start_tick"]), FRAME0 + int(w["end_tick"]), w["actions"])
            for w in scenario.get("windows", [])]
    allw = [(620, 623, ["start"]), (820, 823, ["start"])] + wins
    lua_w = "{" + ",".join("{%d,%d,{%s}}" % (s, e, ",".join('"%s"' % b for b in bs))
                           for s, e, bs in allw) + "}"
    inj_lua = []
    for tick, ops in sorted(((int(k), v) for k, v in scenario.get("injections", {}).items())):
        entries = []
        for op in ops:
            if op[0] == "u16":
                entries.append('{"u16",%d,%d}' % (int(op[1]), int(op[2])))
            else:
                entries.append('{%d,%d}' % (int(op[0]), int(op[1])))
        inj_lua.append("[%d]={%s}" % (tick, ",".join(entries)))
    lua_inj = "{" + ",".join(inj_lua) + "}"
    fields = lua_field_addrs(ir_path)
    events = scenario.get("event_addrs", DEFAULT_EVENT_ADDRS)
    checkpoint_ticks = sorted(set(int(t) for t in scenario.get("snapshot_ticks", [])))
    cps = "{" + ",".join(str(FRAME0 + t) for t in checkpoint_ticks) + "}"
    return (TEMPLATE_PATH.read_text(encoding="utf-8")
            .replace("__MAX_FRAMES__", str(FRAME0 + int(scenario["ticks"])))
            .replace("__SAMPLE_STRIDE__", str(int(scenario.get("sample_stride", 1))))
            .replace("__WINDOWS__", lua_w)
            .replace("__INJECT__", lua_inj)
            .replace("__FIELDS__", "{" + ",".join(str(a) for a in fields) + "}")
            .replace("__EVENTS__", "{" + ",".join('"%s"' % e for e in events) + "}")
            .replace("__CHECKPOINTS__", cps))


def run_once(mesen: Path, scen_path: Path, out: Path, timeout: int,
             ir_path: Path = IR_PATH) -> None:
    scen = json.loads(scen_path.read_text(encoding="utf-8"))
    vtype = scen.get("validation_type")
    if vtype not in ("natural_controller_input_only", "controlled_entry_direct_state_injection",
                     "static_rom_derived_validation"):
        raise SystemExit(f"scenario missing/invalid validation_type: {vtype}")
    out.mkdir(parents=True, exist_ok=True)
    script = out / "capture.lua"
    script.write_text(render(scen, ir_path).replace("__OUT__", out.as_posix()), encoding="utf-8")
    for p in out.iterdir():
        if p.name != "capture.lua" and p.suffix in (".ndjson", ".hex", ".bin", ".png", ".txt", ".json"):
            p.unlink()
    cmd = [str(mesen), "--testRunner", f"--timeout={timeout}", "--doNotSaveSettings",
           "--enableStdout", "--debug.scriptWindow.allowIoOsAccess=true",
           str(script), str(REPO_ROOT / ROM_REL)]
    proc = subprocess.run(cmd, cwd=str(mesen.parent), env=os.environ.copy(),
                          capture_output=True, text=True, timeout=timeout + 120)
    (out / "capture_stdout.txt").write_text((proc.stdout or "") + (proc.stderr or ""), encoding="utf-8")
    if proc.returncode != 0:
        raise SystemExit(f"Mesen exited {proc.returncode} for {scen_path}; see {out/'capture_stdout.txt'}")
    artifacts = {}
    for p in sorted(out.iterdir()):
        if p.name in ("capture.lua", "capture_manifest.json"):
            continue
        artifacts[p.name] = {"sha256": sha256_file(p), "size_bytes": p.stat().st_size}
    inject_count = sum(len(v) for v in scen.get("injections", {}).values())
    manifest = {
        "schema": "rom-inspector-phase36-39-mesen-capture-manifest/1",
        "scenario_id": scen.get("scenario_id"),
        "scenario_path": str(scen_path.resolve().relative_to(REPO_ROOT)).replace("\\", "/")
        if scen_path.resolve().is_relative_to(REPO_ROOT) else str(scen_path),
        "scenario_sha256": sha256_file(scen_path),
        "validation_type": vtype,
        "classification": scen.get("classification", vtype),
        "notes": scen.get("notes", ""),
        "injection_count": inject_count,
        "emulator": {"name": "MesenCE", "exe": mesen.name, "exe_sha256": sha256_file(mesen),
                     "command": "Mesen.exe --testRunner --timeout=<N> --doNotSaveSettings --enableStdout --debug.scriptWindow.allowIoOsAccess=true capture.lua <rom>"},
        "rom": {"path": ROM_REL, "sha256": ROM_SHA},
        "script_template": {"path": str(TEMPLATE_PATH.relative_to(REPO_ROOT)).replace("\\", "/"),
                            "sha256": sha256_file(TEMPLATE_PATH)},
        "ir": {"path": str(ir_path.resolve().relative_to(REPO_ROOT)).replace("\\", "/")
               if ir_path.resolve().is_relative_to(REPO_ROOT) else str(ir_path),
               "sha256": sha256_file(ir_path)},
        "tick0_frame": FRAME0,
        "frame_mapping": "frame = 899 + tick; boot Start windows 620-623 and 820-823",
        "ticks": int(scen["ticks"]),
        "max_frames": FRAME0 + int(scen["ticks"]),
        "sample_stride": int(scen.get("sample_stride", 1)),
        "state_fields": lua_field_addrs(ir_path),
        "event_addrs": scen.get("event_addrs", DEFAULT_EVENT_ADDRS),
        "checkpoint_ticks": sorted(set(int(t) for t in scen.get("snapshot_ticks", []))),
        "artifact_count": len(artifacts), "artifacts": artifacts,
    }
    (out / "capture_manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mesen", default=str(DEFAULT_MESEN))
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--ir", default=str(IR_PATH))
    args = ap.parse_args()
    mesen = Path(args.mesen).resolve()
    if not mesen.is_file():
        print(f"Mesen not found: {mesen}", file=sys.stderr)
        return 2
    run_once(mesen, Path(args.scenario).resolve(), Path(args.out).resolve(), args.timeout, Path(args.ir).resolve())
    print("phase36_39 MesenCE capture complete:", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
