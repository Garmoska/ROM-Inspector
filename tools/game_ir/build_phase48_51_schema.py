"""Build additive Game IR v0.22.0 schema from v0.21.0 (deterministic)."""
from __future__ import annotations
import copy, json
from pathlib import Path
REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_DIR = REPO_ROOT / "src/game_ir/schema"
V21 = SCHEMA_DIR / "game-ir-0.21.schema.json"
V22 = SCHEMA_DIR / "game-ir-0.22.schema.json"

def main() -> int:
    sch = copy.deepcopy(json.loads(V21.read_text(encoding="utf-8")))
    sch["$id"] = "https://rom-inspector.local/schemas/game-ir/0.22.0/game-ir.schema.json"
    sch["title"] = "Game IR v0.22.0 (bank 11 targets/projectiles, bank 14 rapids, FA45 bitstream CHR loader, OAM)"
    sch["description"] = (str(sch.get("description", "")) +
                          " v0.22.0 additive: bank 11 target/projectile/AI subsystem, bank 14 barrel "
                          "physics/collision/intro, FA45/$FA94 bitstream CHR decoder, presentation decoder "
                          "data and OAM composition metadata.")
    props = sch["properties"]
    props["ir_version"]["pattern"] = r"^0\.(8|9|10|11|12|13|14|15|16|17|18|19|20|21|22)\.[0-9]+$"
    defs = sch["$defs"]
    defs["presentation"]["properties"]["schema"]["const"] = "game-ir-presentation/0.22.0"
    defs["provenance"]["properties"]["phase48_51_evidence_index"] = {"type": "string"}
    V22.write_text(json.dumps(sch, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    print("wrote", V22)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
