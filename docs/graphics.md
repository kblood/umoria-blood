# Graphics and sprite audit

[All creatures in ID order](screenshots/creatures.png) · [2D before](screenshots/town-before-2d.png) / [after](screenshots/town-after-2d.png) · [first-person before](screenshots/town-before-3d.png) / [after](screenshots/town-after-3d.png) · [board before](screenshots/town-before-board.png) / [after](screenshots/town-after-board.png)

## What changed

The original 16 entity cells included the hero and a chest. The letter-based selectors disagreed across renderers. For example, creeping coins used the chest, bats used the rat and townspeople often used the same merchant. Creature IDs now select individual pictures through `core/art_cells.blood`. Each has a separate cell even when two creatures share a design. The board and first-person renderers use 16-bit cell numbers. Visibility still comes from the game.

Town streets use lightly textured earth. Shops have terracotta tiles, timber frames and lit windows. In 2D the south edge shows the facade beneath shaded roof slopes, ridge tiles and chimney stacks. The board uses the north and south edges to raise a roof ridge. First-person uses a painted roof band on its ray-cast walls. Terrain cells 19–24 contain numbered entrances, selected from store subtypes 101–106. The board draws one camera-facing plaque above each unnumbered entrance so the number stays upright from every direction. [East-facing gable and sign](screenshots/town-gable.png) shows shop 2 in seed 10. Dungeon floors and walls retain their original cells.

### Item review

| Old picture | Affected items | Current treatment |
|---|---|---|
| Breastplate | Boots, gloves, cloaks | Separate equipment silhouettes |
| Axe | Digging tools, hafted weapons, long polearms | Pick, mace, flail, hammer, club or spear. Axe subtypes retain the axe |
| Sword | Iron spike | Spike |
| Bow | Ammunition, crossbows and slings | Arrow for shafts and bolts, stones for shot, crossbow or sling |
| Torch | Lanterns | Brass lantern, including in the player's hand |
| Scroll | Magic and prayer books | Open book |
| Rations | Fungi and drinks | Mushroom, mold, tankard or wine cup |
| Potion | Oil and empty bottles | Amber flask or clear glass |
| Living skeleton, rubble, magic staff or default helmet | Remains, pottery and sticks | Bone pile, pottery fragments or broken wood |
| Default helmet in first-person | Hard armour and pack chests | Armour or chest |

Rings, amulets, shields, helms, wands, staves, potions, scrolls, coins and dungeon fixtures retain type icons. Many subtypes still share an icon, including sword lengths, individual foods, potion effects and ammunition shafts. The pictures do not reveal unidentified effects.

## Rebuilding and extending

From the repository root run `python3 scripts/build_art.py` with Python 3.10+, Pillow with WebP support and DejaVu Sans regular and bold installed. The script reads the frozen original 64-pixel cells and lossless WebP masters in `assets/source/`. The original full-size legacy sheets remain in `assets/`. The script writes the three PNG previews and matching raw RGBA8 sheets, the contact sheet, the coarse family table and the audit below. Keep the masters and generated outputs together. Use the same Pillow and font versions for byte comparisons.

1. Add an isolated, transparent full-body drawing to a master or a new sheet. Record the cell boundaries in the splitter and give the drawing a unique family name. The first matching name rule wins. Use the ID overrides for exceptions and check colour words and sizes.
2. Assign a coarse family for the procedural fallback and scene export. For gear, assign an item slot and update `inventory_cell` in `core/art_cells.blood`. Keep the old 16 cells on each sheet for UI art and fixtures.
3. Rebuild and inspect the contact sheet at full size and reduced scale. Check edges and feet. When increasing the template count update the count checks, generated family array length and sheet capacity together. Rebuild native and web targets. Replace all three raw sheets as a set.
4. To reproduce a town frame run `./umoria_app --seed 51 --mode board --screenshot /tmp/town.png`. Repeat with `2d` and `3d`. The updated board frame uses `--width 1280` to fit the sign. The other comparison frames use the default 960 by 600 resolution.

### Frame layout for future animation

Each page is four cells wide with a 1,024-byte row stride. Each 64 by 64 cell has straight alpha. Terrain has 32 slots, items 48 and entities 304. Entity slot zero is the hero, 15 is the chest and 16 + template ID is the creature. The current entity page contains only the resting frame. Black and low-luminance sprites receive a one-pixel blue-grey rim before packing. The common foot anchor for new figures is at (32, 62).

For real-time play, keep this page as frame zero. Add identically laid out pages per action and frame with a manifest giving durations, looping, direction and foot offsets. Use the same slot on every page. Load additional pages separately so existing byte-count validation still works. A missing frame uses page zero. Select the page from elapsed presentation time in all views and freeze it for paused play and deterministic captures. Keep simulation turns, saves, collision and visibility independent of animation. No animation runs today.

## Creature audit

The original columns describe the baked asset selected by each old code path, including ID overrides and the first-person spell check. “Wrong kind” means neither picture conveyed the intended family. “One wrong” means only one selector matched. “Variant” includes broad matches that needed colour, size, rank or species detail. “Keep” indicates a suitable original family. The final column gives the current slot, optional tint, source design and maximum size in pixels. The procedural fallback and abstract Bloodshot export have fewer shapes.

<!-- generated audit -->

197 wrong kind, 68 variant, 8 keep, 6 one wrong.

| ID | Template | Old 2D and board | Old first-person | Assessment | Current cell and design |
|---:|---|---|---|---|---|
|0|Filthy Street Urchin|merchant|merchant|wrong kind|16 ·  urchin 60|
|1|Blubbering Idiot|merchant|merchant|wrong kind|17 ·  fool 60|
|2|Pitiful-Looking Beggar|merchant|merchant|wrong kind|18 ·  beggar 60|
|3|Mangy-Looking Leper|merchant|merchant|wrong kind|19 ·  pauper 60|
|4|Squint-Eyed Rogue|merchant|merchant|wrong kind|20 ·  rogue 60|
|5|Singing, Happy Drunk|merchant|merchant|wrong kind|21 ·  drunk 60|
|6|Mean-Looking Mercenary|merchant|merchant|wrong kind|22 ·  mercenary 60|
|7|Battle-Scarred Veteran|merchant|merchant|wrong kind|23 ·  veteran 60|
|8|Grey Mushroom patch|slime|slime|wrong kind|24 · grey mushrooms 60|
|9|Giant Yellow Centipede|spider|spider|wrong kind|25 · yellow centipede 60|
|10|Giant White Centipede|spider|spider|wrong kind|26 · white centipede 60|
|11|White Icky-Thing|slime|slime|variant|27 · white icky 60|
|12|Clear Icky-Thing|slime|slime|variant|28 · clear icky 60|
|13|Giant White Mouse|rat|rat|wrong kind|29 · white mouse 45|
|14|Large Brown Snake|kobold|kobold|wrong kind|30 · brown snake 60|
|15|Large White Snake|kobold|kobold|wrong kind|31 · white snake 60|
|16|Kobold|kobold|kobold|variant|32 ·  kobold 45|
|17|White Worm mass|slime|slime|wrong kind|33 · white worms 60|
|18|Floating Eye|slime|slime|wrong kind|34 ·  eye 60|
|19|Shrieker Mushroom patch|slime|slime|wrong kind|35 · red mushrooms 60|
|20|Blubbering Icky-Thing|slime|slime|variant|36 · tan icky 60|
|21|Metallic Green Centipede|spider|spider|wrong kind|37 · green centipede 49|
|22|Novice Warrior|merchant|merchant|wrong kind|38 ·  mercenary 43|
|23|Novice Rogue|merchant|merchant|wrong kind|39 · blue rogue 43|
|24|Novice Priest|wizard|wizard|wrong kind|40 ·  priest 43|
|25|Novice Mage|wizard|wizard|variant|41 · blue wizard 43|
|26|Yellow Mushroom patch|slime|slime|wrong kind|42 · yellow mushrooms 60|
|27|White Jelly|slime|slime|variant|43 · white jelly 60|
|28|Giant Green Frog|slime|slime|wrong kind|44 · green frog 60|
|29|Giant Black Ant|spider|spider|wrong kind|45 · black ant 60|
|30|White Harpy|rat|goblin|wrong kind|46 · white harpy 60|
|31|Blue Yeek|goblin|goblin|wrong kind|47 · blue yeek 45|
|32|Green Worm mass|slime|slime|wrong kind|48 · green worms 60|
|33|Large Black Snake|kobold|kobold|wrong kind|49 · black snake 60|
|34|Poltergeist|ghost|ghost|variant|50 · violet ghost 60|
|35|Metallic Blue Centipede|spider|spider|wrong kind|51 · blue centipede 49|
|36|Giant White Louse|spider|spider|wrong kind|52 · white louse 45|
|37|Black Naga|kobold|kobold|wrong kind|53 · black naga 60|
|38|Spotted Mushroom patch|slime|slime|wrong kind|54 · tan mushrooms 60|
|39|Yellow Jelly|slime|slime|variant|55 · yellow jelly 60|
|40|Scruffy-Looking Hobbit|merchant|merchant|wrong kind|56 ·  traveler 60|
|41|Huge Brown Bat|rat|rat|wrong kind|57 · brown bat 64|
|42|Giant White Ant|spider|spider|wrong kind|58 · white ant 60|
|43|Yellow Mold|slime|slime|wrong kind|59 · yellow mold 60|
|44|Metallic Red Centipede|spider|spider|wrong kind|60 · red centipede 49|
|45|Yellow Worm mass|slime|slime|wrong kind|61 · yellow worms 60|
|46|Large Green Snake|kobold|kobold|wrong kind|62 · green snake 60|
|47|Radiation Eye|slime|slime|wrong kind|63 · radiation eye 60|
|48|Drooling Harpy|rat|goblin|wrong kind|64 · green harpy 60|
|49|Silver Mouse|rat|rat|wrong kind|65 · silver mouse 45|
|50|Black Mushroom patch|slime|slime|wrong kind|66 · black mushrooms 60|
|51|Blue Jelly|slime|slime|variant|67 · blue jelly 60|
|52|Creeping Copper Coins|chest|chest|wrong kind|68 · copper coins 60|
|53|Giant White Rat|rat|rat|variant|69 · white rat 60|
|54|Giant Black Centipede|spider|spider|wrong kind|70 · black centipede 60|
|55|Giant Blue Centipede|spider|spider|wrong kind|71 · blue centipede 60|
|56|Blue Worm mass|slime|slime|wrong kind|72 · blue worms 60|
|57|Large Grey Snake|kobold|kobold|wrong kind|73 · grey snake 60|
|58|Jackal|rat|rat|wrong kind|74 ·  jackal 60|
|59|Green Naga|kobold|kobold|wrong kind|75 · green naga 60|
|60|Green Glutton Ghost|ghost|ghost|variant|76 · green ghost 60|
|61|White Mushroom patch|slime|slime|wrong kind|77 · white mushrooms 60|
|62|Green Jelly|slime|slime|variant|78 · green jelly 60|
|63|Skeleton Kobold|skeleton|skeleton|variant|79 ·  bone-lizard 43|
|64|Silver Jelly|slime|slime|variant|80 · silver jelly 60|
|65|Giant Black Frog|slime|slime|wrong kind|81 · black frog 60|
|66|Grey Icky-Thing|slime|slime|variant|82 · grey icky 60|
|67|Disenchanter Eye|slime|slime|wrong kind|83 · disenchanter eye 60|
|68|Black Yeek|goblin|goblin|wrong kind|84 · black yeek 45|
|69|Red Worm mass|slime|slime|wrong kind|85 · red worms 60|
|70|Giant House Fly|spider|spider|wrong kind|86 ·  fly 45|
|71|Copperhead Snake|kobold|kobold|wrong kind|87 · copperhead snake 60|
|72|Rot Jelly|slime|slime|variant|88 · rot jelly 60|
|73|Purple Mushroom patch|slime|slime|wrong kind|89 · purple mushrooms 60|
|74|Brown Mold|slime|slime|wrong kind|90 · brown mold 60|
|75|Giant Brown Bat|rat|rat|wrong kind|91 · brown bat 60|
|76|Creeping Silver Coins|chest|chest|wrong kind|92 · silver coins 60|
|77|Orc|orc|orc|keep|93 ·  orc 60|
|78|Grey Harpy|rat|goblin|wrong kind|94 · grey harpy 60|
|79|Blue Icky-Thing|slime|slime|variant|95 · blue icky 60|
|80|Rattlesnake|kobold|kobold|wrong kind|96 · tan rattler 60|
|81|Bloodshot Eye|slime|slime|wrong kind|97 · bloodshot eye 60|
|82|Red Naga|kobold|kobold|wrong kind|98 · red naga 60|
|83|Red Jelly|slime|slime|variant|99 · red jelly 60|
|84|Giant Red Frog|slime|slime|wrong kind|100 · red frog 60|
|85|Green Icky-Thing|slime|slime|variant|101 · green icky 60|
|86|Zombie Kobold|ghost|slime|wrong kind|102 ·  zombie 43|
|87|Lost Soul|ghost|ghost|variant|103 · white ghost 60|
|88|Greedy Little Gnome|merchant|merchant|wrong kind|104 ·  gnome 45|
|89|Giant Green Fly|spider|spider|wrong kind|105 · green fly 45|
|90|Brown Yeek|goblin|goblin|wrong kind|106 · brown yeek 45|
|91|Green Mold|slime|slime|wrong kind|107 · green mold 60|
|92|Skeleton Orc|skeleton|skeleton|variant|108 · green bone-orc 54|
|93|Seedy Looking Human|merchant|merchant|keep|109 ·  merchant 60|
|94|Red Icky-Thing|slime|slime|variant|110 · red icky 60|
|95|Bandit|merchant|merchant|wrong kind|111 · green rogue 60|
|96|Yeti|troll|troll|wrong kind|112 ·  yeti 60|
|97|Bloodshot Icky-Thing|slime|slime|variant|113 · bloodshot icky 60|
|98|Giant Grey Rat|rat|rat|variant|114 · grey rat 60|
|99|Black Harpy|rat|goblin|wrong kind|115 · black harpy 60|
|100|Giant Black Bat|rat|rat|wrong kind|116 · black bat 60|
|101|Clear Yeek|goblin|goblin|wrong kind|117 · clear yeek 45|
|102|Orc Shaman|orc|orc|variant|118 ·  shaman 60|
|103|Giant Red Ant|spider|spider|wrong kind|119 · red ant 60|
|104|King Cobra|kobold|kobold|wrong kind|120 ·  cobra 64|
|105|Clear Mushroom patch|slime|slime|wrong kind|121 · clear mushrooms 60|
|106|Giant White Tick|spider|spider|wrong kind|122 · white tick 45|
|107|Hairy Mold|slime|slime|wrong kind|123 · grey mold 60|
|108|Disenchanter Mold|slime|slime|wrong kind|124 · disenchanter mold 60|
|109|Giant Red Centipede|spider|spider|wrong kind|125 · red centipede 60|
|110|Creeping Gold Coins|chest|chest|wrong kind|126 · gold coins 60|
|111|Giant Fruit Fly|spider|spider|wrong kind|127 · yellow fly 45|
|112|Brigand|merchant|merchant|wrong kind|128 · crimson rogue 60|
|113|Orc Zombie|ghost|slime|wrong kind|129 · green zombie 54|
|114|Orc Warrior|orc|orc|variant|130 · grey orc 60|
|115|Vorpal Bunny|rat|rat|wrong kind|131 ·  rabbit 60|
|116|Nasty Little Gnome|merchant|wizard|wrong kind|132 · red gnome 45|
|117|Hobgoblin|goblin|goblin|keep|133 ·  goblin 60|
|118|Black Mamba|kobold|kobold|wrong kind|134 · black mamba 60|
|119|Grape Jelly|slime|slime|variant|135 · grape jelly 60|
|120|Master Yeek|goblin|goblin|wrong kind|136 · purple yeek 64|
|121|Priest|wizard|wizard|wrong kind|137 ·  priest 60|
|122|Giant Clear Ant|spider|spider|wrong kind|138 · clear ant 60|
|123|Air Spirit|ghost|ghost|variant|139 · white wind 60|
|124|Skeleton Human|skeleton|skeleton|variant|140 ·  skeleton 58|
|125|Human Zombie|ghost|slime|wrong kind|141 ·  zombie 58|
|126|Moaning Spirit|ghost|ghost|variant|142 · grey ghost 60|
|127|Swordsman|merchant|merchant|wrong kind|143 · silver knight-blue 60|
|128|Killer Brown Beetle|spider|spider|wrong kind|144 · brown beetle 60|
|129|Ogre|orc|orc|wrong kind|145 ·  ogre 60|
|130|Giant Red Speckled Frog|slime|slime|wrong kind|146 · red frog 49|
|131|Magic User|wizard|wizard|keep|147 ·  wizard 60|
|132|Black Orc|orc|orc|variant|148 · black orc 60|
|133|Giant Long-Eared Bat|rat|rat|wrong kind|149 · tan bat 49|
|134|Giant Gnat|spider|spider|wrong kind|150 · silver fly 45|
|135|Killer Green Beetle|spider|spider|wrong kind|151 · green beetle 60|
|136|Giant Flea|spider|spider|wrong kind|152 ·  flea 45|
|137|Giant White Dragon Fly|spider|spider|wrong kind|153 · white dragonfly 60|
|138|Hill Giant|troll|troll|wrong kind|154 · brown giant 60|
|139|Skeleton Hobgoblin|skeleton|skeleton|variant|155 · tan bone-orc 58|
|140|Flesh Golem|troll|troll|wrong kind|156 ·  flesh-golem 60|
|141|White Dragon Bat|rat|rat|wrong kind|157 · white dragon-bat 60|
|142|Giant Black Louse|spider|spider|wrong kind|158 · black louse 45|
|143|Guardian Naga|kobold|kobold|wrong kind|159 · gold naga 60|
|144|Giant Grey Bat|rat|rat|wrong kind|160 · grey bat 60|
|145|Giant Clear Centipede|spider|spider|wrong kind|161 · clear centipede 60|
|146|Giant Yellow Tick|spider|spider|wrong kind|162 · yellow tick 45|
|147|Giant Ebony Ant|spider|spider|wrong kind|163 · ebony ant 60|
|148|Frost Giant|troll|troll|wrong kind|164 · frost giant 60|
|149|Clay Golem|troll|troll|wrong kind|165 · clay golem 60|
|150|Huge White Bat|rat|rat|wrong kind|166 · white bat 64|
|151|Giant Tan Bat|rat|rat|wrong kind|167 · tan bat 60|
|152|Violet Mold|slime|slime|wrong kind|168 · violet mold 60|
|153|Umber Hulk|troll|troll|wrong kind|169 ·  hulk 60|
|154|Gelatinous Cube|slime|slime|wrong kind|170 ·  cube 60|
|155|Giant Black Rat|rat|rat|variant|171 · black rat 60|
|156|Giant Green Dragon Fly|spider|spider|wrong kind|172 · green dragonfly 60|
|157|Fire Giant|troll|troll|wrong kind|173 · fire giant 60|
|158|Green Dragon Bat|rat|rat|wrong kind|174 · green dragon-bat 60|
|159|Quasit|kobold|goblin|wrong kind|175 ·  imp 60|
|160|Troll|troll|troll|keep|176 ·  troll 60|
|161|Water Spirit|ghost|ghost|wrong kind|177 · spirit water 60|
|162|Giant Brown Scorpion|spider|spider|wrong kind|178 · brown scorpion 60|
|163|Earth Spirit|ghost|ghost|wrong kind|179 · spirit earth 60|
|164|Fire Spirit|ghost|ghost|wrong kind|180 · fire fire 49|
|165|Uruk-Hai Orc|orc|orc|variant|181 · crimson orc 60|
|166|Stone Giant|troll|troll|wrong kind|182 · stone giant 60|
|167|Stone Golem|troll|troll|wrong kind|183 · stone golem 60|
|168|Grey Ooze|slime|troll|one wrong|184 · grey slime 60|
|169|Disenchanter Ooze|slime|troll|one wrong|185 · disenchanter slime 60|
|170|Giant Spotted Rat|rat|rat|variant|186 · tan rat 60|
|171|Mummified Kobold|skeleton|skeleton|wrong kind|187 ·  mummy 43|
|172|Killer Black Beetle|spider|spider|wrong kind|188 · black beetle 60|
|173|Red Mold|slime|slime|wrong kind|189 · red mold 60|
|174|Quylthulg|slime|slime|wrong kind|190 ·  summoner 60|
|175|Giant Red Bat|rat|rat|wrong kind|191 · red bat 60|
|176|Giant Black Dragon Fly|spider|spider|wrong kind|192 · black dragonfly 60|
|177|Cloud Giant|troll|troll|wrong kind|193 · cloud giant 60|
|178|Black Dragon Bat|rat|rat|wrong kind|194 · black dragon-bat 60|
|179|Blue Dragon Bat|rat|rat|wrong kind|195 · blue dragon-bat 60|
|180|Mummified Orc|skeleton|skeleton|wrong kind|196 · green mummy 54|
|181|Killer Boring Beetle|spider|spider|wrong kind|197 · brown beetle 49|
|182|Killer Stag Beetle|spider|spider|wrong kind|198 ·  stag-beetle 60|
|183|Black Mold|slime|slime|wrong kind|199 · black mold 60|
|184|Iron Golem|troll|troll|wrong kind|200 · iron golem 60|
|185|Giant Yellow Scorpion|spider|spider|wrong kind|201 · yellow scorpion 60|
|186|Green Ooze|slime|troll|one wrong|202 · green slime 60|
|187|Black Ooze|slime|troll|one wrong|203 · black slime 60|
|188|Warrior|merchant|merchant|wrong kind|204 ·  knight-blue 60|
|189|Red Dragon Bat|rat|rat|wrong kind|205 · red dragon-bat 60|
|190|Killer Blue Beetle|spider|spider|wrong kind|206 · blue beetle 60|
|191|Giant Silver Ant|spider|spider|wrong kind|207 · silver ant 60|
|192|Crimson Mold|slime|slime|wrong kind|208 · crimson mold 60|
|193|Forest Wight|ghost|ghost|wrong kind|209 · green wight 60|
|194|Berzerker|merchant|merchant|wrong kind|210 ·  berserker 60|
|195|Mummified Human|skeleton|skeleton|wrong kind|211 · tan mummy 58|
|196|Banshee|ghost|ghost|variant|212 · silver banshee 60|
|197|Giant Troll|troll|troll|variant|213 ·  troll 64|
|198|Giant Brown Tick|spider|spider|wrong kind|214 · brown tick 45|
|199|Killer Red Beetle|spider|spider|wrong kind|215 · red beetle 60|
|200|Wooden Mold|slime|slime|wrong kind|216 · wooden wood 60|
|201|Giant Blue Dragon Fly|spider|spider|wrong kind|217 · blue dragonfly 60|
|202|Giant Grey Ant Lion|spider|slime|wrong kind|218 · grey antlion 60|
|203|Disenchanter Bat|rat|rat|wrong kind|219 · disenchanter bat 60|
|204|Giant Fire Tick|spider|spider|wrong kind|220 · fire tick 45|
|205|White Wraith|ghost|ghost|variant|221 · white wraith 60|
|206|Giant Black Scorpion|spider|spider|wrong kind|222 · black scorpion 60|
|207|Clear Ooze|slime|troll|one wrong|223 · clear slime 60|
|208|Killer Fire Beetle|spider|spider|wrong kind|224 · fire beetle 60|
|209|Vampire|wizard|wizard|wrong kind|225 ·  vampire 60|
|210|Giant Red Dragon Fly|spider|spider|wrong kind|226 · red dragonfly 60|
|211|Shimmering Mold|slime|slime|wrong kind|227 · shimmering mold 60|
|212|Black Knight|merchant|wizard|wrong kind|228 · black knight 60|
|213|Mage|wizard|wizard|variant|229 · red wizard 60|
|214|Ice Troll|troll|troll|variant|230 · ice troll 60|
|215|Giant Purple Worm|slime|slime|wrong kind|231 · purple worm 60|
|216|Young Blue Dragon|dragon|dragon|variant|232 · blue hatchling 43|
|217|Young White Dragon|dragon|dragon|variant|233 · white hatchling 43|
|218|Young Green Dragon|dragon|dragon|variant|234 · green hatchling 43|
|219|Giant Fire Bat|rat|rat|wrong kind|235 · fire bat 60|
|220|Giant Glowing Rat|rat|rat|variant|236 · glowing rat 60|
|221|Skeleton Troll|skeleton|skeleton|variant|237 ·  bone-troll 64|
|222|Giant Lightning Bat|rat|rat|wrong kind|238 · lightning bat 60|
|223|Giant Static Ant|spider|spider|wrong kind|239 · static ant 60|
|224|Grave Wight|ghost|ghost|wrong kind|240 · grey wight 60|
|225|Killer Slicer Beetle|spider|spider|wrong kind|241 · silver beetle 60|
|226|Giant White Ant Lion|spider|slime|wrong kind|242 · white antlion 60|
|227|Ghost|ghost|ghost|keep|243 ·  ghost 60|
|228|Giant Black Ant Lion|spider|slime|wrong kind|244 · black antlion 60|
|229|Death Watch Beetle|spider|spider|wrong kind|245 · death beetle 60|
|230|Ogre Mage|orc|orc|wrong kind|246 · blue ogre-mage 60|
|231|Two-Headed Troll|troll|troll|variant|247 ·  twin-troll 60|
|232|Invisible Stalker|ghost|ghost|variant|248 · clear ghost 60|
|233|Giant Hunter Ant|spider|spider|wrong kind|249 · brown ant 60|
|234|Ninja|merchant|merchant|wrong kind|250 ·  ninja 60|
|235|Barrow Wight|ghost|ghost|wrong kind|251 · brown wight 60|
|236|Skeleton 2-Headed Troll|skeleton|skeleton|variant|252 ·  twin-skeleton 60|
|237|Water Elemental|ghost|ghost|wrong kind|253 ·  water 60|
|238|Fire Elemental|ghost|ghost|wrong kind|254 · fire fire 60|
|239|Lich|ghost|wizard|wrong kind|255 ·  lich 60|
|240|Master Vampire|wizard|wizard|wrong kind|256 · purple vampire 64|
|241|Spirit Troll|ghost|ghost|wrong kind|257 · spirit troll 60|
|242|Giant Red Scorpion|spider|spider|wrong kind|258 · red scorpion 60|
|243|Earth Elemental|ghost|ghost|wrong kind|259 ·  earth 60|
|244|Young Black Dragon|dragon|dragon|variant|260 · black hatchling 43|
|245|Young Red Dragon|dragon|dragon|variant|261 · red hatchling 43|
|246|Necromancer|wizard|wizard|variant|262 · green wizard 60|
|247|Mummified Troll|skeleton|skeleton|wrong kind|263 ·  mummy 64|
|248|Giant Red Ant Lion|spider|slime|wrong kind|264 · red antlion 60|
|249|Mature White Dragon|dragon|dragon|variant|265 · white adult 52|
|250|Xorn|troll|troll|wrong kind|266 ·  xorn 60|
|251|Giant Mottled Ant Lion|spider|slime|wrong kind|267 · tan antlion 60|
|252|Grey Wraith|ghost|ghost|variant|268 · grey wraith 60|
|253|Young Multi-Hued Dragon|dragon|dragon|variant|269 · rainbow hatchling 43|
|254|Mature Blue Dragon|dragon|dragon|variant|270 · blue adult 52|
|255|Mature Green Dragon|dragon|dragon|variant|271 · green adult 52|
|256|Iridescent Beetle|spider|spider|wrong kind|272 · rainbow beetle 60|
|257|King Vampire|wizard|wizard|wrong kind|273 · gold vampire 64|
|258|King Lich|ghost|wizard|wrong kind|274 · silver lich 64|
|259|Mature Red Dragon|dragon|dragon|variant|275 · red adult 52|
|260|Mature Black Dragon|dragon|dragon|variant|276 · black adult 52|
|261|Mature Multi-Hued Dragon|dragon|dragon|variant|277 · rainbow adult 52|
|262|Ancient White Dragon|dragon|dragon|variant|278 · white elder 60|
|263|Emperor Wight|ghost|ghost|wrong kind|279 · gold wight 64|
|264|Black Wraith|ghost|ghost|variant|280 · black wraith 60|
|265|Nether Wraith|ghost|ghost|variant|281 · nether wraith 60|
|266|Sorcerer|wizard|wizard|variant|282 · blue wizard 60|
|267|Ancient Blue Dragon|dragon|dragon|variant|283 · blue elder 60|
|268|Ancient Green Dragon|dragon|dragon|variant|284 · green elder 60|
|269|Ancient Black Dragon|dragon|dragon|variant|285 · black elder 60|
|270|Crystal Ooze|slime|troll|one wrong|286 · crystal slime 60|
|271|Disenchanter Worm|slime|slime|wrong kind|287 · disenchanter worm 60|
|272|Rotting Quylthulg|slime|slime|wrong kind|288 · rotting summoner 60|
|273|Ancient Red Dragon|dragon|dragon|variant|289 · red elder 60|
|274|Death Quasit|kobold|goblin|wrong kind|290 · death imp 60|
|275|Emperor Lich|ghost|wizard|wrong kind|291 · gold lich 64|
|276|Ancient Multi-Hued Dragon|dragon|dragon|variant|292 · rainbow elder 60|
|277|Evil Iggy|archmage|archmage|keep|293 ·  archmage 60|
|278|Balrog|demon|demon|keep|294 ·  demon 60|
