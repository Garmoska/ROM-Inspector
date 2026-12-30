"""Build the additive Game IR v0.20.0 schema from v0.19.0 (deterministic).

Adds v0.20 version markers, the additive phase40_43 provenance index and the
permissive minigame_scratch variable flag inherited from v0.19.  Historical
v0.13-v0.19 schemas are never modified.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_SCHEMA = REPO_ROOT / "src/game_ir/schema"
V19 = SRC_SCHEMA / "game-ir-0.19.schema.json"
V20 = SRC_SCHEMA / "game-ir-0.20.schema.json"


def main() -> int:
    sch = copy.deepcopy(json.loads(V19.read_text(encoding="utf-8")))
    sch["$id"] = "https://rom-inspector.local/schemas/game-ir/0.20.0/game-ir.schema.json"
    sch["title"] = "Game IR v0.20.0 (complete mini-game mechanics, research corpus and presentation fidelity)"
    sch["description"] = (str(sch.get("description", "")) +
                          " v0.20.0 additive: ROM-derived mini-game collision maps, record tables and state "
                          "machines for banks 9/10/11/13/14, external research corpus provenance, dynamic "
                          "mini-game presentation inventory.")
    props = sch["properties"]
    props["ir_version"]["pattern"] = r"^0\.(8|9|10|11|12|13|14|15|16|17|18|19|20)\.[0-9]+$"
    defs = sch["$defs"]
    defs["presentation"]["properties"]["schema"]["const"] = "game-ir-presentation/0.20.0"
    defs["provenance"]["properties"]["phase40_43_evidence_index"] = {"type": "string"}
    defs["provenance"]["properties"]["external_research_corpus"] = {"type": "string"}
    V20.write_text(json.dumps(sch, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    print("wrote", V20)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
