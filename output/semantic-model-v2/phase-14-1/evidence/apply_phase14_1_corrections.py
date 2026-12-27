"""Phase 14.1 Stage D documentation/metadata corrections (reproducible).

Applies only the approved documentation/metadata corrections established by the
Phase 14.1 audit:

  * game_package/metadata/unresolved_registry.json  (descriptions/classifications/impacts)
  * quality-gates/quality_gates.json and QG-16/17/18/22.json (wording/evidence precision)
  * game_package/metadata/package_manifest.json     (derived hashes for changed metadata)

The Game IR, schema, loader, runtime, extracted package content and historical
tests are NOT touched.

Run from repository root after the report edits (report handled separately):
    python output/semantic-model-v2/phase-14-1/evidence/apply_phase14_1_corrections.py
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
P14 = ROOT / "output/semantic-model-v2/phase-14"

# ---------------------------------------------------------------------------
# Corrected unresolved-registry entries (package metadata). Only entries with
# demonstrable stale wording / contradictions / ambiguous design-U references
# are changed; all other entries are preserved verbatim from the Game IR copy.
# ---------------------------------------------------------------------------
CORRECTIONS: dict[str, dict[str, str]] = {
    "U01": {
        "classification": "STATIC_ONLY",
        "description": (
            "player.mode ($AA) != 0 axis and mode-gated input are modelled in v0.13 via "
            "death_respawn_tick ($8130/$D0C8/$8162) and $85D2 gating. The immediate transition "
            "to mode=1 (meter=$5F, timer=$64, display stepping) and the resulting mode-1 behaviour "
            "are capture-verified on D1 frames 4398-4400 (anim_state=5: world_x 555, "
            "screen_y 108->109->110). Full death animation progression (anim states 6->7/8->9 "
            "driving mode 1..$7F), $8162 respawn and game-over detection are implemented from "
            "static decode but not exercised by D1-D3 (U31, U48); game-over title/menu/new-game "
            "transition is out of scope (U58)."
        ),
        "impact": (
            "Mode axis, input gating and immediate transition are implemented and capture-verified "
            "(D1 4398-4400); progression/respawn remain STATIC_ONLY pending a death capture; no "
            "unresolved_behavior early return on mode!=0 in v0.13."
        ),
    },
    "U02": {
        "classification": "OUT_OF_SCOPE",
        "description": (
            "player.submode ($AE) == 2 auto-movement branch and its jump logic are not reconstructed; "
            "player_update emits unresolved_behavior (code 4) and forces tmp.a=0 when submode != 0. "
            "The unexercised $B9FA active path can set $AE=2 (U46); D1-D3 never enter it."
        ),
        "impact": "Submode stays 0 in D1-D3; non-zero emits unresolved_behavior.",
    },
    "U03": {
        "classification": "OUT_OF_SCOPE",
        "description": (
            "Phase 12 corrected $03C9 from the misidentified 'column-stream/auto-move block flag' "
            "to script.lift.overlap ($9DDC-$9FED vertical-lift $F81A overlap, which also gates the "
            "$874F ambient-decor RNG); the lift state machine including auto-move modes $02/$FE and "
            "the $03CB inverted-control branch (player.control_invert, horizontal_move $86BF-$86C8) "
            "are modelled in v0.13. The remaining unmodelled auto-movement branch is the player "
            "submode $AE==2 path (U02), which emits unresolved_behavior."
        ),
        "impact": (
            "No unmodelled $03C9 or $03CB branch remains; the $AE==2 auto-movement branch is tracked "
            "in U02 and is never entered in D1-D3."
        ),
    },
    "U05": {
        "classification": "ACCEPTED_LIMITATION",
        "description": (
            "APU waveform/sample synthesis is not reconstructed (same limitation as U18/U25); v0.13 "
            "models the bank-8 APU driver, channel state and register-write/event streams "
            "deterministically. SFX 9/12/15/19 and Songs 8/11 are exact at the register/event level "
            "since v0.11; Phase 14 adds SFX 3/6/8/14/16/18 and song-request events with the "
            "classified timing residuals in verification/differential_d*.json."
        ),
        "impact": (
            "Register-write streams, channel state, envelopes, arpeggio, vibrato, SFX override/restore "
            "and event timing are exact; audible waveform rendering is not claimed."
        ),
    },
    "U14": {
        "classification": "ACCEPTED_LIMITATION",
        "description": (
            "Original C500 column streaming progresses scroll map_col unevenly across the first "
            "ticks of each blocking load (e.g., frames 1572-1574: 20, 22, 25, 26) with CPU/PPU "
            "cycle-dependent pacing; the IR computes the exact initial/final scroll state (frame "
            "1572 header fields, frame 1575 final state) but holds the pre-stream initial map_col "
            "during loading."
        ),
        "impact": (
            "Only transient scroll.map_col during the first 2-3 ticks of each blocking load / "
            "exit-resume differs (23 frames in D1/D2, 29 in D3; classified TIMING_DIFFERENCE); all "
            "gameplay state and final scroll/camera state match every tick."
        ),
    },
    "U18": {
        "classification": "ACCEPTED_LIMITATION",
        "description": (
            "APU waveform/sample synthesis is not reconstructed (same limitation as U05/U25); v0.13 "
            "models the bank-8 APU driver, channel state and register-write/event streams "
            "deterministically. SFX 9/12/15/19 and Songs 8/11 are exact at the register/event level "
            "since v0.11; Phase 14 adds SFX 3/6/8/14/16/18 and song-request events with the "
            "classified timing residuals in verification/differential_d*.json."
        ),
        "impact": (
            "Register-write streams, channel state, envelopes, arpeggio, vibrato, SFX override/restore "
            "and event timing are exact; audible waveform rendering is not claimed."
        ),
    },
    "U21": {
        "classification": "STATIC_ONLY",
        "description": (
            "T13 item-use dispatch IS implemented in v0.13: bank0 $8BC0 generic dispatch reads T13 "
            "record byte 6 ($F599 stride 10) and indexes the 32-entry jump table $8C3D-$8C7C; "
            "resources.item_use_handler_table maps all 64 records to handler indices 0-31 and "
            "resources.item_use_handlers holds 32 descriptors (30 decoded, 2 stub: 0 noop, 4 "
            "dispatch-guard no-op); indices 32-39 are out-of-table and unused. Runtime dispatch is "
            "exercised in D1/D2/D3 for handler 1 (record 9 door key, D1/D2/D3 tick 576), handler 4 "
            "(record 7 rope no-op, D3 tick 4045) and handler 31 (record 2 wrench, D3 tick 5264); the "
            "remaining 29 descriptors are static-only (U51) and no capture dispatches handler 0."
        ),
        "impact": (
            "Dispatch, common effects (SFX 12, timers/F2, display slot, record->handler selection) "
            "and handlers 1/4/31 are capture-consistent with zero mandatory mismatches; other "
            "handlers remain STATIC_ONLY; 8 out-of-table indices (32-39) are not dispatch targets."
        ),
    },
    "U22": {
        "classification": "ACCEPTED_LIMITATION",
        "description": (
            "T02 handler-3 toggle table: Phase 10/14 extract only params 0..11 (36 bytes, bank1 "
            "$8C18-$8C3B) of the bank-1 handler-3 table; params 12..38 used by other rooms (T02 "
            "script-table entries for rooms 0x01, 0x03, 0x04, 0x05, 0x07, 0x12, 0x13, 0x17, 0x19, "
            "0x1A, 0x1B, 0x1C, 0x1E, 0x21, 0x22, 0x23, 0x29, 0x2B, 0x2C, 0x30) are not extracted or "
            "validated. ROM inspection shows the same bank-1 table continues at $8C3C-$8C8C with 27 "
            "further 3-byte [x_lo,x_hi,y] records (handler-3 params 12..38; 39 records total), "
            "immediately followed by the handler-5 table at $8C8D. The earlier statement that "
            "params >= 12 read into the bank-0 $8C3D T13 item-use jump table is a bank/address "
            "conflation and is incorrect. Modelled rooms use handler-3 params 0, 6, 7, 8, 9, 10, 11 "
            "only."
        ),
        "impact": (
            "None for modelled rooms (all handler-3 params <= 11); non-target-room handler-3 setup "
            "for params 12..38 is not extracted. The T13 $8C3D dispatch is a separate bank-0 "
            "structure (U21); the v0.13 table asset note still repeats the old bank-conflation "
            "explanation (IR/package assets unchanged in Phase 14.1)."
        ),
    },
    "U29": {
        "classification": "NOT_REACHED",
        "description": (
            "Room 0x0E T13 records 26 (x2372,y104) and 52 (x2380,y240) and Room 0x0D T13 records "
            "18/51 remain unobserved beyond gaps in the explored natural input budget; Room 0x0E "
            "T02 handler-0 param 28 (x2018) is active (oscillating; mapped state $04EB/$04EC matches "
            "capture) but no player interaction/trigger was observed."
        ),
        "impact": (
            "Generic T02/T13 implementation covers their static structure; pickup/interaction "
            "remains NOT_REACHED, not claimed."
        ),
    },
    "U31": {
        "classification": "STATIC_ONLY",
        "description": (
            "Player death/respawn path, separated by component: (1) mode axis and input gating are "
            "modelled via death_respawn_tick ($8130) and $85D2 gating; (2) the immediate transition "
            "into mode=1 (meter=$5F, timer=$64, display stepping) is modelled via meter_add/$F328 "
            "and capture-verified on D1 frames 4398-4400; (3) full death animation progression "
            "(mode 1..$7F incrementing while anim_state is 7 or 9; animation states 6->7 / 8->9 from "
            "the animation scripts) is implemented from static decode but not capture-exercised; "
            "(4) $8162 respawn (checkpoint restore, DEC $94, $80F8 reset_vars, room_entry_init, "
            "song request, same-room reload) is implemented from static decode but not "
            "capture-exercised; when $94 underflows to $FF the runtime emits game.over only and "
            "does not wire game-over -> title/menu -> new-game reset (U58); (5) reset-profile "
            "semantics are encoded separately (U42, QG-18); (6) D1-D3 capture coverage is limited "
            "to the three mode=1 frames 4398-4400 and room_change in D3."
        ),
        "impact": (
            "Progression/respawn/game-over path remains STATIC_ONLY pending a death capture; the "
            "mode=1 transition is capture-verified; game-over/title/menu rendering is out of scope "
            "(U58)."
        ),
    },
    "U32": {
        "classification": "OUT_OF_SCOPE",
        "description": (
            "T02 handlers 1, 4, 7, 11 and 13 in non-target rooms remain unmodelled/out of scope; "
            "Room 0x0D handler-6 drawing tiles are presentation-only (movement/meter/cursor "
            "accounting modelled, tiles not rendered). Phase 14 models T02 handlers 0, 2, 3, 5, 6, "
            "8, 9, 10 and 12 in the modelled rooms (including h5/h9/h10/h12 in rooms "
            "0x11/0x2D/0x2E/0x2F); the T13 item-use jump table $8C3D/$8BC0 IS modelled (U21), not "
            "unmodelled."
        ),
        "impact": (
            "None for modelled rooms/entries; handler-6 movement/meter semantics and cursor "
            "accounted; T13 dispatch covered by U21."
        ),
    },
    "U33": {
        "classification": "OUT_OF_SCOPE",
        "description": (
            "Room 0x0F bottom exit records: $C76C threshold 500 -> room 0x13 (decimal 19), $C76F "
            "threshold 65535 -> room 0x11 (decimal 17). Room 0x11 IS reconstructed as scene room_11 "
            "(room_id 17) and the $C76F exit was naturally exercised in D1 at frame 4126 "
            "(0x0F->0x11, 13-tick load, zero mandatory mismatches); room 0x13 (decimal 19) is NOT "
            "reconstructed and the $C76C exit remains unmodeled (runtime raises if triggered; "
            "Phase 12 naturally observed commit frame 2421 in probe_room15_left_exit). Natural "
            "reachability of both targets was observed in Phase 12 and recorded in "
            "phase-12/evidence/world_graph.json; the v0.13 IR exit record and package "
            "world/exits.json still carry the Phase 12 annotations modeled=false/target_scene=null "
            "and 'target Room 0x11 not reconstructed' (unchanged in Phase 14.1)."
        ),
        "impact": (
            "Room 0x13 target remains OUT_OF_SCOPE; the room 0x11 exit is functionally exercised in "
            "D1 via runtime target-room resolution by room_id even though the exit-record "
            "annotation remains stale; no capture claim is made for the Room 0x13 target beyond "
            "the Phase 12 probe observation."
        ),
    },
    "U34": {
        "classification": "UNKNOWN",
        "description": (
            "Room 0x0F special secret: the $99FD trigger branch (gate world_x_hi < 3, $0724==0, "
            "anim_state $10, queue.b3 != $24, buggy F84C box (464, queue.b3) half (20,10) -> "
            "request anim state $11 and increment anim_index) is modelled; the $910E pickup/prize "
            "state machine (sets $0724, queues item, awards score) is not implemented, and a "
            "natural pickup has not been observed."
        ),
        "impact": "Secret pickup effects beyond the modelled trigger path are not claimed.",
    },
    "U38": {
        "classification": "OUT_OF_SCOPE",
        "description": (
            "T02 handlers 1, 4, 7, 11 and 13 (and h4 init $942F) in non-target rooms remain out of "
            "scope/unmodelled. Reconstructed T02 handlers in the 8 modelled rooms: h0, h2, h3, h5, "
            "h6, h8, h9, h10, h12 (h5/h9/h10/h12 in rooms 0x11/0x2D/0x2E/0x2F; h6 in 0x0D/0x11; "
            "h0/h2/h3/h8 across target rooms). Runtime capture exercise in D1-D3: h0/h2/h3/h6/h8/"
            "h9/h5/h10 are processed in visited rooms with mapped state or trigger effects matching "
            "capture; h12 is evaluated in rooms 0x2D/0x2E during D3 with no pickup overlap "
            "triggered; h1/h4/h7/h11/h13 are unmodelled."
        ),
        "impact": (
            "None for modelled rooms; remaining out-of-scope handlers are confined to non-target "
            "rooms. See the Phase 14.1 T02 handler coverage matrix in "
            "output/semantic-model-v2/phase-14-1/PHASE14_1_AUDIT_REPORT.md."
        ),
    },
    "U41": {
        "classification": "PRESENTATION_DIFFERENCE",
        "description": (
            "OAM cursor accounting is implemented for $B43F/$D63F/$B252/$B129/$B9FA/$BAFC/$95DA/"
            "$99A2/$9D1B/$FC11 and the thrown-item display slot; residual oam.cursor differences "
            "are confined to three classified presentation/timing sources: blocking-load/"
            "exit-resume frames, frames inside the capture's $0590 cooldown window (unmodeled "
            "$CFC6 write; D3 6660-6811 and 6908-7074), and D1/D3 frame 3775 (one room 0x0F draw "
            "edge). No gameplay/RNG field mismatches."
        ),
        "impact": (
            "Cursor-coupled RNG ($BEFC) reconciled on D1 frames 3998-4000/4362-4364; OAM cursor "
            "residuals are presentation-only (QG-14 PARTIAL)."
        ),
    },
    "U42": {
        "classification": "STATIC_ONLY",
        "description": (
            "Death/reset persistence of elevator flags $0738-$073B is statically resolved: P1 cold "
            "reset and P2 soft reset clear the flags; P3 death/respawn, P4 game over -> title/new "
            "game and P5 room change preserve them. Runtime validation is separate: P5 room_change "
            "is runtime-verified in D3 (frames 5724/7015/7299); P1/P2/P3/P4 are runtime_verified="
            "false because no capture exercises reset/death/game-over. Static semantic certainty "
            "does not imply runtime verification (QG-18 PARTIAL)."
        ),
        "impact": (
            "reset_profiles encode the full P1-P5 clear/preserve matrix; missing runtime profile "
            "coverage is tracked by U31/U48 and QG-18."
        ),
    },
    "U43": {
        "classification": "UNRESOLVED",
        "description": (
            "Cymbals conflict: T13 record 58 is placed in room 0x2D by ROM; handler 24's room "
            "branch requires room 0x06; the guide claims the under-bridge area. The ROM placement "
            "and handler guard facts are statically decoded but the conflict is not resolved "
            "(duplicate summary in U53)."
        ),
        "impact": (
            "Record 58 preserved as static world object in room 0x2D; handler 24 is a statically "
            "decoded descriptive cymbals_handler descriptor with no room item-use rule and no "
            "capture dispatch."
        ),
    },
    "U44": {
        "classification": "ACCEPTED_LIMITATION",
        "description": (
            "Room 0x2D/0x2E/0x2F exits and lifts beyond the naturally captured route are statically "
            "modeled but only partially runtime-observed."
        ),
        "impact": (
            "See game_package/world/exits.json and output/semantic-model-v2/phase-12/evidence/"
            "world_graph.json for the observed subset."
        ),
    },
    "U45": {
        "description": (
            "$B43F active branches in room 0x2E ($9D>=5): stages/RNG/cursor/egg/hit path modelled "
            "from the Stage A ledger; active branches not exercised by D1-D3."
        ),
        "impact": (
            "Model complete from ledger; tables/config covered only by descriptor/table tests in "
            "Phase 14; D4 natural capture required for runtime claim (design §16 U1)."
        ),
    },
    "U46": {
        "impact": "No gameplay divergence in D1-D3; gate early-returns in all captures (design §16 U3/U4).",
    },
    "U47": {
        "impact": (
            "Static/config representation only; room 0x2F is not visited by D1-D3 and no synthetic "
            "test exercises the active path (design §16 U4)."
        ),
    },
    "U48": {
        "description": (
            "Death/respawn progression ($8130/$8162/$80F8) is implemented in death_respawn_tick and "
            "reset_profiles encode P1-P5, but the death path is not capture-exercised: no capture "
            "exercises death animation progression, respawn or game over; the runtime emits "
            "game.over on life underflow without wiring the game-over -> title/menu -> new-game "
            "reset (U58). runtime_verified=false for death/game-over; only the mode=1 transition "
            "(D1 4398-4400) and room_change (D3) are capture-verified."
        ),
        "impact": (
            "D1 4398-4400 exercises the mode=1 transition/freeze only; reset profiles U42; "
            "death/game-over capture pending (design §16 U5/U11)."
        ),
    },
    "U49": {
        "impact": (
            "Synthetic draw tests cover descriptor 20 expansion/clipping/wrap; D3 target call sites "
            "are clipped offscreen; D4 capture in room 0x2E required for on-screen usage "
            "(design §16 U2)."
        ),
    },
    "U50": {
        "impact": "Presentation-only (design §16 U10); control_machine_draw cursor modelled.",
    },
    "U51": {
        "description": (
            "Item-use handlers other than 1/4/31 (28 decoded handlers + handler 0 stub; handler 4 "
            "stub is excluded and capture-consistent) are declarative descriptors with static "
            "semantics; non-target-room animation slots remain descriptive (handlers 20, 21, 24 are "
            "execution=descriptive)."
        ),
        "impact": (
            "32 descriptors + record->handler table; runtime tests cover descriptor lookup for "
            "handlers 0/1/4/31 and dispatch only for 1/4/31 in D1-D3; no per-handler synthetic "
            "tests exist for the other decoded handlers; capture-confirmed effects only for "
            "handlers 1 and 31, handler 4 no-op capture-consistent (design §16 U18/U24)."
        ),
    },
    "U52": {
        "impact": (
            "Static rule in room_2f only; record 61 acquisition is in unmodeled room 0x1C; no "
            "capture (design §16 U12)."
        ),
    },
    "U53": {
        "description": (
            "Record 58 cymbals placement conflict (ROM room 0x2D vs guide) remains unresolved; this "
            "is a duplicate summary of U43."
        ),
        "impact": "See U43 (design §16 U13).",
    },
    "U54": {
        "impact": (
            "Supplementary SFX 3 during lift ride is not in the runtime event stream; lift state "
            "machine unaffected (design §16 U14)."
        ),
    },
    "U55": {
        "impact": "Presentation-only; no collision effect proven (design §16 U15).",
    },
    "U56": {
        "impact": (
            "Design §16 U6/U8/U16; the $CFC6 write is disabled (enable_cooldown_write=false) in the "
            "final IR and causes classified cooldown/cursor presentation residuals (U41)."
        ),
    },
    "U57": {
        "impact": "Design §16 U20; exit records kept modeled:false; no silent transition.",
    },
    "U58": {
        "impact": "Design §16 U21.",
    },
    "U59": {
        "impact": "Design §16 U22 (metasprite visual meaning not claimed).",
    },
    "U60": {
        "impact": "Design §16 U23.",
    },
    "U61": {
        "impact": (
            "Design §16 U25; frame-counter freeze is capture-aligned (D1 4127-4140, D3 7016-7030)."
        ),
    },
    "U62": {
        "impact": (
            "Design §6.3; extra $9D==6/$9C threshold semantics implemented from the Stage A ledger, "
            "not capture-exercised."
        ),
    },
}

# ---------------------------------------------------------------------------
# Quality Gate wording / evidence corrections (statuses unchanged).
# ---------------------------------------------------------------------------
QG_CORRECTIONS: dict[str, dict[str, str]] = {
    "QG-16": {
        "explanation": (
            "Mine elevator state machine (vertical_lift_object $9DDC-$9FED, lift table $9DA6 "
            "entries 5-8) reproduced; rooms 0x2D/0x2E lifts are runtime-verified in D3 (ride "
            "coverage 6720-7030), room 0x2F lift is statically modelled only (no 0x2F capture, "
            "U44); item handler 3/31 etc.; D3 mandatory state matches."
        ),
        "evidence": "D3 differential; physics/movement.json; U44",
    },
    "QG-17": {
        "explanation": (
            "Record->handler item-use dispatch table (32 descriptors: 30 decoded, 2 stub; 8 "
            "out-of-table indices 32-39 unused) and the inventory queue/display slots are "
            "reproduced; D1/D2/D3 item-use and D3 lift mandatory fields match (handlers 1, 4 and "
            "31 dispatched in D1-D3; other handlers static-only, U21/U51)."
        ),
        "evidence": "items/*.json; differential results; U21/U51",
    },
    "QG-18": {
        "explanation": (
            "Five reset profiles (cold, soft, death_respawn, game_over_new_game, room_change) are "
            "encoded and schema-validated; room_change is runtime-verified in D3. death_respawn_tick "
            "and $8162 respawn are implemented from static decode and game over emits game.over "
            "only (game-over -> title/new-game reset not wired), but no capture exercises death, "
            "game over or reset; death/game-over/soft/cold profiles remain runtime_verified=false "
            "(U31, U42, U48)."
        ),
        "evidence": "reset_profiles; metadata/completeness.json; U31/U42/U48",
    },
    "QG-22": {
        "explanation": (
            "OAM/RNG branches validated on D1 (cursor/RNG couplings) and D3 (skip branch); no D4 "
            "natural-input capture was made, so $B43F active animation branches (U45/U62), $B129 "
            "active path (U47), on-screen $D63F usage (U49) and the $B9FA active path (U46) remain "
            "STATIC_ONLY."
        ),
        "evidence": "unresolved registry U45/U46/U47/U49/U62; reports/B43F_OAM_RNG_ANALYSIS.md",
    },
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    reg_path = P14 / "game_package/metadata/unresolved_registry.json"
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    by_id = {item["id"]: item for item in reg["items"]}
    applied = []
    for uid, patch in CORRECTIONS.items():
        item = by_id[uid]
        for key, value in patch.items():
            item[key] = value
        applied.append(uid)
    reg["by_classification"] = {
        c: sum(1 for u in reg["items"] if u.get("classification") == c)
        for c in sorted({u.get("classification") for u in reg["items"]})
    }
    reg_path.write_text(json.dumps(reg, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print("corrected registry items:", applied)
    print("by_classification:", reg["by_classification"])

    qg_master = P14 / "quality-gates/quality_gates.json"
    qg = json.loads(qg_master.read_text(encoding="utf-8"))
    for gid, patch in QG_CORRECTIONS.items():
        for key, value in patch.items():
            qg["gates"][gid][key] = value
    qg_master.write_text(json.dumps(qg, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for gid in QG_CORRECTIONS:
        g = qg["gates"][gid]
        ind = {"gate": gid, **g}
        (P14 / "quality-gates" / f"{gid}.json").write_text(
            json.dumps(ind, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("corrected QGs:", sorted(QG_CORRECTIONS))

    # Derived package manifest refresh: update hashes/sizes of changed metadata files only.
    pkg = P14 / "game_package"
    pm_path = pkg / "metadata/package_manifest.json"
    pm = json.loads(pm_path.read_text(encoding="utf-8"))
    changed = []
    for entry in pm["files"]:
        p = pkg / entry["path"]
        h = sha(p)
        size = p.stat().st_size
        if entry["sha256"] != h or entry["bytes"] != size:
            changed.append(entry["path"])
            entry["sha256"] = h
            entry["bytes"] = size
    pm["total_bytes"] = sum(e["bytes"] for e in pm["files"])
    pm_path.write_text(json.dumps(pm, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print("package_manifest updated entries:", changed, "total_bytes:", pm["total_bytes"])


if __name__ == "__main__":
    main()
