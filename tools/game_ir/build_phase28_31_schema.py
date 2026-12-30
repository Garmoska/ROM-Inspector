"""Build the additive Game IR v0.17.0 schema from v0.16.0 (deterministic).

Adds:
  * ir_version 0.17.x pattern and presentation schema const 0.17.0;
  * room_script_entry kinds screen_y_clamp / screen_y_clamp_bottom;
  * t02_handler variant unmodeled_t02_handler (explicit static-only T02 entries).
Historical v0.13-v0.16 schemas are left byte-identical.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_SCHEMA = REPO_ROOT / "src/game_ir/schema"
V16 = SRC_SCHEMA / "game-ir-0.16.schema.json"
V17 = SRC_SCHEMA / "game-ir-0.17.schema.json"
PKG = REPO_ROOT / "output/semantic-model-v2/phase-28-31"


def main() -> int:
    sch = copy.deepcopy(json.loads(V16.read_text(encoding="utf-8")))
    sch["$id"] = "https://rom-inspector.local/schemas/game-ir/0.17.0/game-ir.schema.json"
    sch["title"] = "Game IR v0.17.0 (additive full 50-room reconstruction)"
    sch["description"] = (str(sch.get("description", "")) +
                          " v0.17.0 additive: full 50-room scenes/presentation configs, explicit "
                          "unmodeled_t02_handler entries, screen_y_clamp room-script kinds.")
    props = sch["properties"]
    props["ir_version"]["pattern"] = r"^0\.(8|9|10|11|12|13|14|15|16|17)\.[0-9]+$"
    defs = sch["$defs"]
    defs["presentation"]["properties"]["schema"]["const"] = "game-ir-presentation/0.17.0"
    kinds = defs["room_script_entry"]["properties"]["kind"]["enum"]
    for k in ("screen_y_clamp", "screen_y_clamp_bottom"):
        if k not in kinds:
            kinds.append(k)
    defs["instr_t02_init_handlers"]["properties"]["state_byte_vars"]["maxItems"] = 64
    prov_props = defs["provenance"]["properties"]
    prov_props.setdefault("phase28_31_evidence_index", {"type": "string"})
    # unmodeled T02 handler variant (static-only declaration for handlers 1/4/7/11)
    t02 = defs["t02_handler"]
    if not any(v.get("properties", {}).get("kind", {}).get("const") == "unmodeled_t02_handler"
               for v in t02["oneOf"]):
        t02["oneOf"].append({
            "additionalProperties": False,
            "properties": {
                "id": {"type": "string"},
                "kind": {"const": "unmodeled_t02_handler"},
                "entry_index": {"maximum": 1023, "minimum": 0, "type": "integer"},
                "handler_index": {"maximum": 255, "minimum": 0, "type": "integer"},
                "handler_cpu": {"type": "string"},
                "parameter": {"maximum": 255, "minimum": 0, "type": "integer"},
                "semantics": {"type": "string"},
                "state_ram_start": {"type": "string"},
                "evidence": {"$ref": "#/$defs/evidence_list"},
            },
            "required": ["id", "kind", "entry_index", "handler_index", "handler_cpu", "parameter",
                         "semantics", "state_ram_start", "evidence"],
            "type": "object",
        })
    # room script entry semantics/trigger fields are already permissive; ensure additional
    # properties allow 'trigger' and 'semantics' strings (already present in v0.16 schema).
    text = json.dumps(sch, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
    V17.write_text(text, encoding="utf-8")
    pkg_schema = PKG / "schema"
    pkg_schema.mkdir(parents=True, exist_ok=True)
    (pkg_schema / "game-ir-0.17.schema.json").write_text(text, encoding="utf-8")
    print("wrote", V17, len(text), "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
