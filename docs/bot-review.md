# Campaign bot survival review

Across 96 paired Recall kit games, starvation deaths fell from 11 to 5 and all deaths from 73 to 69. The held-out gain was one survivor. No one won. The existing save-assisted perception limits what these results establish about screen-only play.

## Method

The comparison starts at `128c8b6`. Two Claude Haiku 5.5 agents inventoried the commands and ran the 16 default development campaigns. I checked the inventory against the action enum, input mapper, renderer and Python handlers, and independently replayed those 16 games. All 16 matched on outcome, action count, last sampled turn, deepest floor and final screen. I corrected several inferences from the first review. For example, the campaign does pick up items through the shared `choose_action`, and a monster message after resting does not establish that the monster was visibly adjacent before the rest.

Use the same compiled game for both policies. From the project root run

```sh
export PATH="$HOME/.blood/bin:$PATH" BLOOD_CC=clang-21
blood build umoria_app.main -o ./umoria_app
python3 scripts/campaign_bot.py --binary ./umoria_app --seed 42002 \
  --recall-kit --provision-recall --poison-kit --retreat-to-stairs \
  --max-actions 12000 --action-log /tmp/42002.jsonl --report /tmp/42002.json
python3 -m unittest discover -s scripts
python3 scripts/playtest_bot.py --binary ./umoria_app --tui-playtest
```

Campaign exit code 1 includes both deaths and action limits. Read `status` and `clean_exit` from the report. An action is a bot key, including menu keys but excluding automatic save probes. A command sequence can cross the cap. A rest may advance several game turns. Turns below are the last sample before death or quit. A survivor reached the cap alive. That is a censored result, never a victory. All trials use classic generation, race 7 and warrior class 0.

Three configurations explain apparently conflicting historical results.

* **Default** uses no optional policies and 6,000 actions.
* **Deep** uses 12,000 actions and the three flags from the archived floor-31 run, `--provision-recall --poison-kit --retreat-to-stairs`.
* **Recall kit** adds `--recall-kit` to Deep, as in the earlier 32+32 resupply study. This changes opening purchases and much of the subsequent game. I checked the archived food-first JSON reports. The median deepest floors were 7 and 5.5, with 23 and 26 deaths respectively. The current code puts the General Store first on resupply and releases the initial 50-gold food reserve.

## What killed the bot

### Default development set

| Seed | Max floor | Last turn | Killer | Evidence in final 40 actions |
|---|---:|---:|---|---|
| 42003 | 5 | 4,441 | Creeping Gold Coins | 31 exploration moves, four retreats, poison treatment and a Cure Light Wounds potion. Sickness messages continued. |
| 42004 | 2 | 814 | Novice Priest | 18 retreats, three rests, three healing doses and two attacks. Fear and wounds messages recur. |
| 42005 | 3 | 750 | Metallic Red Centipede | 35 retreats and five rests. Repeated contact messages and a wall collision. |
| 42007 | 8 | 5,631 | Skeleton Orc | 38 retreats and two attacks, with further hits and misses. |
| 42013 | 3 | 2,719 | Novice Priest | 36 retreats, two rests and an escape scroll command. Both a centipede and priest appear. |
| 42015 | 10 | 5,568 | Cloud Giant | 30 retreats and three attacks. Repeated lightning messages, source not shown. |

Four of six deaths had at least 30 retreat keys in the last 40. Two were attributed to Novice Priests. The ten survivors include 42009 with a sampled minimum of one HP. The last displayed message can persist across frames, so repeated text is not an exact hit count. The new action log adds post-key HP, maximum HP and character level. Values can be null on menus and tombstones.

### Longer games

On Deep seeds 42001–42016, 14 died. Four tombstones name stationary enemies (Violet Mold, White Mushroom patch, Green Jelly and Hairy Mold), two name starvation, one poison and seven other creatures. One of those seven was a town mercenary. On 42007 the bot continued towards a store through four hit messages, bought Phase Door and died by action 114. On 42009 and 42015 resupply began on floors 9 and 6 with zero Recall scrolls. In their final 1,200 actions they issued 200 and 454 explicit search commands respectively.

**The 42002 starvation is specific to the Recall kit.** The archived log shows theft at actions 5,933 and 5,935, separated by a retreat. The bot stepped straight back towards the thief. With 384 gold and no Recall it started home on floor 6 and died at action 7,461. Of the last 1,527 actions, 1,522 were on floor 5. They included 828 corridor moves and 635 exploration moves. The bot was looking for an exit, but did not repeatedly press the search key. It never reached the shop. Deep without the kit instead died to a Black Harpy on floor 11. Buying food first cannot prevent losses before reaching town.

## Experiments

Each candidate was compared to the unmodified policy unless stated otherwise. The 16 development seeds were 42001–42016. The following rejected experiments explain why a high survival count on its own is insufficient.

| Change | Result | Decision |
|---|---|---|
| Explore longer before shallow descent when character level trails the floor | Default deaths 6 → 5, median floor 7 → 8.5. One survivor was still on floor 2. | Small and inconclusive. |
| Add 40 movement cost within one step of visible monster-colored m, J or comma | Default deaths 6 → 1, but multiple characters alternated between two squares for the last 400 keys as contact disappeared and reappeared. | Reject. |
| Remember the same cost for the floor | Default deaths 6 → 2 and Deep 14 → 11. Held-out Deep 73101–73116 deaths 13 → 14, median floor 12.5 → 10. Independent 85001–85016 deaths 12 → 13, median floor 10.5 → 6. | Reject. Avoidance also bypasses experience and can penalize a cleared tile. |
| Interrupt shopping whenever an enemy is adjacent | Deep deaths stayed at 14. Combined with remembered hazards, default deaths rose from 2 to 4 vs hazards alone. | Reject broad interruption. Distinguish dangerous town contacts first. |
| Strike after four consecutive ordinary retreats only if no route up is known | Default deaths stayed at 6 and Deep at 14. | The normally known arrival stair makes this too restrictive. |
| Strike once after four ordinary retreats even if a distant stair is known | Default deaths 6 → 4, Deep 14 → 10. On unseen 91001–91016 default deaths rose 4 → 9. On Deep 91001–91032 deaths fell 27 → 26, median floor 9 → 10. On 64 Recall kit seeds deaths fell 49 → 47, median floor 6 → 9. Seed 42 fell from floor 31 to 21. | Reject as a universal response. A retreat count alone cannot distinguish winnable melee from a lethal group. |

### Changes retained

1. **Protect the last meal.** On floors 1–7, use the existing recent-theft signal, pack count and safety checks to eat the last ration or waybread once out of contact. The player sees “It got at your rations!” and can inspect the remaining pack. No new nutrition threshold or seed exception. This can spend a meal earlier than necessary. It preserves the existing hunger rule and the deeper travel policy. On 42002 the bot ate at action 5,938 and reached town at 6,496 using Recall. It subsequently died to a Novice Warrior at 7,286, earlier than the original starvation at 7,461. Returning to town alone is insufficient.
2. **Distinguish food from juice.** The inventory matcher accepted the substring “Slime Mold” inside “Slime Mold Juice”. The game defines item 24 as food and 222 as a potion in `core/data_items.blood`. The rejection in `core/magic.blood` (`eat_food`) is correct. On 42011 and 42015 the baseline issued **124 rejected eat commands each**, despite carrying food. In the 42011 replay the visible inventory contained `j) Slime Mold Juice` and `p) 5 Rations of Food`. At action 6,375 the corrected matcher selected p and the game confirmed the meal. Real singular and plural Slime Molds remain edible. This is a bot parsing bug. No game rules changed.
3. **Make the smoke bot speak the right controls.** Its movement and save keys assume ClassicVi. The app defaults to Modern, where k does not move and Shift+S can run south. The unmodified short harness stalled on k at action zero on classic 42. Passing `--controls vi` at launch and reload restored all eight 120-action checks, including save/load. Campaign already used vi. The full harness also passed 63 screenshots and three Bloodshot exports. Run it with `--all` in place of `--tui-playtest`.

### Paired results for the two food changes

Recall kit, 12,000 actions. Development includes 42000–42031 and 42100–42131. The 32 fresh seeds 93001–93032 were excluded from tuning. The intermediate policy changes meal timing alone. The final policy also corrects the juice matcher. The baseline and final policy were run on every seed. For the intermediate development comparison I replayed every run with a recorded shallow theft leaving food in the pack. Other runs reuse the baseline because the new condition cannot fire. All held-out intermediate runs were replayed.

| Set | Policy | Deaths | Starved | Median floor | Mean floor | Floor 10+ | Median last turn | Rations stolen |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Development | Baseline | 49/64 | 8 | 6 | 6.94 | 23 | 7475.5 | 111 |
| Development | Last meal | 48/64 | 5 | 7 | 7.19 | 26 | 7568 | 100 |
| Development | Both | 46/64 | 3 | 7.5 | 7.30 | 27 | 7586.5 | 103 |
| Held out | Baseline | 24/32 | 3 | 7.5 | 8.59 | 10 | 7598.5 | 70 |
| Held out | Last meal | 23/32 | 2 | 7.5 | 8.66 | 12 | 7881 | 69 |
| Held out | Both | 23/32 | 2 | 7.5 | 8.66 | 12 | 7881 | 69 |

[Per-seed results](bot-review-results.csv) include tombstone cause or action limit, maximum floor, actions, last sampled turn, thefts and counts of retreat and basic attack commands in the final 40 actions. These counts describe the bot’s commands, not confirmed hits or successful movement.

Five development runs changed from death to survival, while 42110 and 42131 regressed. Among held-out runs only 93022 changed survival status, reaching the cap on floor 5 instead of dying on floor 9. On 93030 starvation gave way to a Hobgoblin death on floor 11. No held-out run hit the juice bug. Median held-out depth was unchanged. These results support a narrower claim about preventing failed meals and some starvation deaths. They do not establish a general combat improvement.

I replayed classic seed 42 with Deep flags and a 22,000-action cap. Both the baseline and final bot died to a Killer Red Beetle on floor 31 at action 18,798, last sampled turn 20,895. This matches the archived floor-31 result.

### Verification and next steps

The targeted juice-only replay eliminated both starvation deaths. 42011 reached floor 21 before a Vampire killed it at action 11,181. 42015 reached the limit on floor 9. With the meal rule as well, both reached 12,000 actions alive, on maximum floors 13 and 9. The 212 Blood tests, seven Python policy tests, and full short playtest suite passed. No evidence here establishes a game porting bug.

1. **Separate screen play from diagnostics.** Reconstruct movement from successful steps and scrolling landmarks, inspect inventory and equipment through menus, and use visible hunger and status transitions. Keep save data in an observer that cannot influence decisions. Compare with the current assisted runs before drawing conclusions about player-equivalent performance.
2. **Measure pursuit before choosing to fight.** Record nearby hostile glyphs, distance to a visible exit, HP loss per turn and whether retreat actually opened a gap. Try a reachable stair or escape item before repeated trades with fast pursuers. A message after rest cannot prove adjacency before it.
3. **Reduce failed walkouts.** Track gold and Recall stock separately from food. Test using the last scroll only for returning home, and compare exploration by newly revealed tiles per turn with the current unvisited-square heuristic. Record theft, exhaustion and failed meals separately.
4. **Build toward floor 50.** Measure protection against poison, paralysis, confusion and drain, reliable healing and escape stock, and progress beyond floors 15 and 25. Compare several classes and fresh batches with longer caps. A single floor-31 replay cannot establish readiness for the Balrog.

## What the bot can do

The command list follows `core/types.blood` (`Action`), `input/mapper.blood` (ClassicVi and command mappings), and `core/engine_player.blood`. Ratings describe the campaign policy. **Well** means dedicated handling with feedback, **crudely** means a limited rule or partial coverage, and **never** means no deliberate use. A smoke test that opens a menu does not count as a survival strategy. Some commands are interface actions rather than turn-consuming moves.

| Player action or mechanic | Use | Evidence and limits |
|---|---|---|
| Start, character creation, race, class, seed, generator | Crudely | CLI parameters in `main`. Default race 7, warrior 0, classic. No stat reroll or adaptive class choice. |
| Walk in eight directions, bump to attack | Well for walking, crudely for melee | `FloorNavigation.observe/route` remembers terrain, trails, failed moves and visits. `choose_action` usually takes the first adjacent enemy in direction order. |
| Shift-run, turn, step forward/back, strafe, context action | Never | Uses individual vi steps. No 3D navigation, context menu strategy or mouse control. |
| Stay (.), rest (R), HP and mana regeneration | Crudely | Waits for Recall. Rests below 75% HP or for low prayer mana, checks HP gained and avoids poison rest. Misses some hidden or distant threats. |
| Search (s), concealed doors and traps | Crudely | Limited retries at walls, extended perimeter searches on return. No general secret-door inference. |
| Toggle continuous searching (#), tunnel (Ctrl+T) | Never | Cannot dig a shortcut or deliberately mine treasure. |
| Ascend and descend (<, >), regenerate a floor | Well | Checks transitions, remembers arrival stairs and drops obsolete maps. Some escape and reset policies are depth-specific. |
| Open (o), close (c), spike (^), bash (f) | Crudely for bump-open and bash, never for explicit open, close or spike | `move_route` tracks resistant doors and checks bash results. No pursuit control by closing doors. |
| Disarm (D), trap detection, falls and teleport traps | Crudely | Avoids known traps first, attempts up to three disarms, sometimes reads detection after a transition. A fall can be inferred from depth even if a message was lost. |
| Look (x), locate (W), map (M), identify symbol (/), monster recall | Never | No inspection for monster identity, lore, sleep or off-screen routes. Symbol lookup differs from magical item identification. |
| Pick up (g or comma), drop (d), pack capacity | Well | Campaign delegates pickup to `choose_action`, checks messages, records refusals and clears space for food. Discard rules can lose value. |
| Inventory (i), equipment screen (e) | Well for inventory, never for equipment screen | Uses pack prompts and labels. Worn slots come from the save parser. |
| Wear/wield (w), blows, armor, resistances, identification and curses | Well for known upgrades, crudely for valuation | `campaign_gear.score/upgrade` estimates strength, weight, dexterity, slaying and protection. Checks swaps, rejects failed items and can read Identify and armor enchantments. |
| Take off (T), swap weapon (X), inscribe ({), refuel (F) | Never | Replaces lights with w at 40 fuel or less. No direct refueling or weapon sets. |
| Eat (E), hunger, theft, travel reserves | Crudely | Eats safe food, sometimes eats before theft, reacts to food loss and can seek food. A return across regenerated floors can exceed reserves. |
| Quaff (q), healing, poison, confusion, detection, heroism | Well for selected remedies, crudely for timing | `step/use_tactical_item` and `apply_tactical` prioritize named cures and check consumption. Cooldowns and HP thresholds can miss lethal bursts. |
| Read (r), teleport, Phase Door, level teleport, sleep, mapping | Crudely | `read_escape` checks blindness and confusion. Mapping and sleep have narrow triggers. No systematic mapping of return routes. |
| Word of Recall | Crudely | Quotes, optional reserve budgeting, countdown and travel tracking. Stock, affordability and missing scrolls can still force a walk. |
| Aim wand (z), throw (t), use staff (Z) | Crudely for slow/confuse wands and optional oil, never for staves | `campaign_tactics.visible_target` checks straight lines. No general missile or device strategy. |
| Cast arcane spells (m), browse books (P) | Never | No mage, ranger or rogue casting policy. Selecting a prayer from its menu is distinct from browsing. |
| Gain spells (G), pray (p), book selection and mana | Well for supported prayers | `pray_if_useful` and `campaign_prayers.py` cover priest and paladin learning, healing, buffs and utility. Warrior trials exercise none of this. |
| Town stores, buy, sell, leave | Well for buying, crudely for selling and town safety | `shop` budgets food first on restock, compares prices and checks trades. Limited sale candidates, no comprehensive market search. A store route can take priority over an attacker. |
| Unseen attacks, blindness, fear, poison, summoners, stat and life drain | Crudely | Message recognition, probes, recent damage, timed withdrawal, known danger tiles and optional stair retreat. No probability model for the next hit or lost stats. |
| Stationary enemies, sleeping monsters and groups | Crudely | Only known poisonous molds receive a special route penalty. The broader experiment was rejected. No sleep tracking, no general estimate of how many foes can strike next turn. |
| Experience, leveling, gold and training | Crudely | Optional descent and gold gates, no long-term build plan. No deliberate preparation checklist for the Balrog. |
| Character (C), help (?), messages (Ctrl+P), options (=) | Never for campaign decisions | Short playtest checks the first three. Campaign reads the current message only. |
| Select, confirm, cancel, no-op | Well for known menus | Sends letters, Enter and Escape. Unexpected campaign screens can stop a run. No deliberate no-op strategy. |
| Change renderer, cycle renderer or camera, toggle real time, change controls or generator in play | Never | Launch parameters fix the TUI and generator. No runtime switching. |
| Save (S), load, quit (Q), death and victory | Well | Samples saves, smoke-tests reload, verifies clean exit, checks winner text and preserves tombstones. No reloading a death. |

### Information boundary

The terminal exposes an 80×24 viewport with colored glyphs, sidebar values, status words, a single current message and menus. The bot can remember observed tiles and infer contacts. It cannot reliably identify a monster from a shared glyph, see an unlit attacker, know a future floor, or reconstruct messages covered by later events. The renderer gives food a tan comma and mushroom monsters a monster-colored comma (`render_ascii/ascii.blood`, `item_color` and `monster_color`).

**Existing limitation.** These are assisted campaign benchmarks. `Campaign.sample` calls `do_save` on every dungeon step. `playtest_bot.parse_save_file` supplies absolute position, turns, precise nutrition, light and status timers, item and spell data. Some correspond to inventory information, others exceed the ordinary HUD. The parser masks unidentified equipment bonuses. The campaign is therefore unsuitable as proof of screen-only play. Both arms use the same inherited sampler. The new decisions use item labels, the existing last-food count, recent theft and danger checks. They add no save fields, hidden map access, generation data or seed-specific rules. The inherited recent-theft window uses sampled turns. A strict screen-only campaign needs a separate migration and a new baseline.
