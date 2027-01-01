# The 3D room (three.js prototype)

A browser view that draws the real running game in 3D with three.js. It is the sixth view, after ASCII,
2D, 3D, Board and the terminal. Open it with **F9**, the **3D room** button, or *Menu → 3D room* on a phone.
The other views are unchanged.

The rules stay in Blood. The page only draws: it asks the game what the player can see or has explored,
and sends taps back to the game, which decides what they mean.

## What the game sends

`core/room.blood`, `room_snapshot`, is read through the export `umoria_room(h, since)`. It is text, one fact
per line, tab separated:

| Line | Meaning |
|---|---|
| `mode<TAB>realtime\|turn<TAB>ms` | the clock, for the length of a slide |
| `seq`, `size`, `hero` | the newest event number, the level's size, the character and its hit points |
| `r<TAB>y<TAB>map`, `l<TAB>y<TAB>flags` | one row of the map (`' '` unseen, `.` floor, `:` rubble, `#` wall, `%` vein) and one row saying which tiles are lit now |
| `i<TAB>y<TAB>x<TAB>kind<TAB>tval` | a floor item on an explored tile: stairs, doors, store door, gold, or other |
| `m<TAB>uid<TAB>y<TAB>x<TAB>name` | a monster in view now, with a stable identity (`uid`) |
| `e<TAB>seq<TAB>kind<TAB>uid<TAB>fy<TAB>fx<TAB>ty<TAB>tx` | an event after `since`: `move`, `attack`, `hit` or `die` |

Nothing unseen is sent: monsters out of the light are left out, and tiles never explored are blank.
The hero's uid is 0.

Events come from the rules, not from the page. `core/combat.blood` records a move in `move_monster_to`,
an attack in `player_attack_monster` and `monster_attack_player`, a hit in `damage_monster` and
`damage_player`, and a death in `damage_monster`. `core/magic.blood` records a monster that is teleported.
`core/room.blood` keeps the newest 256 events. A monster's `uid` comes from `gs.mon_serial` when it spawns,
so it stays the same for its life, while its slot is reused. Monster identities are not saved, and a loaded
level gets new ones.

The view is `RenderMode.Room3D`. It is saved as render mode 4. In the terminal and in the 2D fallback it
draws the 2D map, and F5 (cycle) skips to 2D.

## Controls

- **Tap or click a square** walks there. **Tap a creature** walks up to it and attacks, through the
  same `far_click` and `map_mouse` code as the 2D map (`umoria_room_click`). Works in turn-based and real time
  play, with mouse and touch. Right-click (or the secondary button) does what a right click does on the 2D map.
- **Drag** turns the camera. **Wheel** or **pinch** zooms. The **⟲ ⟳** and **+ −** buttons do the same
  without a pointer.
- The camera follows the hero, and its distance grows in a narrow window so that a phone in portrait still
  shows the room.

## What is drawn

- **Floor, walls, veins** are shaded boxes with vertex colours, one mesh for the level. Remembered tiles are
  dimmed. The game's terrain textures are not used yet.
- **Stairs, doors, store, gold** are small shapes. Other items are small coloured boxes.
- **Skeletons** (`Skeleton …`) use `skeleton.glb`. **Kobolds** (`Kobold`, `Large kobold`) use `kobold.glb`.
  Each creature has its own `AnimationMixer` and its own cloned skeleton and materials, so animation and hit
  flashes are per creature. Idle plays when it stands, walk while it slides between squares, and attack for
  the clip's length when an attack event arrives. A hit flashes red, and a death falls over and sinks.
  Creatures turn to face the way they move, or the target they attack.
- **The hero and other creatures** are placeholders: a coloured cylinder on a ring, with a name label.
  The hero is cyan and marked *You* with a nose cone. Each other kind of creature has its own colour from its name.
- Slides last the real-time tick (up to 0.52 s) in real time, and 0.19 s in turn-based play.

## Files

| File | What |
|---|---|
| `core/room.blood`, `core/room_tests.blood` | events, the snapshot, the developer room, and their tests |
| `core/types.blood` | `Monster.uid`, `RoomEvent`, `RenderMode.Room3D`, the event fields of `GameState` |
| `web/web.blood` | `umoria_room`, `umoria_room_click`, `umoria_dev_room`; F9 in `key_of`; the 2D fallback frame |
| `input/mapper.blood` | F9 sets the view (`KeyCode.F9`); `input/mapper_tests.blood` checks it |
| `web/site/room/view.js` | the view: the map and its geometry, creatures, animation, camera and taps (loaded on first use) |
| `web/site/room/three.js` | three.js 0.186.1, tree-shaken, with GLTFLoader and SkeletonUtils; `THREE-LICENSE.txt` is MIT |
| `web/room/three-entry.js`, `web/room/build_three.mjs` | the bundle's list of parts and its build (`node web/room/build_three.mjs`) |
| `web/site/room/models/*.glb` | the two models, copied from `umoria-models` |
| `web/room/models/` | the generators (`build_skeleton.py`, `build_humanoid.py`, `example.json`) and the READMEs |
| `web/site/main.js`, `web/site/index.html` | the F9 button and key, lazy loading, the camera buttons, `?dev=room` |
| `scripts/web_checks/room.js` | the browser check (mouse and touch) |

## Loading

The page loads nothing for the room until it is first shown. Then it imports `room/view.js`, which imports
`room/three.js`. Each model is fetched the first time a creature of its kind is in view. Nothing comes from a
CDN.

Download sizes (raw / gzip):

| File | Raw | Gzip | When |
|---|---|---|---|
| `room/three.js` | 642,799 B | 162,736 B | first time the room is shown |
| `room/view.js` | 27,350 B | 9,054 B | first time the room is shown |
| `room/models/skeleton.glb` | 711,580 B | 111,058 B | first skeleton in view |
| `room/models/kobold.glb` | 1,136,284 B | 205,006 B | first kobold in view |
| `umoria.wasm` | 1,132,181 B | 387,283 B | every load (now includes the room code) |

The wasm and `main.js` also grew on every load. I did not measure their size before this change: the
pre-change build was not kept, and `umoria.wasm` is not tracked in git, so the size before cannot be
recovered exactly. The added code for the room in the wasm is the snapshot, the event records and the
developer room.

## Developer room

`?dev=room` on the page starts a game in a small room of creatures: three skeletons and two kobolds, four
of them asleep, and one kobold awake to the east. The room is centred on the hero, who is moved into the
interior of the level if the town's edge is close. Other creatures on the level are removed. The page then opens
the 3D room.

It never affects saved games: the page does not read the save on start, does not write one (Save says
*The developer room is not saved.*), and New game keeps the stored save. The tab's title says so.

## Tests

- `blood test`: 275 pass, 8 of them new. They are in `core/room_tests.blood`: the move events and identity,
  the hero's attack, the snapshot (lit monsters only, blank unseen tiles, a row for every line), the event window,
  the event list's limit, the developer room (placement, and nothing off the map), and a save round trip with the
  new render mode. The F9 key is a new assertion in the existing `input/mapper_tests.blood` test.
- `node scripts/web_checks/room.js mouse` and `… touch` (server on 127.0.0.1:8765, serving `web/site`).
  They check that the room opens in a developer game, that skeletons and kobolds get their models, that a tap walks
  up to a creature and swings, that walk, attack and idle all appear, that real time works with F8, that F2 and F9
  switch views, that a developer game is not saved, and the frame time. Real time runs in a fresh session, because
  the fights leave the hero hurt.
- `scripts/web_checks/run_all.sh` runs the existing checks. They still pass.

## Measured

Headless Chromium (chrome-headless-shell 1223) with software GL (SwiftShader), 1280 × 800 and a 390 × 844
touch viewport, with the developer room (five creatures) on screen:

- Gap between frames: 16.7 ms mean, 16.8 ms 95th percentile. That is the 60 Hz cap of `requestAnimationFrame` here.
- Time the page spends drawing each frame (JavaScript and the WebGL calls, not the GPU): about 0.5–1.0 ms mean,
  1.3–1.5 ms 95th percentile. About 25–30 thousand triangles, 30–40 draw calls. SwiftShader is software, so
  the GPU cost on a real machine is not measured here.

## Not done

- The game's terrain textures are not used: the floor and walls are flat colours with simple shading.
- The hero is a placeholder. Hero attacks have no animation, and a hero's death is not shown.
- Hold-to-follow (holding the button to retarget in real time) is in the 2D view only.
- Only the monsters' walk, attack and death have animation that the game's events drive. Creatures
  that are not skeletons or kobolds are placeholders.
- Real-time balance and the 450 ms tick are unchanged and untuned, as in `docs/realtime.md`.
- The `three.js` bundle is large for a prototype (163 KB gzipped). It includes the renderer, which a smaller
  renderer would not need.
- The GLBs are not compressed (Draco or meshopt). They are 0.7 MB and 1.1 MB on disk.
- A creature that leaves view gets its models and label textures removed from the scene, but their GPU
  memory is not released explicitly. Fine for a prototype; a long game would need disposal.
- Without WebGL the page keeps the 2D map: checked in headless Chromium with WebGL disabled, where F9 leaves the
  2D map on screen and logs the error. Not checked on real devices.
