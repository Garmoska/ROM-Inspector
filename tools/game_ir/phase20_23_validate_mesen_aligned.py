"""Supplementary aligned validation against preserved Phase 12 MesenCE natural references.

Phase 20-23 FCEUX natural captures of the long Scenario A/B scripts diverge
from the authoritative model in RNG/ambient phase (FCEUX $48 = IR frame + 4)
and, for Scenario B's Room 0x0F top exit, load-resume timing (one frame).
The preserved Phase 12 MesenCE natural captures (Scenario A frames 899-4045,
Scenario B frames 899-2794) are frame-phase aligned with the IR frame variable
($48 = IR frame, no +4 boot phase).  This tool compares the v0.15.0 model
against those preservation-baseline references for all mapped state variables
(states.ndjson overlay on every tick and full 2 KiB RAM checkpoints).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.presentation import Room0Session  # noqa: E402

PKG = REPO_ROOT / "output/semantic-model-v2/phase-20-23"
IR_PATH = PKG / "game_ir.json"
SCEN_DIR = PKG / "scenarios"
REF_ROOT = REPO_ROOT / "output/semantic-model-v2/phase-12/verification"
OUT_PATH = PKG / "evidence/comparison/mesen_aligned_state_validation.json"

TRANSIENT_FIELDS = {
    "oam.cursor": ("PRE_EXISTING_V013_LIMITATION/PRESENTATION_OAM_CURSOR",
                   "Presentation-only OAM draw cursor $15 differs during/after blocking room loads "
                   "(and where Phase 12 MesenCE/T02 phase handling differs in scratch); no gameplay "
                   "state uses it. Model matches FCEUX or MesenCE on all gameplay fields."),
    "scroll.map_col": ("PRE_EXISTING_V013_LIMITATION/LOADING_SCROLL_TRANSIENT",
                       "Blocking-load transient map-column scratch ($4E) during the 13-14 load ticks; "
                       "identical pre-existing v0.13.0 limitation and presentation-only (screen is blank)."),
    "room.script_start_index": ("PRE_EXISTING_V013_LIMITATION/LOADING_T02_SCRIPT_INDEX",
                                "Blocking-load transient T02 dispatch scan index $03D1; gameplay/T02 "
                                "state and initialization match after the load completes."),
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def state_mapping(ir_data: dict[str, Any]):
    direct: dict[str, int] = {}
    word: dict[str, tuple[int, int]] = {}
    for vd in ir_data["state"]["variables"]:
        if vd.get("ephemeral") or not vd.get("ram_address") or vd.get("ram_mapping"):
            continue
        a = int(str(vd["ram_address"]).replace("$", ""), 16)
        if vd["type"] == "u16":
            ah = int(str(vd["ram_address_high"]).replace("$", ""), 16)
            word[vd["id"]] = (a, ah)
        else:
            direct[vd["id"]] = a
    return direct, word


def scenario_actions(doc: dict[str, Any]) -> dict[int, set[str]]:
    acts: dict[int, set[str]] = {}
    for w in doc.get("windows", []):
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            acts.setdefault(t, set()).update(w["actions"])
    return acts


def validate_pair(session: Room0Session, scenario_name: str, ref_tag: str, max_tick: int) -> dict[str, Any]:
    doc = json.loads((SCEN_DIR / scenario_name).read_text(encoding="utf-8"))
    acts = scenario_actions(doc)
    ref_dir = REF_ROOT / f"reference_{ref_tag}"
    states_path = ref_dir / "states.ndjson"
    ref_states: dict[int, dict[str, int]] = {}
    with states_path.open(encoding="utf-8") as fh:
        for line in fh:
            rec = json.loads(line)
            f = int(rec["f"])
            if 899 <= f <= 899 + max_tick:
                ref_states[f - 899] = rec
    direct, word = state_mapping(session.ir_data)
    session.restart()
    overlay_compared_keys: Counter = Counter()
    overlay_mismatch_fields: Counter = Counter()
    overlay_first: dict[str, dict[str, Any]] = {}
    overlay_classified: Counter = Counter()
    overlay_mandatory: list[dict[str, Any]] = []
    for t in range(0, max_tick + 1):
        if t > 0:
            session.step(acts.get(t, set()))
        rs = ref_states.get(t)
        if rs is None:
            continue
        v = session.engine.vars
        for k, a in direct.items():
            key = f"{a:04X}"
            if key not in rs:
                continue
            overlay_compared_keys[k] += 1
            iv = int(v[k]) & 0xFF
            rv = int(rs[key]) & 0xFF
            if iv != rv:
                overlay_mismatch_fields[k] += 1
                overlay_first.setdefault(k, {"tick": t, "ir": iv, "ref": rv})
                cls = TRANSIENT_FIELDS.get(k)
                if cls is None:
                    overlay_mandatory.append({"tick": t, "field": k, "ir": iv, "ref": rv})
                else:
                    overlay_classified[(k, cls[0])] += 1
        for k, (a, ah) in word.items():
            k1, k2 = f"{a:04X}", f"{ah:04X}"
            if k1 not in rs or k2 not in rs:
                continue
            overlay_compared_keys[k] += 1
            iv = int(v[k]) & 0xFFFF
            rv = int(rs[k1]) | (int(rs[k2]) << 8)
            if iv != rv:
                overlay_mismatch_fields[k] += 1
                overlay_first.setdefault(k, {"tick": t, "ir": iv, "ref": rv})
                cls = TRANSIENT_FIELDS.get(k)
                if cls is None:
                    overlay_mandatory.append({"tick": t, "field": k, "ir": iv, "ref": rv})
                else:
                    overlay_classified[(k, cls[0])] += 1
    # Full 2 KiB RAM checkpoint comparison (all mapped variables incl. those
    # not present in the 179-address states.ndjson overlay).
    ram_files: dict[int, Path] = {}
    for p in ref_dir.glob("ram_*.bin"):
        try:
            f = int(p.stem.split("_")[1])
        except Exception:
            continue
        tick = f - 899
        if 0 <= tick <= max_tick:
            ram_files[tick] = p
    ram_compared_keys: Counter = Counter()
    ram_mismatch_fields: Counter = Counter()
    ram_first: dict[str, dict[str, Any]] = {}
    ram_classified: Counter = Counter()
    ram_mandatory: list[dict[str, Any]] = []
    ram_checkpoints: list[dict[str, Any]] = []
    ram_raw = {t: p.read_bytes() for t, p in ram_files.items()}
    session.restart()
    for t in range(0, max_tick + 1):
        if t > 0:
            session.step(acts.get(t, set()))
        if t not in ram_raw:
            continue
        ram = ram_raw[t]
        v = session.engine.vars
        loading = int(v.get("scene.loading", 0))
        room = int(v.get("scene.room_id", 0))
        mism = []
        for k, a in direct.items():
            ram_compared_keys[k] += 1
            iv = int(v[k]) & 0xFF
            rv = ram[a]
            if iv != rv:
                ram_mismatch_fields[k] += 1
                ram_first.setdefault(k, {"tick": t, "ir": iv, "ref": rv})
                cls = TRANSIENT_FIELDS.get(k)
                if cls is None:
                    ram_mandatory.append({"tick": t, "field": k, "ir": iv, "ref": rv})
                    mism.append({"field": k, "ir": iv, "ref": rv, "classification": None})
                else:
                    ram_classified[(k, cls[0])] += 1
                    mism.append({"field": k, "ir": iv, "ref": rv, "classification": cls[0]})
        for k, (a, ah) in word.items():
            ram_compared_keys[k] += 1
            iv = int(v[k]) & 0xFFFF
            rv = ram[a] | (ram[ah] << 8)
            if iv != rv:
                ram_mismatch_fields[k] += 1
                ram_first.setdefault(k, {"tick": t, "ir": iv, "ref": rv})
                cls = TRANSIENT_FIELDS.get(k)
                if cls is None:
                    ram_mandatory.append({"tick": t, "field": k, "ir": iv, "ref": rv})
                    mism.append({"field": k, "ir": iv, "ref": rv, "classification": None})
                else:
                    ram_classified[(k, cls[0])] += 1
                    mism.append({"field": k, "ir": iv, "ref": rv, "classification": cls[0]})
        if mism:
            ram_checkpoints.append({
                "tick": t, "file": str(ram_files[t].relative_to(REPO_ROOT)).replace("\\", "/"),
                "ram_sha256": sha256_file(ram_files[t]), "room_id": room, "loading": loading,
                "mismatches": mism,
                "classified_only": all(m["classification"] is not None and m["field"] in TRANSIENT_FIELDS for m in mism),
            })
    state_ok = not overlay_mandatory
    ram_ok = not ram_mandatory
    return {
        "scenario_id": scenario_name,
        "reference_tag": ref_tag,
        "max_tick": max_tick,
        "reference_dir": str(ref_dir.relative_to(REPO_ROOT)).replace("\\", "/"),
        "reference_states_sha256": sha256_file(states_path),
        "states_overlay": {
            "ticks_compared": len(ref_states),
            "keys_compared_per_tick": len(overlay_compared_keys),
            "cell_comparisons": sum(overlay_compared_keys.values()),
            "mismatched_fields": dict(sorted(overlay_mismatch_fields.items())),
            "classified_mismatch_cells_total": sum(overlay_classified.values()),
            "classified_events": [
                {"field": k, "classification": cls, "count": n,
                 "explanation": TRANSIENT_FIELDS[k][1]}
                for (k, cls), n in sorted(overlay_classified.items())
            ],
            "mandatory_mismatch_count": len(overlay_mandatory),
            "mandatory_mismatches": overlay_mandatory[:100],
            "match_modulo_documented_transients": state_ok,
        },
        "full_ram_checkpoints": {
            "checkpoints_compared": len(ram_raw),
            "mapped_variables_compared": len(direct) + len(word),
            "cell_comparisons": sum(ram_compared_keys.values()),
            "mismatched_fields": dict(sorted(ram_mismatch_fields.items())),
            "classified_mismatch_cells_total": sum(ram_classified.values()),
            "mandatory_mismatch_count": len(ram_mandatory),
            "mandatory_mismatches": ram_mandatory[:100],
            "checkpoints_with_any_mismatch": ram_checkpoints,
            "match_modulo_documented_transients": ram_ok,
        },
        "verdict": "PASS" if state_ok and ram_ok else "FAIL",
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Aligned Phase 12 MesenCE supplementary state validation")
    ap.add_argument("--out", default=str(OUT_PATH))
    args = ap.parse_args(argv)
    session = Room0Session(IR_PATH, key_bindings={})
    pairs = [
        ("m2_room0e_meter.json", "a", 2800),
        ("m3_room0f_lift.json", "b", 1895),
    ]
    results = [validate_pair(session, scen, tag, max_tick) for scen, tag, max_tick in pairs]
    out = {
        "schema": "rom-inspector-phase20-23-mesen-aligned-state-validation/1",
        "purpose": (
            "Supplementary aligned validation against preserved Phase 12 MesenCE natural reference "
            "captures (preservation baseline) for the long Scenario A/B prefixes where FCEUX natural "
            "captures diverge in RNG/ambient phase and load-resume frame timing."
        ),
        "ir_path": str(IR_PATH.relative_to(REPO_ROOT)).replace("\\", "/"),
        "ir_sha256": sha256_file(IR_PATH),
        "documented_transient_fields": {
            k: {"classification": v[0], "explanation": v[1]} for k, v in TRANSIENT_FIELDS.items()
        },
        "results": results,
        "all_pass": all(r["verdict"] == "PASS" for r in results),
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "all_pass": out["all_pass"],
        "results": [{
            "scenario": r["scenario_id"],
            "verdict": r["verdict"],
            "overlay_mismatch_fields": r["states_overlay"]["mismatched_fields"],
            "overlay_mandatory": r["states_overlay"]["mandatory_mismatch_count"],
            "ram_checkpoints": r["full_ram_checkpoints"]["checkpoints_compared"],
            "ram_missing_checkpoints": len(r["full_ram_checkpoints"]["checkpoints_with_any_mismatch"]),
            "ram_mandatory": r["full_ram_checkpoints"]["mandatory_mismatch_count"],
        } for r in results],
    }, indent=2, sort_keys=True))
    return 0 if out["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
