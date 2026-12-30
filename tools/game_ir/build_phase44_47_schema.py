"""Build the additive Game IR v0.21.0 schema from v0.20.0 (deterministic).

Adds v0.21 version markers, the additive phase44_47 extension declaration and
the permissive v0.21 presentation schema id.  Historical v0.13-v0.20 schemas
are never modified.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_SCHEMA = REPO_ROOT / "src/game_ir/schema"
V20 = SRC_SCHEMA / "game-ir-0.20.schema.json"
V21 = SRC_SCHEMA / "game-ir-0.21.schema.json"


def main() -> int:
    sch = copy.deepcopy(json.loads(V20.read_text(encoding="utf-8")))
    sch["$id"] = "https://rom-inspector.local/schemas/game-ir/0.21.0/game-ir.schema.json"
    sch["title"] = "Game IR v0.21.0 (complete mini-game mechanics, shared F004 life-cycle and dynamic presentation)"
    sch["description"] = (str(sch.get("description", "")) +
                          " v0.21.0 additive: literal bank 9/10/11/14 mechanics and timing, shared F004 life-lost "
                          "life-cycle state machine, ROM-derived graphics loader presentation replay, "
                          "differential mismatch taxonomy and deterministic scenarios.")
    props = sch["properties"]
    props["ir_version"]["pattern"] = r"^0\.(8|9|10|11|12|13|14|15|16|17|18|19|20|21)\.[0-9]+$"
    defs = sch["$defs"]
    defs["presentation"]["properties"]["schema"]["const"] = "game-ir-presentation/0.21.0"
    defs["provenance"]["properties"]["phase44_47_evidence_index"] = {"type": "string"}
    V21.write_text(json.dumps(sch, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    print("wrote", V21)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
