# Research: real-time mode and VR readiness

**Line numbers refer to commit 7b51228** (`Add the browser version (WebAssembly)`). I checked each cited line with `git show 7b51228:<path>`. Controls work has since changed several files in the working tree, so the current numbers may differ. Re-check with `git show` before relying on a number.

Paths are relative to the repository root.

## Summary

- The turn is one `GameState` tick: `eg_one_turn` in `core/engine.blood`.
- Real-time mode is partly built but unwired. `step_realtime_tick` exists. No host calls it, no key toggles the mode, and no test covers it.
- Positions are an integer grid with 8-way facing. There is no sub-tile or continuous time.
- Renderers read `GameState` directly. There is no event stream.
- `vr/` holds only vendored three.js, a WebXR button script, and three atlas PNGs. It contains no code and uses no game logic.

## 1. Turn mechanics

### Verified

- `step(gs, action)` (`core/engine.blood:293`) runs one player action. The result of `eg_handle` decides what happens next:
  - `.Ignored` returns false (`:297`).
  - `.Free` refreshes derived values only (`:298`).
  - `.Turn` calls `eg_end_turn(..., monsters_act=true)` (`:299`).
  - `.Arrived` calls `eg_end_turn(..., monsters_act=false)` (`:300`).
- `eg_end_turn` (`core/engine.blood:525`) repeats `eg_one_turn` while the player is paralysed. In `RealTime` it returns after one turn (`:530`).
- `eg_one_turn` (`core/engine.blood:535`) is the clock tick:
  1. `gs.turn += 1`.
  2. `eg_tick_player`.
  3. Teleport and level requests.
  4. `update_monsters` (only if `monsters_act`).
  5. Store maintenance every `EG_STORE_TURNS = 1000` (`:22`).
  6. View update.
- `eg_tick_player` (`core/engine.blood:571`) runs per game turn:
  - light burn;
  - digestion (`eg_digest`, `:615`);
  - regeneration by fixed-point 65536ths (`eg_regenerate`, `:594`), doubled while resting;
  - timed effects (`eg_tick_timers`, `:668`, which uses `eg_expires`, `:565`);
  - searching and random teleport.
- Monster speed (`core/combat.blood:475`, spawn):
  - `speed = creature speed - 10`.
  - `ai_moves_this_turn` (`core/ai.blood:445`) gives `speed` moves per turn if positive. If negative, it gives one move every `2 - speed` turns, using `gs.turn % n`.
  - There is no energy accumulator.
  - The player's `status.speed` is added to the monster's speed. The player always gets one action per turn.
- `update_monsters` (`core/ai.blood:453`) skips monsters that are unlit and beyond `area_radius`. It processes monsters newest first.
- Spawning happens only at level generation (`core/engine.blood:222`, `:261`), from a `spawn_monster_at` call in `core/engine_player.blood:581` (context not examined), and by summons (`core/ai.blood:221-289`). I found no periodic spawner.
- Assumptions tied to one action = one turn:
  - Running (`core/engine_player.blood:369`) and resting (`:447`) loop `eg_walk` and `eg_end_turn` inside a single `step()`.
  - `eg_play` (`core/engine_player.blood:16`) passes a turn for any non-interface action while paralysed (`:20`).
  - Stairs (`:461`) use `enter_level` (`core/engine.blood:172`), and `.Arrived` skips monster action.
  - Shops are `UiScreen.StoreView` (`core/types.blood:861`), opened by `eg_open_store` (`core/engine.blood:465`).
  - `GameState.messages` is a `Vec<str>` capped at 64 (`core/combat.blood:11`, `add_message` at `:35`). It has no timestamps.
  - The RNG is one `u64` (`core/rng.blood:10`). It is saved on line `rng` (`core/save.blood:82`).
  - The save format is line-based, `SV_VERSION = "1"` (`core/save.blood:9`). Loading rejects any other version (`:246`). Optional fields are read with `fields.contains`, as `realtime` is (`:259`).
- Existing real-time code:
  - `TimeMode { TurnBased, RealTime }` (`core/types.blood:779`).
  - `GameState.time_mode` (`core/types.blood:929`) and `realtime_tick_ms` (`:932`, default 450 at `:968`).
  - `step_realtime_tick` (`core/engine.blood:310`), which returns false unless the mode is `RealTime` and the screen is `Playing` (`:311`).
  - `Action.ToggleRealTime` (`core/engine.blood:332`).
  - Persisted in the save (`core/save.blood:92`, `:259-263`).
  - Nothing calls `step_realtime_tick` (checked across the repo, excluding `.refs`). `input/mapper.blood` does not map `ToggleRealTime`. `core/engine_tests.blood` has no realtime tests.
- Double advance in `RealTime` (verified by reading the code, latent): `step()` still runs `eg_end_turn(..., true)` for every player action (`core/engine.blood:299`). `eg_end_turn` skips only the paralysis loop in `RealTime` (`:530`). Once a host calls `step_realtime_tick`, monsters would act on both the tick and each player action.

### Proposed

- Real-time turns should not advance monsters on player actions. Give the player a cooldown instead.

## 2. Positions and facing

### Verified

- `Coord { y, x }` is an `i32` grid position (`core/types.blood:12`). The distance function is UMoria's (`core/types.blood:22`).
- `Dir` is eight compass values plus `None` and `Wait` (`core/types.blood:32`).
- `Player.facing: Dir` (`core/types.blood:580`) is marked "Not in UMoria". It is a grid direction, not a continuous angle.
- There is no sub-tile position, no velocity, and no time beyond the integer `gs.turn`.

## 3. Renderer reads and event stream

### Verified

- Renderers take `GameState` by value:
  - `render_3d_frame` (`render_3d/renderer.blood:15`);
  - `render_2d_frame` (`render_2d/renderer.blood:66`);
  - the ASCII helpers (`render_ascii/ascii.blood:257` onward, e.g. `map_symbol`).
- Fields read directly, from the working tree (counts approximate):
  - 3D: `player.pos` (about 33 uses), `player.facing` (about 12), `dungeon`, `items`, `monsters`, `turn`, `controls`.
  - 2D: `screen`, `player`, `monsters`, `dungeon`, `messages`, `turn`, `options`.
  - ASCII: `screen`, `player.*`, `monsters`, `dungeon`, `stores`, `messages` (`latest_message` at `:411`), `items`.
- There is no event stream. No callbacks or hooks exist. Combat only appends text with `add_message`:
  - `damage_monster` (`core/combat.blood:588`);
  - `player_attack_monster` (`:687`);
  - `damage_player` (`:746`);
  - `monster_attack_player` (`:1094`).
- The host loop:
  - `run_window` (`app/main.blood:195`) polls events (`:209`), redraws only when dirty, and sleeps 16 ms when idle (`:228`).
  - `terminal_loop` (`app/main.blood:254`) blocks in `read_in` (`:264`), so it cannot tick without a change.
- The web host calls `step` (`web/web.blood:119, 123`).

### Proposed

- Add a transient event log that renderers drain each frame, or have a VR or animation layer diff successive `GameState` values.

## 4. `vr/`

### Verified

- `vr/` contains:
  - `assets/`: `atlas_entities.png`, `atlas_items.png`, `atlas_terrain.png`;
  - `vendor/three.module.min.js` (three.js, MIT, `THREE-LICENSE.txt`);
  - `vendor/VRButton.js`, a WebXR button helper.
- It has no `.blood` files, no HTML, and no entry point. It does not appear in the workspace members listed in `docs/architecture.md`. I did not check `workspace.blood` directly at 7b51228.
- It uses no game logic.

## 5. Module split and ordered steps (proposal)

### Proposed module split

- `core/time.blood`: a tick scheduler and a `Clock` with a tick counter, separate from `turn`.
- `core/events.blood`: `GameEvent` (Move, Attack, Damage, Death) and a transient `events: Vec<GameEvent>` in `GameState`, drained by renderers.
- Host: a fixed-step loop in `app/main.blood` that feeds `step_realtime_tick` from an accumulator. The terminal loop needs a non-blocking read.
- VR: a new package that reads `GameState` and events only, with no IO in `core`.

### Ordered steps

1. Stop player actions from advancing monsters in `RealTime`. Give the player a cooldown in `step` (`core/engine.blood:293`). This removes the double advance.
2. Map `ToggleRealTime` in `input/mapper.blood`. Add a core test covering tick gating and the pause on non-`Playing` screens.
3. In `run_window` (`app/main.blood:195`), drive `step_realtime_tick` from an accumulator in place of the idle sleep at `:228`. Make the terminal read non-blocking (`:264`).
4. Make running and resting stop on a tick. They already stop on `disturb_player` (`core/combat.blood:43`).
5. Add `GameEvent` at the damage and attack sites listed in section 3.
6. Add render-only fine position and yaw for VR and animation. Keep game logic on the grid.
7. Extend the save with optional lines, following the `realtime` pattern, or bump `SV_VERSION`.
8. Build VR as a read-only consumer of `GameState` plus events, in a new package. Reuse the vendored three.js files.

Keep turn-based mode as the default. The existing tests should pass unchanged after each step.
