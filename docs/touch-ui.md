# Mouse and touch in the browser

This describes how the browser version is played without a keyboard: with a mouse, or by touch on a
phone. It covers the layout, how each `Action` in `core/types.blood` is reached, what was checked,
and what still fails. The checks are browser scripts in `scripts/web_checks/`. They are not part of
`blood test`. They click and tap only, with one exception: `walk.js` presses Space once, to check that a
key stops a walk.

## Layout

There are two layouts. The page picks one from the size of the frame, with the same rule the game
uses (`umoria_2d.is_compact`, `render_2d/renderer.blood`): **compact** when the frame is under 700
px wide or under 460 px high, otherwise **desktop**.

**Compact** (a phone in either orientation):

- A **status bar** at the top: name, race, class and level; HP, mana and food as bars; gold, armour
  class and depth; and the conditions (Hungry, Blind, Hasted, …). It is the page's own HTML, with the
  same numbers as the canvas HUD.
- The **map** fills the middle. The last three messages are shown over its top edge, so the map is
  not cut.
- A **dock** at the bottom: the **direction pad** on the left, and the context buttons (Search, Rest,
  Go down stairs, …) with **Inventory**, **Commands** and **Menu** on the right. The dock wraps, so
  nothing is cut off and nothing covers the status.
- **Menu** opens the views (ASCII, 2D, 3D, Board), Change keys, Auto mode, Real time, Save, New game
  and the links, and also the Inventory, Equipment, Map, Character, Messages, Help and Options
  screens. On a phone the top navigation bar is hidden and everything it had is in the menu.
- The canvas draws no HUD and no message or hotkey bar in this layout, so the map is the largest
  part of the screen. The board view draws none of its bars either, so its camera buttons sit over
  the map and nothing else.
- Help, Messages, Recall and Options are drawn by the page, as readable text with a Close button. The
  canvas versions are drawn at a fixed width and were cut off on a phone. The character sheet and the
  map stay on the canvas: the character sheet still cuts off its last word on the right.

**Desktop** (a wide window): the navigation bar at the top, the HUD panel and message bar drawn on
the canvas, the pad over the bottom right of the map, and the action bar at the bottom with the
context buttons, Inventory, Equipment, Commands, Actions (the wheel) and Help.

Checked in headless Chromium at 390×844 and 844×390 (screenshots below). The page has no horizontal
overflow.

## Every command by mouse or touch

**Commands** (the panel on the action bar, or in the phone menu) lists every command the keyboard
has, in groups: Move and act, Doors and digging, Items, Magic, Look and information, and Game. A
command sends the game's action directly (`umoria_command` in `web/web.blood`), not a key, so it does
not depend on how the keyboard mapping shares its letters. In the default Modern scheme `c` is the
equipment and `f` is search; that is why Close a door and Bash were unreachable by key until this
change.

| Action | How it is reached |
|---|---|
| `NoOp` | none needed |
| `Move(dir)` | the pad (eight ways), or a tap or click next to the player on 2D and the board |
| `Run(dir)` | **Commands → Run…**, then tap one of the eight directions |
| `TurnLeft`, `TurnRight` | a drag in 3D (and the turn buttons on the board) |
| `StepForward`, `StepBack`, `StrafeLeft`, `StrafeRight` | the pad in 3D, as before (not re-checked) |
| `Stay` | the pad's centre **·** |
| `Rest`, `Search`, `ToggleSearchMode` | Commands (Rest, Search, Search for secret doors), and the bar's Rest and Search |
| `GoUpStairs`, `GoDownStairs`, `Context` | the context buttons on the bar |
| `Tunnel(dir)`, `OpenDoor(dir)`, `CloseDoor(dir)`, `SpikeDoor(dir)`, `Bash(dir)`, `Disarm(dir)` | Commands. Each one then asks for a direction: the eight directions are buttons in the panel (verified for Tunnel; the others answer at once where there is nothing to act on) |
| `Look(dir)` | Commands → Look around. In this game Look takes no direction; it describes what is near |
| `Locate` | Commands → Locate (scroll the map). It opens; moving the view by pad was not checked |
| `PickUp` | **Commands → Pick up**, or a click or tap on your own square (the primary button) |
| `Wear`, `TakeOff`, `Drop`, `Throw`, `Eat`, `Quaff`, `ReadScroll`, `Refuel`, `Inscribe`, `AimWand`, `UseStaff`, `SwapWeapon`, `BrowseBook` | **Inventory**, tap an item, and choose its command (see Items). Or **Commands**, where the command asks for the item |
| `CastSpell`, `Pray`, `GainSpells` | **Commands → Cast a spell / Pray / Gain spells**, then the book and the spell by tap (see Magic) |
| `ShowInventory`, `ShowEquipment` | the bar, or the menu |
| `ShowCharacter`, `ShowMap`, `ShowMessages`, `ShowHelp`, `ShowOptions` | Commands → Look and information (each has a Close button) |
| `IdentifySymbol`, `ShowRecall` | Commands → Identify a symbol (opens the recall screen) |
| `SetRenderMode(m)` | the ASCII, 2D, 3D and Board views (navigation bar, or the menu) |
| `CycleRenderMode` | the views' buttons (F5 has no button of its own) |
| `TurnBoard(d)`, `ZoomBoard(d)` | the board's turn and zoom buttons, and the wheel on the board |
| `ToggleRealTime` | **Real time: off/on** (navigation bar, or the menu) |
| `Cycle3DCamera` | Commands → 3D camera (it says which camera it chose) |
| `SetControlScheme(s)` | **Change keys** |
| `SetWorldGen(g)` | Commands → Change new levels |
| `Select(n)`, `Confirm`, `Cancel` | the buttons in the panel (see Prompts) |
| `Save` | **Save**, in the navigation bar or the menu, or Commands → Save |
| `Quit` | Commands → Quit, which asks for confirmation |
| Auto mode (not an `Action`) | **Auto** (navigation bar), **Auto mode** (menu), or the wheel |

Checked by `commands.js` (mouse and touch): Character sheet, Map, Messages, Help and Options each open
and close with their Close button; Identify a symbol opens the recall screen; 3D camera and Change
new levels say what they did; Search spends a turn; Rest answers; Search for secret doors toggles; the
door and digging commands answer; Save writes the save. Run and Tunnel are checked by `flows.js`.

## Items, spells and prayers, shops, prompts

- **Items.** Tapping an item in the inventory or the worn list does not use it. It opens the item's
  commands: Eat, Quaff, Read, Use, Aim, Browse and Wear or wield, as the item allows, with Throw,
  Drop and Inscribe for any item. **Back** returns to the list. Worn items offer Take off. A command
  performs at once, as the keyboard does from the inventory screen (`umoria_item_commands`,
  `umoria_item_do`, `core/engine_context.blood` `item_actions`). Checked by `flows.js` (Eat) and
  `items.js` (wear a torch, then take it off), mouse and touch.
- **Spells and prayers.** Cast a spell, Pray and Browse open the book list when there is more than
  one book, and the spells at once when there is only one. Each spell is a button with its level and
  mana. A spell that needs a direction asks for one by tap. Checked by `spells.js` with a Mage
  (Magic Missile, aimed east) and a Priest (Detect Evil), mouse and touch, from a save that the script
  makes: the warrior's save with the class changed, a book added and three spells learnt.
- **Shops.** Walk to a shop's door by a tap on it (tap-to-walk allows the door as the last square).
  The shop's list is the panel, with your gold in its heading. A tap on an item **buys it at once**;
  there is no quantity or confirmation. **Sell an item** lists the pack; a tap sells that item. The
  shop only buys what it sells, so the check tries pack items in turn. **Cancel** leaves. Checked by
  `flows.js` in both modes: walk to a shop, buy, sell, leave.
- **Prompts.** Yes and no (quit), direction prompts, item lists and shop lists are buttons in the
  panel. A tap on a title, creation, death or victory screen confirms, as Enter does. Help, Map,
  Messages, Options, Recall and the character sheet have a Close button.

## Tap to walk, click to attack

A tap or click on a square more than one step away acts on it, in the 2D view and on the board:

- **A known square** is walked to, one step at a time, along the shortest route over squares the
  player has seen. A closed door on the way is walked into (which opens it), and a shop door is the
  last square of a walk, which enters the shop.
- **A visible monster** is pursued. Beside the character, a tap is an attack, as a step into the
  monster is. Farther off, the character walks up to it and then attacks.
- **In real time** a walk or a pursuit goes on by itself: one step or one attack per clock tick, so
  an attack waits for the cooldown as any other action does. It ends when it arrives, when the
  monster dies, when it leaves view, or when another tap or key is given (any input stops it).
- **Holding the button** (mouse), in real time, makes the character follow the pointer: each move
  sets the target to the square under it.
- **In turn mode** a click is one step or one attack, as before. A far walk on the map still goes on
  until it arrives or stops, one step per 200 ms, since that is what tap-to-walk has always done.

A walk or pursuit stops on danger, and it is refused when the danger is already close:

- an **awake** monster within three squares refuses a walk that starts; one that comes into view or
  gets within three squares stops a walk that runs. A sleeping monster is no danger, so a walk can
  go past a sleeping townsperson;
- a pursuit is refused while **another awake** monster is within three squares; during a pursuit it stops
  when HP is below 40%, when the target is out of sight or gone, when another monster is close, or
  when the character is weak with hunger;
- a hit stops a walk ("you were hit").

The message says why: `Walk stopped: a monster came into view.`, `Stopped: HP is below 40%.`.

In town, townspeople wander within three squares of the character often, so walks and pursuits are
refused or stop there often. The checks wait a turn with the pad's wait button and try again.

Core: `core/autoplay.blood` (`walk_step`, `walk_stop_reason`, `pursue_step`, `pursue_stop_reason`,
`visible_monster_at`, `monster_close`). Host: `web/web.blood` (`umoria_walk_tick`, `umoria_walking`,
`umoria_goal`, `far_click`, `chase_start`, `chase_once`). Page: `web/site/main.js` (the loop's walk
tick, the hold-to-follow in `pointermove`).

## Auto mode

Auto mode no longer stops at 40% HP on its own. It rests when nothing is in view, drinks a healing
potion when it has one, and backs off from a monster in view that is not beside it
(`autoplay_choose`, `ap_retreat_step`: a step that is strictly farther from every visible monster).
It stops for a reason only when HP is below 40%, a monster is in view, and it has no potion and no
step back (`ap_danger`), and also when it is dead, starving with no food, stuck, or in a menu.
Tested in `core/autoplay_tests.blood`: rests below 40% with nothing in view; backs off from a monster
in view, to a square farther away; stops when hurt with no potion and no way back. The browser checks
did not run auto mode.

## What was checked

All browser checks run headless Chromium (`chrome-headless-shell`) on the served `web/site` build, from
the page's own buttons and canvas. The last full run: 129 checks pass, none fail, 4 skip (listed below
with their reasons); exit status 0. Run them with `scripts/web_checks/run_all.sh` after starting the
server (`cd web/site && python3 -m http.server 8765 --bind 127.0.0.1`).

| Script | What it does | Result |
|---|---|---|
| `flows.js mouse`, `flows.js touch` | start, Inventory and Eat, Run, Tunnel, walk to a shop, buy, sell, leave | mouse 20 of 20, touch 20 of 20 |
| `commands.js mouse`, `commands.js touch` | the command panel's screens, door and digging commands, Save | mouse 23 of 23, touch 23 of 23 |
| `items.js mouse`, `items.js touch` | wear a torch, take it off | mouse 6 of 6, touch 6 of 6 |
| `spells.js mouse mage`, `… priest`, `touch mage`, `touch priest` | cast Magic Missile, say Detect Evil, from a made save | mage: mouse 4 of 4, touch 4 of 4; priest: mouse 3 of 3, touch 3 of 3 |
| `walk.js mouse 2d`, `touch 2d`, `mouse board`, `touch board` | a tap walks several squares; a key stops it | 2D: mouse and touch pass. Board: pass, and the key check skipped once per mode, because no walk would start |
| `chase.js mouse`, `chase.js touch` | turn mode: one click, one action. Real time: click a monster, it is pursued and attacked | mouse 6 of 6. touch 2 of 2 checks pass, and 2 skipped: no monster on the phone map |
| `hold.js` (mouse) | hold and drag in real time: the walk follows the pointer | 3 of 3 |

Core tests (`blood test`): 267 pass. The new ones are in `core/autoplay_tests.blood` (walk steps,
walk stop rules, pursuit, auto mode's retreat) and `core/engine_context_tests.blood` (the item command
list).

Screenshots are in `/tmp/claude-1000/web-checks/` (written by the scripts; set `SHOTS` to change it).

## Not done, or failing

- **Skipped, not failed, when the test cannot run:** the chase and the key-stop checks need a monster
  on the screen, and a walk needs no monster within three squares. Townspeople decide that, and the
  checks report a skip with the reason when they are absent. On a phone the map shows fewer monsters,
  so the touch chase skipped in most runs.
- **Not checked:** touch hold-to-follow (the test browser cannot hold a drag by touch; the code is the
  same `pointermove` path as the mouse, so it is untested on a touch screen); the gamepad; the 3D view
  with touch; a walk or pursuit in the dungeon (the checks are in town, where townspeople stop them);
  Locate's view movement; Options changes (the game's options screen has no toggles, so there is
  nothing to tap).
- **Landscape phones**: the map is about 250 px high, because the dock takes about 110 px. It is
  readable, but small.
- **Character sheet** on a phone: the canvas panel is cut off on the right (the weight line).
- **Shops**: a tap buys one item at once, with no quantity and no confirmation.
- **Equipment**: a worn item offers only Take off.
- **Pinch zoom**: not done. The zoom buttons cover the board only.
- **Hit points and flee**: a pursuit stops at 40% HP; the game has no potion-drinking in pursuit.
- **Animation and art**: not started, as asked (`docs/plan-action-controls.md`, steps 2 to 7).
- **Cycle3DCamera** is reached by the Commands panel only; the game has no key for it.
- **Quit** is on the Commands panel and its Yes and No buttons exist, but no run tapped them; the confirmation is not checked.
- **Auto mode** in the browser: its rules are tested in `core/autoplay_tests.blood`, but no browser run turned it on.
