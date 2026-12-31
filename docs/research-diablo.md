# Research: how Diablo (1996) went from turn-based roguelike to real time

Scope: web research only. Nothing was edited except this file. Markings: **[verified]** means the claim was read in a fetched source; **[unverified]** means it comes from a search snippet, a single weak source, or memory; **[fan analysis]** means a fan site, not a developer statement.

## 1. Design history

- **Turn-based origin, roguelike influences.** Diablo began as a turn-based roguelike, influenced by Moria, Rogue, Angband, and X-COM. Brevik wanted to keep Wizardry/Rogue-style tension, where one mistake could erase long progress. **[verified]** https://www.pcgamer.com/the-moment-the-arpg-was-born
- **Blizzard pushed for real time and multiplayer; the team voted.** Per PC Gamer's quote: "I voted no and everybody else voted yes." **[verified]** https://www.pcgamer.com/the-moment-the-arpg-was-born
- **Who proposed the vote.** Filfre says Allen Adham suggested the team vote. **[verified]** https://www.filfre.net/2023/07/diablo/
- **Conversion time.** Brevik reportedly said real-time combat took about three hours to get running. **[unverified]**, search snippet only: https://www.pcgamesn.com/diablo-series/diablo-retrospective-with-david-brevik-reveals-how-he-reluctantly-invented-the-arpg-in-a-few-hours
- **Prototype feel.** "Click and swing." Clicking a monster walks the character over and attacks automatically. **[verified]** https://www.filfre.net/2023/07/diablo/
- **Permadeath removed.** The Southerners argued it "just wouldn't fly" commercially. The team compromised on a single save slot. **[verified]** https://www.filfre.net/2023/07/diablo/
- **Multiplayer added late.** The pitch's modem/network plans were largely forgotten. Brevik says the multiplayer idea came about six months before launch. Diablo was the first Battle.net-enabled game. **[verified]** https://www.filfre.net/2023/07/diablo/ ; the six-month figure is from a search summary of PC Gamer, **[unverified]** https://www.pcgamer.com/uk/diablos-battlenet-originally-ran-on-a-single-pc
- **Networking model.** Original Diablo used peer-to-peer networking. Character saves lived on the client, which made cheating easy. **[unverified]**, search summary only: https://www.pcgamer.com/uk/diablos-battlenet-originally-ran-on-a-single-pc
- **Battle.net scope at launch.** Chat and basic game listing only; Battle.net first ran on a single PC, per Brevik's GDC postmortem as reported by PC Gamer. **[unverified]**, search summary: https://www.pcgamer.com/uk/diablos-battlenet-originally-ran-on-a-single-pc
- **Primary sources.** Brevik's GDC 2016 "Classic Game Postmortem: Diablo" and the original design pitch are the primary sources. Neither was retrieved. The pitch PDF was reportedly released by Brevik. **[unverified]** https://www.gdcvault.com/play/1023469 (listing, not fetched) ; https://www.pcgamer.com/david-brevik-has-released-the-original-diablo-design-pitch ; https://gameinformer.com/b/news/archive/2016/03/21/diablo-design-doc-shows-the-action-rpg-in-its-primal-form (pitch: turn-based with action points, X-COM influence, permadeath, town hub; **[verified]** only as summarized by Filfre)

## 2. Engine facts from the devilution source

Source: the devilution reconstruction, raw files on GitHub. The repo's README says it reconstructs the 1996 code, including bugs. Reconstruction came from a debug build hidden inside DIABDAT.MPQ / D1221A.MPQ. **[verified]** https://github.com/diasurgical/devilution

- **Main loop structure. [verified]** `run_game_loop` → `game_loop` → `game_logic()`, one simulation tick per call. `game_logic` calls `ProcessPlayers`, `ProcessMonsters`, `ProcessObjects`, `ProcessMissiles`, `ProcessItems`, `ProcessLightList`, `ProcessVisionList` in the dungeon; `ProcessTowners` in town. Rendering runs once per loop iteration (`DrawAndBlit`) after the tick. https://raw.githubusercontent.com/diasurgical/devilution/master/Source/diablo.cpp
- **Tick gating. [verified] that the code gates on `nthread_has_500ms_passed`; [unverified] that this equals the game-tick rate.** The loop runs up to 3 ticks per call (up to 60 at startup); single-player breaks after one tick. The helper's body was not in the fetched excerpt. Source: https://raw.githubusercontent.com/diasurgical/devilution/master/Source/diablo.cpp
- **Palette cycling. [verified]** Uses a 50 ms `GetTickCount` timer, separate from game logic. Same file.
- **Monster animation. [verified]** Each animation (MA_STAND, MA_WALK, MA_ATTACK, MA_SPECIAL, MA_GOTHIT, MA_DEATH) has a frame count and a rate from `monsterdata`. `NewMonsterAnim()` sets `_mAnimLen`, `_mAnimDelay`, and resets `_mAnimFrame`/`_mAnimCnt`. https://raw.githubusercontent.com/diasurgical/devilution/master/Source/monster.cpp
- **Monster movement. [verified]** Speed comes from `_mxvel`/`_myvel`, passed in by `M_StartWalk*`. A velocity table `MWVel[24][3]` is indexed by frame count. Per tick, `M_DoWalk*` add velocity; the tile position commits when the walk frames run out. Same file.
- **Monster attacks. [verified]** Damage lands on a specific animation frame (`mAFNum`, `mAFNum2`). Some types have extra hits on fixed frames (e.g. frame 9 magma, frame 13 storm). Attacks end when `_mAnimFrame == _mAnimLen`. Same file.
- **Monster delays. [verified] names only.** `M_StartDelay` sets `_mVar2` and enters `MM_DELAY`; `M_DoDelay` was cut off. Same file.
- **AI dispatch. [verified] partial.** `AiProc[]` is indexed by AI ID (`MAI_Zombie`, `MAI_Fat`, ...). The function that selects the mode handler and calls `AiProc` was not in the excerpt (read to character 100000 of about 195000).
- **RNG. [verified]** `SetRndSeed` / `GetRndSeed` / `random_(idx, v)`. https://raw.githubusercontent.com/diasurgical/devilution/master/Source/engine.h
- **Multiplayer hooks. [verified] that they exist; [unverified] what they do.** The loop calls `multi_process_network_packets` and `multi_handle_delta`. Lockstep vs. delta sync is not confirmed. Same file as the main loop.
- **Networking backends. [verified]** Battle.net, IPX (via wrapper), UDP using `Standard.snp` from StarCraft 1.16.1. https://github.com/diasurgical/devilution

## 3. Fan analysis (weak)

- **20 fps / hidden turn-based engine.** The diablobytes page says D1 "runs on a hidden turn-based engine" at about 20 fps, with fixed frame-count actions. It cites Jarulf's Guide. **[fan analysis, unverified]** https://www.diablobytes.com/diablo-i/mechanics/
- **Attack speed frame table.** Fan analysis, per the same page. **[fan analysis]**

## 4. Not found or not retrieved

- Brevik's GDC 2016 talk (video or slides) and the original pitch PDF: not fetched.
- The `nthread_has_500ms_passed` helper body and the true game-tick rate (`gnTickDelay` not located).
- The rest of `monster.cpp` past offset 100000: the AI mode dispatcher and `M_DoDelay`.
- Netcode: whether Diablo's multiplayer is lockstep, turn-based, or delta-sync; determinism guarantees; how state diverges between peers.
- Hunger, item identification mechanics, spell formulas, click-to-move pathing, monster movement scheduling in the original (only fan-site mentions).
- Ports: none of the DevilutionX internals were checked beyond the file names above.

## 5. What to read next

1. `https://raw.githubusercontent.com/diasurgical/devilution/master/Source/nthread.cpp` for `nthread_has_500ms_passed` and any `gnTickDelay`.
2. Rest of `monster.cpp` from offset 100000 (AI dispatch, `M_DoDelay`), and the multiplayer delta code (`multi.cpp` or similar; path not verified).
3. Brevik's GDC 2016 slides or recording (gdcvault), and the pitch PDF from the PC Gamer link above.
4. Jarulf's Guide (for fan-level timing numbers, to be verified against the source).

## 6. Proposal: what these points mean for converting a turn-based Moria port to real time

These are my proposals, not findings from the sources.

1. **Separate a fixed simulation tick from rendering.** Diablo runs logic in a tick function and renders once per loop iteration. A Moria port could keep its turn engine as a discrete tick, with a tick rate chosen so existing turn costs map to whole tick counts.
2. **Make actions take time through animation frames.** Diablo's monsters and players are driven by per-animation frame counts and rates, and damage lands on specific frames. Replace "one action = one turn" with "one action = one animation length in ticks," with the hit on a fixed frame.
3. **Turn per-entity speed into per-tick velocity.** Diablo uses velocity per frame for walking, with an indexed table. Moria's speed (energy) values could become ticks-per-move, with a lookup table, rather than a turn counter.
4. **Keep tick-based AI, but schedule it on the monster's own timer.** Each monster has an animation and delay state. Moria's per-turn monster loop could run once per monster's ready tick instead of once per player turn.
5. **Decide the netcode early.** The devilution code suggests the original had a delta-style sync layer, but I did not confirm it. Real-time multiplayer is hard to retrofit, so if the port needs it, pick a model (lockstep, server authority, or delta sync) before the tick is fixed. This is the largest unresolved risk.
6. **Expect grid movement to become click-to-move.** Diablo's prototype used click-to-walk-then-attack. Pathing and target selection will need their own design; the original's pathing was not retrieved.
7. **Dropped or changed features (per sources, verified only where noted).** Permadeath was removed for commercial reasons (verified). Turn-based combat was replaced (verified). Hunger and identification were not verified; any decision on them is a design call, not something the research supports.
