# Phase 11 Audio Reconstruction Summary

Status: **register/event-level model exact; waveform synthesis deferred**.

| Layer | Status | Evidence |
|---|---|---|
| A — sound/music request event contract | CONFIRMED EXACT | 59 F98D calls, EFF0 requests, deferred request countdown |
| B — bank-8 driver/channel RAM state | CONFIRMED EXACT | 163 variables × 2,702 frames, 0 mismatches; frame 899 initial state matches |
| C — APU register writes ($4000-$4015, excluding OAM DMA/controller) | CONFIRMED EXACT | 24,924 writes across frames 900–3600, 0 mismatched frames |
| D — waveform/sample synthesis | NOT IMPLEMENTED | No oscillator/noise/envelope-clock audio-rate rendering; not claimed |

Targets: Song 8 deferred request (reference frame 1691, runtime tick 792); Song 11 initial state at frame 899; SFX 9 (16 calls), SFX 12 (3), SFX 15 (1), SFX 19 (38); incidental SFX 20 hidden-secret reward (1) and SFX 6 unobserved (0).

Driver state page: `$0300-$03D5`; model entry `$93A2`, state base `$0300`, song API `$EFF0-$F003`, SFX API `$F98D-$F9AD` (fixed table `$F9AE`, fallback `$F9C3`).
