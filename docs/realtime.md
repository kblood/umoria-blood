# Real time

Real time is a switch you turn on with **F8** in the window and the browser, or with the **Real
time** button on the web. Turn-based play is the default. The terminal (`--mode tui`) stays
turn-based: it has no clock, so F8 there only says so.

## Rules

- **An action costs one clock tick.** A player action that takes game time does not move the
  world itself. It sets a cooldown of one tick, and the player may act again after the next tick.
- **The tick is the only clock.** Each tick is one game turn: monsters move, food digests, the
  light burns, hit points and mana regenerate, and status timers run. These happen once per tick,
  never once per action and once per tick.
- **Same game time as turn-based play.** One action plus its tick does exactly what one turn does
  in turn-based play. `core/realtime_tests.blood` runs one action script through both modes, ticks
  the clock after each action, and requires the saved game to be identical afterwards.
- **Free actions never wait.** Looking, opening screens, settings and turning the character or the
  board camera take no time, so they work at any moment, including during a cooldown.
- **Runs and rests take one step per tick.** Each step is a tick, so the monsters act between
  steps. A run stops for the same reasons as in turn-based play: a monster within 5 squares, a
  confused character, a wall, a level change, or a junction in a corridor. A rest stops when it is
  finished, when it is disturbed, when a monster comes into view, or after 500 ticks.
- **Any key stops a run or a rest, and the key is not carried out.** This is how a player stops a
  run in real time. It applies to every key, free actions included; press the key again once the
  run has stopped.
- **Menus pause the clock.** The clock passes ticks only on the map. Inventory, shops, prompts,
  the title, character creation, the death screen and the victory screen do not tick. Nothing
  owed from a menu is paid back afterwards.

## Clock

- **Web** (`web/site/main.js`): a `requestAnimationFrame` loop keeps the time owed since the last
  frame. It pays out whole ticks of `realtime_tick_ms` (450 ms), at most four per frame. At most
  one second is ever owed, so a stall does not turn into a burst. A tick the game refuses (a menu)
  clears what is owed. A hidden tab passes no ticks and owes nothing when it comes back.
- **Window** (`app/main.blood`, `run_window`): the same accumulator, driven by the window loop.
  It keeps its own timer, so the clock does not depend on the frame rate.
- **Terminal**: none. Real time is refused there with a message.
- **3D room** (`docs/threejs-view.md`): opening the room turns real time on, and leaving it puts back
  the clock the player had before. F8 can still turn it off inside the room. The page holds ticks,
  auto and walk steps while the room's models are loading, so no turn passes before the player can act.

## Indicator

A label in the top-left corner of the view shows **REAL TIME**, or **AUTO  REAL TIME** together
with auto mode. The web button reads **Real time: on** or **Real time: off**, with `aria-pressed`.

## Code

- `core/engine.blood`: `step` (the cooldown gate and the spending of time) and `step_realtime_tick`
  (the clock).
- `core/realtime.blood`: the cooldown, run and rest steps, and `rt_reset` when the mode is switched.
- `core/engine_player.blood`: `eg_run` and `eg_rest` hand off to the real-time versions in real time.
- `core/types.blood`: the transient state (`rt_cooldown`, `rt_quiet`, `rt_resting`, `rt_repeat`,
  and the run's direction and corridor flags). It is not saved, and a loaded game starts with
  no cooldown.
- `core/realtime_tests.blood`: the tests listed below.

## Tests

- real time plays the same game as turn-based play, action for action (same saved game at the end)
- an action does not pass time itself, and a second action waits for the tick
- a kobold moves once per action in real time, as in turn-based play
- free actions and menus neither spend nor pass time
- the toggle switches the mode, and turn-based play is the default
- a real-time run ends where the turn-based run does, one tick per step
- a monster in view stops a run before the wall
- a key during a run stops it and is not carried out
- resting in real time takes one tick per turn and ends when healed
- a monster coming into view interrupts a rest

The auto-mode tests in `core/autoplay_tests.blood` also check that auto mode takes one action per tick
in real time and never moves the clock by acting.

## Not done

This is the rest of plan phase 2 (`docs/plan-controls-realtime.md`):

- Step 5, the `GameEvent` list (move, attack, damage, death) that renderers drain.
- Steps 6 and 7, smooth positions and the camera, and hold-to-attack.
- The window does not pause when it loses focus. It pauses in menus only.
- Gamepad input works as it always did, but has not been tested in real time with a real controller.
- Real-time balance has not been checked: a tick is 450 ms, and nothing is tuned.
