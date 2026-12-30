"""Build additive Game IR v0.22.2 (Phase 64-67) from immutable v0.22.1.

Preserves v0.22.1 artifacts byte-for-byte; corrects the animation state
transition semantics to match ROM fixed $D0DA:

  ROM $D0DA (set_animation_state) performs the player.mode != 0 remap
  (arg 7/9 exempt; submode!=0 -> 8; else grounded!=0 -> 6 with $B5=6;
  airborne keeps arg) BEFORE the pickup-pending override and BEFORE
  storing anim_state/anim_desired/anim_index and entering $D12E.

  v0.22.1 IR placed the remap only in request_animation_state, so animation
  script end-transitions (animation_step -> set_animation_state) skipped the
  remap.  With player.mode == 1 (meter full, e.g. room 0x0E $AE0B trigger),
  the ROM transitions to state 6 -> 7 -> death countdown -> F004 respawn,
  while v0.22.1 bounced on the state-2 self transition forever (softlock).

Writes output/semantic-model-v2/phase-64-67/game_ir.json and the release copy
under release/game_ir_0_22_2/.
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BASE_DIR = REPO / "release/game_ir_0_22_1"
BASE_IR = BASE_DIR / "game_ir.json"
BASE_SHA = "8893c335624f0d94c1f717341015e1208f6287ac62449927270d23535f85892b"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
OUT_DIR = REPO / "output/semantic-model-v2/phase-64-67"
OUT_IR = OUT_DIR / "game_ir.json"
RELEASE_DIR = REPO / "release/game_ir_0_22_2"
RELEASE_IR = RELEASE_DIR / "game_ir.json"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _cmp(var: str, op: str, lit: int) -> dict:
    return {"kind": "compare", "left": {"var": var}, "op": op,
            "right": {"lit": lit}, "signed": False, "width": 8}


def _set(target: str, value) -> dict:
    return {"op": "set", "target": target,
            "value": value if isinstance(value, dict) else {"lit": value}}


def corrected_animation_procedures(ir_data: dict) -> None:
    cmp = _cmp
    setop = _set
    procs = ir_data["behaviors"]["procedures"]
    # --- ROM $D0DA set_animation_state: mode remap + pickup override + step
    remap = {
        "op": "if",
        "cond": cmp("player.mode", "ne", 0),
        "then": [
            {"op": "if",
             "cond": {"kind": "not",
                      "condition": {"kind": "any",
                                    "conditions": [cmp("tmp.arg_state", "eq", 7),
                                                   cmp("tmp.arg_state", "eq", 9)]}},
             "then": [
                 {"op": "if",
                  "cond": cmp("player.submode", "ne", 0),
                  "then": [setop("tmp.arg_state", 8)],
                  "else": [
                      {"op": "if",
                       "cond": cmp("player.grounded", "ne", 0),
                       "then": [setop("player.b5", 6),
                                setop("tmp.arg_state", 6)]}
                  ]}
             ]}
        ],
    }
    old = procs["set_animation_state"]["steps"]
    # old[0] is the grounded/pickup-pending override, old[1:] state store + step
    procs["set_animation_state"]["steps"] = [remap] + old
    # --- ROM $D0C8 request_animation_state: desired early-out, mode-filter 0/10, call $D0DA
    old_req = procs["request_animation_state"]["steps"]
    new_req = [
        old_req[0],
        {"op": "if", "cond": cmp("player.mode", "ne", 0),
         "then": [{"op": "if",
                   "cond": {"kind": "any",
                            "conditions": [cmp("tmp.arg_state", "eq", 0),
                                           cmp("tmp.arg_state", "eq", 10)]},
                   "then": [{"op": "return"}]}]},
        {"op": "call", "process": "set_animation_state"},
    ]
    procs["request_animation_state"]["steps"] = new_req


def build() -> dict:
    assert sha256_file(BASE_IR) == BASE_SHA, "v0.22.1 baseline hash mismatch"
    base = json.loads(BASE_IR.read_text(encoding="utf-8"))
    assert base["ir_version"] == "0.22.1"
    ir = copy.deepcopy(base)
    ir["ir_version"] = "0.22.2"
    corrected_animation_procedures(ir)
    ir.setdefault("extensions", {})["phase64_67"] = {
        "schema": "dizzy-phase64-67-ir-corrections/1",
        "base_ir_version": "0.22.1",
        "base_ir_sha256": BASE_SHA,
        "rom_sha256": ROM_SHA,
        "corrections": [
            {
                "id": "CORR-64-01",
                "scope": "behaviors.procedures.set_animation_state / request_animation_state",
                "defect": ("v0.22.1 applied the player.mode!=0 remap only in "
                           "request_animation_state; animation_step script-end "
                           "transitions call set_animation_state directly and skipped "
                           "the remap."),
                "rom_evidence": [
                    "fixed:$D0C8-$D0D9 request_animation_state early filters (arg==$A6; mode!=0 + arg in {0,10} -> RTS)",
                    "fixed:$D0DA-$D101 set_animation_state mode!=0 remap: arg not 7/9; submode!=0 -> 8; grounded!=0 -> 6 ($B5=6); airborne keeps arg",
                    "fixed:$D10A-$D12E pickup-pending override then $A5/$A6 store, $A9=0, JMP $D12E",
                    "MesenCE differential: room 0x0E $AE0B meter-full trigger -> $AA=1, $A5=$A6=2 until animation script end at tick+18, then $A5=$A6=6 -> 7 death countdown -> F004 -> respawn",
                ],
                "behavior_change": ("animation script end transitions under player.mode!=0 "
                                    "now remap to state 6/8 per ROM; no change when player.mode==0."),
            }
        ],
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_IR.write_text(json.dumps(ir, indent=1, sort_keys=False), encoding="utf-8")
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    # copy assets from v0.22.1 release (identical resource files)
    src_assets = BASE_DIR / "assets"
    dst_assets = RELEASE_DIR / "assets"
    if dst_assets.exists():
        shutil.rmtree(dst_assets)
    shutil.copytree(src_assets, dst_assets)
    RELEASE_IR.write_text(json.dumps(ir, indent=1, sort_keys=False), encoding="utf-8")
    return {
        "ir_version": "0.22.2",
        "out_ir": str(OUT_IR.relative_to(REPO)).replace("\\", "/"),
        "out_sha256": sha256_file(OUT_IR),
        "release_ir": str(RELEASE_IR.relative_to(REPO)).replace("\\", "/"),
        "release_sha256": sha256_file(RELEASE_IR),
        "base_sha256": BASE_SHA,
    }


if __name__ == "__main__":
    print(json.dumps(build(), indent=1))
