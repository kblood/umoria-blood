# Controls audit (research)

> **Snapshot.** This describes the code at commit `7b51228`, before the 2026-12-31 controls work that is now changing these files (`app/`, `input/`, `web/web.blood`, `core/engine_player.blood`, `core/types.blood`, `render_2d/`, `render_3d/screens.blood`). Line numbers below are from `git show 7b51228:<path>`, not the working tree. Files not listed as changed are read from the working tree, which matches the commit for them.

**How to read the tags.** `[V]` means verified by reading the cited code. `[I]` means inferred from the code, not run. Nothing was executed: no native build, no browser session, no X11 or Danish keyboard test.

Paths are relative to the project root.

---

## 1. Action enum and key bindings

The `Action` enum is `core/types.blood:788-859`. `UiScreen` is `core/types.blood:861`. `ControlScheme` is `ClassicVi | ArrowsNumpad | Wasd3D` (`core/types.blood:775`). `RenderMode` is `Ascii | Tiles2D | FirstPerson3D` (`core/types.blood:772`).

### 1a. Keys on every screen [V]
- F1 `SetRenderMode(Ascii)`, F2 `SetRenderMode(Tiles2D)`, F3 `SetRenderMode(FirstPerson3D)`, F4 `SetControlScheme(next)`, F5 `CycleRenderMode` (`input/mapper.blood:96-100`).
- Next scheme cycles ClassicVi → ArrowsNumpad → Wasd3D → ClassicVi (`input/mapper.blood:71-77`).
- Shift+F5, or Ctrl+G, toggles world gen. This is a `Command`, not an `Action` (`app/keys.blood:42-47`; the web equivalent is `web/web.blood:85-97`).

### 1b. Playing screen, all schemes [V]
- Tab `ShowEquipment` (`input/mapper.blood:170`).
- Ctrl+T `Tunnel(None)`, Ctrl+P `ShowMessages`, Ctrl+S `Save`, Ctrl+Q `Quit`. Other Ctrl keys are `NoOp` (`input/mapper.blood:152-167`).

### 1c. ClassicVi (`input/mapper.blood:188-215`, shared table 312-356) [V]
- hjklyubn `Move` (h W, j S, k N, l E, y NW, u NE, b SW, n SE; `dir_from_vi` at 439-451). Shift+ same keys `Run`.
- `<` `GoUpStairs`, `>` `GoDownStairs` (192-193).
- `,` `PickUp`; Shift+`,` `GoUpStairs` (195-197).
- `.` `Stay`; Shift+`.` `GoDownStairs` (198-200).
- `?` `ShowHelp` (194); Shift+`/` `ShowHelp`; `/` `IdentifySymbol` (201-203).
- `5` `Stay`; Shift+5 `NoOp` (210-212).
- Plain letters (`map_command_char`, 333-355): `o` OpenDoor, `c` CloseDoor, `s` Search, `g` PickUp, `i` ShowInventory, `e` ShowEquipment, `w` Wear, `t` Throw, `d` Drop, `q` Quaff, `r` ReadScroll, `m` CastSpell, `p` Pray, `z` AimWand, `f` Bash, `x` Look, `#` ToggleSearchMode, `=` ShowOptions, `{` Inscribe, `^` SpikeDoor.
- Shifted letters (314-330): `t` TakeOff, `e` Eat, `z` UseStaff, `r` Rest, `c` ShowCharacter, `m` ShowMap, `q` Quit, `s` Save, `d` Disarm, `w` Locate, `g` GainSpells, `p` BrowseBook, `x` SwapWeapon, `f` Refuel.

### 1d. ArrowsNumpad (`input/mapper.blood:217-240`) [V]
- Arrows `Move`; Shift+arrows `Run`.
- Digits 1-9 `Move` in the matching direction; 5 `Stay`; shifted digits `Run`.
- Any other key falls through to the ClassicVi character table, so `q` is Quaff and `e` is ShowEquipment here.

### 1e. Wasd3D (`input/mapper.blood:242-306`) [V]
- Up `StepForward`, Down `StepBack`, Left `TurnLeft`, Right `TurnRight`, Space `OpenDoor(None)`, Enter `PickUp` (244-249).
- Plain `w` StepForward, `s` StepBack, `a` StrafeLeft, `d` StrafeRight, `q` TurnLeft, `e` TurnRight (274-279).
- Shift+`w` Wear, Shift+`d` Drop, Shift+`l` Locate (287-289).
- Plain `u` Quaff, `f` Search, `b` Bash, `j` Disarm (294-297).
- Digits 1-9 (no shift) `Select(n-1)`, which uses pack slot n (254-257).
- `<` `>` `?` `,` `.` `/` behave as in ClassicVi (259-269).
- Because `w s a d q e` are taken by movement, plain `e` (Eat or Equipment), plain `w` (Wear) and plain `d` (Drop) are unreachable. Equipment is Tab only.

### 1f. Modal screens (`input/mapper.blood:360-373`, 375-389, 393-415) [V]
- Inventory, Equipment, StoreView, SpellList, ItemPrompt: Esc `Cancel`, Enter `Confirm`, `y` `Confirm`, letters a-z `Select(ch-'a')`, digits `Select(ch-'0')`. Other keys `NoOp`.
- QuitConfirm: Esc `Cancel`, Enter `Confirm`, `y` `Confirm`, `n` `Cancel`.
- DirPrompt: Esc `Cancel`; arrows N/S/W/E; `.` Wait; hjklyubn; numpad 1-9 (5 Wait). Completes the pending action via `complete_dir` (469-486).
- CharacterSheet, Map, Help, Messages, Options, Recall: Esc or Enter closes. Everything else is `NoOp` (`map_key`, 111-115).

### 1g. Title, CharacterCreation, Death, Victory [V]
- Native: Enter or Space `Confirm`; Esc or `q` `Quit` (`app/keys.blood:50-58`). On Title, any other non-Ctrl key also confirms (57). The engine side is `core/engine.blood:363-371`.
- Web: Enter or Space confirm; Esc and `q` return 0 (no quit) (`web/web.blood:98-104`). Any non-Ctrl key on Title confirms (104).

### 1h. Mouse (`input/mapper.blood:120-148`, `app/keys.blood:67-82`, `web/web.blood:134-147`) [V]
- Only in Tiles2D. The mouse is ignored in ASCII and 3D.
- A click on an adjacent tile is `Move(dir)` (any button). A click on self is `PickUp` for button 1, `Stay` for others. Clicks farther away are `NoOp`.
- DirPrompt: a click on an adjacent tile completes the direction, and a click on self waits.
- Wheel buttons 4 and 5 are ignored (`app/keys.blood:72`, `web/web.blood:137`).
- The hotbar is drawn but has no hit test. `tile_offset_at` returns `None` outside the map (`render_2d/renderer.blood:48-56`).

### 1i. Actions with no key or only an indirect path [V]
- `ToggleRealTime`: handled in engine (`core/engine.blood:332`), no key.
- `Cycle3DCamera`: handled in engine (`core/engine.blood:340`), no key.
- `ShowRecall`: handled in engine (`core/engine_player.blood:153`), no key. `IdentifySymbol` opens the Recall screen (same line), so `/` opens monster recall, not an identify.
- `Sell`: no key. Store selling goes Enter to ItemPrompt, then a letter (`core/engine.blood` store section, `eg_in_store` and ItemPrompt).
- `SetWorldGen`: only via the Ctrl+G or Shift+F5 command.
- `Select`, `Confirm`, `Cancel`: through the modal keys above.

---

## 2. Danish layout

### 2a. Native path [V]
- Keys come from X11 `KeyPress` (`window_linux/x11_host.c:276-312`). `key_code` calls `XLookupString` on the event with Control masked off (282-284).
- Only one byte below 128 is kept (`x11_host.c:311`). So `æ ø å € ´ ¨` are dropped, because their UTF-8 is multi-byte or the keysym is dead.
- No XIM or compose call exists in the file. Dead keysyms other than `dead_tilde`, `dead_circumflex` and `dead_grave` return 0 (`x11_host.c:305-308` for the three mapped; any other dead keysym falls through to 0).
- Keypad diagonals with Num Lock off map to 1, 3, 7, 9 (`x11_host.c:299-304`).
- Shift and Ctrl are passed as modifier bits (`window_linux/window.blood:73`, `x11_host.c:323-328`).
- `app/keys.blood:14-36` turns the code into a `KeyInput`. Shift is kept only for letters and digits (31-34). So shifted punctuation arrives as its own character.

### 2b. Browser path [V]
- Keys come from `keydown` and use `event.key` (`web/site/main.js:103-116`).
- Named keys come only from `NAMED` (`main.js:9-13`): Enter, Escape, Backspace, Tab, the four arrows, F1-F5. Home, End, PageUp, PageDown and Insert are ignored, so NumLock-off numpad diagonals do nothing in the browser.
- A single character is accepted only if its code is at most 126 (`main.js:107`). So `æ ø å € ´ ¨` and `Dead` are dropped.
- Alt is ignored unless AltGraph is set (`main.js:104`). `ctrl` is false when AltGraph is set (`main.js:111`), so AltGr characters are typed text.
- Any Ctrl key except g or s returns before `preventDefault` (`main.js:113`). The browser keeps Ctrl+P, Ctrl+T and Ctrl+Q for itself. Those three never reach the game.
- Shift is kept only for letters and digits (`web/web.blood:76-80`), the same rule as native.
- Buttons send codes 264-267 for F1-F4 and `?` (63), and Ctrl+s for Save (`web/site/index.html:23-29`, `main.js:132-137`).

### 2c. What works on Danish [V unless marked I]
- `<` and `>` are plain or Shift on the ISO key left of Z, and both work on both paths.
- `/` is Shift+7, and `?` is Shift++. Both reach the mapper as their characters, so `/` is IdentifySymbol and `?` is ShowHelp.
- `#` is Shift+3, `=` is Shift+0, `{` is AltGr+7. All three work on both paths.
- `^` is Shift+¨ on Danish, and it arrives as `dead_circumflex`, which native maps to `^`. Here SpikeDoor works natively. On the browser `^` may arrive as `Dead` followed by a composed key (I).
- `~` and `` ` `` are mapped natively but unbound in the mapper, so they do nothing (`input/mapper.blood` has no case for them).
- `[ ] \ @ |` are unbound in the mapper, so they do nothing.
- Shifted comma and shifted period produce `;` and `:` on Danish, so the GoUp and GoDown aliases at `,` and `.` with Shift cannot be produced (I). The `<` and `>` keys are the working route.
- Ctrl+P, Ctrl+T and Ctrl+Q do not work in the browser (`main.js:113`).

---

## 3. Turning in 3D

### 3a. Where turning exists [V]
- `TurnLeft` and `TurnRight` exist only in Wasd3D: Left and Right arrows (`input/mapper.blood:246-247`), and plain `q` and `e` (278-279).
- They are free actions (`core/engine_player.blood:28-35`), so no monster moves.
- Facing is one of eight compass directions (`render_3d/world.blood:35`, `facing_vector` at 51). The HUD compass reads `gs.player.facing` (`render_3d/hud.blood:87-105`).
- The 3D eye reads `p.facing` (`render_3d/renderer.blood:40-41`). So facing is the view direction.

### 3b. Which scheme is active after F3 [V]
- F3 changes only `render_mode` (`input/mapper.blood:98`). It does not change the scheme.
- Native default: `app/main.blood:76` takes `cli.controls ?? default_controls(mode)`, and `default_controls` gives `Tiles2D → ArrowsNumpad` (`app/cli.blood:127-133`). Mode defaults to Tiles2D (`app/main.blood:75`, from `cli.mode ?? .Tiles2D`).
- Browser: `fresh()` starts at Tiles2D with ArrowsNumpad (`web/web.blood:32-34`).
- So after a default start and F3, the scheme is ArrowsNumpad.
- Only `--mode 3d` (FirstPerson3D → Wasd3D, `app/cli.blood:127-133`) or an F4 press starts in WASD.

### 3c. What the player sees in arrows mode [V]
- Left and Right are `Move(W)` and `Move(E)` (`input/mapper.blood:221-222`). Walking sets facing (`core/engine_player.blood:306-308`, `if turn { gs.player.facing = dir }`).
- Bumping a wall with an arrow still turns you, for free. The facing is set before the tile check, and the wall branch returns `Free` when not stumbling (`core/engine_player.blood:327-330`). This is the only turn-in-place in arrows mode, and it covers the four cardinal directions. Diagonals need digits.
- `q` is Quaff and `e` is ShowEquipment (`input/mapper.blood:339, 343`).

### 3d. Hints that exist [V]
- The 3D HUD shows `[F1:ASCII F2:2D F3:3D | WASD/QE]` in every scheme (`render_3d/hud.blood:10`). In arrows mode `q` and `e` are not turns, so the hint is wrong there.
- The 2D hotbar shows `[F4:Controls]` (`render_2d/renderer.blood:301`), but only in 2D.
- The 3D help (`render_3d/screens.blood:156-181`) lists WASD keys only if the scheme is already WASD, and the F4 entry says only "key layout". Help is reached with `?`.
- The 2D help (`render_2d/modals.blood:291-335`) shows `Q E Turn left, right` only in the WASD block (313).

### 3e. Why a new player misses it [I]
- The default 2D start shows arrows and the F4 hint in the hotbar. Pressing F3 changes the view but not the keys. Arrows walk, so the view changes only by walking.
- F4 is the single fix, and nothing says so directly.

### 3f. Camera [V]
- `Cycle3DCamera` has an engine handler (`core/engine.blood:340-346`), and camera state is saved (`core/save.blood:91, 262`). No key is bound, and nothing in `render_3d/` reads `camera_3d`. It is inert. There is no look or pitch.

### 3g. Mouse in 3D [V]
- No mouse path exists in 3D. Clicks are handled only in Tiles2D (`app/keys.blood:70`).

---

## 4. Screens, navigation, gamepad

### 4a. Screens [V]
`UiScreen` (`core/types.blood:861-885`): Title, CharacterCreation, Playing, Inventory, Equipment, CharacterSheet, SpellList, StoreView, Map, Help, Messages, Options, Recall, DirPrompt, ItemPrompt, QuitConfirm, Death, Victory.

- **Title:** any key starts (see 1g).
- **CharacterCreation:** Enter or Space confirms (`core/engine.blood:363-371`). No picker is bound. Race and class come from CLI flags (`app/cli.blood`).
- **Playing:** see section 1.
- **Inventory, ItemPrompt:** letter select, no cursor, no highlight (`input/mapper.blood:360-368`). `draw_inventory` shows `[a-v] Select` (`render_2d/modals.blood:175-190`).
- **Equipment:** letter select = TakeOff (`core/engine.blood:403-406`).
- **SpellList:** letter select to cast (`core/engine.blood:408-414`).
- **StoreView:** letter select to buy (`core/engine.blood:484-491`). Enter opens sell via ItemPrompt (`core/engine.blood:494`).
- **DirPrompt:** direction keys (see 1f).
- **QuitConfirm:** y or n (`core/engine.blood:380-384`).
- **CharacterSheet, Map, Help, Messages, Options, Recall:** close only.
  - Messages shows only the newest lines, with no scroll (`render_2d/modals.blood:` Messages case, and `mapper.blood:111-115`).
  - Options is read-only. Only Esc or Enter closes it (`render_2d/modals.blood:337-359`). No key toggles an option.
- **Death, Victory:** Enter restarts (`core/engine.blood:372-376`).

### 4b. Gamepad [V]
- No gamepad or joystick code exists in the repo (`grep` for gamepad, joystick, xinput and `getGamepads` finds nothing in `.js`, `.blood`, `.c` or `.html` outside `.refs/`). Nothing is gamepad-driven today.

### 4c. What a pad alone could not drive, even with a mapping [V]
- Item selection needs letter keys. There is no cursor (1f).
- Store buy and spell cast need letter keys.
- Messages and Options cannot scroll or toggle (`input/mapper.blood:111-115`).
- The hotbar cannot be clicked (`render_2d/renderer.blood:48`, `app/keys.blood:67-82`).
- Mouse exists only in Tiles2D.

---

## 5. What core exposes for context actions

### 5a. Public state [V]
- `GameState` is public (`core/types.blood:899`). Fields include `dungeon`, `items`, `monsters`, `player`, `stores`, `screen`, `controls`, `render_mode`, `camera_3d`, `explored`, `options` (`core/types.blood:899-944`).
- `Dungeon.get_tile(c)` is public (`core/types.blood:755`). `Tile` has `creature_id`, `treasure_id`, `feature_id`, and light flags (`core/types.blood:119-126`).
- `Tile.is_open` is public (`core/types.blood:144`).
- `Player.inventory` is a `Vec<Item>` (`core/types.blood:637`). Slots 0-21 are the pack and 22-33 are worn equipment (`core/types.blood:242`). `pack_count` and `equipment_count` are public (639, 642).
- `Item.is_empty` is public (`core/types.blood:418`).
- `step(mut gs, action) -> bool` is public and returns whether state changed (`core/engine.blood:293`).

### 5b. Stairs, doors, shop, floor items [V]
- Stairs, doors and store doors are items, not tile flags. A tile's `treasure_id` indexes `gs.items`, and that item's `tval` says what is there (`core/engine_player.blood:178-183`, `eg_item_at` and `eg_tval_at`). The worldgen mapping is `feature_tval` (`core/worldgen.blood:31-41`).
- Constants (`core/types.blood`): TV_OPEN_DOOR 104 (197), TV_CLOSED_DOOR 105 (198), TV_UP_STAIR 107 (199), TV_DOWN_STAIR 108 (200), TV_STORE_DOOR 110 (202).
- A store door's store id is its item's `p1` (`core/engine_player.blood:322-325`).
- Stairs use the same lookup: `eg_take_stairs` requires the tile below the player to be TV_UP_STAIR or TV_DOWN_STAIR (`core/engine_player.blood:461-469`).
- "Item here" is hidden for traps and doors by `eg_visible_item` (`core/engine_player.blood:186-189`). A wheel that reads raw items would need the same filter.

### 5c. Monsters [V]
- A tile holds a monster when `creature_id` is at least `MON_MIN_INDEX_ID` and `monsters[id].alive` (`core/magic.blood:327-331`). That helper is private, so a frontend must copy the check.

### 5d. Missing: a public "available actions" query [V]
- Eligibility logic is in private `eg_*` functions (`core/engine_player.blood`). A wheel cannot call them.
- `step` returns only whether state changed, so it cannot be used to ask whether an action would succeed.

### 5e. Possible workaround [I]
- Clone `GameState` (the web code already clones it, `web/web.blood` `gs.clone()`), then call `step` on the copy and see whether it changed. That is a probe with side effects (messages, turns, RNG), and it costs a full state copy per query.
- A cleaner route is a public `available_actions(gs) -> Vec<Action>` in core, reusing the existing `eg_*` checks.

---

## 6. Summary of problems found

1. Turning in 3D is unreachable with the default scheme. The only hint is a stale one (`render_3d/hud.blood:10`).
2. The 3D HUD hint says `WASD/QE` in every scheme, which is wrong in arrows mode.
3. `Cycle3DCamera` and `ToggleRealTime` have no key.
4. `ShowRecall` has no key; `/` opens Recall through `IdentifySymbol`.
5. Browser loses Ctrl+P, Ctrl+T and Ctrl+Q (`main.js:113`), and so has no route to Messages.
6. Browser ignores Home, End, PageUp and PageDown (`main.js:9-13`).
7. Native loses non-ASCII and dead-key input (`x11_host.c:311`, `305-308`). Browser loses the same set (`main.js:107`).
8. Messages and Options cannot scroll or toggle (`input/mapper.blood:111-115`).
9. Shifted `,` and `.` GoUp and GoDown aliases are unreachable on Danish (I).
10. No gamepad input at all.
11. No public available-actions query in core.

---

## 7. Not verified

- No build or run of the native or browser client.
- No test with a Danish keyboard, X server or browser.
- Dead-key behaviour in the browser, and the native XLookupString result for AltGr with dead keys, are inferred.
- The uncommitted working-tree changes to `app/`, `input/`, `web/web.blood`, `core/engine_player.blood`, `core/types.blood`, `render_2d/`, and `render_3d/screens.blood` were not reviewed beyond the committed lines cited here.
