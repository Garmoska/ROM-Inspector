# Game IR v0.21.0 Architecture (Phase 44-47)

- Additive over v0.20.0 (`8dd53dbea4b3a98f01b385b30124686d39dda5d8a22d81c06365446b0a5fdf2d`); historical v0.13-v0.20 packages, reports and schemas unchanged.
- IR SHA-256: `6bcefd7225b2d23a706cb07ae846d9a24b03e2e9b3ad62395eb3fab0a4a880e9`; schema `src/game_ir/schema/game-ir-0.21.schema.json` (byte-identical package copy);
  presentation schema `game-ir-presentation/0.21.0`.
- Variables: 978 (additive `mg.c3d6`, `mg.c771`, `mg.c3cd`).
- New ROM-derived tables: `table.player_anim_state_ptrs`, `table.player_anim_scripts` ($D151/$D191 fixed
  player animation state machine), `table.mg_bank11_romdata` (whole bank 11 window), `table.mg_f004_oam_init`,
  `table.mg_f004_oam_alt`, `table.mg_f004_text_ptrs`, `table.fixed_bank_romdata` (fixed bank $C000-$FFFF),
  `table.mg_bank13_low_romdata` ($8000-$8D0E), `table.mg_chr_blocks` (pre-decoded DE1C/DEBF CHR payloads with
  destination/offset metadata).
- Engine v0.21 (`_v21` version gate; v0.20 behaviour preserved for v0.20 IR):
  * shared player animation machine `_mg21_anim_*` (fixed $D0C8/$D12E literal);
  * shared F004 life-lost screen state machine `_mg21_f004_*` (fixed $F004 -> bank10 $A5C2; lives>0 setup
    59 ticks + 200-tick loop; lives==0 game-over input-wait path; D365 life decrement on exit);
  * deferred result commit `_mg21_schedule_result` / `_mg21_pending_tick` modelling the literal $E142 restore
    sequence length measured from MesenCE captures (15 ticks; bank10 death 16 ticks);
  * literal fixed $CDA4-$CFC2 scroll stream port `_mg21_cda4` (both pending signs, hidden $03B9/$03BA/$03B5-$B7);
  * Bank 9 full init/title/ready/play port (`_mg21_*_bank9`) with collision-aware physics (`$8CE0` bit order
    corrected to carry bit 7-(mask&7)), hazards, enemy, damage, death/respawn through F004, goal;
  * Bank 10 literal death ($822A-$82A7) and ending ($82BC-$8398) state machines + F004;
  * Bank 11 failure path through F004 + deferred commit;
  * Bank 14 life-loss through F004 + deferred commit (exit commit tick aligned);
  * Bank 13 retained literal port routed through shared F004 crash screen and deferred commit.
- Presentation: `game_ir.presentation.minigame_presentation` implements ROM loader replay ($D3BD/$D98B/$DE1C/$DEBF),
  F004 row CHR transfer reconstruction, and a deterministic state/render path used by `Room0Renderer` for v0.21
  when a mini-game or F004 is active. Gameplay state remains authoritative in the engine.
- Loader: v0.21 schema/version/semantic gates require `extensions.phase44_47`, base v0.20 provenance and the
  phase44_47 evidence index.
