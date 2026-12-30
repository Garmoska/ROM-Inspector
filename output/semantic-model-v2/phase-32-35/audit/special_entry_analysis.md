# Special Entry Analysis

| Entry | Kind | Stub | Bank Routine | Classification |
|---|---|---|---|---|
| 0x32 | special_32_rewrite | $8485-$84A3 | None | implemented |
| 0x33 | special_33 | $84A5-$84AB / $81C2-$81F4 | None | implemented |
| 0x7A | checkpoint_respawn | $E190-$E1AD | bank12:$8001 (arg A=$87) | implemented_with_classified_screen_residual |
| 0x7B | fixed_transition | $E350-$E371 | bank9:$8001 | implemented_dispatch_with_classified_minigame_body |
| 0x7C | result_transition | $E2F6-$E34F | bank11:$8001 | implemented_dispatch_with_classified_minigame_body |
| 0x7D | result_transition | $E25D-$E2F5 | bank13:$8013 (mine-cart ride) | implemented_stub_dispatch_with_classified_minigame_body |
| 0x7E | result_transition | $E1E7-$E257 | bank14:$8001 | implemented_dispatch_with_classified_minigame_body |
| 0x7F | result_transition | $E1AE-$E1E6 | bank10:$8001 | implemented_dispatch_with_classified_minigame_body |

No special entry remains an unexplained placeholder. 0x7A checkpoint respawn and 0x7B fixed transition are dispatched and validated; 0x7C-0x7F result transitions model every ROM-defined result path and use a labelled default branch with `special_entry.unresolved_minigame` when the mini-game result is unavailable. Bank9/10/11/13/14 mini-game bodies remain classified residuals.
