"""Build additive Game IR v0.22.0 (Phase 48-51) from immutable v0.21.0."""
from __future__ import annotations
import copy, json, shutil, sys
from pathlib import Path
from typing import Any
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import phase48_51_common as C

PKG = C.PKG

def main() -> int:
    if C.sha256_file(C.BASE_IR) != C.BASE_SHA:
        raise SystemExit("v0.21.0 IR hash mismatch; refusing to build")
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
                raise SystemExit(f"asset copy mismatch {rel}")
    ir = copy.deepcopy(base_ir)
    ir["ir_version"] = "0.22.0"
    ir["presentation"]["schema"] = "game-ir-presentation/0.22.0"
    ir["provenance"]["phase48_51_evidence_index"] = "evidence/phase48_51_evidence_index.json"

    # -- new ROM-derived table: bank 14 low code/table window $8000-$99A5 --
    low14 = list(C.bank_bytes(rom, 14, 0x8000, 0x99A6 - 0x8000))
    tpath = PKG / "assets/tables/table.mg_bank14_low_romdata.json"
    C.write_json(tpath, {"id": "table.mg_bank14_low_romdata", "values": low14, "length": len(low14),
                         "evidence_refs": ["bank14:$8000-$99A5"], "base_address": 0x8000,
                         "description": "Bank 14 low window $8000-$99A5: code tables $8DF6/$8BBB/$8DD9/$8DF6, "
                                        "secret records $9260, ripple table $9680, $8A7B/$8C/8D routines."})
    ir["resources"]["tables"].append({
        "id": "table.mg_bank14_low_romdata", "path": "assets/tables/table.mg_bank14_low_romdata.json",
        "format": "json_object_with_values_array", "element_type": "u8", "length": len(low14),
        "evidence": ["bank14:$8000-$99A5"],
    })

    # -- Bank 7 FC66 F004 continuation rows (two 32-byte rows) -------------
    def _fc66_row(base: int) -> list[int]:
        out: list[int] = []
        for off in list(range(1, 0x11)) + list(range(0x12, 0x22)):
            out.append(C.bank_byte(rom, 7, base + off))
        return out
    b7_rows = _fc66_row(0x935B) + _fc66_row(0x937D)
    C.write_json(PKG / "assets/tables/table.mg_f004_bank7_rows.json", {
        "id": "table.mg_f004_bank7_rows", "values": b7_rows, "length": len(b7_rows),
        "evidence_refs": ["bank7:$BCEB-$BD3E", "bank7:$935B-$939F"],
        "description": "Bank 7 $BCEB F004 continuation: two 32-byte rows staged to $0517 "
                       "with destinations $84F0 (CHR $04F0) and $8510 (CHR $0510).",
    })
    ir["resources"]["tables"].append({
        "id": "table.mg_f004_bank7_rows", "path": "assets/tables/table.mg_f004_bank7_rows.json",
        "format": "json_object_with_values_array", "element_type": "u8", "length": len(b7_rows),
        "evidence": ["bank7:$BCEB-$BD3E", "bank7:$935B-$939F"],
    })

    # -- FA45/$FA94 decoded CHR stream inventory (all 18 T11 entries) -------
    from rom_inspector import chr_ram_verifier as cv
    from rom_inspector.chr_ram_timeline import parse_t11_table, decode_fa45_index
    prg = cv.BankedPrg(rom[16:])
    t11 = parse_t11_table(prg)
    fa45_streams: list[dict[str, Any]] = []
    for e in t11:
        r = decode_fa45_index(prg, e["index"])
        out = PKG / "assets/graphics" / f"fa45_{e['index']:02d}.bin"
        out.write_bytes(r["decoded"])
        fa45_streams.append({
            "index": e["index"], "source_bank": e["bank"], "source_cpu": f"${e['source_cpu']:04X}",
            "source_cpu_end": f"${e['source_cpu'] + r['consumed_bytes'] - 1:04X}",
            "destination_ppu": int(r["destination_start"]),
            "destination_ppu_hex": f"${r['destination_start']:04X}",
            "destination_end": int(r["destination_end"]),
            "stream_length": int(r["consumed_bytes"]),
            "decoded_length": int(r["decoded_size"]),
            "units": int(r["units_count"]),
            "stream_sha256": C.sha256_bytes(C.bank_bytes(rom, e["bank"], e["source_cpu"], int(r["consumed_bytes"]))),
            "decoded_sha256": r["decoded_sha256"],
            "asset_path": f"assets/graphics/fa45_{e['index']:02d}.bin",
            "output_is_chr_ram": int(r["destination_start"]) < 0x2000,
            "entry_recipe_usage": [b for b, idxs in C.ENTRY_FA45_INDICES.items() if e["index"] in idxs],
            "decoder_version": C.FA45_DECODER_VERSION,
        })

    # -- correct v0.22 presentation recipe/metadata in inherited block -----
    ext44 = ir["extensions"]["phase44_47"]
    pres44 = ext44["presentation"]
    pres44["bank_recipes"] = C.BANK_RECIPES_V022
    pres44["loader_replay"]["FA45"] = (
        "fixed $FA45-$FBDB T11/T12 bitstream CHR loader: 18-entry 4-byte table $F9FD + "
        "$FA94 bitstream decoder writing 16-byte units directly to PPU $2007 (all destinations "
        "in CHR-RAM $0000-$1FFF); decoded during v0.22 entry replay; NOT a nametable compressor."
    )
    pres44["dynamic_updates"]["CHR"] = (
        pres44["dynamic_updates"]["CHR"] +
        "; FA45/FA94 decoded CHR streams for entry indices bank10:15, bank11:17, bank13:12/13, bank14:16"
    )
    pres44["fa45_correction"] = {
        "kind": "fixed-bank compressed CHR-RAM bitstream loader",
        "destination_region": "CHR-RAM $0000-$1FFF",
        "not": "nametable compressor (Phase 44-47 description corrected by ROM evidence)",
        "table": "$F9FD-$FA44 (18 x 4-byte entries [src_lo, src_hi, addr_unit, bank_region])",
        "entry_indices_used_by_minigame_recipes": C.ENTRY_FA45_INDICES,
        "bank14_recipe_fix": "ROM bank14 $914B-$915A calls DF2C $B0C3, DE1C:01, FA45:$10, DE1C:25; "
                             "v0.21 recipe mistakenly listed DE1C:10/FA45:25 which were never emitted.",
    }

    ext = {
        "base_ir_version": "0.21.0",
        "base_ir_sha256": C.BASE_SHA,
        "presentation_schema": "game-ir-presentation/0.22.0",
        "new_tables": ["table.mg_bank14_low_romdata", "table.mg_f004_bank7_rows"],
        "new_variables": [],
        "fa45": {
            "decoder_module": "game_ir.presentation.fa45",
            "decoder_version": C.FA45_DECODER_VERSION,
            "table_cpu": "$F9FD-$FA44",
            "code_range": "$FA45-$FA97/$FA94-$FBDB + helpers $FB60-$FBDB",
            "kind": "bitstream CHR-RAM loader (not nametable)",
            "entry_indices": C.ENTRY_FA45_INDICES,
            "streams": fa45_streams,
            "validation": {
                "method": "bytewise CHR-RAM comparison at settled MesenCE entry checkpoints "
                          "(written masks include FA45 destinations)",
                "settled_exact": {"bank9": "no FA45 stream", "bank10": True, "bank11": True,
                                  "bank13": True, "bank14": "29-65 dynamic runtime bytes differ at CHR $1C4x"},
            },
        },
        "presentation": {
            "schema": "game-ir-presentation/0.22.0",
            "module": "game_ir.presentation.minigame_presentation",
            "fa45_module": "game_ir.presentation.fa45",
            "bank_recipes": C.BANK_RECIPES_V022,
            "fa45_streams": [s["index"] for s in fa45_streams],
            "oam_reconstruction": {
                "module": "game_ir.presentation.oam_composer_v15",
                "d521": "$D51E/$D521 metasprite descriptor renderer (OAM records 4 bytes via $15 cursor; "
                        "descriptor tables via $16/$17; $D63E 3-sprite extension; $D7BF single sprite)",
                "d7bf": "$D7BF single 8x8 sprite record writer (A=tile, X=x, Y=y, $32=attr -> $0200+$15)",
                "note": "D521/D7BF are OAM/metasprite writers, not nametable text glyph layout; F004 text/score "
                        "glyphs are OAM sprites over CHR rows loaded by $A70E/$DA5A.",
            },
            "f004_replay": {
                "chr_rows": "A70E/A6E5 rows from bank10 $AAA4/$AEC4/$A8E4 into CHR $0A10/$0200",
                "vram_queue": "$DA5A/$DA92 records from bank10 $B017/$B0xx -> PPU $2000-$3FFF (palette/NT)",
                "oam": "metasprite digits/lives/star + $A82E star/popup rendered by D521/D7BF",
            },
        },
        "timing": {
            "destination_commit_delay_ticks": {"11": 15},
            "destination_commit_delay_by_result": {"11": {"0": 15, "1": 16}},
            "bank11_f004_first_tick": "v0.22 runs F004 setup tick 1 on the same tick the bank11 fail path "
                                      "enters $F004 (capture tick 338 c60=0x23), giving F004 exit/commit "
                                      "ticks 596/611 exact vs emulator.",
        },
        "minigames": {
            "11": {
                "status": "IMPLEMENTED_AND_VALIDATED",
                "implemented": [
                    "literal $9227-$93C3 player control/velocity/friction/integration (A=shoot, B=rise/duck)",
                    "literal $8597-$8657 outgoing projectile state machine ($0533-$0536, $0538, RNG)",
                    "literal target slots $0517/$051E/$0525/$052C with RNG spawn/dedup/thresholds, record-driven "
                    "path table $8AB9/$8ADD-$8BB8, direction movement, direction $14 falling hazard launch",
                    "$9189/$91E9/$8DE9/$8E65/$8F26 projectile entity slots $6C/$6D/$6E homing/fade/hit test "
                    "and score +2 ($9011 -> D3F4 A=2,Y=3), $0537 target-count updates",
                    "$8CE0/$8D59/$8BCC/$8C58 hazards ($7F/$80/$81/$82, $87/$88/$89/$8A) spawn/motion/player hit",
                    "$84C4 fail timer $0539/$62/$A3 drift, BCD timer $053A-$053D, success state machine "
                    "$83B7-$84A7, $0539==$8C -> shared F004",
                ],
                "validation": "controlled_bank11_controls_ab: gameplay fields match every tick 181-421 with "
                              "capture frame parity aligned (only OAM cursor $15/$86 and inactive pre-entry "
                              "scratch $0518/$0530/$0532 differ); RNG state exact; fail F004 entry 338 / "
                              "commit 611 exact vs extended capture.",
                "residuals": [
                    "OAM sprite composition/pixel output (metasprite draws) not byte-compared in capture "
                    "scenario (OAM snapshot model implemented separately; per-frame OAM not yet replayed "
                    "for bank11 in renderer)",
                    "entry prehistory: engine consumes room-script RNG 3 steps on the transition tick that "
                    "the controlled capture does not; classified CAPTURE_PREHISTORY; aligned validation "
                    "reports both raw and prestate-aligned runs",
                ],
            },
            "14": {
                "status": "PARTIAL_IMPLEMENTED_VALIDATED_CORE",
                "implemented": [
                    "literal $8001-$8087 init, $CB94 map pointer state, $9846/$9912 intro cutscene "
                    "(A2 walk-in, $7B arc/rise/fall, D0C8 animation states, 3 LFSR calls/tick via $960B)",
                    "literal $8E0C barrel direction-code approach/input mapping/velocity decay/bounds, "
                    "$92FE/$927E/$931E/$940D collision response, $8F7B/$8FAF/$9041/$9075 wall collision, "
                    "exact $CDA4 scroll stream",
                    "literal $9504 bonus heal, $936F crocodile/heal interactions, $916F hidden-secret scan/"
                    "$FC53/$FC74/$0770 popup state, $81A5 special completion trigger, $81DC/$8A mode drain "
                    "with $C8 F004 routing, exit corridors 2/3 exact",
                    "$960B ripple RNG consumption (3 LFSR steps/tick)",
                ],
                "validation": "controlled_minigame_bank14_entry: intro tick 109-363 matches all tracked "
                              "fields exactly after aligning the 3-step RNG prehistory at tick 109; barrel "
                              "coordinates/scroll match through tick 479; residual divergences are the "
                              "unported $76/$81/$86 entity motion/collision subsystem ($65-$75/$77/$78/"
                              "$7F) and one scroll tick near tick 480. controlled_bank14_steering (new "
                              "Phase 48-51 MesenCE capture, 700 ticks with right/left/up/down input "
                              "windows): after RNG alignment, player A2/A3, direction codes $60/$63, "
                              "pending scroll $5B, scroll stream $4E/$4F/$0F, and map/collision response "
                              "match every tick 109-699; only health $9B diverges from tick 634 when the "
                              "capture's partial entity subsystem triggers a +0x20 heal. exits 2/3 commit "
                              "ticks 1016 preserved.",
                "residuals": [
                    "entity/crocodile motion state $86D6/$8990/$89ED/$8BBE only partially modeled (simplified "
                    "integration), so entity-carried barrel hits/bonuses and hidden-secret overlap involving "
                    "entities are not fully validated",
                    "special completion $9692/$9745 animation runs in simplified phase (trigger + state "
                    "machine start wired; final result-1 animation tick sequence not yet cycle-literal)",
                    "$9528 mode-$8A trajectory simplified (core increments/A3 curve modeled)",
                    "capture prehistory RNG 3-step offset at special-entry transition tick",
                ],
            },
            "10": {
                "status": "PARTIAL_INHERITED_V021",
                "implemented": ["v0.21 death/ending state machines + shared F004 retained"],
                "residuals": ["intro/cutscene $8A82-$8D4C and arena entities $8650-$8A7B still not ported "
                              "(remains classified unmodeled subsystem)"],
            },
            "9": {"status": "VALIDATED_ANCHOR_PRESERVED"},
            "13": {"status": "VALIDATED_ANCHOR_PRESERVED"},
        },
        "evidence_refs": [
            "bank11:$8597-$93C3", "bank11:$0517-$0546", "bank14:$8001-$99A5",
            "fixed:$FA45-$FBDB", "fixed:$F9FD-$FA44", "fixed:$D51E-$D7BE",
            "bank10:$A5C2-$A8B9",
        ],
    }
    ir["extensions"]["phase48_51"] = ext

    unresolved = ir.setdefault("unresolved", [])
    ids = {u.get("id") for u in unresolved if isinstance(u, dict)}
    for uid, desc, impact, cls in [
        ("phase48_51.fa45_is_chr_loader",
         "ROM evidence proves $FA45/$FA94 is a bitstream CHR-RAM loader (T11 destinations $0000-$1FFF), "
         "not a nametable compressor; Phase 44-47 wording corrected in v0.22 metadata.",
         "Decoded CHR bytes validated bytewise against captures.", "ACCEPTED_LIMITATION"),
        ("phase48_51.bank14_entity_subsystem",
         "Bank 14 entity/crocodile motion $86D6/$8990/$89ED/$8BBE and $9528 full trajectory are only "
         "partially ported; barrel physics/collision/scroll/intro/secret/heal are literal.",
         "No-input capture matches intro exactly and barrel/scroll through tick 479; entity states remain residual.",
         "ACCEPTED_LIMITATION"),
        ("phase48_51.bank10_intro_cutscene",
         "Bank 10 intro/cutscene $8A82-$8D4C and arena entities remain unported from v0.21.",
         "Normalized ending still exact at tick 1802; unnormalized prestate remains divergent.",
         "ACCEPTED_LIMITATION"),
        ("phase48_51.frame_phase_offset",
         "Bank 11 controlled capture frame counter $48 is one less than the engine tick index (+1 phase "
         "offset inherited from loader sampling); bank 14 frame phase aligns exactly. Mechanics are not "
         "distorted; differential reports raw and aligned comparisons.",
         "Bank11 control capture matches every gameplay field once frame parity is aligned; raw run differs "
         "on parity-dependent target movement/cadence.", "ACCEPTED_LIMITATION"),
        ("phase48_51.oam_dynamic_replay",
         "D521/D51E/D7BF OAM compositor and metasprite descriptors are modeled in the presentation layer; "
         "per-frame OAM for all dynamic mini-game scenes and final F004 pixel-exactness remain partially "
         "validated (quantified comparisons in evidence).",
         "F004/bank snapshots bytewise where modeled; pixel differences quantified.", "ACCEPTED_LIMITATION"),
    ]:
        if uid not in ids:
            unresolved.append({"id": uid, "description": desc, "classification": cls, "impact": impact})

    C.write_json(PKG / "game_ir.json", ir)
    (PKG / "schema").mkdir(parents=True, exist_ok=True)
    shutil.copy2(C.REPO_ROOT / "src/game_ir/schema/game-ir-0.22.schema.json",
                 PKG / "schema/game-ir-0.22.schema.json")
    (PKG / "reconstructed").mkdir(parents=True, exist_ok=True)
    C.write_json(PKG / "reconstructed/fa45.json", {
        "schema": "rom-inspector-phase48-51-fa45/1", "ir_version": "0.22.0", "fa45": ext["fa45"],
        "bank_recipes": C.BANK_RECIPES_V022,
    })
    C.write_json(PKG / "reconstructed/minigames.json", {
        "schema": "rom-inspector-phase48-51-minigames/1", "ir_version": "0.22.0", "minigames": ext["minigames"],
    })
    print("built v0.22.0 IR:", C.sha256_file(PKG / "game_ir.json"))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
