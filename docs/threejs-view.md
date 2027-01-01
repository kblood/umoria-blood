# The 3D room (three.js prototype)

A browser view that draws the real running game in 3D with three.js. It is the sixth view, after ASCII,
2D, 3D, Board and the terminal. Open it with **F9** or the **3D room** button.
The other views are unchanged.

The rules stay in Blood. The page only draws: it asks the game what the player can see or has explored,
and sends taps back to the game, which decides what they mean.

## The clock in the 3D room

- **Opening the room turns real time on.** Leaving it for another view puts back the clock the player had
  before. **F8** or the **Real time** button still switches it off inside the room; leaving the room then still
  restores the clock from before it.
- The rule is in `web/web.blood`: `apply` checks whether the action entered or left the room, and `room_clock`
  and `set_clock` move the clock. It is only for the 3D room.
- **The clock waits while the room loads.** The page holds real-time ticks, auto steps and walk steps until
  `room.ready()` is true: the hero's model and the model of each creature in view have loaded or failed
  (`clockHeld` in `web/site/main.js`). No turn passes while a model loads. Turn-based play is not held: time
  passes there only on a move.
- **Saves.** A save keeps the clock it was saved with. The clock from before the room is not saved, so a game
  loaded from a save restores turn-based play when the player leaves the room (`web_load` sets it).
- **Death.** Real-time ticks stop when the game is not in play (`step_realtime_tick` refuses other screens). The
  room stays on the screen behind the death screen, with the hero lying down (`death` clip).
- **Auto mode (F6)** is not changed by the room. In the developer room it was seen to fight in real time in a
  trace (see *Not verified*).

## What the game sends

`core/room.blood`, `room_snapshot`, is read through the export `umoria_room(h, since)`. It is text, one fact
per line, tab separated:

| Line | Meaning |
|---|---|
| `mode<TAB>realtime\|turn<TAB>ms` | the clock, and the real-time tick length |
| `seq`, `size`, `hero` | the newest event number, the level's size, the character and its hit points |
| `r<TAB>y<TAB>map`, `l<TAB>y<TAB>flags` | one row of the map (`' '` unseen, `.` floor, `:` rubble, `#` wall, `%` vein) and one row saying which tiles are lit now |
| `i<TAB>y<TAB>x<TAB>kind<TAB>tval` | a floor item on an explored tile: stairs, doors, store door, gold, or other |
| `m<TAB>uid<TAB>y<TAB>x<TAB>name` | a monster in view now, with a stable identity (`uid`) |
| `e<TAB>seq<TAB>kind<TAB>uid<TAB>fy<TAB>fx<TAB>ty<TAB>tx` | an event after `since`: `move`, `attack`, `hit` or `die` |

Nothing unseen is sent: monsters out of the light are left out, and tiles never explored are blank.
The hero's uid is 0.

Events are recorded by the rules, not by the page (`room_note` in `core/room.blood`):

- `move`: `move_monster_to` (`core/combat.blood`) and a monster teleported in `core/magic.blood`.
- `attack`: `player_attack_monster` (the hero's swing, hit or miss) and `monster_attack_player` (a monster's attack).
- `hit`: `damage_monster` and `damage_player`, when the damage is above zero.
- `die`: `damage_monster`.

The newest 256 events are kept (`ROOM_EVENTS_KEPT`). A monster's `uid` is taken from `gs.mon_serial` when
`spawn_monster_at` creates it.

The view had ignored the hero's own events (uid 0), so the hero never swung or flinched. `view.js` now reads
them. The game already sent them, so the core needed no change for this.

The view is `RenderMode.Room3D`. It is saved as render mode 4. In the terminal and in the 2D fallback it
draws the 2D map.

## Controls

- **Tap or click a square** walks there. **Tap a creature** walks up to it and attacks, through the same
  `far_click` and `map_mouse` code as the 2D map (`umoria_room_click`). The game refuses a walk or pursuit while
  an awake monster is within three squares, as it does on the 2D map. Then a tap on an adjacent creature is the way
  to attack.
- **Drag** turns the camera (mouse). **Wheel** zooms (mouse). The **⟲ ⟳** and **+ −** buttons do the same
  without a pointer.
- The camera follows the hero.

## What is drawn

- **Floor and walls** are shaded boxes with vertex colours, one mesh for the level.
  The game's terrain textures are not used.
- **Stairs, doors, store, gold and other items** are small shapes.
- **The hero** uses `hero.glb`, a human adventurer (`web/room/models/README-hero.md`). It is scaled to 1.8 tiles tall,
  with a blue ring under its feet and the label *You*. Until the model has loaded, a cyan placeholder stands in.
  Its clips: `idle`; `walk` while it slides between squares; `attack` on each of its own attacks, hit or miss;
  `hit` when it is struck (a flinch, which does not interrupt a swing); and `death`, which holds when it is down.
- **Skeletons** (`Skeleton …`) use `skeleton.glb`. **Kobolds** (`Kobold`, `Large kobold`) use `kobold.glb`
  (`MODEL_OF` in `view.js`). Each creature has its own `AnimationMixer` and its own cloned skeleton, so animation
  and hit flashes are per creature. A hit flashes red, and a death falls over and sinks.
- Creatures and the hero turn to face the way they move, and turn to face the creature they swing at.
  A hit on the hero flashes it more softly (0.45, against 0.9 for creatures), so the hero stays readable.
- **Other creatures** are placeholders: a coloured cylinder on a ring, with a name label. Each one has its own colour
  from its name.
- A slide lasts most of the real-time tick (at most 0.52 s) in real time, and 0.19 s in turn-based play.

## Files

| File | What |
|---|---|
| `core/room.blood`, `core/room_tests.blood` | events, the snapshot, the developer room, and their tests |
| `core/types.blood` | `Monster.uid`, `RoomEvent`, `RoomEventKind`, `RenderMode.Room3D`, the event fields of `GameState` |
| `web/web.blood` | `umoria_room`, `umoria_room_click`, `umoria_dev_room`; the clock with the room (`apply`, `room_clock`, `set_clock`) |
| `input/mapper.blood`, `input/mapper_tests.blood` | F9 sets the view; its test checks it |
| `web/site/room/view.js` | the view: the map and its geometry, the hero and creatures, animation, camera, taps and `ready()` |
| `web/site/main.js` | the F9 button and key, lazy loading, the clock held while the room loads (`clockHeld`), the camera buttons, `?dev=room` |
| `web/site/index.html` | the F9 button, the real-time button, the camera buttons and the page's layout |
| `web/site/room/three.js`, `web/site/room/THREE-LICENSE.txt` | three.js 0.186.1, bundled, with GLTFLoader and SkeletonUtils; MIT licence |
| `web/room/three-entry.js`, `web/room/build_three.mjs` | the bundle's list of parts and its build |
| `web/site/room/models/hero.glb`, `kobold.glb`, `skeleton.glb` | the three models. `hero.glb` is new; the other two were already in the repository and were not regenerated |
| `web/room/models/` | the generators (`build_humanoid.py` for the kobold and the hero, `build_skeleton.py`), their parameters (`example.json`, `hero.json`) and the READMEs (`README-hero.md` is new) |
| `scripts/web_checks/room.js` | the browser check (mouse and touch) |

## Loading

The page loads nothing for the room until it is first shown. Then it imports `room/view.js`, which imports
`room/three.js`, and starts the hero's model. Each other model is fetched the first time a creature of its kind is in
view. Nothing comes from a CDN. The clock waits for the hero's model and for any creature model still loading.

Sizes of the files this work adds or depends on (raw / gzip, measured on disk):

| File | Raw | Gzip | When |
|---|---|---|---|
| `room/three.js` | 642,799 B | 163,433 B | first time the room is shown |
| `room/view.js` | 30,131 B | 10,007 B | first time the room is shown |
| `room/models/hero.glb` | 1,111,356 B | 204,294 B | first time the room is shown |
| `room/models/skeleton.glb` | 711,580 B | 111,455 B | first skeleton in view |
| `room/models/kobold.glb` | 1,136,284 B | 205,878 B | first kobold in view |
| `umoria.wasm` | 1,134,037 B | 388,941 B | every load (includes the room code) |

I did not record the sizes before this work, so I cannot give the change in the wasm or `main.js` size.

## Developer room

`?dev=room` on the page starts a game in a small room of creatures: three skeletons (a Skeleton Kobold, a Skeleton
Orc and a Skeleton Human) and two kobolds, all awake (`room_dev_setup`). The room is centred on the hero, who is moved
into the interior of the level if the start is near an edge; other creatures on the level are removed. The hero's
maximum hit points are raised to 200 (`ROOM_DEV_HERO_HP`), so that a fight lasts. The page then opens the 3D room,
in real time.

The maximum is raised through the base hit points of each level (`base_hp_levels`), because the bonuses recalculate
the maximum from those; a direct change to the maximum is undone on the next turn.

It never affects saved games. The page does not read the save on start (`main.js` only reads it when not in the
developer room), does not write one (`save()` shows *The developer room is not saved.* and returns), and does not
remove the stored save on a new game. The tab's title says so.

All the creatures being awake means the game's rule against walks and pursuits near awake monsters applies (see
*Controls*). The creatures come to the hero, and the hero attacks by tapping one beside it.

## Tests

- `blood check`: ok. `blood test`: **276 passed, 0 failed** (picked 276, executed 41, refused 0; exit 0). Baseline
  before this work was 275 passed. The new tests are in `core/room_tests.blood`: the move events and identity, the
  hero's attack as uid 0, the snapshot (the lit monsters, the unseen tiles left out, a row for every line), the
  event window, the event list's limit, the developer room's placement and staying on the map, its creatures being
  awake and the hero's hit points, and a save round trip in the 3D room. The F9 key is one more assertion in
  `input/mapper_tests.blood`.
- `web/build.sh`: ok (`built umoria_web -> web/site/umoria.wasm`).
- `scripts/web_checks/room.js`, run through `run_all.sh`:
  - **mouse: 39 checks, 0 failed.** **touch: 36 checks, 0 failed.** Both exit 0 in their final runs.
  - The clock holds while the hero's model is held back by the network, and the clock runs once it has loaded.
  - The room opens in real time in a developer game; the hero and the skeletons and kobolds have their models; some
    creatures move with no input.
  - In real time the hero swings at a creature beside it and faces it; its attack clip plays; a skeleton's or
    kobold's attack clip plays; screenshots are taken mid-attack of the hero and of a monster.
  - F8 turns real time off in the room; F2 leaves with the clock from before the room; F9 enters in real time again.
  - A developer game is never saved; frames are drawn.
  - In turn-based play, number keys step the hero (its walk clip plays and it turns to face the step), a swing plays
    its attack clip, and a creature's attack clip plays.
  - With a mouse, a drag turns the view and the wheel zooms it. No errors on the page.
- The other checks in `run_all.sh` (`flows`, `commands`, `items`, `spells`, `walk`, `chase`, `hold`) are not part of
  this work. Their results are in *Not verified*. The full run ended with exit 1 because of them.

Screenshots (`$SHOTS`, here `scratchpad/shots-all/`): `mouse-hero-attack.png`, `mouse-monster-attack.png`,
`touch-hero-attack.png` and `mouse-room-start.png`.

## Measured

Headless Chromium (chrome-headless-shell 1223), developer room with five creatures and the hero on screen, from the
final run:

- Gap between frames: 16.7 ms mean, 16.7–16.8 ms 95th percentile. That is the 60 Hz cap of `requestAnimationFrame`.
- Time the page spends drawing each frame (JavaScript and WebGL calls, not the GPU): mouse 0.57 ms mean, 1.2 ms 95th
  percentile; touch 0.72 ms mean, 1.2 ms 95th percentile. About 45 thousand triangles and 52 draw calls. The hero's
  model is about 6,300 triangles.
- Headless Chromium does not use the real GPU here, so the GPU cost on a real machine is not measured.

## Not verified, and what looks bad

- **Checks that fail in the full run, not in the room.** The full `run_all.sh` run ended with exit 1:
  - `flows.js mouse`: an item costs no more than the gold held. Failed once and passed on the clean build and on a rerun.
  - `flows.js touch`: a tap on a far door walks there and enters the shop. Fails on the clean build too.
  - `walk.js mouse board`: a locator timeout. Fails on the clean build too.
  I compared against a clean checkout of `HEAD` (a temporary worktree, built with `web/build.sh`, since removed). The
  shop flows look flaky with the random store stock and gold. None of these check the room, and I did not fix them.
- **Auto mode in the developer room** fought in real time in a trace (hero down at about 11.6 s, auto off on death, no
  page errors). It is not one of the saved checks.
- **Save and load inside the room** were not tested in the browser. The code keeps the clock of the save, and leaving
  the room afterwards restores turn-based play (by design; see *The clock in the 3D room*).
- **The hero's model** has no armour plates, and the hair is a solid cap. The tunic shoulder shows a small blue flap in
  one attack pose, from the skinning. The feet can slide a little during the walk clip; this was not measured.
- **The attack is readable but small.** In `mouse-hero-attack.png` the hero, the creatures and their labels are crowded
  at the centre, and the "You" and creature labels overlap. The camera is not tuned for the attack, and figures are small
  on a wide window.
- **The hero's death** shows the body on the floor, but the room stays on the screen behind the death screen. The body
  is partly hidden by the crowd and a wall (`dbg/hero-down.png`, kept in the scratchpad).
- **Other creatures** are placeholders. Only skeletons and kobolds have models.
- **The real-time tick** (450 ms) and the balance of real time are unchanged and untuned, as in `docs/realtime.md`.
- **The three.js bundle** is 163 KB gzipped. It includes the renderer, which a smaller renderer would not need.
- **The GLBs are not compressed** (no Draco or meshopt). They are 0.7 MB, 1.1 MB and 1.1 MB on disk.
- **The `umoria-models` copy** of `build_humanoid.py` is unchanged and lacks the hero's options. The copy in
  `web/room/models` is the one to use.
- **The window and the terminal** were compiled (`blood check`) but not run with F9.
- **Real devices** were not tested. Touch was tested only in headless Chromium with a 390 × 844 viewport.
