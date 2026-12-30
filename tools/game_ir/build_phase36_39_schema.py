"""Build the additive Game IR v0.19.0 schema from v0.18.0 (deterministic).

Adds v0.19 version markers, the additive minigame_tick instruction, the
minigame_scratch variable flag and provenance.phase36_39_evidence_index.
Historical v0.13-v0.18 schemas are left byte-identical.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_SCHEMA = REPO_ROOT / "src/game_ir/schema"
V18 = SRC_SCHEMA / "game-ir-0.18.schema.json"
V19 = SRC_SCHEMA / "game-ir-0.19.schema.json"


def main() -> int:
    sch = copy.deepcopy(json.loads(V18.read_text(encoding="utf-8")))
    sch["$id"] = "https://rom-inspector.local/schemas/game-ir/0.19.0/game-ir.schema.json"
    sch["title"] = "Game IR v0.19.0 (mini-game reconstruction, dynamic validation and fidelity)"
    sch["description"] = (str(sch.get("description", "")) +
                          " v0.19.0 additive: reconstructed mini-game state machines for banks 9/10/11/13/14, "
                          "minigame_tick instruction, minigame scratch variables, residual evidence references.")
    props = sch["properties"]
    props["ir_version"]["pattern"] = r"^0\.(8|9|10|11|12|13|14|15|16|17|18|19)\.[0-9]+$"
    defs = sch["$defs"]
    defs["presentation"]["properties"]["schema"]["const"] = "game-ir-presentation/0.19.0"
    defs["provenance"]["properties"]["phase36_39_evidence_index"] = {"type": "string"}
    vprops = defs["variable"]["properties"]
    vprops["minigame_scratch"] = {"type": "boolean"}
    # minigame_tick instruction: carry per-bank config indirectly via
    # extensions.phase36_39.minigames.  Permissive additive object.
    defs["instr_minigame_tick"] = {
        "type": "object",
        "required": ["op"],
        "properties": {"op": {"const": "minigame_tick"}},
        "additionalProperties": True,
    }
    instr = defs["instruction"]
    existing = {ref.get("$ref") for ref in instr["oneOf"] if isinstance(ref, dict)}
    ref = "#/$defs/instr_minigame_tick"
    if ref not in existing:
        instr["oneOf"].append({"$ref": ref})
    V19.write_text(json.dumps(sch, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    print("wrote", V19)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
