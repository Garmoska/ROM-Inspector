# Known Limitations (v0.20.0)

- Bank 13: crash tail enters shared F004 life-lost screen (bank10 $A5C2) which waits for input in no-input MesenCE captures; engine returns result0 without the screen. Hidden-secret scan $8C3F-$8D0D tracks only $0773. Presentation drawing not rendered. Engine `frame` ($48) inherits pre-entry loader sampling offset (+2 in controlled capture), affecting frame-phase obstacle counter mg.c74 only on this capture.
- Bank 10: cutscene $8A82-$8D4C and intro/entity/arena code not replayed; outcome destination rooms match new captures but ticks differ.
- Bank 11: target/entity/projectile subroutines not fully wired; F004 life-lost screen blocks fail-result return in no-input captures; success/fail destination paths validated by engine tests and static stubs.
- Bank 14: movement/collision physics, mode $8A $9528 script, special completion $9692 ending, bonus/heal $9504 and entity routines remain residual; exit2/exit3 destinations and meter match captures, engine commit is 15 ticks earlier (stub/room-load latency).
- Bank 9: intro/title animation $811C-$831A and full gameplay body (collision-gated physics, hazards, death/respawn) not wired; goal result meter/room matches new capture (commit 15 ticks earlier); lives=$FF observed to follow goal precedence; death-screen F004 blocks life-lost return.
- Bank 10/11/14/9 engine output during active bodies is still the v0.19 behavioral model plus shared helpers; only bank13 is a full literal port in v0.20.
- Presentation: 209 checkpoint sets / 1463+ artifacts inventoried bytewise; no engine-vs-emulator per-frame CHR/NT/palette/OAM replay for mini-games.
- External: several sources inaccessible (HTTP 403/404) or placeholder maps; claims remain classified UNVERIFIED/EDITION_MISMATCH.
