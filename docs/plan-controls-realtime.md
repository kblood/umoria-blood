# Plan: modern controls, then real time, then VR

## Findings (2026-12-31, from code audit and research)

- F3 only changes the renderer. Turning exists only in the WASD3D scheme, so the default
  arrow scheme cannot turn in 3D without walking.
- Stairs need `<` and `>`. No gamepad code, no clickable actions, mouse only works in 2D.
- `core` already has `time_mode`, `step_realtime_tick` and `ToggleRealTime`, unused and untested.
  In real time each player action still advances monsters, so they would move about twice as often.
- There is no event stream for animation or VR. `vr/` holds only art and three.js.

## Phase 1: controls (now)

One **Modern** scheme, the default everywhere. Classic vi, numpad and WASD stay selectable (F4).
No key in it needs `< >`, a dead key or AltGr.

| Action | Keyboard | Mouse | Gamepad (web) |
|---|---|---|---|
| Move (2D/ASCII) | WASD or arrows, numpad diagonals | click | left stick / d-pad (diagonals) |
| Move (3D) | W/S forward/back, A/D strafe | | left stick |
| Turn (3D) | Q/E or Left/Right | drag | right stick / LB, RB |
| Context action (stairs, pick up, door, shop) | Space or Enter | button bar | A |
| Run | Shift + move | | hold RT + move |
| Inventory / Equipment | I / C | button | Y / View |
| Action wheel | Tab | right-click | X |
| Search / Rest | F / R | wheel | wheel |
| Cancel / back | Esc | button | B |
| Help | H or ? | button | Menu |

- `core`: a public `context_actions(gs)` returning the actions possible right now, with labels.
  The keyboard, buttons, wheel and later VR all use it.
- 3D movement and turning follow the *view*, whatever scheme was active before F3.
- Web: button bar, radial wheel, item and shop lists that can be clicked and driven by gamepad.
- Native window: gets the scheme and Space context action. Buttons, wheel and gamepad are web only
  in this phase.

## Phase 2: real time (steps 1-4 done, 5-7 not started)

See [realtime.md](realtime.md) for what was built and what is missing.

1. Done: the double monster turn is gone. A player action sets a one-tick cooldown, and the tick is the only clock.
2. Done: tests for the tick, menu pause and the toggle. F8 and the web button switch real time.
3. Done: the web `requestAnimationFrame` accumulator and the window loop drive the clock. The terminal stays turn-based.
4. Done: runs and rests go one step per tick and stop on danger or any key.
5. Not started: a `core` event list (move, attack, damage, death) drained by renderers.
6. Not started: render-only smooth positions and camera yaw. Rules stay on the grid.
7. Not started: Diablo-style click-to-attack: hold a target, walk to it, attack on cooldown.

Module split: `core/time.blood` (clock and scheduler), `core/events.blood`, a host-side loop
package. Turn-based stays the default and its tests keep passing after every step.

## Phase 3: VR (not started)

A new read-only WebXR package over `core` state and events, rendering real 3D geometry with three.js.
It depends on phase 2 steps 5 and 6.

## Diablo notes

Diablo started as a turn-based roguelike influenced by Moria; the team voted to make it real time
([PC Gamer](https://www.pcgamer.com/the-moment-the-arpg-was-born)). The often quoted "a few hours"
for the first conversion is unverified. Its source shows a fixed simulation tick with actions that
last a number of animation frames, and damage on a specific frame
([devilution](https://github.com/diasurgical/devilution)). Permadeath was dropped
([Filfre](https://www.filfre.net/2023/07/diablo/)). Tick rate and monster scheduling are unconfirmed;
read `nthread.cpp` and `monster.cpp` before phase 2.
