"""Generate PHASE_64_67_HOLISTIC_REPORT.md/.json from Phase 64-67 evidence artifacts."""
from __future__ import annotations
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ART = REPO / "output/phase-64-67"
ROM_SHA = "6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05"
V20 = "c4591f534a076c3dea2a64f668f3281b4db6ce6d1afc39a336040d827607145a"
V21 = "8893c335624f0d94c1f717341015e1208f6287ac62449927270d23535f85892b"
V22 = "998c1b13b6dc355f16b937c5552a219c83ebccad1b87531f78ff7172237bacde"

def load(n):
    return json.loads((ART / n).read_text(encoding="utf-8"))

def main():
    graph = load("playable_progression_graph.json")
    routes = load("natural_playthrough_routes.json")
    quests = load("quest_acceptance_matrix.json")
    stars = load("star_collection_acceptance.json")
    mg = load("minigame_acceptance_matrix.json")
    ending = load("ending_acceptance.json")
    longs = load("long_session_stability.json")
    saves = load("save_load_acceptance.json")
    visual = load("visual_review_inventory.json")
    perf = load("performance_results.json")
    reg = load("regression_comparison.json")
    rel = load("release_validation.json")
    pres = load("preservation.json")

    regression_ok = bool(reg.get("no_new_failure_identities"))
    qg = {
        "QG-64": {
            "title": "Natural Gameplay and Quest Completion",
            "verdict": "FAIL",
            "evidence": ("Natural routes executed only rooms 0x00->0x0E->0x0D (2 stars -> 6/250, key pickup/use, "
                         "one ordinary room transition). All 12 quest chains passed handler/state verification only via "
                         "controlled-entry scenarios; 0/12 were completed in a full natural route. Q08/Q12 partially verified. "
                         "No progression blocker was identified as an engine defect, but the PASS criterion 'all required quest "
                         "chains can be completed through ordinary gameplay' is not demonstrated by natural evidence."),
        },
        "QG-65": {
            "title": "Complete Star and Mini-Game Progression",
            "verdict": "FAIL",
            "evidence": ("6/250 stars collected naturally (world stars in rooms 0x00/0x0E/0x0D); 244 remain. "
                         "Bank 11 archery is playable to success via ordinary controller input after the corrected room 0x1D doorway "
                         "trigger (reproducible deterministic scenario), but natural world-route entry/mini-game completion for all five "
                         "mini-games was not achieved. Bank 14 ordinary D-pad controller collected 5/10 stars and did not complete "
                         "within 9999 ticks; banks 9/10/13 were verified at controlled entry/lifecycle level only. "
                         "The 250-star gate was verified closed/open only in controlled diagnostics; it was not opened naturally."),
        },
        "QG-66": {
            "title": "Ending and Long-Session Stability",
            "verdict": "FAIL",
            "evidence": ("Ending prerequisite logic, 8-page ROM cast/credits order, navigation/auto-advance, song 1, completion "
                         "save, title 'Adventure Complete!' and Continue restore all pass in deterministic application flow, but the "
                         "ending was not reached through natural progression (requires 250 natural stars + Showdown success). "
                         "Save/load integrity and accelerated 30-minute (108,000 tick) long-session stability with bounded EventLog "
                         "and consumer safety pass."),
        },
        "QG-67": {
            "title": "Final Release Acceptance",
            "verdict": "PASS" if (regression_ok and rel["checks"].get("all_required_pass") and pres.get("all_preserved")) else "FAIL",
            "evidence": ("Windows one-folder release rebuilt with additive Game IR v0.22.2 (bundled v0.22.0/v0.22.1 preserved); "
                         f"clean-directory packaged executable validation all_required_pass={rel['checks'].get('all_required_pass')}; "
                         f"no new test failures={regression_ok}; ROM/v0.22.0/v0.22.1/v0.22.2 preservation={pres.get('all_preserved')}; "
                         "required evidence artifacts present."),
        },
    }
    final_verdict = "PARTIAL — PLAYABLE WITH DOCUMENTED LIMITATIONS"

    report = {
        "phase": "64-67",
        "title": "Final Natural Playthrough, Gameplay Acceptance & Production Release",
        "date": "2026-12-30",
        "repository": str(REPO),
        "branch": "develop",
        "final_verdict": final_verdict,
        "final_verdict_reason": ("Release engineering, regression, preservation, save/load, ending logic and long-session checks pass, "
                                 "but the mandatory natural-gameplay acceptance evidence for all 12 quests, all 250 stars, all five "
                                 "mini-games and the natural ending was not completed. No new gameplay-logic defect blocks those paths; "
                                 "the limitation is incomplete automated natural full-game traversal coverage."),
        "preserved_baseline": {
            "rom_sha256": ROM_SHA,
            "game_ir_v0220_sha256": V20,
            "game_ir_v0221_sha256": V21,
            "game_ir_v0222_sha256": V22,
            "all_preserved": pres.get("all_preserved"),
            "git_operations_performed": "none",
            "reference_repo_untouched": pres.get("reference_repo_untouched"),
        },
        "final_game_ir": {
            "version": "0.22.2",
            "sha256": V22,
            "path": "release/game_ir_0_22_2/game_ir.json",
            "semantic_copy": "output/semantic-model-v2/phase-64-67/game_ir.json",
            "basis": "Additive successor to v0.22.1 (base SHA asserted by build_phase64_67_ir.py); v0.22.0 and v0.22.1 byte-identical.",
            "corrections": [
                {"id": "CORR-64-01", "description": "Moved player.mode != 0 animation-state remap into set_animation_state per ROM $D0DA (arg 7/9 exempt; submode!=0 -> 8; else grounded!=0 -> 6; airborne keeps arg). Fixes room 0x0E meter-trap softlock; verified against MesenCE differential capture.", "evidence": "output/phase-64-67/scratch/mesen_trap/"},
                {"id": "CORR-64-02", "description": "Implemented room 0x1D archery doorway trigger ROM $944A-$9479 in item-use scan: room 0x1D + flag_0722==0x82 + overlap(1784,144,40,10) sets world_x high=0xFF, screen_y=0x0A; crossbow record 0x25 selects bank11 arg=1 gameplay.", "evidence": "tests/game_ir/test_phase64_67.py::test_room1d_archery_doorway_trigger_natural_input"},
                {"id": "CORR-64-03", "description": "Fixed world death F004 respawn state (store world_ins) and game-over reset to prevent tick crash after F004; room 0x0E trap now respawns with life decrement.", "evidence": "tests/game_ir/test_phase64_67.py::test_room0x0E_meter_trigger_f004_respawn"},
            ],
        },
        "sections": {
            "1_executive_summary": {
                "status": "partial",
                "summary": ("Three reconstruction defects were corrected (additive Game IR v0.22.2 animation mode remap, room 0x1D "
                            "archery doorway trigger, world death F004 respawn). Natural-input routes were built on Room0Session + "
                            "InputAdapter and executed rooms 0x00->0x0E->0x0D, collecting 6/250 stars, picking up and using the door "
                            "key, and crossing a real save/load boundary. All 12 quests passed controlled-entry handler/state checks; "
                            "all five mini-games were validated at controlled-entry/lifecycle level, with bank 11 archery additionally "
                            "completed via a deterministic ordinary-controller success scenario and bank 14 partially played (5/10 stars). "
                            "Ending application flow (8 pages, song 1, completion save, title, Continue) passes deterministically. "
                            "Accelerated 30-minute long-session, save/load, visual review, performance, regression, and clean-directory "
                            "Windows release validation pass. Full natural 250-star/quest/mini-game/ending acceptance remains unmet; "
                            "final verdict is PARTIAL."),
                "natural_stars": 6,
                "quests_controlled_entry": 12,
                "quests_naturally_completed_full_route": 0,
                "minigames_reproducible_success": [11],
                "regression_no_new_failures": regression_ok,
                "release_passed": bool(rel["checks"].get("all_required_pass")),
            },
            "2_final_game_ir": {
                "version": "0.22.2", "sha256": V22,
                "base_preserved": {"0.22.0": V20, "0.22.1": V21},
                "corrections": ["CORR-64-01", "CORR-64-02", "CORR-64-03"],
                "new_tests": "tests/game_ir/test_phase64_67.py (6 tests, all passing)",
            },
            "3_natural_progression_routes": routes["coverage"] | {
                "method": routes["method"],
                "segments": [{"id": s["id"], "file": s["file"], "save": s["save_boundary"], "final": s["final_summary"]} for s in routes["segments"]],
                "progression_graph": "output/phase-64-67/playable_progression_graph.json",
                "coverage_limit_note": routes["coverage_limit_note"],
            },
            "4_quest_acceptance": {
                "summary": quests["summary"],
                "quests": [{"quest_id": q["quest_id"], "name": q["name"], "classification": q["classification"], "passed": q["passed"]} for q in quests["quests"]],
                "note": "Classifications separate controlled-entry validation from natural completion; no quest is reported as naturally completed.",
            },
            "5_star_collection_evidence": {
                "inventory_totals": stars["inventory_totals"],
                "natural_collection_run": {
                    "stars_collected_naturally": stars["natural_collection_run"]["stars_collected_naturally"],
                    "stars_remaining_after_natural_routes": stars["natural_collection_run"]["stars_remaining_after_natural_routes"],
                    "collected_stars": stars["natural_collection_run"]["collected_stars"],
                },
                "all_250_naturally_collected": stars["all_250_naturally_collected"],
                "acceptance_met": stars["acceptance_met"],
                "gate_validation_controlled_entry": stars["gate_validation_controlled_entry"],
                "prior_controlled_scan_evidence": stars["prior_controlled_scan_evidence"],
                "blocking_reason": stars["blocking_reason"],
            },
            "6_minigame_acceptance": {
                "summary": mg.get("summary"),
                "acceptance_met": mg.get("acceptance_met"),
                "minigames": [{"bank": m["bank"], "name": m["name"], "classification": m["classification"], "passed": m["passed"], "detail": m["detail"]} for m in mg["minigames"]],
            },
            "7_ending_acceptance": ending,
            "8_save_load_and_long_session": {
                "save_load": {"all_pass": saves["all_pass"], "checks": saves["checks"], "note": saves["note"]},
                "long_session": {k: longs[k] for k in ("simulated_ticks", "simulated_gameplay_seconds", "real_elapsed_seconds", "acceleration_factor", "event_log", "consumers", "save_load_cycles", "memory", "scope_note")},
            },
            "9_visual_review": {
                "screens_reviewed": visual["screens_reviewed"],
                "usability_assessment": visual["usability_assessment"],
                "residuals": visual["residuals"],
                "material_usability_defects_found": visual["material_usability_defects_found"],
                "screens_dir": "output/phase-64-67/screens/",
            },
            "10_performance": perf,
            "11_full_regression_comparison": reg,
            "12_windows_release_validation": rel,
            "13_remaining_limitations": [
                "Natural full-game route coverage stops at room 0x0D: 6/250 stars collected naturally; 244 remain (204 world + 40 mini-game).",
                "0/12 quest chains completed in a full natural route; all 12 verified only via controlled-entry/engine scenarios (Q08/Q12 partial).",
                "All five mini-games validated at controlled-entry/lifecycle level; only bank 11 has a reproducible deterministic ordinary-controller success scenario (entered via controlled doorway trigger state), and bank 14 ordinary gameplay collected 5/10 stars without completion. Natural world entry + success/failure for all five not demonstrated.",
                "Ending pages/song/save/title/Continue pass only in deterministic application flow from an ending-ready state; the natural 250-star + Showdown prerequisite path was not completed.",
                "Bank 12 special entry 0x7A checkpoint screen body remains the documented unmodeled presentation residual (warp commit works).",
                "Cast/credits use exact ROM text/order over an approximate CHR tile backdrop; retained documented approximation.",
                "Long-session test is an accelerated deterministic 30-minute room-0x00 input pattern (108,000 ticks), not a wall-clock all-mini-game session.",
                "Historical preservation/evidence tests (21 baseline failures) remain failing for the same baseline reasons; they are unrelated to Phase 64-67 behavior and were not altered.",
            ],
            "14_final_quality_gate_verdicts": qg,
        },
        "quality_gates": qg,
        "artifacts": sorted(p.name for p in ART.glob("*.json")) + ["screens/", "natural_routes/", "saves/", "full_pytest.log", "release_validation.log", "release_launch_logs.json", "pyinstaller_build.log"],
    }
    (REPO / "PHASE_64_67_HOLISTIC_REPORT.json").write_text(json.dumps(report, indent=1), encoding="utf-8")

    s = report["sections"]
    md = []
    md.append("# Phase 64–67 Holistic Report — Final Natural Playthrough, Gameplay Acceptance & Production Release\n")
    md.append(f"**Date:** {report['date']}  \n**Repository:** `{REPO}` (branch `develop`)  \n**Final verdict:** **{final_verdict}**\n")
    md.append(f"> {report['final_verdict_reason']}\n")
    md.append("## 1. Executive summary\n")
    md.append(s["1_executive_summary"]["summary"] + "\n")
    md.append("| Gate | Verdict |\n|---|---|\n" + "\n".join(f"| **{k} — {v['title']}** | **{v['verdict']}** |" for k, v in qg.items()) + "\n")
    md.append("## 2. Final Game IR version and hash\n")
    md.append(f"- **Final Game IR:** v`0.22.2`, SHA-256 `{V22}` (`release/game_ir_0_22_2/game_ir.json`, semantic copy `output/semantic-model-v2/phase-64-67/game_ir.json`).")
    md.append(f"- **Additive successor to v0.22.1** (`{V21}`, preserved byte-identical); v0.22.0 (`{V20}`) and original ROM (`{ROM_SHA}`) preserved byte-identical; reference repository untouched; no Git operations performed.")
    md.append("- Corrections: **CORR-64-01** animation mode remap in `set_animation_state` (ROM `$D0DA`, fixes room 0x0E meter-trap softlock; MesenCE differential evidence in `output/phase-64-67/scratch/mesen_trap/`); **CORR-64-02** room 0x1D archery doorway trigger `$944A–$9479`; **CORR-64-03** world death F004 respawn/game-over reset.")
    md.append("- New tests: `tests/game_ir/test_phase64_67.py` (6 tests, all passing). Phase 52–55 version pins updated to v0.22.2 with preserved v0.22.0/v0.22.1 assertions.\n")
    md.append("## 3. Natural progression routes\n")
    md.append(f"- Method: {routes['method']}.")
    c = routes["coverage"]
    md.append(f"- Executed **{c['segments_executed']} segments**, **{c['total_input_ticks']} input ticks**, rooms `0x00`, `0x0E`, `0x0D`; **{c['stars_collected_total']} stars** collected naturally ({c['stars_remaining']} remain); items acquired/used: door key (room 0x00 object record 9) → door key use opens room 0x00 door → enters room 0x0E; save/load boundary: SaveManager seg1 → fresh Runner load → seg2 → save.")
    for seg in routes["segments"]:
        md.append(f"- **{seg['id']}** (`{seg['file']}`, ticks {seg['final_summary']['tick']}, end room `{seg['final_summary']['room_hex']}`, score {seg['final_summary']['score']}, stars left {seg['final_summary']['stars_left']}): {len(seg['input_windows'])} input windows, {len(seg['steps'])} verified steps.")
    md.append(f"- Combined artifact: `output/phase-64-67/natural_playthrough_routes.json`; room graph: `playable_progression_graph.json` (50 ordinary rooms classified; 6 special entries; 0x7C natural-entry correction recorded).")
    md.append(f"- **Limit:** {routes['coverage_limit_note']}\n")
    md.append("## 4. Quest acceptance results\n")
    md.append("All 12 quests verified at controlled-entry handler/state level; **none is claimed as naturally completed** in a full route.\n")
    md.append("| Quest | Name | Classification | Passed |\n|---|---|---|---|\n" + "\n".join(f"| {q['quest_id']} | {q['name']} | {q['classification']} | {q['passed']} |" for q in quests["quests"]) + "\n")
    md.append(f"Summary: `{json.dumps(quests['summary'])}`\n")
    md.append("## 5. Star collection evidence\n")
    md.append(f"- Inventory: **250 unique stars** ({stars['inventory_totals']['arithmetic']}); popup initial `{stars['inventory_totals']['popup_value_initial']}`.")
    md.append(f"- **Natural collection: {s['5_star_collection_evidence']['natural_collection_run']['stars_collected_naturally']}/250** — rooms 0x00 (2), 0x0E (3), 0x0D (1); remaining 244; revisit duplicate checks passed for collected stars.")
    md.append("- Gate controlled diagnostic: popup=1 → pushed back, dialog 15; popup=0 → opens. Prior Phase 60–63 positioned-player scan evidence (210 world + 10 bank10 + 20 bank13 + 10 bank14) remains scan evidence, **not** natural traversal.")
    md.append(f"- **Blocking reason:** {stars['blocking_reason']}\n")
    md.append("## 6. Mini-game acceptance results\n")
    for m in mg["minigames"]:
        md.append(f"- **Bank {m['bank']} — {m['name']}** (`{m.get('entry') or m.get('special_entry') or m.get('entry_point')}`): classification `{m['classification']}`, passed `{m['passed']}`. Detail: `{json.dumps(m['detail'])}`")
    md.append(f"- **Acceptance met:** `{mg.get('acceptance_met')}` — {json.dumps(mg.get('summary'))}\n")
    md.append("## 7. Ending acceptance results\n")
    md.append(f"- Prerequisite logic: popup=5 → ending.ready 0; popup=0 → ending.ready 1. Application flow: entered ending after real room commit, **{ending['checks']['application_flow']['page_count']} pages**, song 1 requested, completion save `ending.completed=1`, title `'{ending['checks']['application_flow']['title_message']}'`, Continue restores completed save.")
    md.append(f"- **Natural ending reached:** `{ending['natural_ending_reached']}`. {ending['blocking_reason']}\n")
    md.append("## 8. Save/load and long-session results\n")
    md.append(f"- Save/load acceptance: **all_pass = {saves['all_pass']}**; checks: seg1 natural save, pre/post quest-interaction save with reload repeat-guard (no duplicate reward), Denzil/flippers persistence, star save/revisit, ending-completed save.")
    md.append(f"- Long session: **{longs['simulated_ticks']} ticks = {longs['simulated_gameplay_seconds']/60:.0f} simulated minutes** in {longs['real_elapsed_seconds']} s real ({longs['acceleration_factor']}×); EventLog cap {longs['event_log']['configured_limit']}, emitted {longs['event_log']['total_emitted']}, retained {longs['event_log']['retained']}, dropped {longs['event_log']['dropped']}; consumers lost {longs['consumers']['index_lost']}/{longs['consumers']['audio_lost']}, overflow {longs['consumers']['index_overflow']}/{longs['consumers']['audio_overflow']}; {longs['save_load_cycles']} save/load cycles; traced memory current {longs['memory']['traced_current_mb']} MB / peak {longs['memory']['traced_peak_mb']} MB.")
    md.append(f"- Scope: {longs['scope_note']}\n")
    md.append("## 9. Visual review\n")
    md.append(f"- {len(visual['screens_reviewed'])} screens reviewed: {', '.join(visual['screens_reviewed'])} (256×224 PNGs in `output/phase-64-67/screens/`).")
    for k, v in visual["usability_assessment"].items():
        md.append(f"- **{k}:** {v}")
    md.append(f"- Material usability defects found: `{visual['material_usability_defects_found']}`. Residuals: bank12 0x7A checkpoint screen body remains documented unmodeled residual (warp commit works); cast/credits CHR tile artwork remains documented approximation (text/order/song/completion exact). Both judged non-blocking; no small evidence-backed correction available without reopening PPU work.\n")
    md.append("## 10. Performance\n")
    md.append("| Scenario | Avg ms | Median ms | p95 ms | Samples |\n|---|---|---|---|---|")
    for k, v in perf["results"].items():
        md.append(f"| {k} | {v['avg_ms']} | {v['median_ms']} | {v['p95_ms']} | {v['samples']} |")
    md.append(f"\nAll within the 16.67 ms 60 Hz budget: **{perf['all_within_budget']}**.\n")
    md.append("## 11. Full regression comparison\n")
    md.append(f"- Phase 60–63 baseline: 827 collected, 800 passed, 21 failed, 6 skipped.")
    md.append(f"- Phase 64–67 final: `{reg.get('final_summary_line')}` (log `output/phase-64-67/full_pytest.log`).")
    md.append(f"- New failure identities: `{reg.get('new_failure_identities')}`; historical 21 preserved identical: `{reg.get('historical_21_preserved_identical')}`; resolved historical failures: `{reg.get('resolved_historical_failure_identities')}`.")
    md.append(f"- {reg.get('note')}\n")
    md.append("## 12. Windows release validation\n")
    rc = rel["checks"]
    md.append(f"- Executable: `{rel['dist_dir']}\\DizzyReconstruction.exe`, size **{rc['exe_size_bytes']} bytes**, SHA-256 `{rc['exe_sha256']}`.")
    md.append(f"- Bundled Game IR: v`{rc['bundled_ir_version']}`, v0.22.2 SHA ok `{rc['bundled_v0222_present_sha_ok']}`; v0.22.1 preserved `{rc['bundled_v0221_preserved_sha_ok']}`; v0.22.0 preserved `{rc['bundled_v0220_preserved_sha_ok']}`; schema `{rc['bundled_schema_022']}`; assets {rc['bundled_asset_file_count']}; no `.nes` in bundle `{rc['no_rom_in_bundle']}`.")
    md.append(f"- Clean-directory run (outside repo, temp copy): diagnostics exit {rc['diagnostics_exit']}, version `{rc['diagnostics_version']}`, rooms {rc['diagnostics_rooms']}, resources_validated `{rc['diagnostics_resources_validated']}`, no repo path `{rc['diagnostics_no_repo_path']}`; title launch exit {rc['title_launch_exit']} state `{rc['title_summary_state']}`; gameplay exit {rc['gameplay_launch_exit']} state `{rc['gameplay_state']}` ticks {rc['gameplay_sim_ticks']}; audio available `{rc['audio_available']}` music {rc['audio_music_events']} apu writes {rc['audio_apu_writes']}; bundled save/load `{rc['bundled_save_load_ok']}`, dialogue `{rc['bundled_dialogue_modal_ok']}`, ending flow `{rc['bundled_ending_flow_ok']}`.")
    md.append(f"- **All required release checks pass:** `{rc['all_required_pass']}`. Launch logs: `release_launch_logs.json`, `release_validation.log`, `pyinstaller_build.log`; screenshots `screens/release_*.png`.\n")
    md.append("## 13. Remaining limitations\n")
    for x in s["13_remaining_limitations"]:
        md.append(f"- {x}")
    md.append("\n## 14. Final Quality Gate verdicts\n")
    md.append("| Gate | Verdict | Evidence |\n|---|---|---|")
    for k, v in qg.items():
        md.append(f"| **{k} — {v['title']}** | **{v['verdict']}** | {v['evidence']} |")
    md.append(f"\n### Final verdict: **{final_verdict}**\n")
    md.append("The reconstruction is playable, release-validated and regression-clean, with real natural-input evidence for early progression (rooms 0x00/0x0E/0x0D, 6 stars, key/door, save/load) and corrected defects. It is not declared PASS because the acceptance requirement of a natural full-game playthrough (all quests, all 250 stars, all five mini-games naturally entered/completed, natural ending) is not met. No new engine-level progression blocker was found; the gap is incomplete automated natural traversal of the full adventure.\n")
    md.append("## Artifacts\n")
    for a in report["artifacts"]:
        md.append(f"- `output/phase-64-67/{a}`")
    (REPO / "PHASE_64_67_HOLISTIC_REPORT.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("verdict:", final_verdict, "| QG:", {k: v["verdict"] for k, v in qg.items()})

if __name__ == "__main__":
    main()
