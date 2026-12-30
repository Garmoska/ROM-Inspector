# Known Limitations (v0.21.0)

- Bank 11 target/entity subsystem ($8667-$88B3/$8977/$8BCD-$9018: three target slots, RNG spawn, type
  trajectory records $8AB9, hit detection) is NOT ported; only the shared failure/F004 lifecycle and inherited
  v0.19 motion core are implemented. Tracked target variables ($0517-$0536) still mismatch captures.
- Bank 14 barrel movement/collision physics ($8E0C-$92FF/$931E-$949C), current/momentum, mode $8A script
  ($9528-$95E1), bonus/heal ($9504), hidden secret ($916F), special completion ($9692) and intro ($9846) are
  NOT ported; only shared F004 life-loss integration and exact exit commit timing are new.
- Bank 10 intro/cutscene $8A82-$8C35 and ready overlay $80D2-$8224 are not ported, causing pre-injection state
  drift (screen_y 80 vs 111); the literal ending state machine is validated from normalized pre-state (exact
  tick 1802) and death timing has -4 ticks because engine $48 is +4 from pre-entry route/loader simulation.
- Bank 9: 60-iteration prelude is unsynchronized on 6502 CPU timing (cycle-budget approximation; up to 1-2
  ticks intermediate divergence in prelude, exact from tick 232 onward). RNG state at controlled entry differs
  from capture prehistory, so RNG-driven enemy spawn timing differs from the frozen captures (mechanics are
  literal and deterministic under engine RNG). Bank 9 drawing side effects beyond RNG/animation state skipped.
- Bank 13: frame-phase $74 residual remains (inherited $48 sampling offset; not compensated).
- Presentation: FA45/$FA94 compressed nametable loader is not decoded (bank 10/11/13/14 entry NT/CHR regions
  written by FA45 are excluded/unwritten; quantified); D521/D7BF text/metasprite nametable layout for F004 is
  not replayed, so F004 pixel frames are not claimed exact even though F004 CHR row transfers are byte-exact at
  F004 checkpoints. Per-frame mini-game OAM/CHR/NT/pixel replay beyond the reconstructed snapshots remains
  quantified residual.
- RNG prehistory / controlled-entry frame offsets are reported as CAPTURE_PREHISTORY classifications rather
  than compensated with artificial delays.
