# Residual Investigation Results

## Hidden-star cooldown

Status: `root_cause_identified_trigger_remains_ppu_raster_timing_residual`

$EF88 gates the bank13 $B31F hidden-secret scan and $0773 anim_tick while RAM $0590 is nonzero (decrement each frame; scan runs when it reaches 0). $0590 is set to $98 by $CFC6 when PPU status bit6 (sprite-0 hit) is set at the end-of-frame read and $076F popup != 0. The sprite-0 split flow consumes the flag mid-frame in $80E7/$90F9; whether the end-of-frame $CFC6 read observes bit6=1 depends on CPU/PPU raster phase (main-loop work length, popup drawing sprite count, etc.). This is a cycle/raster timing condition, not a rule/table value.

Observed cooldown set events on natural route (phase 32-35 capture):
- tick 5780: cooldown=133 popup=24 anim_tick=2 room=45
- tick 6020: cooldown=141 popup=18 anim_tick=15 room=45
- tick 6940: cooldown=143 popup=33 anim_tick=15 room=46

Engine vs emulator natural-route mismatch ticks: {'secret_anim_tick_mismatch_ticks': 85, 'secret_cooldown_mismatch_ticks': 24}. The $EF88 gating semantics are implemented in v0.19 (cooldown_var); the $CFC6 sprite-0 raster trigger is a PPU scanline/CPU-cycle timing condition not representable in the tick model.

## OAM cursor

Status: `root_cause_linked_to_hidden_star_cooldown_scan_gating`

The 8 sampled oam.cursor mismatches on the natural route occur only while secret.popup is active and map to hidden-secret OAM draws (+4 per visible secret in room 0x2E). Engine v0.19 scans every frame (no $0590 trigger), so it emits +4/+8 more cursor writes than the ROM during cooldown windows.

Natural-route mismatch ticks (8): 6140(engine 148 vs emu 140, room 46), 6160(engine 156 vs emu 148, room 46), 6980(engine 228 vs emu 224, room 46), 7000(engine 248 vs emu 244, room 46), 7020(engine 0 vs emu 252, room 46), 7040(engine 0 vs emu 248, room 46), 7060(engine 152 vs emu 144, room 46), 7080(engine 140 vs emu 132, room 46)

## CHR predecessor / timeline

Status: `checkpoint_alignment_validated_dynamic_windows_exact_static_predecessor_classified`

Remaining mismatch is a checkpoint alignment / static predecessor-room stale-tile artifact, not an event-emission ordering error: engine v0.19 and v0.18 produce identical engine event streams for the room 0x13 controlled-chain scenario (verified in preservation/equivalence check).

## Decompressor shared scratch $0719

$0719-$0720 is the fixed-bank $FA94-$FB56 stream-decompressor temporary buffer (bank15:$FB47 STA $0719,X, $FB4F LDA $0719,X). IR also maps $0719 as progress.visit_byte7; stream decoding during room loads/mini-game prologues overwrites it. Engine does not model stream decode scratch writes.

## Audio

Audio APU driver state/counters differ from MesenCE (known phase-11 approximation; classified known_audio_driver_approximation in every scenario). No gameplay state or frame timing depends on the audio core; event contract (music/sfx ids) and pinned audio-state tests pass. No waveform synthesis expansion performed.

## Controlled-entry transients

Controlled-entry scenarios inject room/player state directly; engine vs MesenCE reveal 1-2 tick load/animation phase offsets on input/gravity windows that reconverge (final_tick_core_match=True for all 16 scenarios). They are classified timing_mismatch_controlled_entry_transient; no mechanism rule mismatch remains (mandatory_gameplay_mismatch_count=0 across all scenarios).
