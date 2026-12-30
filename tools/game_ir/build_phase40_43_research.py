"""Generate the Phase 40-43 external research corpus (provenance-preserving).

Writes research/external/dizzy/:
  source_catalog.json, minigame_reference_index.json, version_comparison.json,
  external_claims.json, source_discrepancies.json, rom_evidence_mapping.json,
  research_summary.md

All external statements are research leads; verification statuses reflect
ROM/emulator checks performed in this repository (see rom_evidence_mapping).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import phase40_43_common as C  # noqa: E402

RETRIEVED = "2026-12-29"
CORPUS = C.RESEARCH_DIR

SOURCES: list[dict[str, Any]] = [
    {
        "id": "S01_NESCARTDB_554",
        "title": "NEScartDB profile 554 - The Fantastic Adventures of Dizzy (Aladdin)",
        "url": "https://nescartdb.com/profile/view/554/the-fantastic-adventures-of-dizzy",
        "author_or_org": "NEScartDB (Bootgod database)",
        "publication_date": "n.d. (database entry)",
        "platform": "NES",
        "game_edition": "Aladdin Compact Cartridge (ALG-DZ)",
        "content_type": "cartridge_database_profile",
        "description": "Hardware/cartridge technical profile: ALG-DZ, USA NTSC, Unlicensed, Camerica/Codemasters, "
                       "PRG0 label FANTASTIC ADV OF DIZZY DZ7A47, PRG 256 KB, CHR RAM 8 KB, PCB ALGNV1-1 "
                       "(Aladdin V2.0), board CAMERICA-ALGN, mapper 71, vertical mirroring, WRAM 0 KB, "
                       "CIC PIC16C54, CCU_V2.00, PRG chip Samsung KM23C2001, CRC32 F732C8FD on the PRG0 row "
                       "(PRG region). Page lists release date 'November 1992' and mfg range 9315 / April 1993.",
        "reliability": "primary_hardware_catalogue",
        "source_class": "primary",
        "retrieval_date": RETRIEVED,
        "retrieval_status": "ok",
        "local_artifact": None,
        "relevant_minigames": [],
        "claims": ["C020"],
    },
    {
        "id": "S02_NESDEV_MAPPER71",
        "title": "NESdev Wiki - INES Mapper 071",
        "url": "https://www.nesdev.org/wiki/INES_Mapper_071",
        "author_or_org": "NESdev Wiki contributors",
        "publication_date": "n.d. (wiki)",
        "platform": "NES",
        "game_edition": "hardware reference (Camerica/Codemasters/CCU boards)",
        "content_type": "hardware_reference",
        "description": "Mapper 71: UNROM-like Camerica/Codemasters mapper; $8000-$BFFF switchable 16 KiB inner PRG "
                       "bank, $8000-$FFFF fixed last 16 KiB bank; CHR 8 KiB RAM not bank-switched; PRG RAM absent; "
                       "no bus conflicts; inner bank select register $C000-$FFFF ('xxxx PPPP'); outer 64 KiB bank "
                       "select $8000-$BFFF (bits 4-3) on mapper 232 / Aladdin CCU; mirroring fixed on most boards. "
                       "Used as hardware reference only, not game-specific behavior evidence.",
        "reliability": "community_hardware_documentation",
        "source_class": "secondary",
        "retrieval_date": RETRIEVED,
        "retrieval_status": "ok",
        "local_artifact": None,
        "relevant_minigames": [],
        "claims": ["C021"],
    },
    {
        "id": "S03_YOLKFOLK_GAME_ARCHIVE",
        "title": "Yolkfolk.com - Fantastic Dizzy game archive page",
        "url": "https://yolkfolk.com/game/fantastic-dizzy-the-fantastic-adventures-of-dizzy/",
        "author_or_org": "Yolkfolk community",
        "publication_date": "n.d.",
        "platform": "NES / 16-bit",
        "game_edition": "mixed (NES original 100 stars / later 250-star releases noted)",
        "content_type": "community_archive_index",
        "description": "Lists activities: Puzzle Swap, The Mine Cart Ride, Bubble Dizzy, The Archery Game, "
                       "Dizzy Down the Rapids, Showdown in Zaks' Tower, Puzzle Hole (unused). Lists NES map "
                       "categories (Beach Area, Blackheart's Pirate Ship, Bubble Dizzy, Graveyard, Keldor Town, "
                       "Keldor Castle, Mine Area, Mine Cart Ride, Other Side, Rapids - NES only, Road, "
                       "Yolkfolk Village, Treehouses, Zaks' Castle). All NES map links currently point to a "
                       "placeholder SVG (assets/images/placeholders/generic.svg), so no map images were retrievable. "
                       "Mentions original NES cartridge has 100 magic stars while other versions have 250 and that "
                       "the Aladdin Deck Enhancer release updated features; no Green Dizzy/Superior/tools mentioned.",
        "reliability": "community_index",
        "source_class": "community_generated",
        "retrieval_date": RETRIEVED,
        "retrieval_status": "ok_but_map_links_placeholders",
        "local_artifact": None,
        "relevant_minigames": ["mine_cart", "bubble_dizzy", "archery", "rapids", "zaks_tower", "puzzle_swap"],
        "claims": ["C006", "C007", "C010", "C011"],
    },
    {
        "id": "S04_TSR_FAQ_ATARIHQ",
        "title": "The Fantastic Adventures of Dizzy FAQ by |tsr (k.gifford), 1998 (AtariHQ mirror)",
        "url": "https://atarihq.com/tsr/faqs/dizzy.txt",
        "author_or_org": "|tsr / k.gifford",
        "publication_date": "1998-09-06 (credits 1998-04-02, 1998-09-05)",
        "platform": "NES",
        "game_edition": "covers both Gold (100 stars) and Aladdin (250 stars) explicitly",
        "content_type": "text_faq_walkthrough",
        "description": "Classic FAQ explicitly distinguishing the gold cartridge (100 stars, slower Dizzy, "
                       "4 mine elevator machines) from the Aladdin cartridge (250 stars, faster walking, simplified "
                       "inventory, one elevator control machine activated by a nearby item so all elevators work). "
                       "Archery controls quoted: 'Press A to shoot and B to duck down and avoid shots.' Shooting "
                       "fills the bottom meter; full white wins and allows castle entry. Mine-cart: avoid dead ends "
                       "and oncoming trolls; four exits in encounter order: (1) another part of the mine, (2) beach "
                       "right of ocean, (3) below Zaks' castle, (4) town (skull-motif key on gold / gravedigger's "
                       "spade on Aladdin). Rapids: hop into barrel on Silver River from Bridge St., avoid crocodiles "
                       "and two trolls, finish near waterfall (pickaxe gold / barrel of rum Aladdin). Bubble: dropped "
                       "from Blackheart's ship, ride air bubbles to surface before oxygen runs out, lands on island. "
                       "Zaks' Tower final battle: jump platforms avoiding bouncing balls; jump over Zaks' magic flame "
                       "so it hits mirror and rebounds to kill Zaks. Puzzle Swap: sliding puzzle spelled verse, timer, "
                       "extra life.",
        "reliability": "high_for_its_era_secondary",
        "source_class": "secondary",
        "retrieval_date": RETRIEVED,
        "retrieval_status": "ok",
        "local_artifact": None,
        "relevant_minigames": ["mine_cart", "bubble_dizzy", "archery", "rapids", "zaks_tower", "puzzle_swap"],
        "claims": ["C001", "C003", "C004", "C005", "C006", "C007", "C008", "C012"],
    },
    {
        "id": "S05_SAMSOLUTIONS_WALKTHROUGH",
        "title": "Dizzy's Domain - Fantastic Adventures of Dizzy fan walkthrough",
        "url": "https://www.samsolutions.co.uk/dizzy/hints/fan-walk.htm",
        "author_or_org": "Dizzy's Domain (fan site)",
        "publication_date": "n.d.",
        "platform": "NES (notes other versions)",
        "game_edition": "NES Gold 1991 and Aladdin 1993 distinguished",
        "content_type": "fan_walkthrough",
        "description": "Distinguishes 1991 gold (100 stars) and 1993 Aladdin (250 stars, faster Dizzy, simplified "
                       "inventory, terrain/item changes). Repeats archery wording 'Press A to shoot and B to duck "
                       "down and avoid shots', four mine-cart exits (mine, beach right of ocean, below Zaks' castle "
                       "with sliding puzzle, town/gravedigger's spade), rapids barrel route, Bubble oxygen goal, "
                       "and Zaks' Tower bounce/mirror fight.",
        "reliability": "secondary_mirror_of_tsr_faq",
        "source_class": "secondary",
        "retrieval_date": RETRIEVED,
        "retrieval_status": "ok",
        "local_artifact": None,
        "relevant_minigames": ["mine_cart", "bubble_dizzy", "archery", "rapids", "zaks_tower", "puzzle_swap"],
        "claims": ["C001", "C003", "C005", "C007"],
    },
    {
        "id": "S06_MOGELPOWER_20837",
        "title": "Mogelpower cheat/walkthrough mirror id=20837",
        "url": "https://www.mogelpower.de/cheats/loesung.php?id=20837",
        "author_or_org": "mogelpower.de mirror",
        "publication_date": "n.d.",
        "platform": "NES",
        "game_edition": "unknown (not retrievable)",
        "content_type": "walkthrough_mirror",
        "description": "HTTP 404 Not Found at retrieval time; no content retrieved. Recorded as unavailable lead.",
        "reliability": "unavailable",
        "source_class": "secondary",
        "retrieval_date": RETRIEVED,
        "retrieval_status": "http_404_not_found",
        "local_artifact": None,
        "relevant_minigames": ["rapids", "bubble_dizzy", "mine_cart", "archery", "zaks_tower", "puzzle_swap"],
        "claims": [],
    },
    {
        "id": "S07_SPEEDRUN_GUIDE_FYG9V",
        "title": "Speedrun.com guide fyg9v - Beginner's Route (100 Star/Blue Version, NES)",
        "url": "https://www.speedrun.com/it-IT/the_fantastic_adventures_of_dizzy/guides/fyg9v",
        "author_or_org": "Speedrun.com community",
        "publication_date": "n.d.",
        "platform": "NES",
        "game_edition": "100 Star / Blue (Gold) version",
        "content_type": "speedrun_route_guide",
        "description": "Direct fetch returned HTTP 403 Forbidden. Search-index excerpt identifies a 100 Star/Blue "
                       "(gold) beginner route; not used as Aladdin evidence.",
        "reliability": "unavailable_direct_403",
        "source_class": "community_generated",
        "retrieval_date": RETRIEVED,
        "retrieval_status": "http_403_forbidden",
        "local_artifact": None,
        "relevant_minigames": ["mine_cart", "rapids", "bubble_dizzy", "archery"],
        "claims": ["C002"],
    },
    {
        "id": "S08_SPEEDRUN_SITE_AND_FORUM_SEARCH",
        "title": "Speedrun.com The Fantastic Adventures of Dizzy boards/forum (search-indexed summary)",
        "url": "https://www.speedrun.com/the_fantastic_adventures_of_dizzy",
        "author_or_org": "Speedrun.com community (route posts by faddy91, yojc, BagOfMagicFood comments)",
        "publication_date": "2021-2025 (community posts)",
        "platform": "NES",
        "game_edition": "Aladdin (Red, 250 stars) primary category; PAL and gold/blue also discussed",
        "content_type": "speedrun_forum_and_comments",
        "description": "Search-indexed summaries: Aladdin/Red version is the main speedrun category (250 stars, "
                       "one elevator control machine vs four gold); route order roughly extras -> rapids -> "
                       "pirate ship/Bubble -> mine cart -> archery. Comments describe bubble hovering by holding A "
                       "during pop, mine cart shortcut hitting last deadly obstacle at bottom drops to Bridge "
                       "Street skull key/shovel, and route variations. Modern guide/search snippets claim B "
                       "shoots/A ducks for archery (contradicted by ROM+emulator).",
        "reliability": "community_secondary_search_summary",
        "source_class": "community_generated",
        "retrieval_date": RETRIEVED,
        "retrieval_status": "search_index_only",
        "local_artifact": None,
        "relevant_minigames": ["mine_cart", "bubble_dizzy", "rapids", "archery", "puzzle_swap"],
        "claims": ["C002", "C013", "C014", "C015"],
    },
    {
        "id": "S09_VIZZED_RCARTER2",
        "title": "Vizzed The Fantastic Adventures of Dizzy NES page and rcarter2 walkthrough (search-indexed)",
        "url": "https://www.vizzed.com/play/the-fantastic-adventures-of-dizzy-nes-48077",
        "author_or_org": "rcarter2 / Vizzed",
        "publication_date": "n.d.",
        "platform": "NES",
        "game_edition": "Gold cartridge ruleset (describes 100 stars and four mine elevator controls)",
        "content_type": "walkthrough_secondary",
        "description": "Direct page fetch returned only play-page metadata (no walkthrough). Search-index summary "
                       "describes a 100-star gold-cartridge walkthrough and states 'B shoots, A ducks' for archery; "
                       "treat as gold-edition comparative source, not Aladdin authority.",
        "reliability": "secondary_gold_edition",
        "source_class": "secondary",
        "retrieval_date": RETRIEVED,
        "retrieval_status": "page_metadata_only_search_summary_for_walkthrough",
        "local_artifact": None,
        "relevant_minigames": ["mine_cart", "bubble_dizzy", "rapids", "archery", "zaks_tower", "puzzle_swap"],
        "claims": ["C002", "C016"],
    },
    {
        "id": "S10_RYANMALLON_DIZZY_GITHUB",
        "title": "RyanMallon/dizzy - reverse-engineering tools for Fantastic Dizzy",
        "url": "https://github.com/RyanMallon/dizzy",
        "author_or_org": "Ryan Mallon",
        "publication_date": "n.d. (GitHub repository)",
        "platform": "DOS (README limitation)",
        "game_edition": "Fantastic Dizzy DOS (1991)",
        "content_type": "reverse_engineering_tools",
        "description": "README limitation quoted: 'The tools work with the DOS version of the game.' Tools: "
                       "unpack.py/repack.py (DIZZY.NDX+DIZZY.RES chunk extraction/repack, 16-bit chunk IDs, "
                       "out/file_<chunk_id>_<file_index>.bin), sprite_view.py (5 sprite sets), stage_view.py "
                       "(.stg stages with layers), dizzy_pack.py, chunks.txt. Public-domain reuse note. No NES "
                       "support, no Green Dizzy references, no external links.",
        "reliability": "primary_tool_readme_but_wrong_platform",
        "source_class": "community_generated",
        "retrieval_date": RETRIEVED,
        "retrieval_status": "ok",
        "local_artifact": None,
        "relevant_minigames": [],
        "claims": ["C017"],
    },
    {
        "id": "S11_GREEN_DIZZY_RETRO_REPLAY",
        "title": "Green Dizzy ROM hack entry (Retro Replay / ROMhacking mirror)",
        "url": "https://retro-replay.com/romhacking/hacks/green-dizzy/",
        "author_or_org": "Berion (hack author); Retro Replay listing",
        "publication_date": "v1.1, 2008-06-26 (modified 2016-02-16)",
        "platform": "NES",
        "game_edition": "NES 1991 NTSC/U base (not the Aladdin 1993 target)",
        "content_type": "romhack_listing",
        "description": "Complete hack by Berion: 'Redesigned all locations in game, changed several colors, few "
                       "tiles and key items/stars position.' Required base ROM named 'Fantastic Adventures of Dizzy, "
                       "The (USA) (Unl).nes - NOINTRO'; listing gives CRC32 59318584, MD5 FE4E19F31ADACFD9FEDC8AE6FBEB1E06, "
                       "SHA-1 8700CB469BA4E0F7BBC04A6AB6F6CE06D9009513, SHA-256 "
                       "6AC7F74D73D1D6937AF1D9D25AD9F2931ED935AE820465F5A44D4A71BE613C79. No attached README; "
                       "credits not mentioned on this listing.",
        "reliability": "community_listing",
        "source_class": "community_generated",
        "retrieval_date": RETRIEVED,
        "retrieval_status": "ok",
        "local_artifact": None,
        "relevant_minigames": [],
        "claims": ["C018"],
    },
    {
        "id": "S12_GREEN_DIZZY_PEGASUS_FORUM",
        "title": "Pegasus Gry forum thread 'The Fantastic Adventures of Dizzy - Green Dizzy' (print view)",
        "url": "https://forum.pegasus-gry.com/index.php?action=printpage;topic=1153.0",
        "author_or_org": "Berion / Dizzy9 and forum members",
        "publication_date": "thread started 2009-05-19",
        "platform": "NES",
        "game_edition": "NES 1991 NTSC/U base (NINJA2 .rup for 1991 NTSC/U; .ips generic) - not Aladdin",
        "content_type": "forum_technical_posts",
        "description": "Credits Chronix (program + explanation of in-game bitmap compression algorithm and "
                       "Codemasters-logo decompression tool), Grimm (map editor, Poogie movement reverse-engineering, "
                       "ASM mods), FFGriever (rewrote/improved Chronix tool; can crash on diamonds), Dr00id88 "
                       "(furball immobilization and crossbow fix 'May the ASM6502 be with you!'), Dizzy9 (helped find "
                       "data tables for level redesign), Berion (author: redesign, star/item moves, palettes, start "
                       "conditions, mine-cart speed maxed 'Zwiększona do maksimum prędkość wagoników', unused music "
                       "module, dialog edits, Poogie no longer runs in air). Archive contains NINJA2 .rup patch for "
                       "the 1991 NTSC/U version and a simpler .ips; MD5 validation rejects betas/overdumps/later "
                       "releases (no MD5 value stated in text). Links: youtube mine-cart video vmpQdcP5l00, "
                       "romhacking.net hacks/413, mirror rar on konsole.cdrinfo.pl. No source repository.",
        "reliability": "primary_community_credits_but_1991_base",
        "source_class": "community_generated",
        "retrieval_date": RETRIEVED,
        "retrieval_status": "ok",
        "local_artifact": None,
        "relevant_minigames": ["mine_cart", "archery"],
        "claims": ["C018", "C019"],
    },
    {
        "id": "S13_SUPERIOR_VITNO",
        "title": "Fantastic Dizzy Superior, 'Fantastic Adventures of Dizzy' NES Hack Work In Progress (Vintage is The New Old)",
        "url": "https://vitno.org/2018/01/12/fantastic-dizzy-superior-fantastic-adventures-of-dizzy-nes-hack-work-in-progress/",
        "author_or_org": "Vintage is The New Old (about Łukasz Kur's hack)",
        "publication_date": "2018-01-12",
        "platform": "NES",
        "game_edition": "multi-variant hack (Red/Blue/Green/White), not target Aladdin cartridge",
        "content_type": "news_article",
        "description": "Announces Fantastic Dizzy Superior by Łukasz Kur, planned as IPS patch only (no source "
                       "code/tools publicly released). Features: improved 'Red' engine (faster walking, better "
                       "inventory handling), 3-slot saves, inventory improvements, glove customization, Techs, "
                       "difficulty settings, achievements, cheats, extra tracks, NTSC/PAL/Pegasus support. Links only "
                       "to Facebook groups/blog; no public source repository.",
        "reliability": "secondary_news_article",
        "source_class": "community_generated",
        "retrieval_date": RETRIEVED,
        "retrieval_status": "ok",
        "local_artifact": None,
        "relevant_minigames": [],
        "claims": ["C022"],
    },
    {
        "id": "S14_WORLD_OF_LONGPLAYS_750",
        "title": "NES Longplay [750] The Fantastic Adventures of Dizzy (World of Longplays, Lemmy556)",
        "url": "https://www.youtube.com/watch?v=fha8FEynhfs",
        "author_or_org": "World of Longplays / Lemmy556",
        "publication_date": "n.d. (video 1:26:47)",
        "platform": "NES",
        "game_edition": "USA Aladdin Compact Cartridge (RED) version, 250 stars",
        "content_type": "video_playthrough",
        "description": "Search-index description explicitly states USA Aladdin Compact Cartridge (RED) version with "
                       "250 stars; video may use save states. Supplementary visual reference only; not used for "
                       "internal state or collision evidence (video frames were not downloaded).",
        "reliability": "visual_reference_only",
        "source_class": "visual_only",
        "retrieval_date": RETRIEVED,
        "retrieval_status": "search_index_description_only",
        "local_artifact": None,
        "relevant_minigames": ["mine_cart", "bubble_dizzy", "archery", "rapids", "zaks_tower", "puzzle_swap"],
        "claims": ["C007"],
    },
    {
        "id": "S15_GEMEPIC",
        "title": "gemepic.com",
        "url": "https://gemepic.com/",
        "author_or_org": "gemepic.com",
        "publication_date": "n.d.",
        "platform": "unknown",
        "game_edition": "unknown",
        "content_type": "website",
        "description": "HTTP 403 Forbidden at retrieval time; no Dizzy content retrieved. Recorded as failed access.",
        "reliability": "unavailable",
        "source_class": "secondary",
        "retrieval_date": RETRIEVED,
        "retrieval_status": "http_403_forbidden",
        "local_artifact": None,
        "relevant_minigames": [],
        "claims": [],
    },
    {
        "id": "S16_DATACRYSTAL_TCRF",
        "title": "DataCrystal wiki (TCRF mirror) - The Fantastic Adventures of Dizzy",
        "url": "https://datacrystal.tcrf.net/w/index.php?oldid=23808&title=The_Fantastic_Adventures_of_Dizzy",
        "author_or_org": "DataCrystal / TCRF contributors",
        "publication_date": "n.d.",
        "platform": "NES",
        "game_edition": "unknown (not retrievable)",
        "content_type": "rom_data_wiki",
        "description": "HTTP 403 Forbidden at retrieval time; potential ROM map/RAM map source not retrieved.",
        "reliability": "unavailable",
        "source_class": "community_generated",
        "retrieval_date": RETRIEVED,
        "retrieval_status": "http_403_forbidden",
        "local_artifact": None,
        "relevant_minigames": [],
        "claims": [],
    },
]

CLAIMS: list[dict[str, Any]] = [
    {
        "id": "C001", "text": "Archery mini-game controls: A = shoot, B = duck.",
        "source_ids": ["S04_TSR_FAQ_ATARIHQ", "S05_SAMSOLUTIONS_WALKTHROUGH"],
        "minigame": "archery", "bank": 11, "edition": "NES (both; wording from 1998 multi-edition FAQ)",
        "platform": "NES", "confidence": "high_after_rom_check",
        "verification_status": "EMULATOR_CONFIRMED",
        "rom_evidence": "bank11 $9227-$926E: bit $40 (B) held moves player y $A3 +3/tick toward $C4 (clamped) and zeroes velocities $63/$64 ($9231-$9248) = duck; at $A3==$AC, bit $80 (A) with B not held sets latch $78=1, plays sfx 8 and calls $9189 which starts projectile timer $6C/$6D/$6E ($9252-$926E, $9189-$9227) = shoot.",
        "implementation_location": "engine _mg_tick_bank11 / v0.20 controls documentation; engine maps raw input bits directly ($40 duck, $80 shoot)",
        "emulator_evidence": "controlled_bank11_controls_ab (Phase 40-43): arg=1, A held ticks 204-205 -> $78=1 and projectile timer $6C starts at 24 (from $19 initiated, decremented by draw timer); B held ticks 224-232 -> $A3 steps 172,175,178,...,196 ($C4) and clamps, $78 stays 0.",
        "notes": "Old FAQ wording matches Aladdin ROM; modern guide wording (C002) is contradicted."
    },
    {
        "id": "C002", "text": "Archery mini-game controls: B = shoot, A = duck (Speedrun guide/Vizzed summary).",
        "source_ids": ["S07_SPEEDRUN_GUIDE_FYG9V", "S08_SPEEDRUN_SITE_AND_FORUM_SEARCH", "S09_VIZZED_RCARTER2"],
        "minigame": "archery", "bank": 11, "edition": "sources target Gold/Blue 100-star or generic",
        "platform": "NES", "confidence": "low",
        "verification_status": "CONTRADICTED_BY_ROM",
        "rom_evidence": "bank11 $9231-$926E and $9189-$9227: bit $40 (B) is duck only (velocity zero, y->$C4); bit $80 (A) triggers projectile via $9189. No path maps B to shooting; arg=1 main gameplay verified dynamically.",
        "implementation_location": "same as C001",
        "emulator_evidence": "controlled_bank11_controls_ab: A triggers $6C projectile timer; B only raises $A3 toward $C4.",
        "notes": "Probable inversion/edition confusion in modern summaries."
    },
    {
        "id": "C003", "text": "Mine Cart Ride has four exits with distinct route outcomes: (1) another part of the mine, (2) beach right of the ocean, (3) area below Zaks' castle, (4) town / gravedigger's spade on Aladdin (skull key on gold).",
        "source_ids": ["S04_TSR_FAQ_ATARIHQ", "S05_SAMSOLUTIONS_WALKTHROUGH"],
        "minigame": "mine_cart", "bank": 13, "edition": "both (item differences noted)",
        "platform": "NES", "confidence": "medium-high",
        "verification_status": "PARTIALLY_CONFIRMED",
        "rom_evidence": "bank13 $82A3-$8345 selects four result codes from map_col/x branches: result1 cols $DC-$DF & x=$82 -> stub 0x7D room 0x2E (underground mine near disused railway track); result2 cols $70/$71/$72/$74 & x=$62 (y-=5) -> stub $E29B room 0x12 + item.flag_03D7=2; result3 cols $19-$1C & x=$42 -> stub $E2B5 room 0x18 (clears accel/vel $CF/$D0/$D1); result4 cols<$08 -> stub default path (room 0x1E, wx16, y29, accel=30), identical stub path to crash result0 ($E2D2-$E2F5). External 'town/gravedigger spade' corresponds to room 0x1E path item context not directly in stub; four ROM result codes exist and are confirmed, but external encounter-order mapping and item descriptions are not fully proven from stub bytes alone. External exit 2 'beach' vs ROM room 0x12 item flag context partially matches; exit 4 shares default crash destination room 0x1E in stub.",
        "implementation_location": "engine _mg20_bank13_outcome / _mg20_tick_bank13 phases 9/10/12/14 + existing _invoke_special_entry 0x7D",
        "emulator_evidence": "controlled_minigame_bank13_result1 (result1 room 0x2E tick 217); Phase40-43 controlled_bank13_exit2/exit3/exit4/crash captures",
        "notes": "Route topology/track data $9E88 now modeled; external statement verified for code branches, not for walkthrough narrative."
    },
    {
        "id": "C004", "text": "Bubble Dizzy: after walking off Blackheart's ship plank, ride air bubbles upward to the surface before oxygen runs out; success lands on an ocean island.",
        "source_ids": ["S04_TSR_FAQ_ATARIHQ", "S05_SAMSOLUTIONS_WALKTHROUGH"],
        "minigame": "bubble_dizzy", "bank": 10, "edition": "both (Aladdin requires action-stage stars)",
        "platform": "NES", "confidence": "medium",
        "verification_status": "PARTIALLY_CONFIRMED",
        "rom_evidence": "bank10 HUD string OXYGEN in screenshot; $9B=$C0 at entry ($800F-$8013), health drain $839B-$83AB when frame&$3F in {0,$14,$28}; death phase $822A-$8294 result0 room 0x1A; surface/ending phase $82AA-$8380 result1 room 0x12. Cutscene $8A82-$8D4C implements ship/plank intro. Bubble-riding mechanic details and island destination narrative are not fully identified in validated runtime.",
        "implementation_location": "engine v0.19 core timers/endings; v0.20 evidence index (cutscene/main bodies classified residual)",
        "emulator_evidence": "controlled_minigame_bank10_entry (612 ticks; covers entry + arrival in cutscene $8A82 state: A2=$58,A3=$50,2C=10,46=6 at tick 232).",
        "notes": "Oxygen drain rate bits confirmed; bubble entity physics remains residual."
    },
    {
        "id": "C005", "text": "Dizzy Down the Rapids: Dizzy hops into a barrel on the Silver River, avoids crocodiles and two trolls (one throwing debris, one in a barrel), and finishes near the waterfall.",
        "source_ids": ["S04_TSR_FAQ_ATARIHQ", "S05_SAMSOLUTIONS_WALKTHROUGH"],
        "minigame": "rapids", "bank": 14, "edition": "both (reward pickaxe gold / barrel of rum Aladdin)",
        "platform": "NES", "confidence": "medium",
        "verification_status": "PARTIALLY_CONFIRMED",
        "rom_evidence": "bank14 entry $8001-$8087 sets health $9B=meter<<1, scroll $4E=$06/$4F=$18/$0F=0, player (0x10,0x34); $8E0C-$92FF movement/collision map $AC53 (DFE0); exit corridors left/right results 2/3 at $80AD-$8108; barrel/entity vars $76/$6C/$65-$73, spawn gate $83B1/$8411/$8485; mode $8A drain $81DC; result2 stub 0x7E room 0x1F (50,1), result3 room 0x1D (20,1), result0 room 0x13. External crocodile/troll specifics and waterfall reward narrative not fully verified.",
        "implementation_location": "engine v0.19 exits/mode8A/health; Phase40-43 evidence.",
        "emulator_evidence": "controlled_minigame_bank14_entry (moves A2 16->96, A3 52->120 with $76 entity active from tick ~398); controlled_minigame_bank14_result2/result3 captures.",
        "notes": "Map/exit/mode logic confirmed; obstacle entity details partially modeled."
    },
    {
        "id": "C006", "text": "Showdown in Zaks' Tower: climb platforms avoiding bouncing evil balls; at the top jump over Zaks' magic flame so it reflects off a mirror and kills Zaks.",
        "source_ids": ["S04_TSR_FAQ_ATARIHQ", "S05_SAMSOLUTIONS_WALKTHROUGH"],
        "minigame": "zaks_tower", "bank": 9, "edition": "both; 100/250 star barrier requirement",
        "platform": "NES", "confidence": "medium",
        "verification_status": "PARTIALLY_CONFIRMED",
        "rom_evidence": "MesenCE screenshot bank9 shows purple tower interior with platforms/spikes and SCORE/DAMAGE/LIVES HUD. bank9 implements side-scrolling movement/jump ($8C2B-$8C64, $8A7D-$8C65), tile collision $8CE0 via $E08A/collision-bits $8CC6, bouncing hazards $860C/$8710 and moving hazard $877B-$896B, death/respawn $83A0-$841A, goal $8347-$835D at map_col $96 & x<$1E. Mirror/Zaks finale sequencing not explicitly matched to a routine in this bank within current validation.",
        "implementation_location": "engine v0.19 bank9 core + v0.20 collision/hazard helpers",
        "emulator_evidence": "controlled_minigame_bank9_entry (screenshot tower; gameplay ticks 234-632 show player move/scroll/hazard spawn at tick 632 $69=1,$6A=70,$6B=153).",
        "notes": "Core platforming/hazards confirmed; mirror boss narrative unverified."
    },
    {
        "id": "C007", "text": "Gold cartridge (1991) has 100 stars, slower Dizzy, original inventory ordering, four mine elevator machines, original terrain/item placement; Aladdin cartridge (1993) has 250 stars, faster Dizzy, simplified inventory, one elevator machine activated by nearby item then all elevators work, small terrain and item placement changes (wrench Aladdin-only, medicine in Grand Dizzy's house, salt on beach, etc.).",
        "source_ids": ["S04_TSR_FAQ_ATARIHQ", "S05_SAMSOLUTIONS_WALKTHROUGH", "S03_YOLKFOLK_GAME_ARCHIVE", "S14_WORLD_OF_LONGPLAYS_750"],
        "minigame": "all", "bank": None, "edition": "Gold vs Aladdin comparison",
        "platform": "NES", "confidence": "high for edition distinction; medium for each detail",
        "verification_status": "PARTIALLY_CONFIRMED",
        "rom_evidence": "Target ROM SHA-256 6bc07e1f... and header identify USA Aladdin Compact Cartridge (mapper71, 256KiB PRG, CHR-RAM 8KiB, vertical); PRG CRC32 F732C8FD matches NesCartDB ALG-DZ PRG0. Edition-specific tables (star count, elevator gate logic, item placement) exist in IR world graph/flags; full 250-star count and every terrain delta were not exhaustively re-derived in Phase 40-43. Gold edition ROM is not present in the workspace, so gold claims are EDITION_MISMATCH/UNVERIFIED from ROM.",
        "implementation_location": "world_graph / item gating extensions (inherited); research version_comparison.json",
        "emulator_evidence": "Target ROM boot in MesenCE: NES2.0 mapper71 sub0, PRG 256KB, CHR RAM 8KB, Vertical mirroring; file/PRG CRC32 computed.",
        "notes": "Do not import gold-only claims into Aladdin model without ROM check."
    },
    {
        "id": "C008", "text": "Puzzle Swap: sliding puzzle spelling 'Hocus pocus / Busy wizzy / Conjure up / Another Dizzy' before time runs out for an extra life; multiple locations including Exit 3 of mine carts.",
        "source_ids": ["S04_TSR_FAQ_ATARIHQ", "S03_YOLKFOLK_GAME_ARCHIVE"],
        "minigame": "puzzle_swap", "bank": None, "edition": "both (locations differ gold/Aladdin)",
        "platform": "NES", "confidence": "medium",
        "verification_status": "UNVERIFIED",
        "rom_evidence": "Not among the five implemented special-entry mini-game banks 9/10/11/13/14 (stubs 0x7B-0x7F). Special stub 0x7A / bank12 screen body remains classified residual in IR; Puzzle Swap may be represented there or in another room mechanism, not established in Phase 40-43.",
        "implementation_location": "none (unresolved P2427-U01 0x7A)",
        "emulator_evidence": None,
        "notes": "Listed in external sources and IR unresolved; no ROM routine identified."
    },
    {
        "id": "C009", "text": "Yolkfolk states original NES cartridge has 100 magic stars while later versions have 250.",
        "source_ids": ["S03_YOLKFOLK_GAME_ARCHIVE"],
        "minigame": "all", "bank": None, "edition": "edition summary",
        "platform": "NES", "confidence": "medium",
        "verification_status": "PARTIALLY_CONFIRMED",
        "rom_evidence": "Target is the 1993 Aladdin Compact Cartridge; sources S04/S05/S14 consistently identify it as 250 stars. Direct ROM star-count enumeration not repeated in Phase 40-43.",
        "implementation_location": "research/version_comparison.json",
        "emulator_evidence": None,
        "notes": "Terminology differs (Yolkfolk 'original NES' = 1991 gold)."
    },
    {
        "id": "C010", "text": "NES map category list includes Bubble Dizzy, Mine Cart Ride, The Rapids (NES only), and others; map images available on Yolkfolk.",
        "source_ids": ["S03_YOLKFOLK_GAME_ARCHIVE"],
        "minigame": "all", "bank": None, "edition": "NES",
        "platform": "NES", "confidence": "low_for_maps",
        "verification_status": "UNVERIFIED",
        "rom_evidence": "Yolkfolk NES map links at retrieval all pointed to placeholder SVG assets/images/placeholders/generic.svg; no map images existed to compare against ROM room/collision map layouts.",
        "implementation_location": "none",
        "emulator_evidence": None,
        "notes": "No external maps preserved; internal ROM maps (bank maps $97E4/$9BBB/$9E88/$AC53) used instead."
    },
    {
        "id": "C011", "text": "The Rapids mini-game is NES-only (not on 16-bit versions).",
        "source_ids": ["S03_YOLKFOLK_GAME_ARCHIVE"],
        "minigame": "rapids", "bank": 14, "edition": "12-bit vs 16-bit",
        "platform": "NES", "confidence": "medium",
        "verification_status": "UNVERIFIED",
        "rom_evidence": "Bank14 exists as a distinct minigame stub 0x7E in the target NES ROM with river/rapids-like screenshot (bridge/water/barrel) and exit stubs; no 16-bit ROM available for comparison.",
        "implementation_location": "bank14 evidence",
        "emulator_evidence": "controlled_minigame_bank14_entry screenshot",
        "notes": "Edition/platform comparison cannot be cross-checked without non-NES ROMs."
    },
    {
        "id": "C012", "text": "Archery meter fills as you shoot people; when completely white you win and can enter the castle; taking hits loses meter / time constraints.",
        "source_ids": ["S04_TSR_FAQ_ATARIHQ", "S05_SAMSOLUTIONS_WALKTHROUGH"],
        "minigame": "archery", "bank": 11, "edition": "both",
        "platform": "NES", "confidence": "medium-high",
        "verification_status": "PARTIALLY_CONFIRMED",
        "rom_evidence": "bank11 OAM health/meter pips $0221-$0240 drawn by $850E/$8523 from $0537 (8 segments, 4 start); $8C30 INC $0537 on target hit (cap 8) + $83=10; $0537==8 at $81E2 starts fail countdown $0539=1 -> $8C result0; success countdown $841F-$84A7 with $7C/$79 reaching result1. Mapping of $0537 to 'meter' vs damage is inverted from external phrasing (hits on Dizzy increase counter toward fail?), needs further target/hit validation.",
        "implementation_location": "engine v0.19 bank11 fail/success countdowns; v0.20 controls evidence",
        "emulator_evidence": "controlled_bank11_controls_ab shows $0537 stays 4 across A/B tests; alt-mode capture shows result0 at $60=$3C.",
        "notes": "Exact target hit routing is part of residual $8BCD-$9011 analysis."
    },
    {
        "id": "C013", "text": "Aladdin version (Red) is the main speedrun category; 250 stars and one elevator control machine vs four on gold.",
        "source_ids": ["S08_SPEEDRUN_SITE_AND_FORUM_SEARCH"],
        "minigame": "all", "bank": None, "edition": "Aladdin/Red vs Gold/Blue",
        "platform": "NES", "confidence": "medium-high",
        "verification_status": "PARTIALLY_CONFIRMED",
        "rom_evidence": "Target cartridge identity matches Aladdin ALG-DZ (PRG CRC32 F732C8FD); one-machine elevator logic/world states exist in IR but not re-audited end-to-end in Phase 40-43.",
        "implementation_location": "IR elevator.* variables / mine scripts (inherited)",
        "emulator_evidence": None,
        "notes": "Edition identified; star count not re-enumerated."
    },
    {
        "id": "C014", "text": "Bubble mini-game: holding A while a bubble pops lets Dizzy hover ~1 extra second; bubble-burst timers reset when stepping off.",
        "source_ids": ["S08_SPEEDRUN_SITE_AND_FORUM_SEARCH"],
        "minigame": "bubble_dizzy", "bank": 10, "edition": "NES (gold/blue comments?)",
        "platform": "NES", "confidence": "low",
        "verification_status": "UNVERIFIED",
        "rom_evidence": "Not verified against bank10 disassembly in Phase 40-43; bank10 cutscene/main entity physics residual.",
        "implementation_location": "none",
        "emulator_evidence": None,
        "notes": "Forum comment summary; might describe gold/blue differences; requires target-ROM test."
    },
    {
        "id": "C015", "text": "Mine-cart shortcut: hitting the last deadly obstacle while the cart is at the very bottom of the screen drops Dizzy onto the skull key/shovel on Bridge Street like a successful exit.",
        "source_ids": ["S08_SPEEDRUN_SITE_AND_FORUM_SEARCH"],
        "minigame": "mine_cart", "bank": 13, "edition": "comment mentions skull key/shovel",
        "platform": "NES", "confidence": "low",
        "verification_status": "PARTIALLY_CONFIRMED",
        "rom_evidence": "bank13 main loop $811C: state $6E set to $28 (outcome) when player y $A3 >= $C0 OR when collision/obstacle sets $6E=1 and $8693 advances state to $28; at $82A3 outcome branches depend on map_col and x. Result4 cols<$08 shares default stub path with crash (room 0x1E). Whether low-y crash can map to exit result requires route/map simulation; code structure is consistent with a low-position outcome entering the normal exit table, but exact shortcut condition not yet dynamically captured.",
        "implementation_location": "engine v0.20 _mg20_tick_bank13 state transitions",
        "emulator_evidence": "controlled_bank13_exit2/3/4 captures (Phase 40-43); crash capture",
        "notes": "Further route simulation or capture needed for exact shortcut verification."
    },
    {
        "id": "C016", "text": "Vizzed rcarter2 walkthrough describes 100-star gold cartridge rules and four separate mine elevator controls.",
        "source_ids": ["S09_VIZZED_RCARTER2"],
        "minigame": "all", "bank": None, "edition": "Gold (100 stars)",
        "platform": "NES", "confidence": "high_for_gold_only",
        "verification_status": "EDITION_MISMATCH",
        "rom_evidence": "Target ROM is Aladdin ALG-DZ (PRG CRC32 F732C8FD, SHA256 6bc07e1f...), not the 100-star gold release; gold details must not be merged into Aladdin model.",
        "implementation_location": "research/version_comparison.json",
        "emulator_evidence": None,
        "notes": "Comparative source only."
    },
    {
        "id": "C017", "text": "RyanMallon/dizzy tools work with the DOS version of Fantastic Dizzy, not the NES version.",
        "source_ids": ["S10_RYANMALLON_DIZZY_GITHUB"],
        "minigame": "all", "bank": None, "edition": "DOS 1991",
        "platform": "DOS", "confidence": "high",
        "verification_status": "EDITION_MISMATCH",
        "rom_evidence": "Repository README explicitly restricts tools to DOS version; formats DIZZY.NDX/.RES chunks and .stg stages are not present in NES PRG bank layout; no code imported.",
        "implementation_location": "none (not imported)",
        "emulator_evidence": None,
        "notes": "Conceptual techniques noted only; incompatible with NES ROM."
    },
    {
        "id": "C018", "text": "Green Dizzy is a ROM hack based on the 1991 NES gold release (not Aladdin), with different credits/base checksums and modified levels/palettes/mine-cart speed.",
        "source_ids": ["S11_GREEN_DIZZY_RETRO_REPLAY", "S12_GREEN_DIZZY_PEGASUS_FORUM"],
        "minigame": "mine_cart", "bank": 13, "edition": "NES 1991 NTSC/U base (gold)",
        "platform": "NES", "confidence": "high",
        "verification_status": "EDITION_MISMATCH",
        "rom_evidence": "Green Dizzy base ROM listing hashes (CRC32 59318584, MD5 FE4E19F3..., SHA256 6AC7F74D...) differ from target Aladdin SHA256 6bc07e1f..., SHA1 c12fb360d1a7807b81cb9281bb94e916b8536f02, MD5 69e62a47a4279163d9c02d50dd774a98, PRG CRC32 F732C8FD; forum states NINJA2 patch targets 1991 NTSC/U version and rejects betas/overdumps/later releases. Hack credits (Chronix compression, Grimm map editor/Poogie, FFGriever tool, Dr00id88 crossbow fix, Dizzy9 tables, Berion author) concern that base, not Aladdin target; no source code released.",
        "implementation_location": "none (research lead only)",
        "emulator_evidence": None,
        "notes": "Do not apply Green Dizzy offsets/fixes to Aladdin ROM."
    },
    {
        "id": "C019", "text": "Green Dizzy hack includes a crossbow fix and maximal mine-cart speed modification.",
        "source_ids": ["S12_GREEN_DIZZY_PEGASUS_FORUM"],
        "minigame": "archery/mine_cart", "bank": 11, "edition": "NES 1991 NTSC/U base",
        "platform": "NES", "confidence": "medium",
        "verification_status": "EDITION_MISMATCH",
        "rom_evidence": "Pertains to modified 1991-base hack ROM, not target Aladdin; no patch bytes/notes available publicly in retrieved text to map onto Aladdin banks.",
        "implementation_location": "none",
        "emulator_evidence": None,
        "notes": "Research lead only."
    },
    {
        "id": "C020", "text": "NesCartDB ALG-DZ profile: PRG0 row CRC32 F732C8FD (PRG region), mapper 71, vertical mirroring, 256 KB PRG, 8 KB VRAM, PCB ALGNV1-1 Aladdin V2.0, CCU_V2.00, CIC PIC16C54, Samsung KM23C2001 PRG.",
        "source_ids": ["S01_NESCARTDB_554"],
        "minigame": "all", "bank": None, "edition": "Aladdin Compact Cartridge ALG-DZ",
        "platform": "NES", "confidence": "high",
        "verification_status": "ROM_CONFIRMED",
        "rom_evidence": "Working ROM file size 262160 = 16-byte header + 262144 PRG; SHA256 6bc07e1f...; CRC32 whole file 1A93CBFC, CRC32 PRG-only (offset 16..len) F732C8FD, CRC32 PRG+CHR (no header; CHR=0) F732C8FD. iNES/NES2.0 header flags: mapper 71 sub0, vertical mirroring, CHR-RAM 8KB, 256KB PRG. MesenCE stdout: 'File CRC32: 0x1A93CBFC / PRG CRC32: 0xF732C8FD / PRG+CHR CRC32: 0xF732C8FD', 'Mapper: 71 Sub: 0', 'PRG ROM: 256 KB, CHR RAM: 8 KB, Mirroring: Vertical'.",
        "implementation_location": "tools/game_ir/phase40_43_cartridge_check.py + evidence/cartridge/crc32_verification.json",
        "emulator_evidence": "controlled captures capture_stdout.txt (MesenCE rom loader report)",
        "notes": "matches exactly; tool docs list release Nov 1992 while prompt/mfg range says April 1993 - date discrepancy recorded in source_discrepancies.json."
    },
    {
        "id": "C021", "text": "Mapper 71: $8000-$BFFF switchable 16 KiB PRG bank selected by write to $C000-$FFFF; $C000-$FFFF fixed last 16 KiB bank; CHR 8 KiB RAM; no PRG RAM; no bus conflicts; outer 64 KiB bank bits on Aladdin CCU/mapper 232.",
        "source_ids": ["S02_NESDEV_MAPPER71"],
        "minigame": "all", "bank": None, "edition": "hardware reference",
        "platform": "NES", "confidence": "high",
        "verification_status": "PARTIALLY_CONFIRMED",
        "rom_evidence": "Header mapper 71 sub0/CHR RAM 8KB/vertical confirmed; fixed bank 15 acts as $C000-$FFFF (vectors at $FFFA-$FFFF, shared helpers $CB94-$E3xx) and minigame banks 9/10/11/13/14 are switchable 16 KiB banks at $8000-$BFFF as used by stubs ($E1AE writes $C014-$C018 bank register, $E190 writes $C016, etc.). Bus conflicts not tested dynamically; CCU outer-bank register behavior not needed because 256KiB linear mapping works in MesenCE. Bank-select writes in stubs target $C000-$FFFF region addresses $C013-$C018, consistent with documented register range.",
        "implementation_location": "rom_inspector/mappers.py + fixed stub evidence; engine bank extraction helpers",
        "emulator_evidence": "MesenCE execution of all five bank entries reproduces ROM behavior with mapper71 bank writes at $C013-$C018.",
        "notes": "Hardware reference only; no game-specific behavior inferred from mapper doc."
    },
    {
        "id": "C022", "text": "Fantastic Dizzy Superior by Lukasz Kur is distributed as an IPS patch; no public source code or tools were released in retrieved sources.",
        "source_ids": ["S13_SUPERIOR_VITNO"],
        "minigame": "all", "bank": None, "edition": "multi-variant hack",
        "platform": "NES", "confidence": "medium",
        "verification_status": "UNVERIFIED",
        "rom_evidence": "No source/tools found; not applicable to target ROM reconstruction. Recorded as unavailable research lead.",
        "implementation_location": "none",
        "emulator_evidence": None,
        "notes": "Investigation result: no public implementation details; do not spend further effort."
    },
]

# add C023 video reference-only note claim
CLAIMS.append({
    "id": "C023", "text": "A 250-star Aladdin (RED) NES longplay is available as supplementary visual reference (World of Longplays #750, 1:26:47, may use save states).",
    "source_ids": ["S14_WORLD_OF_LONGPLAYS_750"],
    "minigame": "all", "bank": None, "edition": "USA Aladdin Compact Cartridge (RED), 250 stars",
    "platform": "NES", "confidence": "medium",
    "verification_status": "VISUAL_REFERENCE_ONLY",
    "rom_evidence": "Video not downloaded; used only as pointer for visual/timing comparison; no ROM behavior inferred from it.",
    "implementation_location": "none",
    "emulator_evidence": None,
    "notes": "Supplementary; internal state evidence comes from MesenCE captures."
})


def main() -> int:
    CORPUS.mkdir(parents=True, exist_ok=True)
    catalog = {
        "schema": "rom-inspector-external-research-catalog/1",
        "project": "The Fantastic Adventures of Dizzy (NES, USA Aladdin Compact Cartridge, 1993) reconstruction",
        "target_rom_sha256": C.ROM_SHA,
        "retrieval_date": RETRIEVED,
        "policy": "External descriptions are research leads, never engine rules. Every claim carries provenance and "
                  "a verification classification; only ROM/emulator-confirmed behavior is implemented.",
        "sources": SOURCES,
        "failed_accesses": [
            {"source_id": "S06_MOGELPOWER_20837", "status": "http_404_not_found"},
            {"source_id": "S07_SPEEDRUN_GUIDE_FYG9V", "status": "http_403_forbidden"},
            {"source_id": "S15_GEMEPIC", "status": "http_403_forbidden"},
            {"source_id": "S16_DATACRYSTAL_TCRF", "status": "http_403_forbidden"},
            {"url": "https://yolkfolk.com/forum/viewtopic.php?f=22&t=784...", "status": "http_404_not_found"},
            {"url": "https://www.vizzed.com/play/the-fantastic-adventures-of-dizzy-nes-48077",
             "status": "page_metadata_only_no_walkthrough_content"},
            {"url": "https://yolkfolk.com/game/... map images",
             "status": "links_point_to_placeholder_generic.svg"},
        ],
    }
    C.write_json(CORPUS / "source_catalog.json", catalog)

    claims_doc = {
        "schema": "rom-inspector-external-claims/1",
        "target_rom_sha256": C.ROM_SHA,
        "verification_vocabulary": ["ROM_CONFIRMED", "EMULATOR_CONFIRMED", "PARTIALLY_CONFIRMED",
                                     "CONTRADICTED_BY_ROM", "EDITION_MISMATCH", "UNVERIFIED",
                                     "VISUAL_REFERENCE_ONLY"],
        "claims": CLAIMS,
    }
    C.write_json(CORPUS / "external_claims.json", claims_doc)

    discrepancies = {
        "schema": "rom-inspector-external-discrepancies/1",
        "discrepancies": [
            {
                "id": "D01", "topic": "Archery/crossbow button mapping",
                "conflict": "Classic |tsr FAQ and fan mirror say A=shoot, B=duck; Speedrun/Vizzed summaries claim B=shoot, A=duck.",
                "resolution": "Target ROM bank11 $9227-$926E / $9189-$9227 and MesenCE controlled_bank11_controls_ab confirm A=shoot (projectile timer $6C starts, latch $78=1), B=duck ($A3 steps +3/tick to $C4). Classic FAQ is correct for this ROM; modern claim classified CONTRADICTED_BY_ROM.",
                "status": "RESOLVED",
                "evidence": ["C001", "C002", "controlled_bank11_controls_ab"],
            },
            {
                "id": "D02", "topic": "Release date of ALG-DZ",
                "conflict": "NesCartDB page text lists 'November 1992' for the profile while PCB mfg range 9315 / April 1993 (and assignment brief) say April 1993.",
                "resolution": "Both recorded; cartridge identity is anchored by PRG CRC32 F732C8FD + SHA256, not date. Date discrepancy unresolved in external source; hardware mfg date 1993-04 supported by PCB code 9315/April 1993.",
                "status": "RECORDED",
                "evidence": ["C020"],
            },
            {
                "id": "D03", "topic": "Star counts by edition",
                "conflict": "Yolkfolk calls 1991 NES original '100 magic stars' and other versions 250; FAQ describes gold=100, Aladdin=250; target is 1993 Aladdin.",
                "resolution": "Target identified as 1993 Aladdin ALG-DZ; use 250-star Aladdin description for target. Star total not independently re-enumerated in Phase 40-43.",
                "status": "CLASSIFIED_PARTIAL",
                "evidence": ["C007", "C009"],
            },
            {
                "id": "D04", "topic": "Mine-cart Exit 4 reward",
                "conflict": "Gold cartridge yields skull-motif key; Aladdin yields gravedigger's spade.",
                "resolution": "Edition-specific external claim; target Aladdin uses spade narrative. ROM stub 0x7D result4 shares default room 0x1E path with crash; item context not rederived from stub alone.",
                "status": "EDITION_DISTINCTION",
                "evidence": ["C003", "C007"],
            },
            {
                "id": "D05", "topic": "Yolkfolk NES maps unavailable",
                "conflict": "Archive lists map categories but all NES map links resolve to placeholder SVG.",
                "resolution": "No external maps preserved; ROM internal maps used ($97E4/$9BBB/$9E88/$AC53 collision/panel data and D98B graphics descriptors).",
                "status": "UNAVAILABLE",
                "evidence": ["C010"],
            },
            {
                "id": "D06", "topic": "Green Dizzy credits and base ROM",
                "conflict": "Retro Replay listing credits only Berion and gives ROM checksums; Polish forum credits Chronix/Grimm/FFGriever/Dr00id88/Dizzy9/Berion and states 1991 NTSC/U base with MD5 rejection of later releases; Green Dizzy is often discussed near Aladdin material.",
                "resolution": "Green Dizzy is a 1991 (gold/blue) base hack; hashes differ from target Aladdin; credits from forum. Not applicable to target implementation.",
                "status": "EDITION_MISMATCH",
                "evidence": ["C018", "C019"],
            },
            {
                "id": "D07", "topic": "Vizzed rcarter2 walkthrough edition",
                "conflict": "Describes 100 stars and four mine elevator machines (gold rules) but is sometimes cited for NES generally.",
                "resolution": "Classified gold-edition comparative source only; not Aladdin authority.",
                "status": "EDITION_MISMATCH",
                "evidence": ["C016"],
            },
            {
                "id": "D08", "topic": "Fantastic Dizzy Superior source availability",
                "conflict": "Described as engine-improvement project; searches for source/tools.",
                "resolution": "No public source code or tools found; IPS patch distribution only per retrieved news article. Recorded and not pursued further.",
                "status": "UNAVAILABLE",
                "evidence": ["C022"],
            },
        ],
    }
    C.write_json(CORPUS / "source_discrepancies.json", discrepancies)

    version_comparison = {
        "schema": "rom-inspector-version-comparison/1",
        "target_edition": {
            "name": "The Fantastic Adventures of Dizzy, USA Aladdin Compact Cartridge (Unl)",
            "catalog_id": "ALG-DZ",
            "year": "1993 (PCB mfg range 9315 / April 1993; NesCartDB page text also shows Nov 1992)",
            "mapper": "71 (submapper 0)",
            "prg_kib": 256, "chr_ram_kib": 8, "mirroring": "vertical",
            "rom_sha256": C.ROM_SHA,
            "rom_sha1": "c12fb360d1a7807b81cb9281bb94e916b8536f02",
            "rom_md5": "69e62a47a4279163d9c02d50dd774a98",
            "crc32_methods": {
                "whole_file_262160_bytes_including_16_byte_header": "0x1A93CBFC",
                "prg_region_262144_bytes_after_header": "0xF732C8FD",
                "prg_plus_chr_after_header": "0xF732C8FD (CHR ROM 0 bytes; CHR is 8 KiB RAM)",
                "nescartdb_alg_dz_prg0_crc32": "F732C8FD -> matches PRG-only region, NOT whole-file CRC",
            },
        },
        "editions": [
            {
                "edition": "Gold cartridge (1991, 'Blue' in speedrun community, 100-star)",
                "stars": "100",
                "movement": "slower Dizzy walking",
                "inventory": "original insertion ordering",
                "mine_elevators": "four separate control machines; toggling one affects adjacent machines (KGifford); rcarter2 calls them four separate elevator controls",
                "terrain_items": "original layout; pickaxe at rapids finish; skull key at mine cart exit 4; large bag of salt left of broken bridge; medicine in mine",
                "version_evidence": ["S04_TSR_FAQ_ATARIHQ", "S05_SAMSOLUTIONS_WALKTHROUGH", "S09_VIZZED_RCARTER2", "S07_SPEEDRUN_GUIDE_FYG9V"],
            },
            {
                "edition": "Aladdin Compact Cartridge (1993, 'Red', 250-star) [TARGET]",
                "stars": "250",
                "movement": "faster Dizzy walking",
                "inventory": "simplified; picked-up item placed as far right as possible",
                "mine_elevators": "one elevator control machine activated using a nearby item; afterwards all elevators work",
                "terrain_items": "small terrain changes and some relocated items; barrel of rum at rapids finish; gravedigger's spade at mine cart exit 4; wrench Aladdin-only repairs elevator control; salt on beach right of ocean; medicine in Grand Dizzy's house; action-stage stars required",
                "version_evidence": ["S04_TSR_FAQ_ATARIHQ", "S05_SAMSOLUTIONS_WALKTHROUGH", "S08_SPEEDRUN_SITE_AND_FORUM_SEARCH", "S14_WORLD_OF_LONGPLAYS_750"],
            },
            {
                "edition": "Green Dizzy ROM hack (v1.1, Berion)",
                "base": "NES 1991 NTSC/U (gold/blue base), NINJA2 .rup/IPS patch; MD5 FE4E19F31ADACFD9FEDC8AE6FBEB1E06; SHA256 6AC7F74D...",
                "status": "NOT TARGET (EDITION_MISMATCH); no source code/tools released publicly; credits Chronix/Grimm/FFGriever/Dr00id88/Dizzy9/Berion per forum",
                "version_evidence": ["S11_GREEN_DIZZY_RETRO_REPLAY", "S12_GREEN_DIZZY_PEGASUS_FORUM"],
            },
            {
                "edition": "Fantastic Dizzy Superior (Lukasz Kur)",
                "status": "IPS patch project; no public source/tools found; not target",
                "version_evidence": ["S13_SUPERIOR_VITNO"],
            },
            {
                "edition": "DOS Fantastic Dizzy (RyanMallon/dizzy tools)",
                "status": "DOS tools (DIZZY.NDX/.RES/.stg); not NES; not imported",
                "version_evidence": ["S10_RYANMALLON_DIZZY_GITHUB"],
            },
        ],
        "conclusion": "The working ROM is the Aladdin Compact Cartridge (PRG CRC32 F732C8FD matches NesCartDB ALG-DZ PRG0 row). "
                      "All engine behavior is validated against this ROM and MesenCE; gold/16-bit/DOS claims are kept "
                      "separate and never merged into the Aladdin model.",
    }
    C.write_json(CORPUS / "version_comparison.json", version_comparison)

    reference_index = {
        "schema": "rom-inspector-minigame-reference-index/1",
        "target_rom_sha256": C.ROM_SHA,
        "activities": [
            {
                "external_name": "Mine Cart Ride", "bank": 13, "special_entry": "0x7D",
                "ir_name": "bank13_mine_cart_ride (v0.19) / mine_cart_ride (v0.20)",
                "sources": ["S04_TSR_FAQ_ATARIHQ", "S05_SAMSOLUTIONS_WALKTHROUGH", "S08_SPEEDRUN_SITE_AND_FORUM_SEARCH", "S12_GREEN_DIZZY_PEGASUS_FORUM"],
                "claims": ["C003", "C015", "C019"], "rom_routines": ["bank13:$8013-$8D0E", "bank13:$82A3-$83A5", "bank13:$88BC-$8BC9", "bank13:$83E0-$85D8"],
                "captures": ["controlled_minigame_bank13_entry", "controlled_minigame_bank13_result1",
                             "controlled_bank13_exit2", "controlled_bank13_exit3",
                             "controlled_bank13_exit4", "controlled_bank13_crash"],
                "implementation": "full main loop, track collision, boost/braking/junction tiles, hazards/objects, all 4 exit branches + crash in v0.20",
            },
            {
                "external_name": "Bubble Dizzy", "bank": 10, "special_entry": "0x7F",
                "ir_name": "bank10_scrolling_action (v0.19) / bubble_dizzy (v0.20)",
                "sources": ["S04_TSR_FAQ_ATARIHQ", "S05_SAMSOLUTIONS_WALKTHROUGH", "S08_SPEEDRUN_SITE_AND_FORUM_SEARCH"],
                "claims": ["C004", "C014"], "rom_routines": ["bank10:$8001-$80D2", "bank10:$8A82-$8D4C", "bank10:$839B-$83AB", "bank10:$822A-$8380"],
                "captures": ["controlled_minigame_bank10_entry"],
                "implementation": "v0.19 entry/oxygen drain/scroll/score/death/ending rules; cutscene $8A82 and entity/arena bodies classified residual",
            },
            {
                "external_name": "The Archery Game (Crossbow)", "bank": 11, "special_entry": "0x7C",
                "ir_name": "bank11_action_paddle (v0.19) / archery_game (v0.20)",
                "sources": ["S04_TSR_FAQ_ATARIHQ", "S05_SAMSOLUTIONS_WALKTHROUGH", "S07_SPEEDRUN_GUIDE_FYG9V", "S08_SPEEDRUN_SITE_AND_FORUM_SEARCH", "S09_VIZZED_RCARTER2"],
                "claims": ["C001", "C002", "C012", "C019"], "rom_routines": ["bank11:$8001-$8119", "bank11:$813D-$8224", "bank11:$9227-$93C3", "bank11:$8597-$8657", "bank11:$8667-$8A80", "bank11:$8BCD-$9018"],
                "captures": ["controlled_minigame_bank11_entry", "controlled_bank11_controls_ab"],
                "implementation": "v0.19 arg/alt/intro/motion/clamps/countdowns; v0.20 A=shoot/B=duck verified dynamically; target/projectile entity tables residual",
            },
            {
                "external_name": "Dizzy Down the Rapids (NES only)", "bank": 14, "special_entry": "0x7E",
                "ir_name": "bank14_exit_action (v0.19) / dizzy_down_the_rapids (v0.20)",
                "sources": ["S04_TSR_FAQ_ATARIHQ", "S05_SAMSOLUTIONS_WALKTHROUGH", "S03_YOLKFOLK_GAME_ARCHIVE"],
                "claims": ["C005", "C011"], "rom_routines": ["bank14:$8001-$8087", "bank14:$8E0C-$92FF", "bank14:$931E-$949C", "bank14:$80AD-$8108", "bank14:$9504-$9692"],
                "captures": ["controlled_minigame_bank14_entry", "controlled_minigame_bank14_result2",
                             "controlled_bank14_exit2", "controlled_bank14_exit3"],
                "implementation": "v0.19 entry/input code/exits/mode8A/health/bonus; v0.20 collision map + movement/exits/special completion (see evidence)",
            },
            {
                "external_name": "Showdown in Zaks' Tower", "bank": 9, "special_entry": "0x7B",
                "ir_name": "bank9_side_scrolling_action (v0.19) / showdown_in_zaks_tower (v0.20)",
                "sources": ["S04_TSR_FAQ_ATARIHQ", "S05_SAMSOLUTIONS_WALKTHROUGH"],
                "claims": ["C006"], "rom_routines": ["bank9:$8001-$80E6", "bank9:$811C-$835D", "bank9:$835E-$8C65", "bank9:$8CE0-$8D3A", "bank9:$860C-$896B"],
                "captures": ["controlled_minigame_bank9_entry", "controlled_bank9_goal", "controlled_bank9_gameover"],
                "implementation": "v0.19 entry/input/jump/physics/timers/goal/gameover; v0.20 collision map/hazards/death/respawn (see evidence)",
            },
            {
                "external_name": "Puzzle Swap", "bank": None, "special_entry": "0x7A? (unconfirmed)",
                "ir_name": "unresolved P2427-U01 0x7A bank12 screen body",
                "sources": ["S04_TSR_FAQ_ATARIHQ", "S03_YOLKFOLK_GAME_ARCHIVE"],
                "claims": ["C008"], "rom_routines": [],
                "captures": [], "implementation": "not reconstructed; recorded UNVERIFIED",
            },
        ],
    }
    C.write_json(CORPUS / "minigame_reference_index.json", reference_index)

    mapping = {
        "schema": "rom-inspector-rom-evidence-mapping/1",
        "target_rom_sha256": C.ROM_SHA,
        "mappings": [
            {"claim": "C001/C002", "rom_routines": ["bank11:$9227-$926E", "bank11:$9189-$9227"],
             "vars": ["$0D input raw bits 0x40 B, 0x80 A", "$A3", "$63/$64", "$78", "$6C/$6D/$6E"],
             "engine": ["_mg_tick_bank11 / v0.20 controls"],
             "emulator": "controlled_bank11_controls_ab states/events/png"},
            {"claim": "C003", "rom_routines": ["bank13:$82A3-$8345", "bank13:$8345-$83A5", "bank13:$83AA-$83DF", "fixed:$E25D-$E2F5"],
             "vars": ["$4E", "$A2", "$81", "$87", "$7F", "$93", "$94"],
             "engine": ["engine _mg20_bank13_outcome / phases 9,10,11,12,14 / _invoke_special_entry"],
             "emulator": "controlled_minigame_bank13_result1 + Phase40-43 exit2/exit3/exit4/crash"},
            {"claim": "C004", "rom_routines": ["bank10:$8001-$80D2", "bank10:$822A-$8380", "bank10:$839B-$83AB", "bank10:$8A82-$8D4C"],
             "vars": ["$9B", "$87", "$B4", "$9C/$9D/$A3/$93"],
             "engine": ["_mg_init_bank10/_mg_tick_bank10", "v0.20 evidence"],
             "emulator": "controlled_minigame_bank10_entry"},
            {"claim": "C005", "rom_routines": ["bank14:$8001-$8087", "bank14:$8E0C-$92FF", "bank14:$80AD-$8108", "bank14:$9504-$95E1", "fixed:$E1E7-$E257"],
             "vars": ["$4E/$4F/$0F/$5B/$03B8", "$A2/$A3", "$63/$60/$46/$64", "$8A", "$9B", "$45"],
             "engine": ["_mg_init_bank14/_mg_tick_bank14 + v0.20 collision helpers"],
             "emulator": "controlled_minigame_bank14_entry/result2 + Phase40-43 exit2/exit3"},
            {"claim": "C006", "rom_routines": ["bank9:$8001-$80E6", "bank9:$8C2B-$8C65", "bank9:$8A7D-$8C65", "bank9:$8CE0-$8D3A", "bank9:$8347-$835D", "bank9:$83A0-$841A", "bank9:$860C-$896B"],
             "vars": ["$A2/$A3/$9C/$9D", "$B6/$B7/$B8/$B9", "$8C", "$8CC6 bits", "$69/$6A/$6B/$6D/$6E/$74/$75/$76", "$65/$66/$9B/$AA"],
             "engine": ["_mg_init_bank9/_mg_tick_bank9 + v0.20 collision/hazard path"],
             "emulator": "controlled_minigame_bank9_entry + Phase40-43 goal/gameover"},
            {"claim": "C020", "rom_routines": ["header $0000-$000F", "PRG region $0010-$3FFFF"],
             "vars": [],
             "engine": ["tools/game_ir/phase40_43_cartridge_check.py"],
             "emulator": "MesenCE loader stdout (PRG CRC32 F732C8FD)"},
            {"claim": "C021", "rom_routines": ["stubs fixed:$E190-$E382 bank writes $C013-$C018", "fixed bank 15 $C000-$FFFF"],
             "vars": [], "engine": ["rom_inspector/mappers.py", "tools/game_ir/phase40_43_common.bank_bytes"],
             "emulator": "all controlled captures (MesenCE mapper 71 sub 0, PRG 256KB, CHR RAM 8KB, vertical)"},
        ],
    }
    C.write_json(CORPUS / "rom_evidence_mapping.json", mapping)

    lines = [
        "# Phase 40-43 External Research Summary",
        "",
        f"Retrieval date: {RETRIEVED}. Target ROM SHA-256: `{C.ROM_SHA}`.",
        "",
        "## Scope and policy",
        "",
        "This corpus preserves provenance for external Dizzy research and separates it from executable Game IR. "
        "External descriptions were treated as hypotheses; each claim was checked against ROM disassembly and/or "
        "MesenCE captures before implementation. No external claim became an engine rule without ROM evidence.",
        "",
        "## Sources retrieved",
        "",
    ]
    for s in SOURCES:
        lines.append(f"- **{s['id']}** ({s['retrieval_status']}): {s['title']} - {s['url']}")
    lines += [
        "",
        "## Failed / unavailable accesses",
        "",
        "- Mogelpower mirror id=20837: HTTP 404.",
        "- Speedrun.com guide fyg9v: HTTP 403 (route topic covered by search-indexed summary only).",
        "- gemepic.com: HTTP 403.",
        "- DataCrystal/TCRF wiki oldid 23808: HTTP 403.",
        "- Yolkfolk forum thread print view: HTTP 404.",
        "- Yolkfolk NES map links: all pointed to placeholder `assets/images/placeholders/generic.svg`; no maps preserved.",
        "- Vizzed play page: only metadata returned; walkthrough content came from search-index summary and is classified gold-edition.",
        "- Fantastic Dizzy Superior: no public source code/tools found in retrieved sources (IPS patch distribution described).",
        "",
        "## Cartridge identity and CRC methodology",
        "",
        "MesenCE loader output on the working ROM reports `File CRC32: 0x1A93CBFC`, `PRG CRC32: 0xF732C8FD`, "
        "`PRG+CHR CRC32: 0xF732C8FD`, NES 2.0, Mapper 71 Sub 0, PRG ROM 256 KB, CHR RAM 8 KB, Vertical mirroring. "
        "Independent Python computation confirms: whole file (262160 bytes incl. 16-byte header) CRC32 = 0x1A93CBFC; "
        "PRG region (bytes 16..262159) CRC32 = 0xF732C8FD; PRG+CHR after header = 0xF732C8FD because CHR ROM is 0 "
        "bytes (8 KiB CHR-RAM). NesCartDB's ALG-DZ PRG0 row value F732C8FD therefore describes the PRG region, "
        "not the whole file. SHA-256 6bc07e1f... / SHA-1 c12fb360... / MD5 69e62a47... are recorded for the file.",
        "",
        "## Crossbow controls discrepancy (resolved)",
        "",
        "Classic |tsr FAQ (S04, mirrored S05) says A=shoot, B=duck; modern guide/Vizzed summaries (S07/S08/S09) say "
        "B=shoot, A=duck. ROM bank11 $9227-$926E: bit $40 (B) moves $A3 +3/tick toward $C4 and zeroes velocities "
        "(duck); bit $80 (A) at standing $A3=$AC triggers $9189 projectile timers $6C/$6D/$6E (shoot). A controlled "
        "MesenCE capture (`controlled_bank11_controls_ab`, arg=1 via $9D=$FF and $0597=$25) dynamically confirmed: "
        "A held ticks 204-205 sets $78=1 and starts $6C projectile timer; B held ticks 224-232 steps $A3 "
        "172->175->...->196 ($C4) and clamps. Result: A=shoot, B=duck (EMULATOR_CONFIRMED); B=shoot/A=duck is "
        "CONTRADICTED_BY_ROM.",
        "",
        "## Edition separation",
        "",
        "The working ROM is the Aladdin Compact Cartridge (1993, 250 stars). Gold 1991 (100 stars, slower walking, "
        "four elevator machines), Green Dizzy (1991-base hack), Fantastic Dizzy Superior (IPS patch, no public "
        "source found), DOS tools (RyanMallon/dizzy), and 16-bit versions are kept separate; gold/DOS claims are "
        "marked EDITION_MISMATCH and never merged into Aladdin Game IR.",
        "",
        "## Mini-game identity mapping (ROM/emulation evidence)",
        "",
        "| External activity | Bank | Special entry | Evidence |",
        "|---|---:|---|---|",
        "| Mine Cart Ride | 13 | 0x7D | MesenCE screenshot mine tracks/cart; map $9E88; stub $E25D |",
        "| Bubble Dizzy | 10 | 0x7F | OXYGEN HUD + ship/sea screenshot; oxygen drain $839B |",
        "| The Archery Game | 11 | 0x7C | castle target screen; A shoot/B duck verified; health pips $0221 |",
        "| Dizzy Down the Rapids | 14 | 0x7E | river/bridge/barrel screenshot; exits left/right; barrel mode $8A |",
        "| Showdown in Zaks' Tower | 9 | 0x7B | purple tower platforms/spikes; jump/collision $8CE0; goal $8347 |",
        "| Puzzle Swap | unresolved | 0x7A? bank12 | listed by sources; not among 5 banks; IR unresolved P2427-U01 |",
        "",
        "## Claim verification summary",
        "",
    ]
    from collections import Counter
    cnt = Counter(c["verification_status"] for c in CLAIMS)
    for k, v in sorted(cnt.items()):
        lines.append(f"- {k}: {v}")
    lines += [
        "",
        "## Research leads not used as implementation evidence",
        "",
        "- Walkthrough route ordering, item names/positions, star counts, and narrative descriptions (mirror fight, "
        "crocodiles/trolls details, Puzzle Swap verse/locations) remained external text and were not encoded as engine rules.",
        "- Green Dizzy tooling/compression algorithms and 'crossbow fix' references concern a different 1991-base ROM; "
        "no code or offsets were imported.",
        "- RyanMallon/dizzy DOS formats (chunks/stages) are incompatible with NES PRG banks; not imported.",
        "- Video reference (World of Longplays #750, 250-star RED Aladdin) was not downloaded; used only as a citation.",
    ]
    (CORPUS / "research_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote research corpus to", CORPUS)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
