# Phase 48-51 Known Limitations (v0.22.0)

1. **Bank 14 entity/crocodile subsystem** (`$86D6/$8990/$89ED/$8BBE`, `$76/$81/$86` records and
   `$65-$7F` state) is only partially ported. Barrel steering, physics, wall/tile collision response,
   current/scroll stream (`$CDA4`), intro cutscene, hidden-secret scan, heal routine `$9504`, mode
   drain and exit/F004 routing are literal/validated. The entity-driven heal in the steering capture
   first diverges at tick 634 (`mg.res_9b`), classified `UNMODELED_SUBSYSTEM`.
2. **Bank 14 special completion** (`$9692/$9745`) is wired with trigger/state start but the final
   result-1 animation sequence is not cycle-literal.
3. **Bank 10 intro/cutscene/arena entities** (`$8A82-$8D4C`, `$8650-$8A7B`) remain inherited v0.21
   partial. Normalized ending state machine is exact at tick 1802; raw controlled capture commit is
   tick 2069 vs emulator 2073 (-4) due frame phase/prehistory.
4. **Frame-phase offsets**: Bank 11 controlled captures show engine `$48` one greater than the
   captured frame counter after loader sampling. Raw bank11 controls/fail/success differentials
   classify parity-dependent differences as `FRAME_COUNTER_PHASE`; diagnostic frame-parity-aligned
   runs match every gameplay/F004 field (only OAM cursor and inactive pre-entry scratch cells remain).
   Mechanics were not distorted to mask this.
5. **Capture prehistory**: Engine special-entry transition consumes 3 room-script LFSR steps that the
   controlled bank11/bank14 captures do not; bank14 diagnostics align the PRNG prestate at tick 109.
6. **FA45 naming correction**: `$FA45/$FA94` is a bitstream CHR-RAM loader, not a nametable
   compressor. All T11 destinations are `$0000-$1FFF`; decoded bytes match captured CHR exactly for
   all entry streams (bank10:15, bank11:17, bank13:12/13, bank14:16). Bank14 post-init dynamic CHR
   writes at `$1C4x` remain a 39-byte residual at tick 118.
7. **Presentation**: F004 CHR rows (including bank7 `$BCEB` continuation rows at `$04F0/$0510`),
   palette records (`$A6E0/$B017`) and OAM slots 18-62 are byte-exact at ticks 440/520. Pixel
   comparison remains quantified residual because F004 reuses the prior room nametable (prehistory
   not reconstructable from F004 alone). Per-frame dynamic OAM for all bank scenes is not yet
   replayed; only F004 OAM composition is byte-validated.
8. **Bank 11 OAM/pixel replay** and bank snapshots pixel comparisons are not claimed exact.
