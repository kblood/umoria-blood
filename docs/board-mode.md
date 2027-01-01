# Board mode

The board view (`--mode board`, `F7`, or the **Board** button on the web) draws the dungeon as a
tabletop: square tiles with grid lines, walls and doors as low raised blocks, and the hero,
monsters and items as standing pieces on round bases. The camera looks down at a raised angle
and follows the hero.

It is an extra view. ASCII, 2D and 3D are unchanged. The renderer lives in `render_board/`
(package `umoria_board`) and only reads game state. The game logic does not know it exists, apart
from the render mode, the camera turn and zoom, and the actions that change them.

## Controls

| Input | Action |
|---|---|
| `F7` | Select the board. `F5` includes it in the cycle (ASCII, 2D, 3D, board). |
| `W A S D` / arrows / digits | Move relative to the screen. Up always goes away from the camera. |
| `Q` / `E`, Right stick, LB / RB (pad) | Turn the camera 90° left or right. |
| `+` / `-`, mouse wheel | Zoom in or out (five steps). |
| Hover | Highlights the square under the pointer, if it is known. The sidebar names it. |
| Click | Steps to a neighbouring square, with the same rules as the 2D view. |
| Right click (web), long press (touch) | Action wheel, as in the other views. |
| `Space` / `Enter` | First action in the list, as in the other views. |

Only squares the hero has seen or explored are drawn. Remembered squares are dimmed, and unexplored
squares are left as the table colour. Monsters and items are shown only when they are in sight.

## Design

- **Camera** (`core/board_camera.blood`, `render_board/camera.blood`): pitch about 50°, field of
  view about 38°, target at the hero's square. Five zoom distances. `board_world_dir` maps the
  screen direction to a world direction for the current turn, so movement, clicks and the camera
  always agree.
- **Rasteriser** (`render_board/raster.blood`): a software z-buffer with perspective-correct
  texture coordinates, near-plane clipping, and a blended overlay for the hover highlight. The
  terrain and entity atlases from `render_2d` are reused. No artwork is copied from commercial
  board games.
- **Scene** (`render_board/scene.blood`): one block per tile. Walls and doors are raised by
  `WALL_H` and `DOOR_H`, so the square behind a wall stays visible at the usual camera angle.
  Pieces are drawn as discs plus a billboard sprite.
- **Picking**: a ray through the pixel is intersected with the board plane (`pick_cell`). Tests
  check every on-screen square at all four turns and all zoom levels.
- **Save**: the render mode is saved as 3, and a `board` line stores the turn and zoom. Old saves
  load with the defaults.

## Performance

Measured natively on an AMD Ryzen 9 9950X3D (single-threaded software rasteriser, hover on,
20 frames per size):

| Frame size | Time per frame |
|---|---|
| 1280×800 | 52 ms (about 19 fps) |
| 1920×1080 | 113 ms (about 9 fps) |

These numbers are good enough for turn-based play, where a frame is drawn only after input, but
they are too slow for smooth animation. The web build was not timed. Likely costs, in order:
per-pixel texture sampling, the full-frame clear, and the overlay pass. The 2D view is much
cheaper, so the board is an option rather than the default.

## Verification

- `blood test`: 241 tests pass. The board tests cover rotation-relative movement at all four
  turns, click-to-square at all turns and zooms, hidden squares not drawn, remembered squares
  dimmed, camera and zoom limits, the save round trip, and the hover highlight.
- Native `--screenshot` at 1280×800, town and depth 2 (cavern), checked by eye.
- Headless Chromium (playwright-core) on the web build: the board starts from the **Board** button,
  hover, wheel zoom and `E` turn all work, with no console errors.

## Weaknesses

- **Dark floors.** Unlit floor texture is close to black, so dark levels read as a few lit
  squares. The lighting is a flat multiplier, with no falloff.
- **Heavy grid.** The grid lines on the wall tops are darker than they need to be at the closest
  zoom.
- **Stairs and doors** are marked by colour and shape, but this was not checked in a screenshot,
  because the test levels had no stairs in sight. Door numbers in shops are not drawn.
- **Hover on walls** shows nothing. The overlay is depth-tested, so a wall top hides the square
  behind it. This is by design, but it can be surprising.
- **Click** only reaches neighbouring squares, as in the 2D view. Longer paths are not planned.
- **Sidebar hover text** is short: a name and a few words, not the full item or monster
  description.
- **Speed**: see Performance above. No caching of static tiles has been tried.
