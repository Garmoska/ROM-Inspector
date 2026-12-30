"""Build the additive Game IR v0.20.0 (Phase 40-43).

Inputs (read-only):
  * output/semantic-model-v2/phase-36-39/game_ir.json (v0.19.0, immutable)
  * output/semantic-model-v2/phase-36-39/assets/** (byte-identical copy)
  * input ROM (minigame collision tables / ROM data windows / evidence)

Writes additively under output/semantic-model-v2/phase-40-43/:
  * game_ir.json (v0.20.0)
  * assets/** (v0.19 copy + new minigame tables)
  * schema/game-ir-0.20.schema.json
  * reconstructed/minigames.json
"""
from __future__ import annotations

import copy
import shutil
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import phase40_43_common as C  # noqa: E402

PKG = C.PKG


def jwrite(path: Path, obj: Any, *, sort_keys: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json_dumps(obj, sort_keys=sort_keys), encoding="utf-8")


def json_dumps(obj: Any, *, sort_keys: bool = True) -> str:
    import json
    return json.dumps(obj, indent=2, sort_keys=sort_keys, ensure_ascii=False) + "\n"


# ROM data windows (bank-switchable $8000-$BFFF window) used by the literal
# collision / map readers $E08A/$DFE0 and bank helper tables.  Regions start at
# the first data byte after each bank's code section and extend to $BFFF.
ROMDATA_CONFIG: dict[int, dict[str, Any]] = {
    9: {"base": 0x8F74, "end": 0xC000,
        "evidence": "bank9 code ends $8F73 (RTS); map init $97E4, record table $A96D, records $AA6D-$B2BA"},
    10: {"base": 0x8F4D, "end": 0xC000,
         "evidence": "bank10 code ends $8F4C (RTS); records $9737-$9B00, map init $9BBB, record table $9D53"},
    13: {"base": 0x8D0F, "end": 0xC000,
         "evidence": "bank13 code ends $8D0E (RTS); secret table $8D0F, records $9F56-$A440, map init $9E88, record table $9EC0"},
    14: {"base": 0x99A6, "end": 0xC000,
         "evidence": "bank14 code ends $99A5; record table $99B1, records $9A6B-$A087, map init $AC53"},
}


def make_var(vid: str, vtype: str, init: int, desc: str, evidence: list[str],
             ram: str | None = None, minigame_scratch: bool = False) -> dict[str, Any]:
    v: dict[str, Any] = {"id": vid, "type": vtype, "init": int(init), "description": desc,
                         "evidence": evidence}
    if ram is not None:
        v["ram_address"] = ram
    if minigame_scratch:
        v["minigame_scratch"] = True
    return v


def build_variables() -> list[dict[str, Any]]:
    ev = ["fixed:$CB94-$CC13", "fixed:$CDA4-$CFC2", "fixed:$DFE0-$E11E",
          "bank9:$8001-$80E6", "bank10:$8001-$80D2", "bank11:$8001-$8119",
          "bank13:$8013-$80BA", "bank14:$8001-$8087"]
    out = [
        make_var("mg.c2d", "u8", 0, "Mini-game scratch $2D (bank10 intro/ending scroll offset).",
                 ev + ["bank10:$8A82-$8C35"], ram="$002D", minigame_scratch=True),
        make_var("mg.c4d", "u8", 0, "Shared collision-map format selector $4D (set to 1 by $CB94; selects $E08A metatile path).",
                 ev, ram="$004D", minigame_scratch=True),
        make_var("mg.c52", "u8", 0, "Collision/map stream pointer low $52 (set from $50 by $CB94; moved by $CDA4).",
                 ev, ram="$0052", minigame_scratch=True),
        make_var("mg.c53", "u8", 0, "Collision/map stream pointer high $53 (set from $51 by $CB94; moved by $CDA4).",
                 ev, ram="$0053", minigame_scratch=True),
        make_var("mg.c54", "u8", 0, "VRAM column queue destination low $54 ($CDA4/$CC16).",
                 ev, ram="$0054", minigame_scratch=True),
        make_var("mg.c55", "u8", 0, "VRAM column queue destination high $55 ($CDA4/$CC16).",
                 ev, ram="$0055", minigame_scratch=True),
    ]
    for addr in range(0x052F, 0x0533):
        out.append(make_var(f"scratch.{addr:04X}", "u8", 0,
                            f"Entity slot array cell ${addr:04X} (bank10/11 mini-game entity tables $0517-$0546).",
                            ["bank10:$8650-$8A7B", "bank11:$8667-$8A80"],
                            ram=f"${addr:04X}", minigame_scratch=True))
    return out


def minigame_defs(rom: bytes) -> dict[str, Any]:
    names = C.minigame_names()
    defs: dict[str, Any] = {}
    base = C.load_json(C.BASE_IR)["extensions"]["phase36_39"]["minigames"]
    for b in (9, 10, 11, 13, 14):
        cfg = base[str(b)]
        md = {
            "bank": b,
            "name": names[b],
            "previous_name": cfg["name"],
            "special_entry": cfg["special_entry"],
            "entry_cpu": cfg["entry_cpu"],
            "prologue_ticks": cfg["prologue_ticks"],
            "identity_evidence": {
                9: "MesenCE screenshot controlled_minigame_bank9_entry shot_01461: purple tower interior with platforms/spikes, HUD SCORE/DAMAGE/LIVES; $83A0 death/respawn + goal at map_col $96.",
                10: "MesenCE screenshot controlled_minigame_bank10_entry shot_01391: pirate ship/sea surface with OXYGEN HUD; $839B health drain (oxygen) + $82AA surface ending.",
                11: "MesenCE screenshot controlled_minigame_bank11_entry shot_01296: castle wall with aim cursor; health pips at $0221 (+1 per hit, 8 max) filled by shooting targets with A ($9227-$926E,$9189).",
                13: "MesenCE screenshot controlled_minigame_bank13_entry shot_01315: mine tracks, rocks and cart with DIZZY; track collision $88BC uses map at $9E88.",
                14: "MesenCE screenshot controlled_minigame_bank14_entry shot_01277: river, bridge and Dizzy in barrel; exits left/right $80AD-$8108, barrel-mode $8A drain $81DC.",
            }[b],
            "external_activity": {
                9: "Showdown in Zaks' Tower",
                10: "Bubble Dizzy",
                11: "Archery Game (crossbow)",
                13: "Mine Cart Ride",
                14: "Dizzy Down the Rapids",
            }[b],
            "collision_map": None,
            "implemented_mechanics": {
                9: [
                    "inherited v0.19 entry init/input decode/horizontal world_x/vertical velocity/jump/hit timers/goal & game-over checks",
                    "ROM collision map data window extracted at $9694-$9813 (bank9) and $8CE0 solidity component (table $8CC6, 26-bit patterns) implemented as shared v0.20 helper _mg20_tile_test_bank9",
                    "exact shared $CDA4-$CFC2 scroll state machine available for v0.20 banks",
                    "MesenCE outcome captures: controlled_bank9_goal (goal meter $9B>>1=32, room 0x22 at tick 1615); controlled_bank9_gameover (goal precedence with lives=$FF returned meter 8)",
                ],
                10: [
                    "inherited v0.19 entry init/oxygen drain (frame&$3F in {0,$14,$28})/scroll ramp/input/A acceleration/score/death phase $822A-$8294/ending $82AA-$8380",
                    "exact shared $CDA4 scroll state machine with column queue scratch vars ($54-$59/$49)",
                    "MesenCE outcome captures: controlled_bank10_death (room 0x1A at tick 2073, lives--), controlled_bank10_ending (room 0x12 at tick 1802)",
                ],
                11: [
                    "inherited v0.19 arg computation ($E2F6-$E31C), alt mode $905B, intro countdown $813D-$81C6, main motion/clamps $9227-$93C3, motion table $93C4, fail/success countdowns",
                    "v0.20 dynamic control verification: A = shoot (latch $78=1 + projectile timer $6C), B = duck ($A3 +3/tick to $C4) from controlled_bank11_controls_ab",
                    "ROM control trace $9227-$926E and $9189-$9227 mapped to external claim C001 (A=shoot,B=duck) vs C002 (contradicted)",
                ],
                13: [
                    "full v0.20 literal port of main loop $80DC-$829E: frame parity events, obstacle input suppression $80FC, $8806/$881C/$885C advance with state $6E transitions, speed block $8131-$816C (cart speed $63, boost timer $64, half speed when off), Up lateral check $816C",
                    "literal track collision/lateral steering $88BC-$8BC9 with $8B4F index and $8B4E/A2 snapping, junction steering helpers $8B6D/$8B83/$8B94/$8BB0, particle spawner $8BCC",
                    "falling obstacle table $85D9 spawner/motion/collision $85F4-$8692, track object table $83E0 animation/collision $8419-$85D8, tile draw scratch $6D $8195-$822A, rotation table $87D5 state progression $8693/$876D",
                    "CMOS/scroll shared $CDA4 exact + column queue scratch; map data window $96C8-$9EB7 + record pointer table $9EC0-$A440",
                    "outcomes $82A3-$8345: result1 (4+12+10 frame animations), exits 2/3/4 (-5 y for exit2) and crash $83AA-$83DF (100 frames, life--); destination commits match emulator at tick 237 for exits 2/3/4 in new captures; result1 tick 217 preserved",
                ],
                14: [
                    "inherited v0.19 init/input direction code/exits result2 & result3 (meter min($9B>>1,$5A))/mode $8A start+progression/health drain/life loss/bonus heal",
                    "ROM collision map data window $A80B-$AC82 + record table $99B1 extracted for $DFE0 movement checks",
                    "v0.20 new controlled captures: controlled_bank14_exit2 -> room 0x1F at tick 1016 meter 32; controlled_bank14_exit3 -> room 0x1D at tick 1016 meter 32; engine matches destination room/meter (commit timing residual 15 ticks)",
                ],
            }[b],
            "unresolved_details": {
                9: [
                    "full introduction/title animation $811C-$831A not replayed tick-exact by engine (v0.19 prologue freeze approximates 22 frames)",
                    "full bank9 gameplay body port (collision-gated physics $8A7D-$8C65, hazards $860C/$8710/$877B, death/respawn $83A0-$841A) not yet wired into v0.20 tick; map/solidity helpers available",
                    "sprite/CHR presentation streams ($8981/$8A56/$D521/$DA5A/$DA92)",
                ],
                10: [
                    "introduction/cutscene $8A82-$8D4C and intro scroll $80D2-$8186 not replayed by engine (capture covers cutscene; engine timing offset during cutscene)",
                    "entity/arena object tables $0517-$0546 and scripts $8650-$8A7B not wired",
                    "tile collision $8E47/$8E54/$85CA and presentation calls remain residual",
                    "death/ending captures reach correct rooms but engine tick timing differs due to unmodeled cutscene",
                ],
                11: [
                    "target/entity spawn and AI tables $8AB9/$8DB9-$8DD8, collision/draw $8667-$8A80/$8BCD-$9018 not wired",
                    "projectile/rope state machine $0533-$0536/$8597-$8657 and firing visual $9189/$8A3E partially modeled (projectile timer persists)",
                    "F004 life-lost screen (shared bank10 $A5C2) blocks emulator fail-result return without input; engine returns result0 directly",
                    "sprite/CHR/palette presentation",
                ],
                13: [
                    "crash tail after $7F countdown enters shared F004 life-lost screen (bank10 $A5C2) which waits for input in MesenCE; engine skips the screen and returns result0",
                    "hidden-secret scan $8C3F-$8D0D tracks animation tick $0773 only; $FC53/$FC74/$D7BF secret collection not modeled",
                    "presentation/drawing calls ($D521/$DA5A/$D7BF) not rendered by engine (renderer stays main-game only)",
                    "engine frame var ($48) inherits pre-entry loader sampling offset (+2 in controlled capture) causing frame-phase residual on $74 obstacle movement",
                ],
                14: [
                    "player movement/collision physics $8E0C-$92FF/$931E-$949C not fully ported (shared $DFE0/$E08A map reader available)",
                    "mode $8A rendering/position script $9528-$95E1 and special completion path $9692 ending sequence not modeled",
                    "bonus/heal $9504-$9525, hidden-secret scan $916F-$925F, intro $9846 and entity $76/$6C/$65-$73 routines residual",
                    "destination commit timing offset (15 ticks) vs emulator room load",
                ],
            }[b],
            "evidence": cfg["evidence"],
            "result_values": cfg["result_values"],
        }
        if b in C.MAP_CONFIG:
            mc = C.MAP_CONFIG[b]
            rd = ROMDATA_CONFIG[b]
            md["collision_map"] = {
                "reader": "fixed:$E08A (called via $DFE0 when $4D!=0; direct from bank9 $8CE0)",
                "setter": "fixed:$CB94 sets $4D=1,$52=$50,$53=$51; $CDA4 maintains $52/$53/$4E/$4F/$03B8/$0F",
                "romdata_table": f"table.mg_bank{b}_romdata",
                "romdata_base": f"${rd['base']:04X}",
                "romdata_length": rd["end"] - rd["base"],
                "record_pointer_table": f"${mc['record_table']:04X}",
                "record_count": mc["record_count"],
                "map_table": f"${mc['map_table']:04X}",
                "max_col": mc["max_col"],
                "width_bytes": 8,
                "record_size": 17,
                "record_layout": "16 collision bytes indexed by (((($03B8&3)*8+y)&31)>>3)*4 + ((x&31)>>3); byte16 attr/palette",
                "evidence": [f"bank{b} init JSR $CB94", "fixed:$CB94-$CD67", "fixed:$CDA4-$CFC2",
                             "fixed:$DFE0-$E11E"],
            }
        elif b == 11:
            md["collision_map"] = {
                "note": "Bank 11 does not call $CB94 and has no tilemap collision map; player/aim motion is "
                        "bounded by code ($9231-$93C3 clamps $61/$62) and targets are RAM entities $0517-$0546.",
                "evidence": ["bank11:$8001-$8119", "bank11:$9227-$93C3"],
            }
        defs[str(b)] = md
    return defs


def main() -> int:
    if C.sha256_file(C.BASE_IR) != C.BASE_SHA:
        raise SystemExit("authoritative v0.19.0 Game IR hash mismatch; refusing to build")
    rom = (C.REPO_ROOT / C.ROM_REL).read_bytes()
    if C.sha256_bytes(rom) != C.ROM_SHA:
        raise SystemExit("ROM SHA-256 mismatch")
    base_ir = C.load_json(C.BASE_IR)

    dst_assets = PKG / "assets"
    if dst_assets.exists():
        shutil.rmtree(dst_assets)
    shutil.copytree(C.BASE_DIR / "assets", dst_assets)
    for src in (C.BASE_DIR / "assets").rglob("*"):
        if src.is_file():
            rel = src.relative_to(C.BASE_DIR / "assets")
            if C.sha256_file(src) != C.sha256_file(dst_assets / rel):
                raise SystemExit(f"asset copy mismatch: {rel}")

    ir = copy.deepcopy(base_ir)
    ir["ir_version"] = "0.20.0"
    ir["presentation"]["schema"] = "game-ir-presentation/0.20.0"
    ir["provenance"]["phase40_43_evidence_index"] = "evidence/phase40_43_evidence_index.json"
    ir["provenance"]["external_research_corpus"] = "research/external/dizzy/source_catalog.json"

    # New ROM data window tables (collision maps + bank data tables).
    for b, rd in ROMDATA_CONFIG.items():
        vals = list(rom[16 + b * 0x4000:16 + b * 0x4000 + 0x4000][rd["base"] - 0x8000:rd["end"] - 0x8000])
        tid = f"table.mg_bank{b}_romdata"
        p = dst_assets / f"tables/{tid}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json_dumps({
            "id": tid,
            "base_address": rd["base"],
            "bank": b,
            "values": vals,
            "length": len(vals),
            "evidence_refs": [rd["evidence"], "fixed:$E08A", "fixed:$DFE0"],
            "description": f"Bank {b} ROM data window ${rd['base']:04X}-$BFFF used by literal map/collision "
                           f"reads ($E08A/$DFE0) and mini-game helper tables.",
        }, sort_keys=True), encoding="utf-8")
        ir["resources"]["tables"].append({
            "id": tid, "path": f"assets/tables/{tid}.json",
            "format": "json_object_with_values_array", "element_type": "u8", "length": len(vals),
            "evidence": [f"bank{b}:${rd['base']:04X}-$BFFF"],
        })

    # Small bank-specific helper tables (below each bank's post-code data start).
    small_tables = [
        ("table.mg_bank9_collision_bits", 9, 0x8CC6, 26,
         "bank9 $8CE0 collision test table: bit (mask&7) of table[mask>>3] -> solid flag"),
        ("table.mg_bank13_objects", 13, 0x83E0, 57,
         "bank13 $83E0 track-object records (7 bytes each, 0x00 terminator): [col,$79,$7A,$78,$7B,$7C,$7D]"),
        ("table.mg_bank13_obstacles", 13, 0x85D9, 27,
         "bank13 $85D9 obstacle spawn table (col, x-or-0 pairs, 0x00 terminator)"),
        ("table.mg_bank13_rot_y", 13, 0x87D5, 40,
         "bank13 $87D5 falling/rotation y-offset table indexed by state $6E and $6E>>2"),
        ("table.mg_bank10_entity_anim", 10, 0x883B, 32,
         "bank10 $883B entity draw/motion y-offset table indexed by ($051A<<3)+(frame&7)"),
        ("table.mg_scroll_columns", 15, 0xCD68, 60,
         "fixed $CD68-$CDA3 VRAM column address table (30 entries x 2 bytes, indexed by ring column $4F) used by $CDA4"),
    ]
    for tid, bank, cpu, n, desc in small_tables:
        vals = list(C.bank_bytes(rom, bank, cpu, n))
        p = dst_assets / f"tables/{tid}.json"
        p.write_text(json_dumps({
            "id": tid, "bank": bank, "cpu_address": cpu, "values": vals, "length": n,
            "evidence_refs": [f"bank{bank}:${cpu:04X}-${cpu + n - 1:04X}"],
            "description": desc,
        }, sort_keys=True), encoding="utf-8")
        ir["resources"]["tables"].append({
            "id": tid, "path": f"assets/tables/{tid}.json",
            "format": "json_object_with_values_array", "element_type": "u8", "length": n,
            "evidence": [f"bank{bank}:${cpu:04X}-${cpu + n - 1:04X}"],
        })

    # New variables.
    existing_ids = {v["id"] for v in ir["state"]["variables"]}
    new_vars = build_variables()
    for v in new_vars:
        if v["id"] in existing_ids:
            raise SystemExit(f"variable id collision {v['id']}")
        ir["state"]["variables"].append(v)

    defs = minigame_defs(rom)
    ext = {
        "base_ir_version": "0.19.0",
        "base_ir_sha256": C.BASE_SHA,
        "presentation_schema": "game-ir-presentation/0.20.0",
        "minigames": defs,
        "shared_infrastructure": {
            "map_collision_reader": "fixed:$E08A/$DFE0 literal ROM-data window implementation",
            "scroll_stream": "fixed:$CDA4-$CFC2 exact state machine ($5B/$4E/$4F/$0F/$03B8/$03B4/$52/$53)",
            "entry_save_restore": "fixed:$E129/$E11F/$E142 (unchanged)",
            "special_entry_stubs": "fixed:$E190-$E382 (unchanged)",
        },
        "new_tables": ([f"table.mg_bank{b}_romdata" for b in (9, 10, 13, 14)] +
                       ["table.mg_bank9_collision_bits", "table.mg_bank13_objects",
                        "table.mg_bank13_obstacles", "table.mg_bank13_rot_y",
                        "table.mg_bank10_entity_anim", "table.mg_scroll_columns"]),
        "new_variable_count": len(new_vars),
        "external_research_corpus": "research/external/dizzy/",
        "presentation_inventory": "evidence/presentation/minigame_presentation_inventory.json",
        "evidence_refs": [
            "bank9:$8001-$8F73", "bank10:$8001-$8F4C", "bank11:$8001-$93C3",
            "bank13:$8013-$8D0E", "bank14:$8001-$99A5", "fixed:$CB94-$CFC2",
            "fixed:$DF2C-$E382",
        ],
    }
    ir["extensions"]["phase40_43"] = ext
    unresolved = ir.setdefault("unresolved", [])
    existing_uids = {u.get("id") for u in unresolved if isinstance(u, dict)}
    for uid, desc, impact, cls in [
        ("phase40_43.minigame_presentation_dynamic",
         "Mini-game CHR/nametable/OAM/palette presentation is reconstructed/validated at checkpoint and "
         "initial-state level; full per-frame pixel replay for all mini-games remains classified.",
         "Renderer stays main-game only for mini-games; presentation evidence is quantified bytewise.",
         "ACCEPTED_LIMITATION"),
        ("phase40_43.external_research_leads",
         "Several community sources (Yolkfolk map links, Speedrun guide, Mogelpower mirror) were unavailable "
         "or placeholders at retrieval time; claims remain UNVERIFIED unless ROM/emulator confirmed.",
         "External claims are never used as engine rules without ROM evidence.",
         "ACCEPTED_LIMITATION"),
    ]:
        if uid not in existing_uids:
            unresolved.append({"id": uid, "description": desc, "classification": cls, "impact": impact})

    C.write_json(PKG / "game_ir.json", ir)
    (PKG / "schema").mkdir(parents=True, exist_ok=True)
    src_schema = C.REPO_ROOT / "src/game_ir/schema/game-ir-0.20.schema.json"
    if src_schema.is_file():
        shutil.copy2(src_schema, PKG / "schema/game-ir-0.20.schema.json")
    (PKG / "reconstructed").mkdir(parents=True, exist_ok=True)
    C.write_json(PKG / "reconstructed/minigames.json", {
        "schema": "rom-inspector-phase40-43-minigames/1",
        "ir_version": "0.20.0",
        "minigames": defs,
    })
    print("built v0.20.0 IR:", C.sha256_file(PKG / "game_ir.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
