# Phase 40-43 External Research Summary

Retrieval date: 2026-12-29. Target ROM SHA-256: `6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05`.

## Scope and policy

This corpus preserves provenance for external Dizzy research and separates it from executable Game IR. External descriptions were treated as hypotheses; each claim was checked against ROM disassembly and/or MesenCE captures before implementation. No external claim became an engine rule without ROM evidence.

## Sources retrieved

- **S01_NESCARTDB_554** (ok): NEScartDB profile 554 - The Fantastic Adventures of Dizzy (Aladdin) - https://nescartdb.com/profile/view/554/the-fantastic-adventures-of-dizzy
- **S02_NESDEV_MAPPER71** (ok): NESdev Wiki - INES Mapper 071 - https://www.nesdev.org/wiki/INES_Mapper_071
- **S03_YOLKFOLK_GAME_ARCHIVE** (ok_but_map_links_placeholders): Yolkfolk.com - Fantastic Dizzy game archive page - https://yolkfolk.com/game/fantastic-dizzy-the-fantastic-adventures-of-dizzy/
- **S04_TSR_FAQ_ATARIHQ** (ok): The Fantastic Adventures of Dizzy FAQ by |tsr (k.gifford), 1998 (AtariHQ mirror) - https://atarihq.com/tsr/faqs/dizzy.txt
- **S05_SAMSOLUTIONS_WALKTHROUGH** (ok): Dizzy's Domain - Fantastic Adventures of Dizzy fan walkthrough - https://www.samsolutions.co.uk/dizzy/hints/fan-walk.htm
- **S06_MOGELPOWER_20837** (http_404_not_found): Mogelpower cheat/walkthrough mirror id=20837 - https://www.mogelpower.de/cheats/loesung.php?id=20837
- **S07_SPEEDRUN_GUIDE_FYG9V** (http_403_forbidden): Speedrun.com guide fyg9v - Beginner's Route (100 Star/Blue Version, NES) - https://www.speedrun.com/it-IT/the_fantastic_adventures_of_dizzy/guides/fyg9v
- **S08_SPEEDRUN_SITE_AND_FORUM_SEARCH** (search_index_only): Speedrun.com The Fantastic Adventures of Dizzy boards/forum (search-indexed summary) - https://www.speedrun.com/the_fantastic_adventures_of_dizzy
- **S09_VIZZED_RCARTER2** (page_metadata_only_search_summary_for_walkthrough): Vizzed The Fantastic Adventures of Dizzy NES page and rcarter2 walkthrough (search-indexed) - https://www.vizzed.com/play/the-fantastic-adventures-of-dizzy-nes-48077
- **S10_RYANMALLON_DIZZY_GITHUB** (ok): RyanMallon/dizzy - reverse-engineering tools for Fantastic Dizzy - https://github.com/RyanMallon/dizzy
- **S11_GREEN_DIZZY_RETRO_REPLAY** (ok): Green Dizzy ROM hack entry (Retro Replay / ROMhacking mirror) - https://retro-replay.com/romhacking/hacks/green-dizzy/
- **S12_GREEN_DIZZY_PEGASUS_FORUM** (ok): Pegasus Gry forum thread 'The Fantastic Adventures of Dizzy - Green Dizzy' (print view) - https://forum.pegasus-gry.com/index.php?action=printpage;topic=1153.0
- **S13_SUPERIOR_VITNO** (ok): Fantastic Dizzy Superior, 'Fantastic Adventures of Dizzy' NES Hack Work In Progress (Vintage is The New Old) - https://vitno.org/2018/01/12/fantastic-dizzy-superior-fantastic-adventures-of-dizzy-nes-hack-work-in-progress/
- **S14_WORLD_OF_LONGPLAYS_750** (search_index_description_only): NES Longplay [750] The Fantastic Adventures of Dizzy (World of Longplays, Lemmy556) - https://www.youtube.com/watch?v=fha8FEynhfs
- **S15_GEMEPIC** (http_403_forbidden): gemepic.com - https://gemepic.com/
- **S16_DATACRYSTAL_TCRF** (http_403_forbidden): DataCrystal wiki (TCRF mirror) - The Fantastic Adventures of Dizzy - https://datacrystal.tcrf.net/w/index.php?oldid=23808&title=The_Fantastic_Adventures_of_Dizzy

## Failed / unavailable accesses

- Mogelpower mirror id=20837: HTTP 404.
- Speedrun.com guide fyg9v: HTTP 403 (route topic covered by search-indexed summary only).
- gemepic.com: HTTP 403.
- DataCrystal/TCRF wiki oldid 23808: HTTP 403.
- Yolkfolk forum thread print view: HTTP 404.
- Yolkfolk NES map links: all pointed to placeholder `assets/images/placeholders/generic.svg`; no maps preserved.
- Vizzed play page: only metadata returned; walkthrough content came from search-index summary and is classified gold-edition.
- Fantastic Dizzy Superior: no public source code/tools found in retrieved sources (IPS patch distribution described).

## Cartridge identity and CRC methodology

MesenCE loader output on the working ROM reports `File CRC32: 0x1A93CBFC`, `PRG CRC32: 0xF732C8FD`, `PRG+CHR CRC32: 0xF732C8FD`, NES 2.0, Mapper 71 Sub 0, PRG ROM 256 KB, CHR RAM 8 KB, Vertical mirroring. Independent Python computation confirms: whole file (262160 bytes incl. 16-byte header) CRC32 = 0x1A93CBFC; PRG region (bytes 16..262159) CRC32 = 0xF732C8FD; PRG+CHR after header = 0xF732C8FD because CHR ROM is 0 bytes (8 KiB CHR-RAM). NesCartDB's ALG-DZ PRG0 row value F732C8FD therefore describes the PRG region, not the whole file. SHA-256 6bc07e1f... / SHA-1 c12fb360... / MD5 69e62a47... are recorded for the file.

## Crossbow controls discrepancy (resolved)

Classic |tsr FAQ (S04, mirrored S05) says A=shoot, B=duck; modern guide/Vizzed summaries (S07/S08/S09) say B=shoot, A=duck. ROM bank11 $9227-$926E: bit $40 (B) moves $A3 +3/tick toward $C4 and zeroes velocities (duck); bit $80 (A) at standing $A3=$AC triggers $9189 projectile timers $6C/$6D/$6E (shoot). A controlled MesenCE capture (`controlled_bank11_controls_ab`, arg=1 via $9D=$FF and $0597=$25) dynamically confirmed: A held ticks 204-205 sets $78=1 and starts $6C projectile timer; B held ticks 224-232 steps $A3 172->175->...->196 ($C4) and clamps. Result: A=shoot, B=duck (EMULATOR_CONFIRMED); B=shoot/A=duck is CONTRADICTED_BY_ROM.

## Edition separation

The working ROM is the Aladdin Compact Cartridge (1993, 250 stars). Gold 1991 (100 stars, slower walking, four elevator machines), Green Dizzy (1991-base hack), Fantastic Dizzy Superior (IPS patch, no public source found), DOS tools (RyanMallon/dizzy), and 16-bit versions are kept separate; gold/DOS claims are marked EDITION_MISMATCH and never merged into Aladdin Game IR.

## Mini-game identity mapping (ROM/emulation evidence)

| External activity | Bank | Special entry | Evidence |
|---|---:|---|---|
| Mine Cart Ride | 13 | 0x7D | MesenCE screenshot mine tracks/cart; map $9E88; stub $E25D |
| Bubble Dizzy | 10 | 0x7F | OXYGEN HUD + ship/sea screenshot; oxygen drain $839B |
| The Archery Game | 11 | 0x7C | castle target screen; A shoot/B duck verified; health pips $0221 |
| Dizzy Down the Rapids | 14 | 0x7E | river/bridge/barrel screenshot; exits left/right; barrel mode $8A |
| Showdown in Zaks' Tower | 9 | 0x7B | purple tower platforms/spikes; jump/collision $8CE0; goal $8347 |
| Puzzle Swap | unresolved | 0x7A? bank12 | listed by sources; not among 5 banks; IR unresolved P2427-U01 |

## Claim verification summary

- CONTRADICTED_BY_ROM: 1
- EDITION_MISMATCH: 4
- EMULATOR_CONFIRMED: 1
- PARTIALLY_CONFIRMED: 10
- ROM_CONFIRMED: 1
- UNVERIFIED: 5
- VISUAL_REFERENCE_ONLY: 1

## Research leads not used as implementation evidence

- Walkthrough route ordering, item names/positions, star counts, and narrative descriptions (mirror fight, crocodiles/trolls details, Puzzle Swap verse/locations) remained external text and were not encoded as engine rules.
- Green Dizzy tooling/compression algorithms and 'crossbow fix' references concern a different 1991-base ROM; no code or offsets were imported.
- RyanMallon/dizzy DOS formats (chunks/stages) are incompatible with NES PRG banks; not imported.
- Video reference (World of Longplays #750, 250-star RED Aladdin) was not downloaded; used only as a citation.
