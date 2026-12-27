# The Fantastic Adventures of Dizzy --- External Gameplay Knowledge Research

**Prepared:** 2026-12-26\
**Purpose:** Build an evidence-traceable external gameplay knowledge
base for the NES ROM reconstruction.\
**Target edition:** NES Aladdin Compact Cartridge (provisional; must be
confirmed against the ROM).

## 1. Executive assessment

The strongest source is **KGifford / \|tsr, "The Fantastic Adventures of
Dizzy -- FAQ" (GameFAQs, updated 1998-04-02)**. It explicitly
distinguishes the 1991 gold-cartridge NES release from the 1993 Aladdin
cartridge release. It documents item names, broad discovery locations,
intended uses, character quests, mini-games, a Keldor town topology
sketch, and edition-specific changes.

**Yolkfolk.com's Fantastic Dizzy archive page** is the best
complementary map index. It lists separate NES map categories for Beach
Area, Blackheart's Pirate Ship, Bubble Dizzy, Graveyard Area, Keldor
Town, Keldor Castle Area, Mine Area, Mine Cart Ride, The Other Side, The
Rapids, The Road, Yolkfolk Treehouse Village, Treehouse Interiors, and
Zaks' Castle.

A long Vizzed walkthrough by **rcarter2** is useful for action sequences
and hazards, but its body explicitly describes **100 stars** and four
separate mine elevator controls. It therefore documents the
gold-cartridge ruleset, not the Aladdin ruleset. Do not import its item
coordinates, route ordering, or mine-control details as authoritative
for the target ROM.

  -----------------------------------------------------------------------
  Source            Best use          Edition           Treatment
                                      confidence        
  ----------------- ----------------- ----------------- -----------------
  KGifford FAQ      Item semantics,   High: explicitly  Primary
  (GameFAQs)        character quests, covers both NES   reference; retain
                    edition deltas,   editions          edition
                    mini-games,                         qualifiers
                    Keldor topology                     

  Yolkfolk game     Region inventory  High for          Primary map index
  archive           and NES map index map-category      
                                      labels; actual    
                                      map files still   
                                      need retrieval    

  rcarter2 Vizzed   Detailed route,   High confidence   Comparative
  walkthrough       hazards, action   it describes      source only
                    sequence          100-star          
                                      gold-cart rules   

  Yolkfolk 2026     Potential         Contributor       Candidate only;
  poster discussion full-world visual identifies it as  verify
                    reference         PAL NES poster    image/edition
  -----------------------------------------------------------------------

## 2. Edition control --- critical

KGifford reports these differences:

  -----------------------------------------------------------------------
  Feature                 Gold cartridge (1991)   Aladdin cartridge
                                                  (1993)
  ----------------------- ----------------------- -----------------------
  Magic stars             100                     250

  Movement                Slower                  Faster

  Inventory insertion     Earlier ordering        Picked-up item is
                          behavior                placed as far right as
                                                  possible

  Terrain/items           Original layout         Small terrain changes
                                                  and some relocated
                                                  items

  Mine elevator control   Four toggle machines;   One control machine
                          toggling one affects    activated using a
                          adjacent machines       nearby item; afterward
                                                  all elevators work

  Medicine recipe         Found in mine           Found in Grand Dizzy's
                                                  house

  Wrench                  Not listed for this     Aladdin-only; repairs
                          edition                 elevator control
                                                  machine

  Large bag of salt       Left of broken bridge   Beach, right of ocean
  -----------------------------------------------------------------------

**Verification rule:** Do not decide the target edition from a guide
title or filename. Confirm it from ROM/runtime evidence. Useful
discriminators are the star total, inventory insertion behavior, the
single wrench-operated mine control, and edition-specific item
placement. The project ROM SHA-256 remains the identity anchor; none of
these public guides identifies that hash.

## 3. Item and quest catalogue

The following is transcribed/paraphrased from KGifford. These are
**GUIDE_REPORTED** facts, not yet ROM-confirmed. Locations are retained
at the guide's granularity; no screen coordinates are inferred.

  -----------------------------------------------------------------------
  Item / object     Guide-reported    Guide-reported    Edition note
                    location          purpose /         
                                      behavior          
  ----------------- ----------------- ----------------- -----------------
  Dizzy door key    Dizzy's house,    Opens Dizzy's     NES
                    start             house exit        

  Denzil door key   Dizzy level,      Opens Denzil's    NES
                    right of weed     house             

  Denzil elevator   Left of Dizzy's   Operates village  NES
  key               house             elevator          

  Daisy door key    Right of meeting  Opens Daisy's     NES
                    hall, Daisy level house             

  Dora door key     Far left in       Opens Dora's      NES
                    Denzil level      house             

  Dylan door key    Dylan level       Opens Dylan's     NES
                                      house             

  Dylan elevator    Far right in      Operates village  NES
  key               Grand Dizzy level elevator          

  Dozy door key     Daisy's house     Opens Dozy's      NES
                                      house             

  Grand Dizzy door  Meeting hall      Opens Grand       NES
  key                                 Dizzy's house     

  Grand Dizzy       In mine           Operates village  NES
  elevator key                        elevator          

  Large strong      Near Dizzy's hut  Covers spiky pit  NES
  plank of wood                       on village ground 
                                      level             

  Bottle of snappy  Village ground,   Kills snappy weed NES
  weed killer       right of spiky    near Dizzy's hut  
                    pit                                 

  Long length of    Just past snappy  Swings from hooks NES
  tough rope        weed              in village,       
                                      pirate ship, and  
                                      Zaks' castle;     
                                      described as      
                                      reusable          

  Pile of dry straw Left of Denzil's  One of two        NES
                    house             components used   
                                      to unfreeze       
                                      Denzil            

  Small animal cage Daisy's house     Drop on Pogie     NES
                                      near Dizzy's      
                                      house to capture  
                                      him               

  Magical star      Denzil's level    One of three      NES
  plant                               ingredients for   
                                      Grand Dizzy's     
                                      medicine          

  Dora (turned into Dora's house      Give to Prince    Quest object
  a frog)                             Clumsy; he        
                                      restores Dora and 
                                      gives the         
                                      crossbow          

  One ton weight    Dylan's level,    Put on hooked     NES
                    right of his      platform right of 
                    house             Dora's hut to     
                                      lower it          

  Roast chicken     Village ground    Throw at Armorog  NES
                                      left of village   
                                      to make him leave 

  Crossbow with     Given by Prince   Required to enter NES
  bolts             after returning   trolls' castle in 
                    Dora              Keldor            

  Heavy bag of gold Near waterfall    Give to troll in  NES
  coins                               tunnel to clear   
                                      passage           

  Protective old    Castle Street,    Protects against  NES
  umbrella          Keldor            dripping water in 
                                      caves and mine    
                                      while carried     

  Red and white     Right of volcano, One of three      NES
  mushroom          right of village  medicine          
                                      ingredients       

  Solid metal       Right of volcano  Repairs mine      **Aladdin only**
  wrench                              elevator control  
                                      machine           

  Heavy-duty        Beach, left of    Releases an air   NES
  rustproof pickaxe ocean             bubble and opens  
                                      another           
                                      ocean-floor area  

  Bridgebuilder's   In mine           Breaks bridge     NES
  sharp axe                           right of volcano  

  Empty medicine    Right of Grand    Medicine          NES
  bottle            Dizzy's house     component;        
                                      ingredients go in 
                                      cauldron on right 
                                      side of house     

  Old medicine      Mine (gold);      Hints at medicine Location differs
  recipe            Grand Dizzy's     ingredients;      
                    house (Aladdin)   optional          

  Full bottle of    After assembling  Give to Grand     NES
  medicine          all three         Dizzy             
                    ingredients                         

  Warm golden       Given by Grand    Prevents mine     Aladdin: drop it
  dragon egg        Dizzy             dragon from       and leave it in
                                      attacking,        lair before
                                      allowing entry to exiting
                                      its lair          

  Barrel of         By waterfall,     Give to           NES
  pirate's rum      accessible after  Blackheart to     
                    Rapids            enter pirate ship 

  Very strong       Right side of     Opens trapdoor in NES
  crowbar           Bridge Street,    pirate ship       
                    Keldor                              

  Zaks' portcullis  Pirate ship       Opens main door   Distinct from
  winch handle                        in Zaks' castle   Keldor handle

  Sticks of         Bottom of pirate  Blasts rocks in   NES
  dynamite          ship              mine at "Danger!  
                                      Blasting Area",   
                                      opening dragon    
                                      area              

  Portcullis winch  Pirate ship       Opens Keldor      Distinct from
  handle                              portcullis to     Zaks' handle
                                      trolls' castle    

  Complete DIY rope Trolls' castle    Spans gap in      NES
  bridge kit                          graveyard         

  Solid gold Irish  Dragon's lair     Give to           NES
  shamrock                            leprechaun below  
                                      Zaks' castle to   
                                      move him          

  Gravedigger's     Exit 4 of         Opens diggable    NES
  rusty spade       mine-cart scene   grave in          
                                      graveyard         

  Key with skull    Graveyard, after  Activates         NES
  motif             bridge kit is     elevator in Zaks' 
                    used              castle            

  Dry match         Area below Zaks'  Used with dry     Quest dependency
                    castle            straw to light    
                                      fire and save     
                                      Denzil            

  Flippers          Given by Denzil   Allow swimming;   NES
                                      do not provide    
                                      underwater        
                                      breathing         

  Cage containing   Obtained by       Give to Dylan     Quest dependency
  Pogie             trapping Pogie                      

  Incredibly small  Given by Dylan    FAQ author        Unresolved in
  pygmy cow         after receiving   reports no known  source
                    caged Pogie       use; not required 
                                      to finish         

  Aqualung          Island in ocean,  Allows underwater NES
                    reached using     exploration       
                    flippers          without drowning  

  Empty treasure    Near sunken ship  Place on wall at  NES
  chest                               beach right of    
                                      ocean; acts as    
                                      step to reach     
                                      area beyond       

  Large bag of salt Beach right of    Put in water at   Location differs
                    ocean (Aladdin);  broken bridge to  
                    left of broken    raise water level 
                    bridge (gold)     and cross log     

  Large coin        Ocean, beneath    Give to           NES
                    rock removed with shopkeeper        
                    crowbar                             

  Brass cymbals     Area under bridge Wake Dozy         NES
                    right of volcano                    

  Thick Persian rug Given by Dozy     Covers spiky area NES
                                      in Zaks' castle   

  Magic green bean  Bought from       Plant below Zaks' NES
                    shopkeeper        castle near sign; 
                                      grows climbable   
                                      beanstalk         

  Empty old tin     Grave under       Fill with water   NES
  bucket            graveyard         in that area      

  Bucket full of    Grave under       Extinguishes fire NES
  water             graveyard         in Zaks' castle   
                                      and opens access  
                                      onward            

  Gymnast's bouncy  Grave under       Lets Dizzy bounce NES
  trampet           graveyard         out of grave; FAQ 
                                      author knows no   
                                      other use         
  -----------------------------------------------------------------------

### Catalogue caveats

-   The FAQ uses in-game item names, making it useful for matching
    item-description text and semantic resource labels.
-   "Found" often means a broad area, not an exact room/screen.
-   Consumption, persistence, and one-time trigger semantics are not
    consistently specified; verify them in ROM.
-   The FAQ explicitly leaves the pygmy cow's use unresolved and says it
    is unnecessary for completion. Do not invent a use.
-   The rope is described as the only item that does not disappear after
    use. Treat this as a testable persistence claim.
-   All medicine quest details must be checked against the Aladdin
    layout before formalizing the quest graph.

## 4. Characters and quest relationships

The FAQ identifies these gameplay roles:

-   **Pogie:** fluffle near Dizzy's house; capture with cage and give to
    Dylan.
-   **Daisy:** kidnapped and held in Zaks' cloud castle.
-   **Denzil:** frozen in his house; dry straw and dry match are
    involved in saving him; he gives flippers.
-   **Dylan:** receives caged Pogie and gives the pygmy cow.
-   **Grand Dizzy:** injured; needs medicine; rewards Dizzy with the
    dragon egg.
-   **Dozy:** asleep; cymbals wake him; he gives the Persian rug.
-   **Dora:** transformed into a frog; return her to Prince Clumsy; he
    restores her and gives the crossbow.
-   **Prince Clumsy:** accepts Dora/frog and provides crossbow.
-   **Theodore:** awards an extra life after sliding-puzzle mini-games.
-   **Shamus / leprechaun:** blocks the route below Zaks' castle;
    shamrock makes him move.
-   **Shopkeeper:** exchanges the large coin for the green bean.
-   **Blackheart:** admits Dizzy to pirate ship after receiving rum.
-   **Troll guards:** gold clears a tunnel; crossbow challenge gates
    entry to trolls' castle.
-   **Armorog:** distracted/removed using roast chicken.
-   **Mine dragon:** permits entry when Dizzy carries the golden egg;
    Aladdin exit behavior has a special warning.

For each quest edge, later record exact trigger, required item,
consumed/preserved status, resulting world-state flag, reward, and
transition.

## 5. Regions and mini-games

Yolkfolk's archive lists these NES map categories:

1.  Beach Area
2.  Blackheart's Pirate Ship
3.  Bubble Dizzy
4.  Graveyard Area
5.  Keldor Town
6.  Keldor Castle Area
7.  Mine Area
8.  Mine Cart Ride
9.  The Other Side
10. The Rapids
11. The Road
12. Yolkfolk Treehouse Village
13. Yolkfolk Treehouses: Interiors
14. Zaks' Castle

Its overview also names the countryside, Keldor town/castle, abandoned
mine, graveyard, pirate ship, Carber Bay, and Zaks' castle. It notes
horizontal scrolling, screen changes when jumping to off-screen
platforms, and day/night scenery cycling.

Mini-games/special sequences:

-   Sliding puzzle / Puzzle Swap: solve scrambled image/poem before time
    expires for an extra life.
-   Dizzy Down the Rapids: NES-only; leads to waterfall/rum access.
-   Bubble Dizzy: entered from pirate ship; underwater bubble ascent.
    KGifford says it is not required in the gold version, but stars in
    action stages are required in Aladdin.
-   Mine-cart ride: multiple exits; exit selection changes world access
    and can lead to otherwise unique items.
-   Crossbow / archery challenge: required to enter trolls' castle.
-   Final tower sequence: access gated by collecting all stars; final
    encounter with Zaks.

**Map retrieval note:** Yolkfolk's page exposes a list of NES map
entries for the 14 categories, but the page crawler currently resolves
repeated map-image links to a generic placeholder rather than the
underlying map files. The map index is verified; the actual image assets
still need separate retrieval and visual inspection. A 2026 Yolkfolk
forum thread discusses a restored/upscaled PAL NES poster map; this is a
candidate overview image, not a substitute for the per-area map set.

## 6. Keldor town topology

KGifford includes an ASCII connectivity map of Keldor. It identifies
Castle Street, Bridge Street, Dock Street, tunnel entrances as the
primary connectors, the shopkeeper on the lower street, the portcullis
to trolls' castle near Castle Street, and exits toward the graveyard,
pirate ship, Rapids, and village.

This is valuable because it describes topology rather than only a route.
Represent it as a separate guide-derived graph and compare it with ROM
transition targets. Do not infer internal room IDs from street names.

## 7. Recommended ingestion schema

Keep source claims separate from implementation truth. Suggested
statuses:

-   `GUIDE_REPORTED` --- stated by an external guide.
-   `MAP_REFERENCE` --- visible on a guide/map asset, not yet mapped to
    ROM room IDs.
-   `STATICALLY_CONFIRMED` --- supported by ROM/code/data analysis.
-   `RUNTIME_OBSERVED` --- observed in natural gameplay or emulator
    trace.
-   `IR_IMPLEMENTED` --- represented in Game IR/runtime.
-   `DIFFERENTIALLY_VERIFIED` --- independently compared against
    reference runtime with required checks passing.
-   `CONFLICTING_EVIDENCE` --- sources or ROM observations disagree.

Suggested record shape:

``` json
{
  "knowledge_id": "GUIDE-ITEM-0001",
  "subject_type": "item",
  "subject_name": "A solid metal wrench",
  "edition_scope": ["NES_ALADDIN_1993"],
  "claim_type": "location_and_use",
  "location_text": "Right of volcano",
  "effect_text": "Repairs mine elevator control machine",
  "source_id": "KGifford-GameFAQs-1998",
  "evidence_status": "GUIDE_REPORTED",
  "rom_evidence": []
}
```

## 8. Reconciliation plan

1.  Confirm ROM edition using star total/counter and Aladdin-specific
    mine-control behavior. Record evidence alongside ROM SHA-256.
2.  Create a guide-derived region index using the 14 NES map categories.
3.  Build a crosswalk: guide region → candidate ROM room IDs → evidence.
    Do not force one-to-one mapping; a region may span many rooms.
4.  Create item records and resolve locations to room/screen only after
    map or runtime evidence.
5.  Build quest dependency edges for medicine, Pogie/Dylan, Dora/Prince,
    Denzil, Dozy, Blackheart, trolls' castle, dragon, leprechaun,
    shopkeeper/bean, graveyard, and Zaks' castle.
6.  Cross-check mini-games and exits against the existing world graph,
    especially Mine Cart exits, Rapids, Bubble Dizzy, and the final
    tower gate.
7.  Generate an investigation backlog for guide claims that are absent,
    only statically inferred, or not naturally observed.
8.  Promote facts into Game IR only after ROM evidence supports the
    exact edition-specific behavior.

### Priority reconciliation targets

-   Aladdin mine elevator controller and wrench interaction.
-   Medicine recipe location and Grand Dizzy medicine quest.
-   Salt location and broken-bridge water-level interaction.
-   Dragon egg pickup/leave-behind behavior.
-   All Mine Cart exits and item reachability.
-   Rapids → waterfall → rum route.
-   Bubble Dizzy and mandatory star coverage in Aladdin.
-   Pygmy cow: verify whether genuinely optional/unused in target ROM.
-   Full Keldor tunnel topology.
-   All 14 NES map regions versus current 50-room ROM inventory.

## 9. Sources

1.  **KGifford / \|tsr, "The Fantastic Adventures of Dizzy -- FAQ"
    (GameFAQs, updated 1998-04-02)**\
    https://gamefaqs.gamespot.com/nes/587269-the-fantastic-adventures-of-dizzy/faqs/3004\
    Primary source for the two NES editions, characters, stars/scenes,
    Keldor topology, elevator-control differences, and item catalogue.

2.  **Yolkfolk.com, "Fantastic Dizzy / The Fantastic Adventures of
    Dizzy"**\
    https://yolkfolk.com/game/fantastic-dizzy-the-fantastic-adventures-of-dizzy/\
    Source for 100/250-star distinction, region overview, NES map index,
    mini-games, and walkthrough index. The site describes itself as a
    fan archive, not a publisher manual.

3.  **rcarter2, "Fantastic Adventures of Dizzy Walkthroughb" (Vizzed,
    2013)**\
    https://www.vizzed.com/boards/thread.php?id=65819\
    Detailed walkthrough. Its 100-star count and four-switch
    mine-control description identify the gold-cartridge ruleset.
    Comparative source only.

4.  **Yolkfolk forum, "Looking for specific poster" (2026)**\
    https://yolkfolk.com/topic.php?id=6893\
    Discussion of a restored/upscaled PAL NES poster map. Candidate
    visual reference; verify image content and edition before use.

5.  **MobyGames, NES releases list**\
    https://www.mobygames.com/game/3142/the-fantastic-adventures-of-dizzy/releases/nes/\
    Corroborates separate 1991 original gold-cart and 1993 Aladdin
    Compact Cartridge NES releases.

## 10. Conclusion

There is enough external material to begin a structured **Gameplay
Knowledge Integration** phase. KGifford is the core item/quest
reference; Yolkfolk is the map-region index; rcarter2 is a gold-cart
comparison source. The next technical step is edition confirmation and
ROM crosswalking---not wholesale import into Game IR.

**No guide-derived claim in this document is
`DIFFERENTIALLY_VERIFIED`.**
