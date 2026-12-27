from __future__ import annotations
from phase10_fixtures import *  # noqa: F401,F403
import hashlib
import json
from pathlib import Path


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_reference_capture_repeatable():
    assert _sha(REFERENCE_DIR / "states.ndjson") == _sha(REPEAT_DIR / "states.ndjson")
    assert _sha(REFERENCE_DIR / "events.ndjson") == _sha(REPEAT_DIR / "events.ndjson")
    manifest = json.loads((REFERENCE_DIR / "reference_manifest.json").read_text(encoding="utf-8"))
    assert manifest["classification"] == "natural_input_no_state_injection"
    assert manifest["schema"] == "rom-inspector-phase10-reference-capture-manifest/1"
    assert manifest["rom"]["sha256"] == "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
    assert len(manifest["artifacts"]) > 500
    # manifest hashes match files
    for name in ("states.ndjson", "events.ndjson", "oam_1590.hex", "ram_1590.bin", "chr_2700.bin"):
        assert name in manifest["artifacts"]
        assert manifest["artifacts"][name]["sha256"] == _sha(REFERENCE_DIR / name)


def test_comparison_results_pass():
    c = json.loads((VERIFY / "comparison_results.json").read_text(encoding="utf-8"))
    assert c["game_ir_version"] == "0.10.0"
    assert c["all_mandatory_checks_match"] is True
    sc = c["state_comparison"]
    assert sc["ticks_compared"] == 2002 and sc["fields_per_tick"] == 106
    assert sc["ram_field_checks"] == 212212 and sc["t13_active_flag_checks"] == 12012
    assert sc["total_checks"] == 224224
    assert sc["mandatory_mismatch_count"] == 0 and sc["match"] is True
    assert len(sc["classified_differences"]) == 8
    ev = c["events_comparison"]
    for k in ("sound_events", "score_events", "t13_pickups", "t02_overlaps", "scene_transitions", "item_use", "music_requests"):
        assert ev[k]["match"] is True, k
    assert ev["t13_pickups"]["records_match"] is True
    assert ev["runtime_unresolved_events"] == []
    assert ev["sound_events"]["reference_count"] == 42
    assert ev["sound_events"]["runtime_by_id"] == {"9": 16, "12": 4, "15": 2, "19": 20}
    oam = c["oam_comparison"]
    assert oam["all_mandatory_sources_match"] is True
    assert oam["present_blocks_checked"] == 86 and oam["absent_checks"] == 276
    g = c["graphics_comparison"]
    assert g["mandatory_match_with_classified_differences"] is True
    assert g["summary"]["chr_comparisons"] == 20
    assert g["summary"]["hud_attr_mismatches"] == 0
    assert c["final_state_match"] is True
    assert c["runtime_determinism"]["all_deterministic"] is True
    ids = {d["id"] for d in c["classified_differences"]}
    assert {"P10-DIFF-01", "P10-DIFF-02", "P10-DIFF-03", "P10-DIFF-12"} <= ids


def test_replay_matches_recorded_comparison_final_hash(replay):
    c = json.loads((VERIFY / "comparison_results.json").read_text(encoding="utf-8"))
    assert replay["engine"].state_hash() == c["final_state"]["runtime_final_state_sha256"]
    assert replay["engine"].state_hash() == "fa37b3171e1bbb43dc8ab1115d11825a930f05fb54cd7b4e8b13c698f0384f37"


def test_semantic_oam_blocks_match_reference_at_checkpoints(replay, ir_doc, resources):
    from game_ir.systems.render import Renderer
    import verify_phase10 as V
    c = json.loads((VERIFY / "comparison_results.json").read_text(encoding="utf-8"))
    renderer = Renderer(ir_doc.data, resources)
    by_tick = {cp["tick"]: cp for cp in c["oam_comparison"]["results"]}
    oam_tick = next(t for t in by_tick if by_tick[t]["scene"] == "room_0e" and t == 1095)  # after handler-3 removal & during T13-60 visibility
    cp = by_tick[oam_tick]
    ref = V.norm_oam(V.oam_from_hex(REFERENCE_DIR / f"oam_{V.FRAME0 + oam_tick:04d}.hex"))
    sem = renderer.build_semantic_oam(replay["snapshots"][oam_tick], events=replay["events"], current_tick=oam_tick)["sources"]
    for sid, recs in sem.items():
        if recs:
            assert V.find_block(ref, V.norm_oam(recs)) is not None, sid
    # handler-3 object (entry 60) was cleared at tick 774 -> absent from source and from reference
    h3 = next(sid for sid in sem if "h3p8" in sid)
    assert sem[h3] == []


def test_wrap_d7dd_and_variant_rules_present_in_results():
    c = json.loads((VERIFY / "comparison_results.json").read_text(encoding="utf-8"))
    # some present source blocks are 2-sprite wrapped D7DD draws (hi==$FF special path) or contain 0x9B chain sprites
    two_sprite_blocks = 0
    chain_blocks = 0
    for cp in c["oam_comparison"]["results"]:
        for sid, s in cp["sources"].items():
            if s["expected"] == "present" and s["count"] == 2:
                two_sprite_blocks += 1
            if s["expected"] == "present" and any(r[1] == 0x9B for r in s["records"]):
                chain_blocks += 1
    assert two_sprite_blocks >= 1 and chain_blocks >= 1
