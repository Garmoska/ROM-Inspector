# Mini-Game Analysis

- `0x7B` (bank9:$8001): body **classified_residual**; dispatch: result ignored; fixed room 0x22/wx1046/y176
- `0x7C` (bank11:$8001): body **classified_residual**; dispatch: result 0 -> room 0x1D/wx1784/y144; else room 0x2C/wx992/y160; default result 0
- `0x7D` (bank13:$8013): body **classified_residual**; dispatch: results 0/1/2/3/default map to rooms 0x2E/0x2E/0x12/0x18/0x1E with configured effects
- `0x7E` (bank14:$8001): body **classified_residual**; dispatch: result 2 -> room 0x1F/wx50/y1 + c5/c6=50/0; result 3 -> room 0x1D/wx20/y1 + c5/c6=229/255; default room 0x13/wx400/y80
- `0x7F` (bank10:$8001): body **classified_residual**; dispatch: result 0 -> room 0x1A/wx1140/y80; nonzero -> room 0x12/wx790/y128

No mini-game rules, timings, scores or random distributions are invented. Result-path dispatch is validated; body simulation is explicitly residual.
