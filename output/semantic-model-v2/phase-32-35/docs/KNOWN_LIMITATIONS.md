# Known Limitations and Classified Residuals

- **hidden_star_cooldown** -- `classified_residual_unresolved`: Natural MesenCE comparison shows secret.cooldown and secret.anim_tick mismatches only (no core gameplay mismatches); inherited from Phase 24-27/28-31 hidden-star cooldown approximation. Impact: Presentation/animation cadence of hidden-star secret only; not a mandatory core state mismatch..
- **chr_predecessor_path** -- `partial_resolution_classified`: Full CHR-RAM predecessor timeline for controlled room 0x13 capture differs from the static direct timeline asset (expected predecessor-room stale tiles). Dynamic F9F5 pattern-table-1 tiles B8-BB changes are reproduced exactly by engine events via presentation room_chr_image. Impact: Static CHR asset for naturally visited rooms preserves historical timeline; dynamic event replay validated exactly for 0x13 checkpoint windows..
- **capture_alignment** -- `resolved_documented`: MesenCE template writes state at endFrame frame=899+tick; engine initial state equals Mesen tick0; engine step t (with window action t) matches Mesen tick t. One-tick mismatch in earlier probe comparisons was an off-by-one comparison loop, not emulator divergence. FCEUX $48 offset +4 remains historical presentation calibration. Impact: No action needed; documented in docs/REPRODUCIBILITY.md..
- **dynamic_presentation** -- `validated_subset_classified`: Engine presentation CHR replay matches MesenCE CHR-RAM checkpoints exactly (0 differing bytes) for room 0x13 windows 90->180, 180->260, 260->360; natural capture validates core gameplay state with zero mandatory mismatches. Impact: Other rooms' dynamic CHR not emulator-compared individually; classified residual..
- **special_transition_semantics** -- `implemented_with_classified_minigame_body_residual`: Special entries 0x7A-0x7F, 0x32, 0x33 classified in extensions.phase32_35.special_entries; dispatch/result paths implemented; bank9/10/11/13/14 mini-game bodies remain classified residuals; default result branch emits special_entry.unresolved_minigame. Impact: Engine never fails on valid special entry; nonzero outcomes validated against ROM result-path stubs but mini-game internal rules not simulated..
- **handlers_1_4_7_11** -- `implemented_validated`: All 59 previously unmodeled T02 entries replaced; h7 differential exact on post-trigger ticks 553-640; handlers 1/4/11 ROM-disassembly unit tests and deterministic controlled-entry smoke. Impact: Resolved..
- **bank0_unmodeled_shims** -- `implemented_validated_engine`: All 23 previously unmodeled bank-0 shim kinds modeled; 0 unmodeled script entries remain; controlled-entry smoke across 50 rooms has zero engine exceptions (room0x0F/0x13 dynamic mechanisms emulator-checked). Impact: Remaining limitation: not every room's dynamic output has individual emulator checkpoint capture..





- Individual per-room emulator capture coverage is partial: natural controller-input capture visited


  rooms 0x00,0x0E,0x0D,0x0F,0x11,0x2D,0x2E,0x2F; controlled-entry captures cover 0x0B (handler 7) and


  0x13 (F9F5/F50A/overlay/rug). Other rooms rely on static + engine controlled-entry tests plus ROM disassembly.


- Bank9/10/11/13/14 mini-game bodies are not simulated; result paths/default branch are modeled and labelled.


- Audio driver counter mismatches vs MesenCE are an existing classified approximation, not new.


