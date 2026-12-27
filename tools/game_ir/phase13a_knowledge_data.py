"""Phase 13A -- normalized external gameplay knowledge (guide content).

All guide-derived content below is transcribed/paraphrased from
``docs/DIZZY_EXTERNAL_GAMEPLAY_KNOWLEDGE_RESEARCH.md`` (2026-12-26), which in turn
transcribes KGifford's 1998 GameFAQs FAQ and lists Yolkfolk's archive categories.
Nothing in this module is a ROM fact; ROM facts are attached by the builder from
static extraction evidence (``output/semantic-model-v2/phase-13a/evidence``).
"""
from __future__ import annotations

PHASE = "13A"
GENERATED = "2026-12-26"
RESEARCH_DOC = "docs/DIZZY_EXTERNAL_GAMEPLAY_KNOWLEDGE_RESEARCH.md"

SOURCE_URLS = {
    "KGifford-GameFAQs-1998": "https://gamefaqs.gamespot.com/nes/587269-the-fantastic-adventures-of-dizzy/faqs/3004",
    "Yolkfolk-GameArchive": "https://yolkfolk.com/game/fantastic-dizzy-the-fantastic-adventures-of-dizzy/",
    "Yolkfolk-HelplineTranscript-1993": "https://yolkfolk.com/assets/archive/yolkfolk-original/games/official/fantastic-dizzy-the-fantastic-adventures-of-dizzy/document/Walkthrough_FantasticDizzyHelpline-38bc3584.txt",
    "rcarter2-Vizzed-2013": "https://www.vizzed.com/boards/thread.php?id=65819",
    "Yolkfolk-Forum-Poster-2026": "https://yolkfolk.com/topic.php?id=6893",
    "MobyGames-NES-Releases": "https://www.mobygames.com/game/3142/the-fantastic-adventures-of-dizzy/releases/nes/",
    "RESEARCH-DOC-2026-12-26": "repo://" + RESEARCH_DOC,
    "ROM-TARGET-6bc07e1f": "repo://input/Fantastic Adventures of Dizzy, The (USA) (Aladdin Compact Cartridge) (Unl).nes",
    "PHASE13A-EVIDENCE": "repo://output/semantic-model-v2/phase-13a/evidence/",
    "PROJECT-PHASE7-INVENTORY": "repo://output/semantic-model-v2/phase-7/room_descriptor_inventory.json",
    "PROJECT-PHASE12-WORLD-GRAPH": "repo://output/semantic-model-v2/phase-12/evidence/world_graph.json",
    "PROJECT-PHASE12-GAME-IR": "repo://output/semantic-model-v2/phase-12/vertical_slice/game_ir.json",
    "PROJECT-PHASE9-REPORT": "repo://docs/phase-9/PHASE9_HOLISTIC_REPORT.md",
    "PROJECT-PHASE10-REPORT": "repo://docs/phase-10/PHASE10_HOLISTIC_REPORT.md",
    "PROJECT-PHASE11-REPORT": "repo://docs/phase-11/PHASE11_HOLISTIC_REPORT.md",
    "PROJECT-PHASE12-REPORT": "repo://docs/phase-12/PHASE12_HOLISTIC_REPORT.md",
}

EVIDENCE_STATUSES = {
    "GUIDE_REPORTED": "Stated by an external guide; not yet independently confirmed against the ROM.",
    "MAP_REFERENCE": "Visible on a guide/map asset or map-category index, not yet mapped to ROM room IDs.",
    "STATICALLY_CONFIRMED": "Supported by ROM/code/data analysis in this project (ROM static extraction or disassembly).",
    "RUNTIME_OBSERVED": "Observed in natural gameplay or an emulator trace in this project (prior phases).",
    "IR_IMPLEMENTED": "Represented in Game IR/runtime (prior phases).",
    "DIFFERENTIALLY_VERIFIED": "Independently compared against a reference emulator run with required checks passing (prior phases).",
    "CONFLICTING_EVIDENCE": "Sources or ROM observations disagree.",
}

EDITION_SCOPES = {
    "NES_GOLD_1991": "Original 1991 gold-cartridge NES release (100 stars, four interacting mine elevator controls).",
    "NES_ALADDIN_1993": "1993 Aladdin Compact Cartridge NES release (250 stars, single wrench-operated mine elevator control).",
    "NES_BOTH_EDITIONS": "Applies to both NES releases as stated by the source (the FAQ labels these rows 'NES').",
    "UNSPECIFIED": "Source does not state an edition.",
}

SECTION_ITEMS = "KG-SEC-ITEMS: KGifford item catalogue (transcribed in research doc section 3, lines 100-332)"
SECTION_CHARACTERS = "KG-SEC-CHARACTERS: KGifford character/quest relationships (research doc section 4, lines 348-378)"
SECTION_EDITIONS = "KG-SEC-EDITIONS: KGifford edition differences (research doc section 2, lines 58-98)"
SECTION_MINIGAMES = "KG-SEC-MINIGAMES: KGifford mini-games / special sequences (research doc section 5, lines 379-423)"
SECTION_KELDOR = "KG-SEC-KELDOR: KGifford Keldor ASCII connectivity map summary (research doc section 6, lines 425-435)"
SECTION_YF_MAPS = "YF-MAPS: Yolkfolk GAME MAPS category index (retrieved page; research doc section 5)"
SECTION_YF_OVERVIEW = "YF-OVERVIEW: Yolkfolk archive overview text (retrieved page 2026-12-26)"
SECTION_YF_MINIGAMES = "YF-MINIGAMES: Yolkfolk overview mini-game list (retrieved page 2026-12-26)"
SECTION_YF_HINTS = "YF-HINTS: Yolkfolk Hints and Tips block (retrieved page 2026-12-26)"
SECTION_HELP_STARS = "HELP-STARS: Codemasters Helpline transcript 'You will need all 250 stars to rescue Daisy.'"
SECTION_HELP_MINE = "HELP-MINE: Codemasters Helpline transcript mine/elevator wrench section"
SECTION_HELP_MEDICINE = "HELP-MEDICINE: Codemasters Helpline transcript Grand Dizzy medicine section"
SECTION_HELP_SALT = "HELP-SALT: Codemasters Helpline transcript broken bridge / bag of salt section"
SECTION_HELP_KELDOR = "HELP-KELDOR: Codemasters Helpline transcript Keldor / Bridge Street spade section"
SECTION_HELP_HEADER = "HELP-HEADER: Codemasters Helpline transcript header '(For All Versions - 19.8.93)'"

# ---------------------------------------------------------------------------
# Guide items (KGifford FAQ item catalogue, research doc section 3).
# Fields: name, location, purpose, edition_note (NAS research doc wording),
# rom_text_index (bank-1 item-name text record index), agreement, agreement_note,
# open_questions (list).
# ---------------------------------------------------------------------------
GUIDE_ITEMS: list[dict] = [
    dict(name="Dizzy door key", location="Dizzy's house, start", purpose="Opens Dizzy's house exit", edition_note="NES", text=6,
         agreement="consistent", agreement_note="ROM T13 record 9 is placed in room 0x00 (Dizzy's own treehouse hut, description 'HOME SWEET HOME!') at world_x 100.", open_questions=[]),
    dict(name="Denzil door key", location="Dizzy level, right of weed", purpose="Opens Denzil's house", edition_note="NES", text=7,
         agreement="consistent", agreement_note="ROM T13 record 17 is in room 0x0F (village ground level) at world_x 1956; the snappy weed killer record 56 is in the same room at world_x 1730, so the key is to the right of the weed record.", open_questions=[]),
    dict(name="Denzil elevator key", location="Left of Dizzy's house", purpose="Operates village elevator", edition_note="NES", text=23,
         agreement="consistent", agreement_note="ROM T13 record 11 is in room 0x0E ('paths through the village near your own hut') at world_x 300.", open_questions=[]),
    dict(name="Daisy door key", location="Right of meeting hall, Daisy level", purpose="Opens Daisy's house", edition_note="NES", text=8,
         agreement="consistent", agreement_note="ROM T13 record 18 is in room 0x0D ('near Daisy's now deserted home in the treehouse') at world_x 1610.", open_questions=["Whether 'meeting hall' refers to room 0x03 cross-room geography is not statically verified."]),
    dict(name="Dora door key", location="Far left in Denzil level", purpose="Opens Dora's house", edition_note="NES", text=5,
         agreement="consistent", agreement_note="ROM T13 record 14 is in room 0x0C ('treehouse paths near Denzil's crucial pad') at world_x 170.", open_questions=[]),
    dict(name="Dylan door key", location="Dylan level", purpose="Opens Dylan's house", edition_note="NES", text=10,
         agreement="consistent", agreement_note="ROM T13 record 15 is in room 0x0A ('near Dylan's hut') at world_x 544.", open_questions=[]),
    dict(name="Dylan elevator key", location="Far right in Grand Dizzy level", purpose="Operates village elevator", edition_note="NES", text=22,
         agreement="consistent", agreement_note="ROM T13 record 10 is in room 0x0B ('center of the treehouse village near Grand Dizzy's hut') at world_x 1500 of 1,696 px.", open_questions=[]),
    dict(name="Dozy door key", location="Daisy's house", purpose="Opens Dozy's house", edition_note="NES", text=9,
         agreement="consistent", agreement_note="ROM T13 record 13 is in room 0x02 ('Daisy's empty hut').", open_questions=[]),
    dict(name="Grand Dizzy door key", location="Meeting hall", purpose="Opens Grand Dizzy's house", edition_note="NES", text=11,
         agreement="consistent", agreement_note="ROM T13 record 16 is in room 0x03 ('You are in the Meeting Hall').", open_questions=[]),
    dict(name="Grand Dizzy elevator key", location="In mine", purpose="Operates village elevator", edition_note="NES", text=24,
         agreement="consistent", agreement_note="ROM T13 record 12 is in room 0x2D ('In the diamond mines near the elevator control machines') at world_x 726.", open_questions=[]),
    dict(name="Large strong plank of wood", location="Near Dizzy's hut", purpose="Covers spiky pit on village ground level", edition_note="NES", text=32,
         agreement="consistent", agreement_note="ROM T13 record 60 is in room 0x0E ('paths through the village near your own hut') at world_x 500; pickup naturally observed in Phase 10.", open_questions=["The 'spiky pit' object itself is not statically identified."]),
    dict(name="Bottle of snappy weed killer", location="Village ground, right of spiky pit", purpose="Kills snappy weed near Dizzy's hut", edition_note="NES", text=31,
         agreement="consistent", agreement_note="ROM T13 record 56 is in room 0x0F (village ground level) at world_x 1730.", open_questions=["The spiky-pit relation is not statically verified."]),
    dict(name="Long length of tough rope", location="Just past snappy weed", purpose="Swings from hooks in village, pirate ship, and Zaks' castle; described as reusable", edition_note="NES", text=3,
         agreement="wording_differs", agreement_note="ROM T13 record 7 is in room 0x0E at world_x 1320; the snappy weed killer record 56 is in the adjacent room 0x0F (world_x 1730). 'Just past' cannot be resolved from table data alone.", open_questions=["Reusability (only item that does not disappear after use per FAQ) is a testable persistence claim; not yet verified."]),
    dict(name="Pile of dry straw", location="Left of Denzil's house", purpose="One of two components used to unfreeze Denzil", edition_note="NES", text=38,
         agreement="wording_differs", agreement_note="ROM T13 record 54 is in room 0x0C ('treehouse paths near Denzil's crucial pad') at world_x 970 of 1,984 px; relative side not confirmed.", open_questions=[]),
    dict(name="Small animal cage", location="Daisy's house", purpose="Drop on Pogie near Dizzy's house to capture him", edition_note="NES", text=41,
         agreement="consistent", agreement_note="ROM T13 record 50 is in room 0x02 ('Daisy's empty hut').", open_questions=["The drop-on-Pogie interaction is not statically identified."]),
    dict(name="Magical star plant", location="Denzil's level", purpose="One of three ingredients for Grand Dizzy's medicine", edition_note="NES", text=21,
         agreement="consistent", agreement_note="ROM T13 record 6 is in room 0x0C ('treehouse paths near Denzil's crucial pad') at world_x 837.", open_questions=[]),
    dict(name="Dora (turned into a frog)", location="Dora's house", purpose="Give to Prince Clumsy; he restores Dora and gives the crossbow", edition_note="Quest object", text=29,
         agreement="consistent", agreement_note="ROM T13 record 36 is in room 0x04 ('You feel so comfortable in Dora's homely hut').", open_questions=["Prince Clumsy NPC is not statically identified in ROM text."]),
    dict(name="One ton weight", location="Dylan's level, right of his house", purpose="Put on hooked platform right of Dora's hut to lower it", edition_note="NES", text=14,
         agreement="consistent", agreement_note="ROM T13 record 8 is in room 0x0A ('near Dylan's hut') at world_x 1222 of 1,440 px.", open_questions=["The hooked platform is not statically identified."]),
    dict(name="Roast chicken", location="Village ground left of village", purpose="Throw at Armorog to make him leave", edition_note="NES", text=0,
         agreement="consistent", agreement_note="ROM T13 record 33 is in room 0x0F (village ground level) at world_x 260 of 2,720 px.", open_questions=["Armorog NPC and throw interaction are not statically identified."]),
    dict(name="Crossbow with bolts", location="Given by Prince Clumsy after returning Dora", purpose="Required to enter trolls' castle in Keldor", edition_note="NES", text=16,
         agreement="conflict", agreement_note="FAQ says the crossbow is given by Prince Clumsy; the ROM T13 table also places a crossbow pickup record 37 in room 0x0F at world_x 467, screen_y 240. Whether that record is the reward placement or an independent pickup is unresolved.", open_questions=["Reconcile T13 record 37 with the Prince Clumsy reward statement via runtime observation."]),
    dict(name="Heavy bag of gold coins", location="Near waterfall", purpose="Give to troll in tunnel to clear passage", edition_note="NES", text=47,
         agreement="consistent", agreement_note="ROM T13 record 28 is in room 0x13 ('near the dangerous but glorious Crystal Falls of Swift River') at world_x 673.", open_questions=[]),
    dict(name="Protective old umbrella", location="Castle Street, Keldor", purpose="Protects against dripping water in caves and mine while carried", edition_note="NES", text=46,
         agreement="consistent", agreement_note="ROM T13 record 43 is in room 0x1D ('On Castle Street, where you'll find the shopkeeper') at world_x 2340.", open_questions=[]),
    dict(name="Red and white mushroom", location="Right of volcano, right of village", purpose="One of three medicine ingredients", edition_note="NES", text=20,
         agreement="consistent", agreement_note="ROM T13 record 5 is in room 0x11 (countryside near an old wooden bridge over Silver Stream) at world_x 620; Yolkfolk notes the 8-bit volcano is background near the mine entrance, and room 0x11's bottom-left exit leads to the mine room 0x2D.", open_questions=[]),
    dict(name="Solid metal wrench", location="Right of volcano", purpose="Repairs mine elevator control machine", edition_note="Aladdin only", text=17,
         agreement="consistent", agreement_note="ROM T13 record 2 is in room 0x11 at world_x 1382 (right of the mushroom record at 620). Item-use handler 31 ($BACC) acts only in room 0x2D and sets the four elevator flags $0738-$073B to 1.", open_questions=["Runtime pickup of record 2 and wrench use at the room 0x2D control machine not yet naturally observed."]),
    dict(name="Heavy-duty rustproof pickaxe", location="Beach, left of ocean", purpose="Releases an air bubble and opens another ocean-floor area", edition_note="NES", text=49,
         agreement="consistent", agreement_note="ROM T13 record 45 is in room 0x12 (Carber Bay beach) at world_x 312 of 3,072 px.", open_questions=["The air-bubble release / ocean-floor opening interaction is not statically identified."]),
    dict(name="Bridgebuilder's sharp axe", location="In mine", purpose="Breaks bridge right of volcano", edition_note="NES", text=4,
         agreement="consistent", agreement_note="ROM T13 record 19 is in room 0x2E ('underground in the mines near the disused railway track') at world_x 264.", open_questions=[]),
    dict(name="Empty medicine bottle", location="Right of Grand Dizzy's house", purpose="Medicine component; ingredients go in cauldron on right side of house", edition_note="NES", text=19,
         agreement="consistent", agreement_note="ROM T13 record 4 is in room 0x0B ('center of the treehouse village near Grand Dizzy's hut') at world_x 841.", open_questions=["Cauldron interaction is not statically identified (room 0x05 description mentions the cast iron cooking cauldron)."]),
    dict(name="Old medicine recipe", location_gold="Mine", location_aladdin="Grand Dizzy's house", purpose="Hints at medicine ingredients; optional", edition_note="Location differs", text=26,
         agreement="consistent", agreement_note="ROM T13 record 55 is in room 0x05 ('In Grand Dizzy's hut near a large cast iron cooking cauldron') at world_x 310 -> Aladdin placement confirmed; no recipe record exists in the mine in this ROM.", open_questions=[]),
    dict(name="Full bottle of medicine", location="After assembling all three ingredients", purpose="Give to Grand Dizzy", edition_note="NES", text=18,
         agreement="consistent", agreement_note="ROM T13 record 3 is in room 0x05 (Grand Dizzy's hut) at world_x 590; the FAQ describes only the assembly step, not a pickup location.", open_questions=["Whether record 3 is the cauldron output/reward record is not statically verified."]),
    dict(name="Warm golden dragon egg", location="Given by Grand Dizzy", purpose="Prevents mine dragon from attacking, allowing entry to its lair", edition_note="Aladdin: drop it and leave it in lair before exiting", text=39,
         agreement="consistent", agreement_note="ROM has two dragon-egg T13 records: 48 in room 0x05 (Grand Dizzy's hut, world_x 148) and 49 in room 0x2E (mine near disused railway track, world_x 1680).", open_questions=["Aladdin drop-and-leave-in-lair behavior and the role of record 49 are unverified."]),
    dict(name="Barrel of pirate's rum", location="By waterfall, accessible after Rapids", purpose="Give to Blackheart to enter pirate ship", edition_note="NES", text=54,
         agreement="consistent", agreement_note="ROM T13 record 63 is in room 0x13 ('near the dangerous but glorious Crystal Falls of Swift River') at world_x 428.", open_questions=[]),
    dict(name="Very strong crowbar", location="Right side of Bridge Street, Keldor", purpose="Opens trapdoor in pirate ship", edition_note="NES", text=44,
         agreement="conflict", agreement_note="ROM T13 record 38 is in room 0x1E (Bridge Street) at world_x 60 of 1,920 px, i.e. the far LEFT of the room, while the FAQ says 'right side of Bridge Street'.", open_questions=["Resolve left/right discrepancy (guide error vs. alternate 'Bridge Street' extent)."]),
    dict(name="Zaks' portcullis winch handle", location="Pirate ship", purpose="Opens main door in Zaks' castle", edition_note="Distinct from Keldor handle", text=53,
         agreement="consistent", agreement_note="ROM T13 record 62 is in room 0x1B ('deep into this old ship now owned by Blackheart') at world_x 780.", open_questions=[]),
    dict(name="Sticks of dynamite", location="Bottom of pirate ship", purpose="Blasts rocks in mine at 'Danger! Blasting Area', opening dragon area", edition_note="NES", text=13,
         agreement="consistent", agreement_note="ROM T13 record 61 is in room 0x1C ('deep in the hull of the pirate ship, well below sea level') at world_x 1016.", open_questions=[]),
    dict(name="Portcullis winch handle", location="Pirate ship", purpose="Opens Keldor portcullis to trolls' castle", edition_note="Distinct from Zaks' handle", text=43,
         agreement="consistent", agreement_note="ROM T13 record 40 is in room 0x19 ('high in the rigging of Blackheart the pirate's ship') at world_x 200.", open_questions=[]),
    dict(name="Complete DIY rope bridge kit", location="Trolls' castle", purpose="Spans gap in graveyard", edition_note="NES", text=51,
         agreement="consistent", agreement_note="ROM T13 record 41 is in room 0x30 ('exploring this far into this deadly castle') at world_x 190.", open_questions=["Exact castle room identity ('trolls castle' vs 'this deadly castle') is inferred from the connected room 0x2C description; no runtime observation."]),
    dict(name="Solid gold Irish shamrock", location="Dragon's lair", purpose="Give to leprechaun below Zaks' castle to move him", edition_note="NES", text=34,
         agreement="wording_differs", agreement_note="ROM T13 record 57 is in room 0x2E ('underground in the mines near the disused railway track') at world_x 1850; region-consistent with the mine, but no ROM room description literally names a dragon's lair.", open_questions=["Confirm that room 0x2E contains the dragon's lair area."]),
    dict(name="Gravedigger's rusty spade", location="Exit 4 of mine-cart scene", purpose="Opens diggable grave in graveyard", edition_note="NES", text=50,
         agreement="consistent_with_corroboration", agreement_note="ROM T13 record 42 is in room 0x1E (Bridge Street) at world_x 60 (far left), world_y 78. QA note: the ROM item text calls it 'A GRAVEDIGGERS MUDDY SPADE' (rusty vs muddy wording). The 1993 Helpline transcript also places the spade at the far left of Bridge Street reachable by completing the mine cart game.", open_questions=["Mine-cart exit 4 logic and the diggable grave are not statically identified."]),
    dict(name="Key with skull motif", location="Graveyard, after bridge kit is used", purpose="Activates elevator in Zaks' castle", edition_note="NES", text=35,
         agreement="consistent", agreement_note="ROM T13 record 34 is in room 0x17 ('in a cold and dark graveyard near an old haunted church') at world_x 1680.", open_questions=["The 'after bridge kit is used' gate is not statically verified."]),
    dict(name="Dry match", location="Area below Zaks' castle", purpose="Used with dry straw to light fire and save Denzil", edition_note="Quest dependency", text=37,
         agreement="consistent_with_caveat", agreement_note="ROM T13 record 53 is in room 0x18 ('on the grasslands near a broken bridge over a dangerous pond') at world_x 1034; room 0x18's top exit list targets room 0x21 (Zaks' cloud castle) for thresholds above 1500, so the grasslands lie below the cloud castle.", open_questions=["Whether 'below Zaks' castle' refers to room 0x18 is an interpretation; no runtime observation."]),
    dict(name="Flippers", location="Given by Denzil", purpose="Allow swimming; do not provide underwater breathing", edition_note="NES", text=12,
         agreement="consistent", agreement_note="ROM T13 record 21 is in room 0x07 ('Denzil's party pad') at world_x 184, world_y 240.", open_questions=["DenZil reward-trigger semantics are not statically verified; the record lies in Denzil's hut."]),
    dict(name="Cage containing Pogie", location="Obtained by trapping Pogie", purpose="Give to Dylan", edition_note="Quest dependency", text=42,
         agreement="wording_differs", agreement_note="ROM has two T13 records for this item text: record 51 in room 0x0D and record 52 in room 0x0E, both at world_x 2380, screen_y 240 (village rooms 0x0D/0x0E are 'near Daisy's home' / 'near your own hut'). The FAQ says the caged Pogie is obtained by trapping Pogie with the small animal cage.", open_questions=["Explain the two placement records (0x0D and 0x0E) and their relation to the cage-drop mechanic."]),
    dict(name="Incredibly small pygmy cow", location="Given by Dylan after receiving caged Pogie", purpose="FAQ author reports no known use; not required to finish", edition_note="Unresolved in source", text=45,
         agreement="consistent", agreement_note="ROM T13 record 46 is in room 0x01 ('Dylan's hut') at world_x 250, world_y 240.", open_questions=["Use remains unknown per FAQ; do not invent. Yolkfolk describes a Mega Drive-only 'Prince's Secret Sign' bonus involving the Pigmy Cow in 16-bit versions - not evidence for the NES target ROM."]),
    dict(name="Aqualung", location="Island in ocean, reached using flippers", purpose="Allows underwater exploration without drowning", edition_note="NES", text=15,
         agreement="wording_differs", agreement_note="ROM T13 record 20 is in room 0x12 ('At Carber Bay gazing over golden sands and palm trees') at world_x 762; the 'island in ocean' landmark is not in the ROM room description text.", open_questions=["Identify the 'island in ocean' landmark location (beach surface vs. ocean sub-area)."]),
    dict(name="Empty treasure chest", location="Near sunken ship", purpose="Place on wall at beach right of ocean; acts as step to reach area beyond", edition_note="NES", text=27,
         agreement="consistent", agreement_note="ROM T13 record 35 is in room 0x16 ('under the sea near the wreck of an old pirate's galleon') at world_x 1420.", open_questions=["Placement-on-wall interaction is not statically identified."]),
    dict(name="Large bag of salt", location_gold="Left of broken bridge", location_aladdin="Beach, right of ocean", purpose="Put in water at broken bridge to raise water level and cross log", edition_note="Location differs", text=28,
         agreement="consistent", agreement_note="ROM T13 record 30 is in room 0x12 (Carber Bay beach, width 3,072 px) at world_x 2616 (far right), screen_y 111 -> Aladdin placement confirmed; no salt record exists in the broken-bridge room 0x18.", open_questions=["Broken-bridge water-raise interaction (handler index 8) is not decoded; room 0x18 is not reconstructed."]),
    dict(name="Large coin", location="Ocean, beneath rock removed with crowbar", purpose="Give to shopkeeper", edition_note="NES", text=1,
         agreement="consistent", agreement_note="ROM T13 record 47 is in room 0x31 ('in a small deep cave below the ocean floor') at world_x 240, world_y 60.", open_questions=["The rock/crowbar condition is not statically identified."]),
    dict(name="Brass cymbals", location="Area under bridge right of volcano", purpose="Wake Dozy", edition_note="NES", text=52,
         agreement="conflict", agreement_note="FAQ places the cymbals 'area under bridge right of volcano'; the ROM T13 record 58 is in room 0x2D ('In the diamond mines near the elevator control machines') at world_x 1800, screen_y 90 - no 'under bridge' or 'volcano' appears in the ROM room-description text.", open_questions=["Resolve guide landmark description vs. room 0x2D placement (check room art / FAQ wording)."]),
    dict(name="Thick Persian rug", location="Given by Dozy", purpose="Covers spiky area in Zaks' castle", edition_note="NES", text=40,
         agreement="consistent", agreement_note="ROM T13 record 39 is in room 0x06 ('Dozy's hut') at world_x 173, world_y 240.", open_questions=["Dozy wake/reward trigger is not statically verified."]),
    dict(name="Magic green bean", location="Bought from shopkeeper", purpose="Plant below Zaks' castle near sign; grows climbable beanstalk", edition_note="NES", text=36,
         agreement="consistent", agreement_note="ROM T13 record 29 is in room 0x1D ('On Castle Street, where you'll find the shopkeeper') at world_x 934, world_y 240.", open_questions=["Shopkeeper exchange is not statically identified; planting interaction is not identified."]),
    dict(name="Empty old tin bucket", location="Grave under graveyard", purpose="Fill with water in that area", edition_note="NES", text=30,
         agreement="consistent", agreement_note="ROM T13 record 31 is in room 0x14 ('in a small eerie cave below the haunted graveyard') at world_x 500, screen_y 80.", open_questions=[]),
    dict(name="Bucket full of water", location="Grave under graveyard", purpose="Extinguishes fire in Zaks' castle and opens access onward", edition_note="NES", text=33,
         agreement="consistent", agreement_note="ROM T13 record 32 is in room 0x14 (cave below the haunted graveyard) at world_x 900, screen_y 134.", open_questions=["Fire-extinguish interaction in Zaks' castle is not statically identified."]),
    dict(name="Gymnast's bouncy trampet", location="Grave under graveyard", purpose="Lets Dizzy bounce out of grave; FAQ author knows no other use", edition_note="NES", text=48,
         agreement="consistent", agreement_note="ROM T13 record 44 is in room 0x14 (cave below the haunted graveyard) at world_x 120, screen_y 80.", open_questions=["No other use is known per FAQ; do not invent."]),
]

ROM_ONLY_ITEM_EXPECTED_TEXT_INDEX = 25  # "THE KEY FOR THE GROUND ELEVATOR"

# ---------------------------------------------------------------------------
# Characters and quest relationships (KGifford; research doc section 4)
# ---------------------------------------------------------------------------
CHARACTERS: list[dict] = [
    dict(id="GUIDE-CHAR-001", name="Pogie", role="fluffle near Dizzy's house; capture with cage and give to Dylan", related_items=["GUIDE-ITEM-015", "GUIDE-ITEM-042", "GUIDE-ITEM-043"], notes=""),
    dict(id="GUIDE-CHAR-002", name="Daisy", role="kidnapped and held in Zaks' cloud castle", related_items=[], notes="Daisy's hut is room 0x02; Room 0x0D description mentions Daisy's now deserted home in the treehouse."),
    dict(id="GUIDE-CHAR-003", name="Denzil", role="frozen in his house; dry straw and dry match are involved in saving him; he gives flippers", related_items=["GUIDE-ITEM-014", "GUIDE-ITEM-040", "GUIDE-ITEM-041"], notes="Denzil's hut is room 0x07."),
    dict(id="GUIDE-CHAR-004", name="Dylan", role="receives caged Pogie and gives the pygmy cow", related_items=["GUIDE-ITEM-042", "GUIDE-ITEM-043"], notes="Dylan's hut is room 0x01."),
    dict(id="GUIDE-CHAR-005", name="Grand Dizzy", role="injured; needs medicine; rewards Dizzy with the dragon egg", related_items=["GUIDE-ITEM-029", "GUIDE-ITEM-030"], notes="Grand Dizzy's hut is room 0x05 (description mentions the cast iron cooking cauldron)."),
    dict(id="GUIDE-CHAR-006", name="Dozy", role="asleep; cymbals wake him; he gives the Persian rug", related_items=["GUIDE-ITEM-048", "GUIDE-ITEM-049"], notes="Dozy's hut is room 0x06."),
    dict(id="GUIDE-CHAR-007", name="Dora", role="transformed into a frog; return her to Prince Clumsy; he restores her and gives the crossbow", related_items=["GUIDE-ITEM-017", "GUIDE-ITEM-020"], notes="Dora's hut is room 0x04."),
    dict(id="GUIDE-CHAR-008", name="Prince Clumsy", role="accepts Dora/frog and provides crossbow", related_items=["GUIDE-ITEM-017", "GUIDE-ITEM-020"], notes="No NPC or room text identifying Prince Clumsy is in the ROM room descriptions; the crossbow also has a T13 record 37 in room 0x0F."),
    dict(id="GUIDE-CHAR-009", name="Theodore", role="awards an extra life after sliding-puzzle mini-games", related_items=[], notes="Yolkfolk overview also names Theodore for the 'Puzzle Swap' sliding puzzle."),
    dict(id="GUIDE-CHAR-010", name="Shamus / leprechaun", role="blocks the route below Zaks' castle; the shamrock makes him move", related_items=["GUIDE-ITEM-037"], notes=""),
    dict(id="GUIDE-CHAR-011", name="Shopkeeper", role="exchanges the large coin for the green bean", related_items=["GUIDE-ITEM-047", "GUIDE-ITEM-050"], notes="Room 0x1D (Castle Street) description: 'On Castle Street, where you'll find the shopkeeper'."),
    dict(id="GUIDE-CHAR-012", name="Blackheart", role="admits Dizzy to the pirate ship after receiving the rum", related_items=["GUIDE-ITEM-031"], notes="Pirate ship rooms 0x19-0x1C descriptions name Blackheart."),
    dict(id="GUIDE-CHAR-013", name="Troll guards", role="gold clears a tunnel; crossbow challenge gates entry to trolls' castle", related_items=["GUIDE-ITEM-021", "GUIDE-ITEM-020"], notes=""),
    dict(id="GUIDE-CHAR-014", name="Armorog", role="distracted/removed using roast chicken", related_items=["GUIDE-ITEM-019"], notes=""),
    dict(id="GUIDE-CHAR-015", name="Mine dragon", role="permits entry when Dizzy carries the golden egg; Aladdin exit behavior has a special warning", related_items=["GUIDE-ITEM-030"], notes="Aladdin note: drop the egg and leave it in the lair before exiting."),
]

# ---------------------------------------------------------------------------
# 14 Yolkfolk NES map categories (research doc section 5)
# ---------------------------------------------------------------------------
REGIONS: list[dict] = [
    dict(id="REG-01", name="Beach Area", yolkfolk_category="Beach Area", overview_place_names=["Carber Bay"],
         mapping_status="mapped", confidence="high", rooms=[18, 21, 22, 49],
         rationale="ROM room descriptions: 0x12 'AT CARBER BAY GAZING OVER GOLDEN SANDS AND PALM TREES', 0x15 'IN THE CRYSTAL CLEAR WATERS OF CARBER BAY', 0x16 'UNDER THE SEA NEAR THE WRECK OF AN OLD PIRATE'S GALLEON', 0x31 'IN A SMALL DEEP CAVE BELOW THE OCEAN FLOOR'. Exit chain 0x12 bottom -> 0x15 -> 0x16 -> 0x31.",
         unresolved=["Room 0x31 (ocean-floor cave) is placed here as an ocean sub-area; it is also a possible candidate for the unmapped 'The Other Side' category - not established."]),
    dict(id="REG-02", name="Blackheart's Pirate Ship", yolkfolk_category="Blackheart's Pirate Ship", overview_place_names=["Blackheart's pirate ship"],
         mapping_status="mapped", confidence="high", rooms=[25, 26, 27, 28],
         rationale="ROM room descriptions: 0x19 rigging, 0x1A upper decks, 0x1B deep into the ship, 0x1C hull - all name Blackheart the pirate's ship. Exit chain 0x1F (Dock St) -> 0x1A -> 0x19 and 0x1A -> 0x1B -> 0x1C -> 0x1D (Castle St).",
         unresolved=[]),
    dict(id="REG-03", name="Bubble Dizzy", yolkfolk_category="Bubble Dizzy", overview_place_names=[],
         mapping_status="unresolved", confidence="none", rooms=[],
         rationale="No ROM room description among the 50 normal rooms mentions an underwater bubble ascent; KGifford describes Bubble Dizzy as a mini-game entered from the pirate ship (not required in gold; action-stage stars required in Aladdin). It may be a special mode without a normal room ID.",
         unresolved=["Determine whether Bubble Dizzy is a special non-room mode or reuses an existing room; retrieve map image."]),
    dict(id="REG-04", name="Graveyard Area", yolkfolk_category="Graveyard Area", overview_place_names=["The graveyard"],
         mapping_status="mapped", confidence="high", rooms=[20, 23],
         rationale="ROM room descriptions: 0x17 'IN A COLD AND DARK GRAVEYARD NEAR AN OLD HAUNTED CHURCH', 0x14 'IN A SMALL EERIE CAVE BELOW THE HAUNTED GRAVEYARD'; exit 0x17 bottom -> 0x14 and 0x17 bottom -> 0x1E (Bridge St, Keldor).",
         unresolved=[]),
    dict(id="REG-05", name="Keldor Town", yolkfolk_category="Keldor Town", overview_place_names=["Keldor town"],
         mapping_status="mapped", confidence="high", rooms=[29, 30, 31, 37, 38, 39, 40, 41, 42, 43],
         rationale="ROM room descriptions: 0x1D 'ON CASTLE STREET, WHERE YOU'LL FIND THE SHOPKEEPER', 0x1E 'IN THE VILLAGE OF KELDOR ... BRIDGE ST.', 0x1F 'IN DOCK ST. IN THE TROLL'S VILLAGE OF KELDOR'; rooms 0x25-0x2B are seven tunnels/passages explicitly described as linking Castle St., Bridge St. and Dock St. Scripted transitions $A5E1 records 17-30 confirm the street<->tunnel links.",
         unresolved=["Guide (KGifford summary) says the portcullis to trolls' castle is 'near Castle Street'; the ROM static stub 0x7E export is in Bridge St (0x1E) top exit list (and 0x13 bottom); unresolved which street the portcullis is on."]),
    dict(id="REG-06", name="Keldor Castle Area", yolkfolk_category="Keldor Castle Area", overview_place_names=["Keldor castle"],
         mapping_status="mapped", confidence="high", rooms=[44, 48],
         rationale="ROM room descriptions: 0x2C 'IN THE RECEPTION HALL OF THE TROLLS' EERIE CASTLE', 0x30 'YOU'RE VERY BOLD EXPLORING THIS FAR INTO THIS DEADLY CASTLE' (paired by exit 0x2C top <-> 0x30 bottom); KGifford refers to 'trolls' castle in Keldor' and the trolls' castle as holding the rope bridge kit. Static stub 0x7E targets include room 0x2C.",
         unresolved=["No static/path edge reaches 0x2C/0x30 except the dynamic stub 0x7E (portcullis); entry condition and runtime access unresolved."]),
    dict(id="REG-07", name="Mine Area", yolkfolk_category="Mine Area", overview_place_names=["The abandoned mine"],
         mapping_status="mapped", confidence="high", rooms=[16, 45, 46, 47],
         rationale="ROM room descriptions: 0x10 and 0x2D share pointer $B664 'IN THE DIAMOND MINES NEAR THE ELEVATOR CONTROL MACHINES', 0x2E 'UNDERGROUND IN THE MINES NEAR THE DISUSED RAILWAY TRACK', 0x2F 'IN THE DEEPEST AND LEAST CHARTED TUNNELS OF THE DIAMOND MINES'.",
         unresolved=["0x10 and 0x2D share one description string; relation (shaft vs. main room) unresolved. 0x10 width 8 blocks links 0x11 top and 0x2E bottom."]),
    dict(id="REG-08", name="Mine Cart Ride", yolkfolk_category="Mine Cart Ride", overview_place_names=[],
         mapping_status="ambiguous", confidence="low", rooms=[], candidate_room_ids=[46],
         rationale="Mine Cart Ride is listed by Yolkfolk as a map category and by both guides as a mini-game with multiple exits (spade = exit 4). The only ROM room with a railway reference is 0x2E ('near the disused railway track'); it is marked a low-confidence candidate only, not a confirmed mapping. The mini-game itself may be a special mode.",
         unresolved=["Confirm whether the mine-cart ride uses room 0x2E or a special mode; map exits 1-4 to rooms/items; retrieve map image."]),
    dict(id="REG-09", name="The Other Side", yolkfolk_category="The Other Side", overview_place_names=[],
         mapping_status="unresolved", confidence="none", rooms=[],
         rationale="No ROM room description among the 50 normal rooms uses 'other side' phrasing; Yolkfolk lists the category in its map index but the overview place list does not name it, and the map link is a placeholder. Left explicitly unresolved; no room is forced.",
         unresolved=["Identify the region's meaning and any candidate room(s); retrieve map image."]),
    dict(id="REG-10", name="The Rapids", yolkfolk_category="The Rapids", overview_place_names=[],
         mapping_status="mapped", confidence="high", rooms=[19],
         rationale="ROM room description 0x13 'NEAR THE DANGEROUS BUT GLORIOUS CRYSTAL FALLS OF SWIFT RIVER'; exit 0x0F bottom-left (threshold 500) -> 0x13; 0x13 top -> 0x1D (Castle St, threshold 500) or 0x0F (village). KGifford links 'Dizzy Down the Rapids' to waterfall/rum access; the rum T13 record 63 is in 0x13.",
         unresolved=[]),
    dict(id="REG-11", name="The Road", yolkfolk_category="The Road", overview_place_names=["The countryside"],
         mapping_status="mapped", confidence="medium", rooms=[17, 24],
         rationale="Yolkfolk overview names 'The countryside' as a place. ROM room descriptions 0x11 'IN THE COUNTRYSIDE NEAR AN OLD WOODEN BRIDGE OVER SILVER STREAM' and 0x18 'ON THE GRASSLANDS NEAR A BROKEN BRIDGE OVER A DANGEROUS POND' are the outdoor connector rooms between village (0x0F), beach (0x12), graveyard (0x17), cloud castle (0x21) and the mine (0x2D). No ROM string literally says 'The Road'; mapping of both rooms to this single map category is a medium-confidence interpretation.",
         unresolved=["Confirm via map image whether 'The Road' spans both 0x11 and 0x18 or only one of them."]),
    dict(id="REG-12", name="Yolkfolk Treehouse Village", yolkfolk_category="Yolkfolk Treehouse Village", overview_place_names=["The Yolkfolk Treehouse Village"],
         mapping_status="mapped", confidence="high", rooms=[8, 9, 10, 11, 12, 13, 14, 15],
         rationale="ROM descriptions of 0x08-0x0F mention the treehouse village / treehouse paths / village near the Yolkfolk huts; 0x0F 'base of the Yolkfolk's secret treehouse village'. Horizontal chain 0x08<->...<->0x0F via exit lists; each of 0x08-0x0E pairs with one hut interior by scripted transitions $A5E1 records 1-16.",
         unresolved=[]),
    dict(id="REG-13", name="Yolkfolk Treehouses: Interiors", yolkfolk_category="Yolkfolk Treehouses: Interors (site spelling)", overview_place_names=[],
         mapping_status="mapped", confidence="high", rooms=[0, 1, 2, 3, 4, 5, 6, 7],
         rationale="ROM descriptions: 0x00 Dizzy's own treehouse hut, 0x01 Dylan's hut, 0x02 Daisy's empty hut, 0x03 Meeting Hall, 0x04 Dora's homely hut, 0x05 Grand Dizzy's hut (cooking cauldron), 0x06 Dozy's hut, 0x07 Denzil's party pad. Each links to its village room by scripted transitions $A5E1.",
         unresolved=[]),
    dict(id="REG-14", name="Zaks' Castle", yolkfolk_category="Zaks' Castle", overview_place_names=["Zaks' castle"],
         mapping_status="mapped", confidence="high", rooms=[32, 33, 34, 35, 36],
         rationale="ROM descriptions: 0x20 'soft white clouds', 0x21 'near Wizard Zaks' magical cloud castle', 0x22 'approaching Zaks' tower where Daisy is being held captive', 0x23 'central part of Zaks' awesome castle', 0x24 'lower level of the evil wizard Zaks' castle'; exit chain 0x21 <-> 0x20 / 0x32 (0x20 scripted -> 0x24); 0x22 <-> 0x23 <-> 0x24. Natural capture reached 0x21 via 0x18 top (threshold 1500) only statically.",
         unresolved=["0x20/0x21 are cloud-exterior rooms and 0x22-0x24 interior; no runtime observation of any Zaks' Castle room."]),
]

# ---------------------------------------------------------------------------
# Mini-games / special sequences (KGifford + Yolkfolk, research doc section 5)
# ---------------------------------------------------------------------------
MINIGAMES: list[dict] = [
    dict(id="MINI-01", name="Sliding puzzle / Puzzle Swap", source_edition_scope=["NES_GOLD_1991", "NES_ALADDIN_1993"],
         description="Solve a scrambled image/poem sliding puzzle before time expires for an extra life; Yolkfolk: scrolls around the map trigger 'Puzzle Swap'; Theodore gives the extra life.",
         entry_exit="Entered from scatter-placed scrolls around the map; mini-game grants an extra life on completion.", guide_refs=["KG-SEC-MINIGAMES", "YF-MINIGAMES"],
         rom_evidence=[], notes="Yolkfolk also mentions an unused cheat-menu mini-game 'Puzzle Hole' (impossible to beat); not in KGifford summary. No ROM evidence extracted in Phase 13A."),
    dict(id="MINI-02", name="Dizzy Down the Rapids", source_edition_scope=["NES_ALADDIN_1993", "NES_GOLD_1991"],
         description="NES-only sequence; leads to waterfall/rum access (KGifford). Yolkfolk lists 'Dizzy Down the Rapids (NES version only)' among mini-games.",
         entry_exit="Leads to waterfall / rum access; related to The Rapids region (room 0x13 Crystal Falls).", guide_refs=["KG-SEC-MINIGAMES", "YF-MINIGAMES"],
         rom_evidence=["STATIC: room 0x13 description 'Crystal Falls of Swift River'; T13 rum record 63 in room 0x13."], notes="Edition scope for gold is inferred from KGifford listing the region/mini-game for NES; the 'NES-only' tag is from Yolkfolk (NES vs 16-bit, not gold vs Aladdin)."),
    dict(id="MINI-03", name="Bubble Dizzy", source_edition_scope=["NES_GOLD_1991", "NES_ALADDIN_1993"],
         description="Entered from the pirate ship; underwater bubble ascent. KGifford: not required in the gold version, but stars in action stages are required in Aladdin. Yolkfolk: like the original Bubble Dizzy game; ALL magic stars in mini-games must be collected.",
         entry_exit="Entered from Blackheart's pirate ship (rooms 0x19-0x1C); exit relation not documented in available sources.", guide_refs=["KG-SEC-MINIGAMES", "YF-MINIGAMES"],
         rom_evidence=[], notes="Edition-specific requirement difference: required-star coverage differs between gold and Aladdin; target edition is Aladdin (250 stars). No normal room mapped (REG-03 unresolved)."),
    dict(id="MINI-04", name="Mine Cart Ride", source_edition_scope=["NES_GOLD_1991", "NES_ALADDIN_1993"],
         description="Mine-cart ride with multiple exits; exit selection changes world access and can lead to otherwise unique items; the gravedigger's spade is at exit 4.",
         entry_exit="Multiple exits (at least 4 per spade note); exit 4 leads to the gravedigger's spade; Helpline: mine cart game starts in the mine; spade reachable at far left of Bridge Street after completing it.", guide_refs=["KG-SEC-MINIGAMES", "YF-MINIGAMES", "HELP-KELDOR"],
         rom_evidence=["STATIC: room 0x2E description 'near the disused railway track' (low-confidence candidate only); T13 spade record 42 in room 0x1E world_x 60 (far left)."], notes="Exit count other than exit 4 is not documented in the available sources."),
    dict(id="MINI-05", name="Crossbow / archery challenge", source_edition_scope=["NES_GOLD_1991", "NES_ALADDIN_1993"],
         description="Required to enter trolls' castle; Yolkfolk: 'The Archery Game (you will need the Crossbow in your inventory to complete the mini-game)'.",
         entry_exit="Gates entry to trolls' castle (Keldor Castle Area, rooms 0x2C/0x30).", guide_refs=["KG-SEC-MINIGAMES", "YF-MINIGAMES"],
         rom_evidence=["STATIC: crossbow T13 record 37 in room 0x0F; item text index 16."], notes=""),
    dict(id="MINI-06", name="Final tower sequence / Showdown in Zaks' Tower", source_edition_scope=["NES_GOLD_1991", "NES_ALADDIN_1993"],
         description="Final tower sequence: access gated by collecting all stars; final encounter with Zaks. Yolkfolk: finding all stars removes the force-field blocking the way to Zaks' Tower; mini-game called 'Showdown in Zaks' Tower'. ROM text: 'collect all the stars to enter through his magical stargate door'.",
         entry_exit="Zaks' tower / cloud castle (rooms 0x20-0x24); gate requires all stars.", guide_refs=["KG-SEC-MINIGAMES", "YF-MINIGAMES", "YF-OVERVIEW"],
         rom_evidence=["STATIC: star counter $0770 initialized to 250 ($F92A) and decremented on hidden-secret pickup ($FC74); ROM text at file 0x2EC67/0x2ECD7 mentions the stargate door and collecting all stars; 210 hidden-secret star entries in the bank-13 table."],
         notes="ROM total 250 stars is statically confirmed; how the 40 stars beyond the 210 hidden-secret entries are obtained is unresolved (possibly mini-games, per Yolkfolk note)."),
]

# ---------------------------------------------------------------------------
# Edition differences (KGifford, research doc section 2)
# ---------------------------------------------------------------------------
EDITION_DIFFERENCES: list[dict] = [
    dict(id="EDDIFF-01", feature="Magic stars", gold="100", aladdin="250",
         rom_static="Star counter $0770 initialized to 250 ($F92A: LDA #$FA; STA $0770) and decremented per hidden-secret pickup ($FC74). 210 hidden-secret star entries in bank-13 tables $B3CC/$B49F/$B572/$B645.",
         evidence_status="STATICALLY_CONFIRMED", indicator_id="ED-01", notes="Confirms Aladdin for the target ROM; how the remaining 40 stars (250 - 210 hidden secrets) are earned is unresolved."),
    dict(id="EDDIFF-02", feature="Movement", gold="Slower", aladdin="Faster",
         rom_static="49-entry movement speed table present (table.move_speed bank0:$86F5-$8725); no comparative gold-ROM measurement possible.",
         evidence_status="UNRESOLVED", indicator_id="ED-07", notes="Not edition-discriminating without a gold reference ROM."),
    dict(id="EDDIFF-03", feature="Inventory insertion", gold="Earlier ordering behavior", aladdin="Picked-up item is placed as far right as possible",
         rom_static="Inventory queue $8AA4-$8AE2 shifts slot X to X+1 (higher/rightward) when the slot timer expires (X=3 never shifted); natural captures in Phase 10/12 show the shift.",
         evidence_status="STATICALLY_CONFIRMED", indicator_id="ED-06", notes="Static code + prior natural runtime observations; gold code unavailable for direct comparison."),
    dict(id="EDDIFF-04", feature="Terrain/items", gold="Original layout", aladdin="Small terrain changes and some relocated items",
         rom_static="Target ROM T13 table has 64 records; edition-specific placements confirmed for wrench (record 2, room 0x11), medicine recipe (record 55, room 0x05), salt (record 30, room 0x12) which the FAQ places elsewhere in the gold edition.",
         evidence_status="STATICALLY_CONFIRMED", indicator_id="ED-02/ED-04/ED-05", notes="Only edition-specific placements named by the FAQ were checked; full terrain comparison needs a gold ROM."),
    dict(id="EDDIFF-05", feature="Mine elevator control", gold="Four toggle machines; toggling one affects adjacent machines", aladdin="One control machine activated using a nearby item (wrench); afterwards all elevators work",
         rom_static="Item-use handler 31 ($BACC) is item 'A SOLID METAL WRENCH' (text 17, T13 record 2); it acts only in room 0x2D (CMP #$2D) and writes 1 to $0738-$073B (all four elevator flags) on the overlap hit.",
         evidence_status="STATICALLY_CONFIRMED", indicator_id="ED-03", notes="No runtime observation yet."),
    dict(id="EDDIFF-06", feature="Medicine recipe", gold="Found in the mine", aladdin="Found in Grand Dizzy's house",
         rom_static="T13 record 55 (item text 26 'AN OLD MmEDICINE RECIPE') in room 0x05, description 'IN GRAND DIZZY'S HUT NEAR A LARGE CAST IRON COOKING CAULDRON'.",
         evidence_status="STATICALLY_CONFIRMED", indicator_id="ED-04", notes="Aladdin placement confirmed."),
    dict(id="EDDIFF-07", feature="Wrench", gold="Not listed for this edition", aladdin="Aladdin-only; repairs elevator control machine",
         rom_static="Item text record 17 'A SOLID MmETAL WwRENCH' exists; T13 record 2 in room 0x11; item-use handler 31 ($BACC).",
         evidence_status="STATICALLY_CONFIRMED", indicator_id="ED-02/ED-03", notes="Presence + dedicated handler confirm the Aladdin-only item exists in the target ROM."),
    dict(id="EDDIFF-08", feature="Large bag of salt", gold="Left of broken bridge", aladdin="Beach, right of ocean",
         rom_static="T13 record 30 (item text 28 'A LARGE BAG OF SALT') in room 0x12 (Carber Bay, 3,072 px wide) at world_x 2616 (far right); the broken-bridge room is 0x18 and contains no salt record.",
         evidence_status="STATICALLY_CONFIRMED", indicator_id="ED-05", notes="Aladdin placement confirmed."),
]

# ---------------------------------------------------------------------------
# Keldor topology (guide summary + ROM static)
# ---------------------------------------------------------------------------
KELDOR_GUIDE_NODES = [
    dict(node_id="KEL-G-N01", name="Castle Street", note="named as a primary connector (KGifford ASCII map summary)"),
    dict(node_id="KEL-G-N02", name="Bridge Street", note="named as a primary connector"),
    dict(node_id="KEL-G-N03", name="Dock Street", note="named as a primary connector"),
    dict(node_id="KEL-G-N04", name="Tunnel entrances", note="named as primary connectors between the streets"),
    dict(node_id="KEL-G-N05", name="Shopkeeper", note="on the lower street"),
    dict(node_id="KEL-G-N06", name="Portcullis to trolls' castle", note="near Castle Street"),
    dict(node_id="KEL-G-N07", name="Graveyard exit", note="exit toward the graveyard"),
    dict(node_id="KEL-G-N08", name="Pirate ship exit", note="exit toward the pirate ship"),
    dict(node_id="KEL-G-N09", name="Rapids exit", note="exit toward the Rapids"),
    dict(node_id="KEL-G-N10", name="Village exit", note="exit toward the village"),
]
KELDOR_GUIDE_STATEMENTS = [
    dict(statement_id="KEL-G-S01", statement="Castle Street, Bridge Street, Dock Street and tunnel entrances are the primary connectors of Keldor.", kind="connectors", source_section=SECTION_KELDOR),
    dict(statement_id="KEL-G-S02", statement="The shopkeeper is on the lower street.", kind="npc_location", source_section=SECTION_KELDOR),
    dict(statement_id="KEL-G-S03", statement="The portcullis to trolls' castle is near Castle Street.", kind="gate_location", source_section=SECTION_KELDOR),
    dict(statement_id="KEL-G-S04", statement="Keldor has exits toward the graveyard, pirate ship, Rapids and village.", kind="exits", source_section=SECTION_KELDOR),
]

# ROM static Keldor links (source room, target, mechanism, detail)
KELDOR_ROM_LINKS = [
    dict(link_id="KEL-R-01", from_room=0x1D, from_name="Castle Street", to_room=0x13, to_name="The Rapids (Crystal Falls)", mechanism="exit_list_bottom", detail="0x1D bottom list record -> 0x13 (default); reverse 0x13 top list threshold 500 -> 0x1D."),
    dict(link_id="KEL-R-02", from_room=0x13, from_name="The Rapids (Crystal Falls)", to_room=0x0F, to_name="Yolkfolk Treehouse Village base", mechanism="exit_list_top", detail="0x13 top list default -> 0x0F (village); gives the Keldor<->village route."),
    dict(link_id="KEL-R-03", from_room=0x1E, from_name="Bridge Street", to_room=0x17, to_name="Graveyard", mechanism="exit_list_top", detail="0x1E top list threshold 190 -> 0x17; reverse 0x17 bottom list threshold 500 -> 0x18, 1300 -> 0x14, default -> 0x1E."),
    dict(link_id="KEL-R-04", from_room=0x1F, from_name="Dock Street", to_room=0x1A, to_name="Pirate ship upper decks", mechanism="exit_list_top", detail="0x1F top list default -> 0x1A; reverse 0x1A bottom list threshold 100 -> 0x1F."),
    dict(link_id="KEL-R-05", from_room=0x1E, from_name="Bridge Street", to_room=0x1F, to_name="Dock Street", mechanism="exit_list", detail="0x1E bottom -> 0x1F; 0x1F bottom -> 0x1E."),
    dict(link_id="KEL-R-06", from_room=0x1D, from_name="Castle Street", to_room=0x26, to_name="Tunnel 0x26", mechanism="scripted_transition", detail="$A5E1 record 27 (trigger 816,144); 0x26 description 'linking Castle St. to Bridge St.'; 0x1E -> 0x26 record 28."),
    dict(link_id="KEL-R-07", from_room=0x1D, from_name="Castle Street", to_room=0x27, to_name="Tunnel 0x27", mechanism="scripted_transition", detail="$A5E1 record 25 (trigger 1072,144); 0x27 'between Castle St. and Bridge St.'; 0x1E -> 0x27 record 26."),
    dict(link_id="KEL-R-08", from_room=0x1D, from_name="Castle Street", to_room=0x28, to_name="Tunnel 0x28", mechanism="scripted_transition", detail="$A5E1 record 24 (trigger 1136,144); 0x28 'between Dock St. and Castle St.'; 0x1F -> 0x28 record 23."),
    dict(link_id="KEL-R-09", from_room=0x1D, from_name="Castle Street", to_room=0x2B, to_name="Tunnel 0x2B", mechanism="scripted_transition", detail="$A5E1 record 19 (trigger 2256,144); 0x2B 'between Castle St. and Bridge St.'; 0x1E -> 0x2B record 20."),
    dict(link_id="KEL-R-10", from_room=0x1D, from_name="Castle Street", to_room=0x2A, to_name="Tunnel 0x2A", mechanism="scripted_transition", detail="$A5E1 record 18 (trigger 1968,144); 0x2A 'links Castle St. to Dock St.'; 0x1F -> 0x2A record 17."),
    dict(link_id="KEL-R-11", from_room=0x1D, from_name="Castle Street", to_room=0x25, to_name="Tunnel 0x25", mechanism="scripted_transition", detail="$A5E1 record 29 (trigger 176,112); 0x25 'between Dock St. and Castle St.'; 0x1F -> 0x25 record 30."),
    dict(link_id="KEL-R-12", from_room=0x1E, from_name="Bridge Street", to_room=0x29, to_name="Tunnel 0x29", mechanism="scripted_transition", detail="$A5E1 record 21 (trigger 1520,144); 0x29 'between Dock St. and Bridge St.'; 0x1F -> 0x29 record 22."),
    dict(link_id="KEL-R-13", from_room=0x1E, from_name="Bridge Street", to_room=0x7E, to_name="Special stub 0x7E (candidate portcullis / trolls' castle route)", mechanism="exit_list_top_stub", detail="0x1E top list default record -> 0x7E (after 0x17 at 190 and $FF at 2500); 0x13 bottom default -> 0x7E. Stub targets statically include room 0x2C (trolls' castle reception). Unresolved: guide says portcullis is 'near Castle Street'."),
]

# ---------------------------------------------------------------------------
# Quest dependency graph (KGifford; research doc sections 3-4, 5)
# Edge fields: required_item (knowledge_id or text), trigger_condition,
# item_consumption, resulting_world_state, reward, transition, source_section,
# evidence_status, rom_evidence, notes, unresolved.
# "not_specified_by_source" is used wherever the FAQ does not state consumption.
# ---------------------------------------------------------------------------
N_S = "not_specified_by_source"

QUESTS: list[dict] = [
    dict(id="QUEST-01", name="Grand Dizzy's medicine",
         summary="Gather three medicine ingredients (magical star plant, red and white mushroom, empty medicine bottle) and combine them in the cauldron in Grand Dizzy's house to make the full bottle of medicine; give it to Grand Dizzy, who rewards Dizzy with the warm golden dragon egg. The old medicine recipe is an optional hint and its location differs by edition.",
         guide_sections=[SECTION_ITEMS, SECTION_CHARACTERS],
         nodes=["GUIDE-ITEM-016", "GUIDE-ITEM-023", "GUIDE-ITEM-027", "GUIDE-ITEM-028", "GUIDE-ITEM-029", "GUIDE-ITEM-030", "GUIDE-CHAR-005"],
         edges=[
             dict(id="QUEST-01-E1", from_node="GUIDE-ITEM-016", to_node="GUIDE-ITEM-029", required_item="GUIDE-ITEM-016", trigger_condition="Magical star plant is one of three ingredients for Grand Dizzy's medicine; ingredients go in the cauldron on the right side of Grand Dizzy's house.", item_consumption=N_S, resulting_world_state="Medicine assembly progresses (not specified further).", reward=N_S, transition="Cauldron mixing (Grand Dizzy's house).", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: T13 record 6 in room 0x0C (world_x 837); room 0x05 description mentions the cast iron cooking cauldron."], notes="", unresolved=[]),
             dict(id="QUEST-01-E2", from_node="GUIDE-ITEM-023", to_node="GUIDE-ITEM-029", required_item="GUIDE-ITEM-023", trigger_condition="Red and white mushroom is one of three medicine ingredients; place in the cauldron.", item_consumption=N_S, resulting_world_state="Medicine assembly progresses.", reward=N_S, transition="Cauldron mixing.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: T13 record 5 in room 0x11 (world_x 620)."], notes="", unresolved=[]),
             dict(id="QUEST-01-E3", from_node="GUIDE-ITEM-027", to_node="GUIDE-ITEM-029", required_item="GUIDE-ITEM-027", trigger_condition="Empty medicine bottle is the medicine component/container; ingredients go in the cauldron on the right side of Grand Dizzy's house.", item_consumption=N_S, resulting_world_state="Medicine assembly progresses.", reward=N_S, transition="Cauldron mixing.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: T13 record 4 in room 0x0B (world_x 841)."], notes="", unresolved=[]),
             dict(id="QUEST-01-E4", from_node="GUIDE-ITEM-028", to_node="GUIDE-ITEM-029", required_item="GUIDE-ITEM-028", trigger_condition="Reading the old medicine recipe hints at the medicine ingredients (optional).", item_consumption=N_S, resulting_world_state="Hint only; no required state change stated.", reward="Ingredient hint (optional).", transition=N_S, source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: T13 record 55 in room 0x05 (Grand Dizzy's hut) - Aladdin placement; world_x 310.", "EDITION: gold location 'Mine' (GUIDE_REPORTED, gold only)."], notes="Recipe location differs by edition; ROM confirms the Aladdin placement.", unresolved=["Whether the recipe is consumed or persistent is not specified."]),
             dict(id="QUEST-01-E5", from_node="GUIDE-ITEM-029", to_node="GUIDE-ITEM-030", required_item="GUIDE-ITEM-029", trigger_condition="Give the full bottle of medicine to Grand Dizzy (after assembling all three ingredients).", item_consumption=N_S, resulting_world_state="Grand Dizzy is cured.", reward="Warm golden dragon egg (given by Grand Dizzy).", transition="Character reward: Grand Dizzy -> Dizzy.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: full medicine T13 record 3 in room 0x05 (world_x 590); dragon egg T13 record 48 in room 0x05 (world_x 148) and record 49 in room 0x2E (world_x 1680)."], notes="ROM has a dragon-egg record inside Grand Dizzy's hut, consistent with the reward being placed there.", unresolved=["Aladdin dragon-egg drop/leave-in-lair behavior unverified; role of the second egg record (0x2E) unresolved."]),
         ],
         unresolved=["All medicine steps are GUIDE_REPORTED only; none of records 3,4,5,6,48,55 has been naturally picked up or used in a captured scenario.",
                     "Cauldron interaction code and item-use handlers for these records are not decoded."]),

    dict(id="QUEST-02", name="Pogie -> Dylan",
         summary="Take the small animal cage from Daisy's house, drop it on Pogie near Dizzy's house to capture him, then give the cage containing Pogie to Dylan, who gives the incredibly small pygmy cow (no known use; not required to finish).",
         guide_sections=[SECTION_ITEMS, SECTION_CHARACTERS],
         nodes=["GUIDE-ITEM-015", "GUIDE-ITEM-042", "GUIDE-ITEM-043", "GUIDE-CHAR-001", "GUIDE-CHAR-004"],
         edges=[
             dict(id="QUEST-02-E1", from_node="GUIDE-ITEM-015", to_node="GUIDE-ITEM-042", required_item="GUIDE-ITEM-015", trigger_condition="Drop the small animal cage on Pogie (fluffle) near Dizzy's house to capture him.", item_consumption=N_S, resulting_world_state="Pogie captured.", reward="Cage containing Pogie.", transition="World interaction near Dizzy's house.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: small animal cage T13 record 50 in room 0x02 (Daisy's empty hut).", "STATIC: cage-containing-Pogie records 51 (room 0x0D) and 52 (room 0x0E), both world_x 2380, screen_y 240."], notes="ROM has TWO placement records for the caged Pogie item text (rooms 0x0D and 0x0E, village rooms near Daisy's home and Dizzy's own hut).", unresolved=["The relation between the cage drop, the trap flag and the two T13 records 51/52 is not statically decoded."]),
             dict(id="QUEST-02-E2", from_node="GUIDE-ITEM-042", to_node="GUIDE-ITEM-043", required_item="GUIDE-ITEM-042", trigger_condition="Give the cage containing Pogie to Dylan.", item_consumption=N_S, resulting_world_state="Dylan satisfied.", reward="Incredibly small pygmy cow.", transition="Character reward: Dylan -> Dizzy.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: pygmy cow T13 record 46 in room 0x01 (Dylan's hut, world_x 250)."], notes="Pygmy cow use: FAQ author reports no known use; not required to finish. Preserve as unknown.", unresolved=["Pygmy cow use/behavior remains unknown per FAQ; Yolkfolk's Mega Drive 'Prince's Secret Sign' Pigmy Cow bonus is 16-bit-only and not evidence for the NES target ROM."]),
         ],
         unresolved=["Pogie NPC entity/placement is not statically identified."]),

    dict(id="QUEST-03", name="Dora -> Prince Clumsy -> Crossbow",
         summary="Dora has been turned into a frog (item in Dora's house). Give the frog to Prince Clumsy; he restores Dora and gives the crossbow with bolts, which is required to enter trolls' castle in Keldor (the archery challenge).",
         guide_sections=[SECTION_ITEMS, SECTION_CHARACTERS, SECTION_MINIGAMES],
         nodes=["GUIDE-ITEM-017", "GUIDE-ITEM-020", "GUIDE-CHAR-007", "GUIDE-CHAR-008"],
         edges=[
             dict(id="QUEST-03-E1", from_node="GUIDE-ITEM-017", to_node="GUIDE-CHAR-007", required_item="GUIDE-ITEM-017", trigger_condition="Return Dora (frog item) to Prince Clumsy.", item_consumption=N_S, resulting_world_state="Dora restored.", reward="Crossbow with bolts.", transition="Character interaction: Prince Clumsy.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: Dora-frog T13 record 36 in room 0x04 (Dora's homely hut, world_x 130).", "STATIC: crossbow T13 record 37 in room 0x0F (world_x 467, screen_y 240)."], notes="CONFLICTING_EVIDENCE: ROM places a crossbow pickup record (T13 record 37) in the village-base room 0x0F; the guide says Prince Clumsy gives it.", unresolved=["Crossbow reward vs T13 record 37 placement is a CONFLICTING_EVIDENCE item until runtime-observed."]),
             dict(id="QUEST-03-E2", from_node="GUIDE-ITEM-020", to_node="QUEST-03-GATE", required_item="GUIDE-ITEM-020", trigger_condition="Crossbow is required to enter trolls' castle in Keldor / complete the archery challenge mini-game.", item_consumption=N_S, resulting_world_state="Access to trolls' castle (Keldor Castle Area) enabled (per guide).", reward="Entry to trolls' castle; rope bridge kit inside.", transition="Archery challenge mini-game gate.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: crossbow item text index 16 exists in the ROM item table."], notes="Gate mechanism not statically decoded.", unresolved=["Archery mini-game implementation and gate flag not identified."]),
         ],
         unresolved=["Prince Clumsy NPC not located in ROM room descriptions or item text."]),

    dict(id="QUEST-04", name="Denzil and the straw/match/flippers sequence",
         summary="Denzil is frozen in his house. The pile of dry straw (left of Denzil's house) and the dry match (area below Zaks' castle) are used with dry straw to light a fire and save Denzil; he gives the flippers, which allow swimming but do not provide underwater breathing.",
         guide_sections=[SECTION_ITEMS, SECTION_CHARACTERS],
         nodes=["GUIDE-ITEM-014", "GUIDE-ITEM-040", "GUIDE-ITEM-041", "GUIDE-CHAR-003"],
         edges=[
             dict(id="QUEST-04-E1", from_node="GUIDE-ITEM-014", to_node="GUIDE-CHAR-003", required_item="GUIDE-ITEM-014", trigger_condition="Pile of dry straw is one of two components used to unfreeze Denzil.", item_consumption=N_S, resulting_world_state="Denzil unfreeze component 1 applied.", reward=N_S, transition="Denzil's house (room 0x07) interaction.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: straw T13 record 54 in room 0x0C (world_x 970)."], notes="", unresolved=[]),
             dict(id="QUEST-04-E2", from_node="GUIDE-ITEM-040", to_node="GUIDE-CHAR-003", required_item="GUIDE-ITEM-040", trigger_condition="Dry match is used with the dry straw to light a fire and save Denzil.", item_consumption=N_S, resulting_world_state="Denzil unfrozen (fire lit).", reward=N_S, transition="Denzil's house (room 0x07) interaction.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: dry match T13 record 53 in room 0x18 (grasslands near broken bridge, world_x 1034)."], notes="Room 0x18's top exit list targets 0x21 (Zaks' cloud castle) above threshold 1500, so the grasslands lie below the cloud castle.", unresolved=[]),
             dict(id="QUEST-04-E3", from_node="GUIDE-CHAR-003", to_node="GUIDE-ITEM-041", required_item="GUIDE-ITEM-041", trigger_condition="Denzil gives the flippers after being saved.", item_consumption=N_S, resulting_world_state="Denzil saved; swimming enabled (no underwater breathing).", reward="Flippers.", transition="Character reward: Denzil -> Dizzy.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: flippers T13 record 21 in room 0x07 (Denzil's party pad, world_x 184, world_y 240)."], notes="", unresolved=[]),
         ],
         unresolved=["The fire/lighting interaction code is not statically identified."]),

    dict(id="QUEST-05", name="Dozy and the cymbals/rug sequence",
         summary="Dozy is asleep; the brass cymbals wake him, and he gives the thick Persian rug, which covers a spiky area in Zaks' castle.",
         guide_sections=[SECTION_ITEMS, SECTION_CHARACTERS],
         nodes=["GUIDE-ITEM-048", "GUIDE-ITEM-049", "GUIDE-CHAR-006"],
         edges=[
             dict(id="QUEST-05-E1", from_node="GUIDE-ITEM-048", to_node="GUIDE-CHAR-006", required_item="GUIDE-ITEM-048", trigger_condition="Brass cymbals wake Dozy (asleep).", item_consumption=N_S, resulting_world_state="Dozy awake.", reward="Thick Persian rug.", transition="Character interaction: Dozy (room 0x06).", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: brass cymbals T13 record 58 in room 0x2D (mining room near elevator control machines, world_x 1800, screen_y 90).", "STATIC: thick Persian rug T13 record 39 in room 0x06 (Dozy's hut, world_x 173, world_y 240)."], notes="CONFLICTING_EVIDENCE: FAQ places the cymbals 'area under bridge right of volcano' but the ROM record is in room 0x2D.", unresolved=["Resolve guide landmark wording vs. ROM room 0x2D placement."]),
             dict(id="QUEST-05-E2", from_node="GUIDE-ITEM-049", to_node="QUEST-12", required_item="GUIDE-ITEM-049", trigger_condition="Thick Persian rug covers the spiky area in Zaks' castle.", item_consumption=N_S, resulting_world_state="Spiky area in Zaks' castle covered (access).", reward=N_S, transition="Use in Zaks' Castle (rooms 0x20-0x24).", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=[], notes="", unresolved=["Spiky area in Zaks' castle not statically identified."]),
         ],
         unresolved=[]),

    dict(id="QUEST-06", name="Blackheart and the rum",
         summary="The barrel of pirate's rum lies by the waterfall (room 0x13 Crystal Falls), accessible after the Rapids; give it to Blackheart to be admitted to the pirate ship. The pirate ship holds the Keldor portcullis winch handle (rigging), the Zaks' portcullis winch handle (deep in the ship) and the sticks of dynamite (hull); the very strong crowbar (Bridge Street) opens a trapdoor in the pirate ship.",
         guide_sections=[SECTION_ITEMS, SECTION_CHARACTERS],
         nodes=["GUIDE-ITEM-031", "GUIDE-ITEM-032", "GUIDE-ITEM-033", "GUIDE-ITEM-034", "GUIDE-ITEM-035", "GUIDE-CHAR-012"],
         edges=[
             dict(id="QUEST-06-E1", from_node="GUIDE-ITEM-031", to_node="QUEST-06-GATE", required_item="GUIDE-ITEM-031", trigger_condition="Give the barrel of pirate's rum to Blackheart; the rum is by the waterfall, accessible after the Rapids.", item_consumption=N_S, resulting_world_state="Blackheart admits Dizzy to the pirate ship.", reward="Entry to Blackheart's pirate ship.", transition="Character gate: Blackheart.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: rum T13 record 63 in room 0x13 (Crystal Falls of Swift River, world_x 428).", "STATIC: rooms 0x19-0x1C descriptions name Blackheart's pirate ship."], notes="", unresolved=["Blackheart admission trigger code not identified."]),
             dict(id="QUEST-06-E2", from_node="GUIDE-ITEM-032", to_node="GUIDE-ITEM-033", required_item="GUIDE-ITEM-032", trigger_condition="Very strong crowbar (right side of Bridge Street per guide) opens the trapdoor in the pirate ship, giving access to the lower ship where the Zaks' portcullis winch handle (and dynamite) lie.", item_consumption=N_S, resulting_world_state="Pirate ship trapdoor opened.", reward="Access to ship interior/hull.", transition="Use at pirate ship trapdoor.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: crowbar T13 record 38 in room 0x1E (Bridge Street) at world_x 60 (far LEFT of 1,920 px); Zaks' handle record 62 in room 0x1B (world_x 780); dynamite record 61 in room 0x1C (world_x 1016)."], notes="CONFLICTING_EVIDENCE: guide says right side of Bridge Street; ROM record is at world_x 60 (left).", unresolved=["Resolve crowbar left/right discrepancy."]),
             dict(id="QUEST-06-E3", from_node="GUIDE-ITEM-035", to_node="QUEST-07", required_item="GUIDE-ITEM-035", trigger_condition="Portcullis winch handle (pirate ship) opens the Keldor portcullis to trolls' castle (distinct from Zaks' handle).", item_consumption=N_S, resulting_world_state="Keldor portcullis to trolls' castle opened.", reward="Access to trolls' castle.", transition="Use at Keldor portcullis.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: Keldor portcullis handle (item text 43 'A PORTCULLIS WINCH WHEEL') T13 record 40 in room 0x19 (pirate ship rigging, world_x 200)."], notes="", unresolved=[]),
             dict(id="QUEST-06-E4", from_node="GUIDE-ITEM-034", to_node="GUIDE-ITEM-030", required_item="GUIDE-ITEM-034", trigger_condition="Sticks of dynamite (bottom of pirate ship, room 0x1C) blast rocks in the mine at 'Danger! Blasting Area', opening the dragon area.", item_consumption=N_S, resulting_world_state="Dragon area opened in the mine.", reward="Access to dragon area (dragon's lair).", transition="Use in mine blasting area.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: dynamite T13 record 61 in room 0x1C (ship hull, world_x 1016)."], notes="", unresolved=["'Danger! Blasting Area' not statically identified."]),
         ],
         unresolved=[]),

    dict(id="QUEST-07", name="Troll Castle and the bridge-building kit",
         summary="The crossbow challenge gates entry to trolls' castle in Keldor and the portcullis winch handle opens the Keldor portcullis; inside trolls' castle lies the complete DIY rope bridge kit, which spans the gap in the graveyard.",
         guide_sections=[SECTION_ITEMS, SECTION_CHARACTERS, SECTION_MINIGAMES],
         nodes=["GUIDE-ITEM-020", "GUIDE-ITEM-035", "GUIDE-ITEM-036", "GUIDE-ITEM-039", "QUEST-07-GATE"],
         edges=[
             dict(id="QUEST-07-E1", from_node="QUEST-07-GATE", to_node="GUIDE-ITEM-036", required_item="GUIDE-ITEM-020", trigger_condition="Crossbow required to enter trolls' castle in Keldor (archery challenge); portcullis opened with the portcullis winch handle.", item_consumption=N_S, resulting_world_state="Trolls' castle entered.", reward="Rope bridge kit inside trolls' castle.", transition="Keldor Castle Area rooms (0x2C, 0x30).", source_section=SECTION_MINIGAMES, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: rope bridge kit T13 record 41 in room 0x30 ('deadly castle', world_x 190).", "STATIC: stub 0x7E targets include room 0x2C (trolls' castle reception)."], notes="", unresolved=["Entry path to 0x2C/0x30 not naturally observed."]),
             dict(id="QUEST-07-E2", from_node="GUIDE-ITEM-036", to_node="GUIDE-ITEM-039", required_item="GUIDE-ITEM-036", trigger_condition="Complete DIY rope bridge kit spans the gap in the graveyard; the key with skull motif is found in the graveyard after the bridge kit is used.", item_consumption=N_S, resulting_world_state="Graveyard gap spanned; skull key accessible.", reward="Key with skull motif.", transition="Graveyard (room 0x17).", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: key with skull motif T13 record 34 in room 0x17 (graveyard, world_x 1680, world_y 44)."], notes="", unresolved=["The 'after bridge kit is used' gate is not statically verified."]),
         ],
         unresolved=[]),

    dict(id="QUEST-08", name="Mine dragon and the golden egg",
         summary="Grand Dizzy gives the warm golden dragon egg, which prevents the mine dragon from attacking and allows entry to its lair. In the Aladdin edition, drop the egg and leave it in the lair before exiting (edition-specific warning).",
         guide_sections=[SECTION_ITEMS, SECTION_CHARACTERS],
         nodes=["GUIDE-ITEM-030", "GUIDE-CHAR-015"],
         edges=[
             dict(id="QUEST-08-E1", from_node="GUIDE-ITEM-030", to_node="QUEST-08-LAIR", required_item="GUIDE-ITEM-030", trigger_condition="Carrying the warm golden dragon egg prevents the mine dragon from attacking, allowing entry to its lair.", item_consumption=N_S, resulting_world_state="Mine dragon does not attack; entry to lair allowed.", reward="Access to dragon's lair.", transition="Mine dragon gate.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: dragon egg T13 record 48 in room 0x05 (Grand Dizzy's hut, world_x 148) and record 49 in room 0x2E (mine, world_x 1680)."], notes="", unresolved=["Dragon encounter code and the lair's room identity not statically confirmed."]),
             dict(id="QUEST-08-E2", from_node="QUEST-08-LAIR-EXIT", to_node="QUEST-08-LAIR", required_item="GUIDE-ITEM-030", trigger_condition="Aladdin only: drop the golden egg and leave it in the lair before exiting.", item_consumption="claimed_preserved_by_dropping (left in lair); exact mechanics not specified", resulting_world_state="Egg left in lair before exit (Aladdin behavior).", reward=N_S, transition="Lair exit.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", edition_scope=["NES_ALADDIN_1993"], rom_evidence=["STATIC: second dragon-egg record 49 in room 0x2E (mine near disused railway track, world_x 1680, screen_y 160)."], notes="EDITION SCOPE: NES_ALADDIN_1993 only (FAQ edition note). The second egg record in the mine is the leading static candidate for the leave-behind/lair mechanic.", unresolved=["Drop-and-leave behavior not runtime-observed; relation of record 49 to the lair is a hypothesis only."]),
         ],
         unresolved=["Aladdin egg drop behavior (priority reconciliation target 4)."]),

    dict(id="QUEST-09", name="Dragon's lair and the shamrock",
         summary="The solid gold Irish shamrock is found in the dragon's lair; give it to the leprechaun (Shamus) below Zaks' castle to make him move out of the way.",
         guide_sections=[SECTION_ITEMS, SECTION_CHARACTERS],
         nodes=["GUIDE-ITEM-037", "GUIDE-CHAR-010"],
         edges=[
             dict(id="QUEST-09-E1", from_node="GUIDE-ITEM-037", to_node="GUIDE-CHAR-010", required_item="GUIDE-ITEM-037", trigger_condition="Give the solid gold Irish shamrock (from the dragon's lair) to the leprechaun below Zaks' castle; he moves.", item_consumption=N_S, resulting_world_state="Leprechaun moves; route below Zaks' castle opened.", reward="Passage below Zaks' castle.", transition="Character interaction: Shamus/leprechaun.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: shamrock T13 record 57 in room 0x2E (underground in the mines near the disused railway track, world_x 1850, screen_y 120)."], notes="Region-consistent with the mine; 'dragon's lair' not named in ROM room descriptions.", unresolved=["Confirm the dragon's lair room identity (0x2E candidate)."]),
         ],
         unresolved=[]),

    dict(id="QUEST-10", name="Shopkeeper, large coin and green bean",
         summary="The large coin lies in the ocean beneath a rock removed with the crowbar; give it to the shopkeeper (Castle Street) to obtain the magic green bean; plant the bean below Zaks' castle near a sign to grow a climbable beanstalk.",
         guide_sections=[SECTION_ITEMS, SECTION_CHARACTERS],
         nodes=["GUIDE-ITEM-047", "GUIDE-ITEM-050", "GUIDE-CHAR-011"],
         edges=[
             dict(id="QUEST-10-E1", from_node="GUIDE-ITEM-047", to_node="GUIDE-ITEM-050", required_item="GUIDE-ITEM-047", trigger_condition="Give the large coin (found in the ocean beneath a rock removed with the crowbar) to the shopkeeper.", item_consumption=N_S, resulting_world_state="Green bean obtained from the shopkeeper.", reward="Magic green bean.", transition="Shopkeeper exchange (Castle Street, room 0x1D).", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: large coin T13 record 47 in room 0x31 (cave below ocean floor, world_x 240); green bean T13 record 29 in room 0x1D (Castle Street, world_x 934); room 0x1D description names the shopkeeper."], notes="", unresolved=["Shopkeeper exchange code not identified."]),
             dict(id="QUEST-10-E2", from_node="GUIDE-ITEM-050", to_node="QUEST-12", required_item="GUIDE-ITEM-050", trigger_condition="Plant the magic green bean below Zaks' castle near a sign; it grows into a climbable beanstalk.", item_consumption=N_S, resulting_world_state="Climbable beanstalk grown below Zaks' castle.", reward="Climbing route to Zaks' castle.", transition="Use below Zaks' castle.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=[], notes="", unresolved=["Sign/planting location not statically identified."]),
         ],
         unresolved=[]),

    dict(id="QUEST-11", name="Graveyard, spade, bucket and trampet",
         summary="The gravedigger's rusty spade (exit 4 of the mine-cart scene; placed at far left of Bridge Street) opens a diggable grave in the graveyard; the grave area yields the empty old tin bucket (fill with water there to get the bucket full of water) and the gymnast's bouncy trampet (lets Dizzy bounce out of the grave). The bucket full of water extinguishes fire in Zaks' castle and opens access onward; the key with skull motif (graveyard, after the rope bridge kit is used) activates the elevator in Zaks' castle.",
         guide_sections=[SECTION_ITEMS, SECTION_CHARACTERS, SECTION_MINIGAMES],
         nodes=["GUIDE-ITEM-038", "GUIDE-ITEM-051", "GUIDE-ITEM-052", "GUIDE-ITEM-053", "GUIDE-ITEM-039", "GUIDE-ITEM-036"],
         edges=[
             dict(id="QUEST-11-E1", from_node="GUIDE-ITEM-038", to_node="GUIDE-ITEM-051", required_item="GUIDE-ITEM-038", trigger_condition="Gravedigger's rusty spade opens a diggable grave in the graveyard.", item_consumption=N_S, resulting_world_state="Grave dug; items beneath the grave become accessible.", reward="Access to empty old tin bucket (and bouncy trampet) in the grave area.", transition="Dig at graveyard grave.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: spade T13 record 42 in room 0x1E (Bridge St, world_x 60, world_y 78); bucket record 31 / trampet record 44 in room 0x14 (cave below graveyard).", "CORROBORATION: Helpline transcript says the spade at far left of Bridge Street is reached by completing the mine cart game."], notes="ROM item text: 'A GRAVEDIGGERS MUDDY SPADE' (FAQ says 'rusty').", unresolved=["Spade's 'exit 4 of mine-cart scene' is not statically linked to T13 record 42's placement in 0x1E."]),
             dict(id="QUEST-11-E2", from_node="GUIDE-ITEM-051", to_node="GUIDE-ITEM-052", required_item="GUIDE-ITEM-051", trigger_condition="Fill the empty old tin bucket with water in that area (grave under the graveyard).", item_consumption=N_S, resulting_world_state="Bucket full of water.", reward="Bucket full of water.", transition="Fill in graveyard cave area (room 0x14).", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: empty bucket record 31 (room 0x14, world_x 500) and full bucket record 32 (room 0x14, world_x 900)."], notes="", unresolved=[]),
             dict(id="QUEST-11-E3", from_node="GUIDE-ITEM-052", to_node="QUEST-12", required_item="GUIDE-ITEM-052", trigger_condition="Bucket full of water extinguishes fire in Zaks' castle and opens access onward.", item_consumption=N_S, resulting_world_state="Fire in Zaks' castle extinguished; access onward opened.", reward="Access onward in Zaks' castle.", transition="Use in Zaks' Castle (rooms 0x20-0x24).", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=[], notes="", unresolved=["Fire object in Zaks' castle not statically identified."]),
             dict(id="QUEST-11-E4", from_node="GUIDE-ITEM-053", to_node="GUIDE-ITEM-038", required_item="GUIDE-ITEM-053", trigger_condition="Gymnast's bouncy trampet lets Dizzy bounce out of the grave (FAQ author knows no other use).", item_consumption=N_S, resulting_world_state="Dizzy can exit the grave.", reward="Exit from grave.", transition="Use in grave area (room 0x14).", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: trampet T13 record 44 in room 0x14 (world_x 120, screen_y 80)."], notes="No other use known per FAQ; do not invent.", unresolved=[]),
             dict(id="QUEST-11-E5", from_node="GUIDE-ITEM-039", to_node="QUEST-12", required_item="GUIDE-ITEM-039", trigger_condition="Key with skull motif (graveyard, after bridge kit is used) activates the elevator in Zaks' castle.", item_consumption=N_S, resulting_world_state="Elevator in Zaks' castle activated.", reward="Elevator access in Zaks' castle.", transition="Use at Zaks' castle elevator.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: skull key T13 record 34 in room 0x17 (graveyard, world_x 1680, world_y 44)."], notes="", unresolved=["Elevator object/flag in Zaks' castle not statically identified."]),
         ],
         unresolved=[]),

    dict(id="QUEST-12", name="Zaks' Castle and final access conditions",
         summary="Daisy is held in Zaks' cloud castle. Access to Zaks' tower is gated by collecting all stars (the ROM initializes a 250-star counter and states the stargate door opens when all stars are collected). Zaks' portcullis winch handle (pirate ship) opens the castle's main door; the thick Persian rug covers a spiky area, the bucket full of water extinguishes fire and opens access onward, the key with skull motif activates the castle elevator, and the magic green bean grows a climbable beanstalk below the castle. The final encounter is Zaks in the final tower sequence ('Showdown in Zaks' Tower').",
         guide_sections=[SECTION_MINIGAMES, SECTION_CHARACTERS, SECTION_ITEMS],
         nodes=["GUIDE-ITEM-033", "GUIDE-ITEM-049", "GUIDE-ITEM-052", "GUIDE-ITEM-039", "GUIDE-ITEM-050", "GUIDE-CHAR-002", "QUEST-12-GATE"],
         edges=[
             dict(id="QUEST-12-E1", from_node="QUEST-12-GATE", to_node="QUEST-12-GATE", required_item="ALL_MAGIC_STARS", trigger_condition="Access to the final tower is gated by collecting all stars; Yolkfolk: finding all stars removes the force-field blocking the way to Zaks' Tower; ROM text: collect all the stars to enter through the magical stargate door.", item_consumption=N_S, resulting_world_state="Stargate door / force-field opens when all 250 stars are collected (Aladdin target).", reward="Entry to Zaks' tower.", transition="Final tower sequence / Showdown in Zaks' Tower.", source_section=SECTION_MINIGAMES, evidence_status="GUIDE_REPORTED", edition_scope=["NES_ALADDIN_1993"], rom_evidence=["STATIC: $F92A LDA #$FA; STA $0770 (counter=250); $FC89 DEC $0770 on hidden-secret pickup.", "STATIC: ROM text at file 0x2EC67 ('collect all the stars to enter through his magical stargate door') and 0x2ECD7 ('WELL DONE! YOU HAVE COLLECTED ALL THE STARS AND CAN NOW ENTER ZAKS' TOWER').", "STATIC: 210 hidden-secret star entries in bank-13 tables."], notes="ROM star total 250 confirmed statically (ED-01); the 210 hidden secrets vs 250 total difference (40 stars) is unresolved (possibly mini-game stars per Yolkfolk).", unresolved=["How the remaining 40 stars are awarded (mini-games / other sources) is not established.", "Star-gate check code location not decoded."]),
             dict(id="QUEST-12-E2", from_node="GUIDE-ITEM-033", to_node="QUEST-12-GATE", required_item="GUIDE-ITEM-033", trigger_condition="Zaks' portcullis winch handle (from the pirate ship) opens the main door in Zaks' castle.", item_consumption=N_S, resulting_world_state="Main door of Zaks' castle opened.", reward="Entry to Zaks' castle.", transition="Use at Zaks' castle main door.", source_section=SECTION_ITEMS, evidence_status="GUIDE_REPORTED", rom_evidence=["STATIC: Zaks' handle T13 record 62 in room 0x1B (pirate ship, world_x 780); item text 53 'ZAKS' PORTCULLIS WINCH HANDLE'."], notes="", unresolved=[]),
         ],
         unresolved=["Zaks' Castle rooms 0x20-0x24 are statically described but not represented in Game IR or runtime captures."]),
]

# ---------------------------------------------------------------------------
# Source registry (external sources + internal evidence sources)
# ---------------------------------------------------------------------------
SOURCES: list[dict] = [
    dict(
        source_id="KGifford-GameFAQs-1998",
        title="The Fantastic Adventures of Dizzy -- FAQ",
        author="KGifford / |tsr",
        publisher="GameFAQs",
        url=SOURCE_URLS["KGifford-GameFAQs-1998"],
        source_type="faq_walkthrough",
        published="1998-04-02",
        accessed="2026-12-26",
        retrieval_status="not_directly_retrieved_http_403_antibot; content taken from research-document transcription",
        edition_scope=["NES_GOLD_1991", "NES_ALADDIN_1993"],
        edition_confidence="high",
        authority_tier="primary_reference",
        best_use="Item semantics, character quests, edition deltas, mini-games, Keldor topology",
        treatment="Primary reference; retain edition qualifiers",
        known_limitations=[
            "Broad locations only; no screen coordinates or room IDs.",
            "Consumption/persistence/one-time trigger semantics not consistently specified.",
            "Pygmy cow use explicitly unresolved; not required to finish.",
            "Retrieved via research-document transcription (direct GameFAQs fetch blocked by anti-bot interstitial on 2026-12-26).",
        ],
        sections=[
            {"section_id": SECTION_EDITIONS, "topic": "edition differences gold vs Aladdin"},
            {"section_id": SECTION_ITEMS, "topic": "item catalogue"},
            {"section_id": SECTION_CHARACTERS, "topic": "characters and quest relationships"},
            {"section_id": SECTION_MINIGAMES, "topic": "mini-games / special sequences"},
            {"section_id": SECTION_KELDOR, "topic": "Keldor ASCII connectivity map"},
        ],
    ),
    dict(
        source_id="Yolkfolk-GameArchive",
        title="Fantastic Dizzy / The Fantastic Adventures of Dizzy (game archive page)",
        author="Yolkfolk.com (fan archive)",
        publisher="Yolkfolk.com",
        url=SOURCE_URLS["Yolkfolk-GameArchive"],
        source_type="fan_archive_overview_and_map_index",
        published="undated (live page)",
        accessed="2026-12-26",
        retrieval_status="fetched_http_200 (35,361 bytes, sha256 1c7671b9...432c)",
        edition_scope=["NES_GOLD_1991", "NES_ALADDIN_1993"],
        edition_confidence="high",
        authority_tier="primary_map_index",
        best_use="Region inventory and NES map index; overview; mini-game list; 100/250-star distinction",
        treatment="Primary map index; map files still need retrieval (NES links are placeholder assets/images/placeholders/generic.svg)",
        known_limitations=[
            "Self-described fan archive, not a publisher manual.",
            "All 14 NES map links resolve to the same placeholder SVG; no map image retrievable on 2026-12-26.",
            "Some overview material covers 16-bit / Mega Drive versions; edition scope must be checked per claim (e.g. Pigmy Cow 'Purple Rain' bonus is Mega Drive only).",
        ],
        sections=[
            {"section_id": SECTION_YF_OVERVIEW, "topic": "overview, 250/100 stars, places list"},
            {"section_id": SECTION_YF_MAPS, "topic": "GAME MAPS category index (14 NES categories)"},
            {"section_id": SECTION_YF_MINIGAMES, "topic": "mini-game list and 'all mini-game stars' note"},
            {"section_id": SECTION_YF_HINTS, "topic": "Hints and Tips block"},
        ],
    ),
    dict(
        source_id="Yolkfolk-HelplineTranscript-1993",
        title="Fantastic Dizzy walkthrough - Codemasters Helpline transcript (For All Versions - 19.8.93)",
        author="Codemasters Helpline (transcribed by Yolkfolk)",
        publisher="Yolkfolk.com",
        url=SOURCE_URLS["Yolkfolk-HelplineTranscript-1993"],
        source_type="official_helpline_transcript",
        published="1993-08-19",
        accessed="2026-12-26",
        retrieval_status="fetched_http_200 (20,448 bytes, sha256 3553291a...30aa)",
        edition_scope=["NES_ALADDIN_1993", "UNSPECIFIED"],
        edition_confidence="medium (declares 'For All Versions', dated 1993, describes the 250-star/wrench ruleset)",
        authority_tier="corroborating_comparative",
        best_use="Corroboration of Aladdin-ruleset details (250 stars, wrench at mine entrance, recipe in Grand Dizzy's room, salt on beach, spade at Bridge Street)",
        treatment="Corroborating comparative source only; never sole proof of target-ROM behavior",
        known_limitations=[
            "Declared 'For All Versions'; not edition-specific by itself.",
            "Dated after the 1993 Aladdin NES release; content matches the 250-star/one-wrench ruleset.",
            "No mention of 'The Other Side', waterfall or rapids.",
        ],
        sections=[
            {"section_id": SECTION_HELP_HEADER, "topic": "scope header"},
            {"section_id": SECTION_HELP_STARS, "topic": "250 stars required"},
            {"section_id": SECTION_HELP_MINE, "topic": "mine elevator machine and wrench location"},
            {"section_id": SECTION_HELP_MEDICINE, "topic": "Grand Dizzy medicine recipe/ingredients"},
            {"section_id": SECTION_HELP_SALT, "topic": "broken bridge and bag of salt on the beach"},
            {"section_id": SECTION_HELP_KELDOR, "topic": "Bridge Street spade from mine cart game"},
        ],
    ),
    dict(
        source_id="rcarter2-Vizzed-2013",
        title="Fantastic Adventures of Dizzy Walkthroughb",
        author="rcarter2",
        publisher="Vizzed",
        url=SOURCE_URLS["rcarter2-Vizzed-2013"],
        source_type="walkthrough",
        published="2013",
        accessed="2026-12-26",
        retrieval_status="fetch_failed (curl transfer error); content taken from research-document summary",
        edition_scope=["NES_GOLD_1991"],
        edition_confidence="high (body explicitly describes 100 stars and four separate mine elevator controls)",
        authority_tier="comparative_only",
        best_use="Gold-cartridge comparison only: route, hazards, action sequence",
        treatment="Comparative source only; its 100-star and four-switch mine-control details must NOT be imported as Aladdin facts",
        known_limitations=[
            "Documents the gold-cartridge ruleset (100 stars, four mine-control switches), not the target Aladdin edition.",
            "Not directly retrieved on 2026-12-26.",
        ],
        sections=[
            {"section_id": "RC-WALKTHROUGH", "topic": "gold-cartridge walkthrough body (100 stars, four mine elevator controls)"},
        ],
    ),
    dict(
        source_id="Yolkfolk-Forum-Poster-2026",
        title="Looking for specific poster (Yolkfolk forum thread)",
        author="Yolkfolk forum contributors",
        publisher="Yolkfolk.com",
        url=SOURCE_URLS["Yolkfolk-Forum-Poster-2026"],
        source_type="forum_discussion",
        published="2026",
        accessed="2026-12-26",
        retrieval_status="fetch_failed_http_403",
        edition_scope=["NES_BOTH_EDITIONS", "UNSPECIFIED"],
        edition_confidence="low (identifies a PAL NES poster map; exact edition unverified)",
        authority_tier="candidate_only",
        best_use="Candidate full-world visual reference (restored/upscaled PAL NES poster map)",
        treatment="Candidate only; verify image content and edition before use",
        known_limitations=["Not retrieved (HTTP 403).", "Poster is a candidate overview image, not a substitute for the per-area map set."],
        sections=[{"section_id": "YF-FORUM-6893", "topic": "PAL NES poster map discussion"}],
    ),
    dict(
        source_id="MobyGames-NES-Releases",
        title="The Fantastic Adventures of Dizzy - NES releases",
        author="MobyGames contributors",
        publisher="MobyGames",
        url=SOURCE_URLS["MobyGames-NES-Releases"],
        source_type="release_database",
        published="undated",
        accessed="2026-12-26",
        retrieval_status="not_attempted (secondary corroboration cited in research document)",
        edition_scope=["NES_GOLD_1991", "NES_ALADDIN_1993"],
        edition_confidence="high",
        authority_tier="secondary_corroboration",
        best_use="Corroborates separate 1991 original gold-cart and 1993 Aladdin Compact Cartridge NES releases",
        treatment="Secondary corroboration",
        known_limitations=["Not fetched in this phase."],
        sections=[{"section_id": "MOBY-RELEASES", "topic": "NES releases list"}],
    ),
    dict(
        source_id="RESEARCH-DOC-2026-12-26",
        title="The Fantastic Adventures of Dizzy -- External Gameplay Knowledge Research (internal research document)",
        author="rom-inspector project (internal)",
        publisher="internal",
        url=SOURCE_URLS["RESEARCH-DOC-2026-12-26"],
        source_type="internal_research_document",
        published="2026-12-26",
        accessed="2026-12-26",
        retrieval_status="local_file",
        edition_scope=["NES_GOLD_1991", "NES_ALADDIN_1993"],
        edition_confidence="n/a (carries source transcriptions and qualifiers)",
        authority_tier="internal_secondary_transcription",
        best_use="Primary input document for Phase 13A; transcription carrier for KGifford and Yolkfolk content",
        treatment="Internal transcription; claims retain the original source ID (KGifford / Yolkfolk) with the research-document section recorded",
        known_limitations=["Transcription, not a primary observation; original sources should be re-checked when reachable."],
        sections=[
            {"section_id": "RDOC-S1", "topic": "executive assessment / source table"},
            {"section_id": "RDOC-S2", "topic": "edition control"},
            {"section_id": "RDOC-S3", "topic": "item and quest catalogue"},
            {"section_id": "RDOC-S4", "topic": "characters and quest relationships"},
            {"section_id": "RDOC-S5", "topic": "regions and mini-games"},
            {"section_id": "RDOC-S6", "topic": "Keldor town topology"},
            {"section_id": "RDOC-S7", "topic": "recommended ingestion schema"},
            {"section_id": "RDOC-S8", "topic": "reconciliation plan"},
            {"section_id": "RDOC-S9", "topic": "sources"},
            {"section_id": "RDOC-S10", "topic": "conclusion"},
        ],
    ),
]

# Internal evidence sources (not external guides; used for ROM/runtime/IR claims).
INTERNAL_SOURCES: list[dict] = [
    dict(source_id="ROM-TARGET-6bc07e1f", title="Target NES ROM (Aladdin Compact Cartridge) static evidence", url=SOURCE_URLS["ROM-TARGET-6bc07e1f"],
         source_type="internal_rom_static", edition_scope=["NES_ALADDIN_1993"], authority_tier="ground_truth_binary",
         notes="ROM SHA-256 6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05; read-only static extraction in output/semantic-model-v2/phase-13a/evidence."),
    dict(source_id="PHASE13A-EVIDENCE", title="Phase 13A static extraction evidence (item texts, T13 records, room descriptions, secret table, edition verification)", url=SOURCE_URLS["PHASE13A-EVIDENCE"],
         source_type="internal_phase_evidence", edition_scope=["NES_ALADDIN_1993"], authority_tier="static_extraction",
         notes="Produced by tools/game_ir/build_phase13a_evidence.py from the target ROM."),
    dict(source_id="PROJECT-PHASE7-INVENTORY", title="Phase 7 room descriptor inventory (50 normal rooms, exit lists, scripted transitions, stubs)", url=SOURCE_URLS["PROJECT-PHASE7-INVENTORY"],
         source_type="internal_project_artifact", edition_scope=["NES_ALADDIN_1993"], authority_tier="static_extraction", notes="Protected historical artifact; read-only input."),
    dict(source_id="PROJECT-PHASE12-WORLD-GRAPH", title="Phase 12 world graph (15 edges; modeled/observed/static classifications)", url=SOURCE_URLS["PROJECT-PHASE12-WORLD-GRAPH"],
         source_type="internal_project_artifact", edition_scope=["NES_ALADDIN_1993"], authority_tier="runtime_and_static_synthesis", notes="Protected historical artifact; read-only input."),
    dict(source_id="PROJECT-PHASE12-GAME-IR", title="Game IR v0.12.0 (4 scenes; world_objects; item_use_rules)", url=SOURCE_URLS["PROJECT-PHASE12-GAME-IR"],
         source_type="internal_project_artifact", edition_scope=["NES_ALADDIN_1993"], authority_tier="ir_implementation", notes="Protected historical artifact; not modified in Phase 13A."),
    dict(source_id="PROJECT-PHASE9-REPORT", title="Phase 9 holistic report (Room 0x0E discovery, key/door scenario)", url=SOURCE_URLS["PROJECT-PHASE9-REPORT"],
         source_type="internal_project_artifact", edition_scope=["NES_ALADDIN_1993"], authority_tier="verified_report", notes=""),
    dict(source_id="PROJECT-PHASE10-REPORT", title="Phase 10 holistic report (T13 records 9/11/60 pickups, key use)", url=SOURCE_URLS["PROJECT-PHASE10-REPORT"],
         source_type="internal_project_artifact", edition_scope=["NES_ALADDIN_1993"], authority_tier="verified_report", notes=""),
    dict(source_id="PROJECT-PHASE11-REPORT", title="Phase 11 holistic report (T13 record 7 pickup, right-side loop)", url=SOURCE_URLS["PROJECT-PHASE11-REPORT"],
         source_type="internal_project_artifact", edition_scope=["NES_ALADDIN_1993"], authority_tier="verified_report", notes=""),
    dict(source_id="PROJECT-PHASE12-REPORT", title="Phase 12 holistic report (Room 0x0F lift; T13 record 59 pickup and item use)", url=SOURCE_URLS["PROJECT-PHASE12-REPORT"],
         source_type="internal_project_artifact", edition_scope=["NES_ALADDIN_1993"], authority_tier="verified_report", notes=""),
]
