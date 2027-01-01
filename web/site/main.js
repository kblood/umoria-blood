// SPDX-License-Identifier: GPL-3.0-or-later
// Loads the game, draws its frames on the canvas and passes keys, clicks, buttons and gamepad
// input to it. The game decides what each input means; this file only names the inputs.
'use strict';

const canvas = document.getElementById('view');
const note = document.getElementById('note');
const bar = document.getElementById('actions');
const panel = document.getElementById('choices');
const wheel = document.getElementById('wheel');
const autoButton = document.getElementById('auto');
const realtimeButton = document.getElementById('realtime');
const pad = document.getElementById('pad');
const cam = document.getElementById('cam');
const roomCanvas = document.getElementById('room');
const ring = document.getElementById('ring');
const status = document.getElementById('status');
const log = document.getElementById('log');
const ctx = canvas.getContext('2d');
const SAVE_KEY = 'umoria-blood.save';
// `?dev=room` starts a developer room: a small room of skeletons and kobolds beside the hero. It is
// never saved and never loads the saved game, so it cannot touch a player's save.
const DEV_ROOM = new URLSearchParams(location.search).get('dev') === 'room';
const NAMED = {
  Enter: 256, Escape: 257, Backspace: 258, Tab: 259,
  ArrowUp: 260, ArrowDown: 261, ArrowLeft: 262, ArrowRight: 263,
  F1: 264, F2: 265, F3: 266, F4: 267, F5: 268, F6: 269, F7: 270, F8: 271, F9: 272,
};
// Auto mode acts this often in turn-based play, whatever the frame rate.
const AUTO_MS = 250;
// The clock never catches up more than this after a stall, so real time cannot run in a burst.
const CLOCK_CAP_MS = 1000;
// Keys that are only held down, so they never hand the character back from auto mode.
const MODIFIER_KEYS = new Set(['Shift', 'Control', 'Alt', 'Meta', 'AltGraph', 'CapsLock']);
const KEY = { space: 32, enter: 256, esc: 257, inventory: 105, equipment: 99, help: 63, map: 109, save: 115, quit: 113, realtime: 271 };
// Numpad digit for each step, with y growing downwards.
const DIGIT = { '-1,1': 49, '0,1': 50, '1,1': 51, '-1,0': 52, '1,0': 54, '-1,-1': 55, '0,-1': 56, '1,-1': 57 };
// Eight directions in the order of the angle, starting east and turning clockwise on screen.
const DIRS = [[1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1], [1, -1]];
const DRAG_PER_TURN = 24;
const LONG_PRESS_MS = 500;
const REPEAT_DELAY_MS = 320;
const REPEAT_RATE_MS = 120;
const STICK_DEAD = 0.5;
const SCREEN_NAMES = {
  inventory: 'Inventory', equipment: 'Equipment', store: 'Store', item: 'Choose an item',
  direction: 'Direction', quit: 'Quit?', spells: 'Spells',
};
// A tap-to-walk step is taken this often in turn-based play, as auto mode is.
const WALK_MS = 200;
// In real time, holding the button retargets the walk or the attack to the pointer this often.
const FOLLOW_MS = 150;
// A command on the page's list. `cmd` is a number that the game maps to its action (see
// umoria_command); `k`, `shift` and `ctrl` are the keys the keyboard sends, for the Ctrl commands.
const key = (k, shift = false, ctrl = false) => ({ k: k.charCodeAt(0), shift, ctrl });
const COMMAND_GROUPS = [
  ['Move and act', [
    ['Run…', { run: true }],
    ['Search', { cmd: 1 }],
    ['Search for secret doors', { cmd: 2 }],
    ['Rest', { cmd: 3 }],
    ['Pick up', { cmd: 4 }],
    ['Look around', { cmd: 5 }],
  ]],
  ['Doors and digging', [
    ['Open a door', { cmd: 6 }],
    ['Close a door', { cmd: 7 }],
    ['Tunnel', { cmd: 8 }],
    ['Bash a door', { cmd: 9 }],
    ['Disarm a trap', { cmd: 10 }],
    ['Spike a door', { cmd: 11 }],
  ]],
  ['Items', [
    ['Wear or wield', { cmd: 12 }],
    ['Take off', { cmd: 13 }],
    ['Drop', { cmd: 14 }],
    ['Throw', { cmd: 15 }],
    ['Quaff a potion', { cmd: 16 }],
    ['Read a scroll', { cmd: 17 }],
    ['Eat', { cmd: 18 }],
    ['Aim a wand', { cmd: 19 }],
    ['Use a staff', { cmd: 20 }],
    ['Refuel a lantern', { cmd: 21 }],
    ['Swap weapons', { cmd: 22 }],
    ['Inscribe', { cmd: 23 }],
  ]],
  ['Magic', [
    ['Cast a spell', { cmd: 24 }],
    ['Pray', { cmd: 25 }],
    ['Browse a book', { cmd: 26 }],
    ['Gain spells', { cmd: 27 }],
  ]],
  ['Look and information', [
    ['Inventory', { cmd: 28 }],
    ['Equipment', { cmd: 29 }],
    ['Character sheet', { cmd: 30 }],
    ['Map', { cmd: 31 }],
    ['Messages', { cmd: 32 }],
    ['Identify a symbol', { cmd: 33 }],
    ['Locate (scroll the map)', { cmd: 34 }],
    ['Help', { cmd: 35 }],
    ['Options', { cmd: 36 }],
  ]],
  ['Game', [
    ['3D camera', { cmd: 37 }],
    ['Change new levels', key('g', false, true)],
    ['Save', key('s', false, true)],
    ['Quit', key('q', false, true)],
  ]],
];
// The eight directions for a run, by numpad digit, in the order of the pad.
const RUN_DIRS = [
  ['↖ North-west', 55], ['↑ North', 56], ['↗ North-east', 57],
  ['← West', 52], ['→ East', 54], ['↙ South-west', 49], ['↓ South', 50], ['↘ South-east', 51],
];

let wasm = null;
let game = 0n;
let pending = false;
let dead = false;
let screen = '';
let mode = '';
let context = [];
let choices = [];
let choiceIndex = 0;
let screenKey = '';
let wheelItems = [];
let wheelIndex = 0;
let wheelOpen = false;
let compact = false;
// What the panel shows when the game has no list of its own: null, or a menu, the commands, a run
// direction, or the commands for one item. Cleared when the game changes screen.
let panelMode = null;
let walkAt = 0;
let suppressClick = false;
let press = null;
let padPrev = [];
let autoAt = 0;
let clockAt = 0;
let owed = 0;
// The 3D room, once it has loaded (see `loadRoom`). `roomFailed` keeps the 2D map when it cannot.
let room = null;
let roomLoading = null;
let roomFailed = false;
let devRoomMade = false;
const repeats = { move: { key: null, at: 0 }, turn: { key: null, at: 0 }, menu: { key: null, at: 0 } };

const bytes = (ptr, len) => new Uint8Array(wasm.memory.buffer, ptr, len);

function alloc(n) {
  const ptr = wasm.blood_alloc(n, 16) >>> 0;
  if (!ptr) throw new Error('out of memory');
  return ptr;
}

function give(data) {
  const ptr = alloc(data.length);
  bytes(ptr, data.length).set(data);
  return [ptr, data.length];
}

// A trap leaves the module unusable, so say so instead of going quiet.
function guard(work) {
  if (dead) return undefined;
  try {
    return work();
  } catch (error) {
    dead = true;
    note.textContent = 'The game stopped with an error. Reload the page to continue from your last save.';
    note.hidden = false;
    throw error;
  }
}

// Text exports take (game, out, length) and return the full length; they write only if it fits.
function readText(fn) {
  return guard(() => {
    const size = Number(fn(game, 0, 0));
    if (!size) return '';
    const ptr = alloc(size);
    try {
      const n = Number(fn(game, ptr, size));
      return n <= size ? new TextDecoder().decode(bytes(ptr, n).slice()) : '';
    } finally {
      wasm.blood_free(ptr, size);
    }
  }) ?? '';
}

// "id<TAB>label" lines, as the choice and context exports write them.
function items(text) {
  return text.split('\n').filter(Boolean).map((line) => {
    const tab = line.indexOf('\t');
    return { id: Number(line.slice(0, tab)), label: line.slice(tab + 1) };
  });
}

function frameSize() {
  const w = Math.max(1, canvas.clientWidth);
  const h = Math.max(1, canvas.clientHeight);
  const scale = Math.min(1, 1600 / w, 1000 / h);
  return [Math.max(1, Math.floor(w * scale)), Math.max(1, Math.floor(h * scale))];
}

function draw() {
  pending = false;
  // The 3D room covers the 2D canvas, which is not drawn while it shows.
  if (!wasm || !game || roomShown()) return;
  guard(() => {
    const [w, h] = frameSize();
    const len = w * h * 4;
    const ptr = alloc(len);
    if (wasm.umoria_frame(game, w, h, ptr, len)) {
      canvas.width = w;
      canvas.height = h;
      const pixels = new Uint8ClampedArray(wasm.memory.buffer, ptr, len).slice();
      ctx.putImageData(new ImageData(pixels, w, h), 0, 0);
    }
    wasm.blood_free(ptr, len);
  });
}

function redraw() {
  if (!pending) {
    pending = true;
    requestAnimationFrame(draw);
  }
}

function save() {
  if (DEV_ROOM) {
    // The game's own message says it saved; the page says what really happened.
    note.textContent = 'The developer room is not saved.';
    note.hidden = false;
    setTimeout(() => { if (note.textContent === 'The developer room is not saved.') note.hidden = true; }, 2500);
    return;
  }
  guard(() => {
    const size = 1 << 22;
    const ptr = alloc(size);
    const n = Number(wasm.umoria_save(game, ptr, size));
    if (n > 0 && n <= size) {
      try {
        localStorage.setItem(SAVE_KEY, new TextDecoder().decode(bytes(ptr, n).slice()));
      } catch {
        note.textContent = 'This browser would not store the save.';
        note.hidden = false;
      }
    }
    wasm.blood_free(ptr, size);
  });
}

function handle(flags) {
  if (flags & 2) save();
  if (flags & 1) redraw();
}

// Every input goes through here: the game changes, then the page shows the new state.
function act(work) {
  if (!game) return;
  handle(guard(work) || 0);
  refresh();
}

function keyAct(code, shift = false, ctrl = false) {
  act(() => wasm.umoria_key(game, code, shift, ctrl));
}

function turnBy(steps) {
  act(() => wasm.umoria_turn(game, steps));
}

// Whether auto mode is playing the character on the map.
function autoOn() {
  return !!game && !dead && !!wasm.umoria_auto_on(game);
}

// Whether real time is on. The clock then passes ticks, and menus pause it.
function walkingOn() {
  return !!game && !dead && !!wasm.umoria_walking(game);
}

function realtimeOn() {
  return !!game && !dead && !!wasm.umoria_realtime_on(game);
}

// Whether the 3D room is the view on screen.
function roomShown() {
  return document.body.classList.contains('room-on');
}

// The clock waits while the 3D room is still loading, so that nothing acts before the room can show
// it: the room's code and the hero's model, and any creature's model that has come into view. Until
// it is ready the page passes no real-time ticks and no auto or walk steps in real time.
function clockHeld() {
  return mode === 'room' && !roomFailed && (!room || !room.ready());
}

// Loads the 3D room the first time it is asked for: its code, three.js and the models, which then
// load when a creature needs them. Until then the 2D map stays on screen.
function loadRoom() {
  if (roomLoading) return roomLoading;
  roomLoading = import('./room/view.js')
    .then((view) => view.createRoom(roomCanvas, {
      tap: (y, x, which) => act(() => wasm.umoria_room_click(game, y, x, which)),
    }))
    .then((view) => {
      room = view;
    })
    .catch((error) => {
      roomFailed = true;
      console.error('The 3D room could not load; the 2D map is shown instead.', error);
    })
    .finally(() => refresh());
  return roomLoading;
}

// Shows the 3D room when the game is in that view, and sends it the game's snapshot.
function syncRoom() {
  const want = mode === 'room' && !roomFailed;
  if (want && !room) {
    loadRoom();
    document.body.classList.remove('room-on');
    return;
  }
  const on = want && !!room;
  document.body.classList.toggle('room-on', on);
  if (!room) return;
  room.setShown(on);
  if (on) room.update(readArgs(wasm.umoria_room, BigInt(room.seq())));
}

function button(label, onClick) {
  const b = document.createElement('button');
  b.type = 'button';
  b.textContent = label;
  b.addEventListener('click', () => {
    b.blur();
    onClick();
  });
  return b;
}

// Reads `fn(game, ...args, out, length)` text exports, which take the output buffer last.
function readArgs(fn, ...args) {
  return guard(() => {
    const size = Number(fn(game, ...args, 0, 0));
    if (!size) return '';
    const ptr = alloc(size);
    try {
      const n = Number(fn(game, ...args, ptr, size));
      return n <= size ? new TextDecoder().decode(bytes(ptr, n).slice()) : '';
    } finally {
      wasm.blood_free(ptr, size);
    }
  }) ?? '';
}

// Compact is the same question the renderer asks of the frame size, so the page and the frame agree.
function isCompact() {
  if (!game || dead) return false;
  const [w, h] = frameSize();
  return !!wasm.umoria_is_compact(w, h);
}

// Reads the game's screen and lists, then redraws the bar, the status and the choice panel.
function readState() {
  return Object.fromEntries(readText(wasm.umoria_state).split('\n').filter(Boolean).map((l) => l.split('\t')));
}

function refresh() {
  if (!game || dead) return;
  let state = readState();
  // The developer room is set up on the first map of a fresh game, and the game is then in it.
  if (DEV_ROOM && !devRoomMade && state.screen === 'playing') {
    devRoomMade = true;
    guard(() => wasm.umoria_dev_room(game));
    state = readState();
  }
  screen = state.screen ?? '';
  mode = state.mode ?? '';
  document.body.dataset.screen = screen;
  document.body.dataset.mode = mode;
  context = screen === 'playing' ? items(readText(wasm.umoria_context)) : [];
  choices = items(readText(wasm.umoria_choices));
  if (screen !== screenKey) {
    screenKey = screen;
    panelMode = null;
    // Quit defaults to No, and a direction prompt to waiting, so a stray A does not quit or move.
    const preferred = screen === 'quit' ? 110 : 53;
    choiceIndex = Math.max(0, choices.findIndex((c) => c.id === preferred));
  }
  if (choiceIndex >= choices.length) choiceIndex = 0;
  if (wheelOpen && screen !== 'playing') closeWheel();
  compact = isCompact();
  document.body.classList.toggle('compact', compact);
  pad.hidden = screen !== 'playing';
  cam.hidden = screen !== 'playing' || (mode !== 'board' && mode !== 'room');
  autoButton.textContent = autoOn() ? 'Stop auto' : 'Auto';
  autoButton.setAttribute('aria-pressed', String(autoOn()));
  realtimeButton.textContent = realtimeOn() ? 'Real time: on' : 'Real time: off';
  realtimeButton.setAttribute('aria-pressed', String(realtimeOn()));
  syncRoom();
  renderStatus();
  renderBar();
  renderPanel();
}

// The status bar and the last messages, shown only in the compact layout.
function renderStatus() {
  const shown = compact && screen !== 'title' && screen !== 'character' && screen !== 'death' && screen !== 'victory';
  status.hidden = !shown;
  log.hidden = !shown;
  if (!shown) return;
  const s = Object.fromEntries(readText(wasm.umoria_status).split('\n').filter(Boolean).map((l) => l.split('\t')));
  const fill = (id, value, full) => {
    const n = Number(value), top = Number(full);
    document.getElementById(id).style.width = top > 0 ? `${Math.max(0, Math.min(100, (n * 100) / top))}%` : '0';
  };
  document.getElementById('name').textContent = s.name ?? '';
  document.getElementById('identity').textContent = s.identity ?? '';
  document.getElementById('hp').textContent = `${s.hp}/${s.maxhp}`;
  fill('hpfill', s.hp, s.maxhp);
  document.getElementById('mana').textContent = `${s.mana}/${s.maxmana}`;
  fill('manafill', s.mana, s.maxmana);
  document.getElementById('food').textContent = s.food ?? '';
  document.getElementById('foodfill').style.width = `${Math.max(0, Math.min(100, Number(s.foodpct ?? 0)))}%`;
  document.getElementById('gold').textContent = `${s.gold} gp`;
  document.getElementById('ac').textContent = `AC ${s.ac}`;
  document.getElementById('depth').textContent = s.depth ?? '';
  document.getElementById('conditions').textContent = s.conditions ?? '';
  const lines = readText(wasm.umoria_messages).split('\n').filter(Boolean).slice(-3);
  log.replaceChildren(...lines.map((text) => {
    const li = document.createElement('li');
    li.textContent = text;
    return li;
  }));
}

function renderBar() {
  bar.hidden = screen !== 'playing';
  if (bar.hidden) {
    bar.replaceChildren();
    return;
  }
  const buttons = context.map((item) => {
    const b = button(item.label, () => act(() => wasm.umoria_context_do(game, item.id)));
    if (item.label.startsWith('Go ')) b.classList.add('stairs');
    return b;
  });
  buttons.push(button('Inventory', () => keyAct(KEY.inventory)));
  if (!compact) buttons.push(button('Equipment', () => keyAct(KEY.equipment)));
  buttons.push(button('Commands', () => openPanel({ kind: 'commands' })));
  buttons.push(compact ? button('Menu', () => openPanel({ kind: 'menu' })) : button('Actions', () => openWheel()));
  if (!compact) buttons.push(button('Help', () => keyAct(KEY.help)));
  bar.replaceChildren(...buttons);
}

// Opens one of the page's own panels (the menu, the commands, a run direction) over the game.
function openPanel(mode) {
  if (!game || dead) return;
  panelMode = mode;
  renderPanel();
}

function closePanel() {
  panelMode = null;
  renderPanel();
}

// Tapping an item in the inventory or the worn list opens its commands, rather than using it.
function openItem(fromEquipment, slot, label) {
  panelMode = { kind: 'item', fromEquipment, slot, label };
  renderPanel();
}

// A choice from the game's list. In the inventory and the worn list a tap opens the item's commands.
function chooseIndex(i) {
  const c = choices[i];
  if (!c) return;
  // Item letters are 97 (a) to 122 (z); Cancel and the rest are keys, and go to the game.
  if ((screen === 'inventory' || screen === 'equipment') && c.id >= 97 && c.id < 123) {
    openItem(screen === 'equipment', c.id - 97, c.label);
    return;
  }
  keyAct(c.id);
}

// The help for a phone, in the page's own words: the canvas help is drawn at a fixed width.
const TOUCH_HELP = [
  'Tap a square to walk there. Tap a monster to walk up to it and attack. In real time the walk or the attack goes on by itself; any other tap or key stops it. Holding the button makes the character follow the pointer.',
  'The pad moves one square, and its centre waits a turn.',
  'Inventory: tap an item for its commands, such as Eat or Wear or wield. Tap a worn item to take it off.',
  'Commands lists every command: run, search, rest, doors, digging, spells and prayers, information and the game.',
  'Shops: tap an item to buy it. Sell an item lists your pack, and a tap sells that item.',
  'Menu: the views, auto mode, real time, save and new game. The 3D room draws the same game in 3D: drag to turn the view, and pinch or use the + and − buttons to zoom.',
  'Auto mode plays your character. Tap anything to take over.',
];

// The text screens on a phone: the page's own panel, with a Close button.
function textSpec() {
  const close = { label: 'Close', run: () => keyAct(KEY.esc) };
  if (screen === 'help') return { heading: 'Help', paragraphs: TOUCH_HELP, buttons: [close] };
  if (screen === 'messages' || screen === 'recall') {
    const lines = readText(wasm.umoria_messages).split('\n').filter(Boolean);
    const shown = screen === 'recall' ? lines.slice(-5) : lines;
    return { heading: screen === 'recall' ? 'Monster recall' : 'Messages', paragraphs: shown.length ? shown : ['Nothing yet.'], buttons: [close] };
  }
  if (screen === 'options') {
    const rows = readText(wasm.umoria_options).split('\n').filter(Boolean).map((l) => {
      const [label, value] = l.split('\t');
      return { label, value };
    });
    return { heading: 'Options', rows, paragraphs: ['Options are set by the game; this page shows them.'], buttons: [close] };
  }
  return null;
}

// What the panel shows: {heading, buttons: [{label, run, on, href}] or groups}, or null for none.
function panelSpec() {
  if (compact && ['help', 'messages', 'recall', 'options'].includes(screen)) return textSpec();
  if (panelMode?.kind === 'item' && (screen === 'inventory' || screen === 'equipment')) {
    const list = items(readArgs(wasm.umoria_item_commands, panelMode.fromEquipment ? 1 : 0, panelMode.slot));
    return { heading: panelMode.label, buttons: list.map((c) => ({
      label: c.label,
      run: () => {
        const fromEquipment = panelMode.fromEquipment;
        const slot = panelMode.slot;
        panelMode = null;
        act(() => wasm.umoria_item_do(game, fromEquipment ? 1 : 0, slot, c.id));
      },
    })).concat([{ label: 'Back', run: () => closePanel() }]) };
  }
  if (choices.length) {
    // A shop says what the character can spend, since its prices are on the shelf.
    const gold = screen === 'store' ? readText(wasm.umoria_status).split('\n').find((l) => l.startsWith('gold\t'))?.split('\t')[1] : null;
    return {
      heading: gold != null ? `${SCREEN_NAMES[screen]}: your gold ${gold}` : SCREEN_NAMES[screen] ?? screen,
      buttons: choices.map((c, i) => ({ label: c.label, on: i === choiceIndex, run: () => chooseIndex(i) })),
    };
  }
  if (!panelMode || screen !== 'playing') return null;
  if (panelMode.kind === 'menu') return menuSpec();
  if (panelMode.kind === 'commands') return commandsSpec();
  if (panelMode.kind === 'run') return runSpec();
  return null;
}

// Runs a command the way the keyboard would: its key, with the modifiers it needs.
function command(entry) {
  const [, what] = entry;
  panelMode = null;
  if (what.cmd) return act(() => wasm.umoria_command(game, what.cmd));
  if (what.run) return openPanel({ kind: 'run' });
  keyAct(what.k, what.shift, what.ctrl);
}

function commandsSpec() {
  return {
    heading: 'Commands',
    groups: COMMAND_GROUPS.map(([title, entries]) => ({
      title,
      buttons: entries.map((entry) => ({ label: entry[0], run: () => command(entry) })),
    })),
    buttons: [{ label: 'Close', run: () => closePanel() }],
  };
}

function runSpec() {
  return {
    heading: 'Run which way?',
    buttons: RUN_DIRS.map(([label, code]) => ({ label, run: () => { closePanel(); keyAct(code, true); } }))
      .concat([{ label: 'Cancel', run: () => closePanel() }]),
  };
}

// The menu for a phone, where the bar at the top is not shown: the views, the toggles, the game
// and the links. Everything on the bar is here too.
function menuSpec() {
  const view = (label, code) => ({ label, run: () => { closePanel(); keyAct(code); } });
  return {
    heading: 'Menu',
    buttons: [
      { label: 'Commands', run: () => openPanel({ kind: 'commands' }) },
      view('Inventory', KEY.inventory),
      view('Equipment', KEY.equipment),
      { label: 'Map', run: () => { closePanel(); keyAct(77, true); } },
      { label: 'Character', run: () => { closePanel(); keyAct(67, true); } },
      { label: 'Messages', run: () => { closePanel(); keyAct(112, false, true); } },
      view('Help', KEY.help),
      view('ASCII view', 264),
      view('2D view', 265),
      view('3D view', 266),
      view('Board view', 270),
      view('3D room', 272),
      { label: autoOn() ? 'Stop auto mode' : 'Auto mode', run: () => { closePanel(); act(() => wasm.umoria_auto_toggle(game)); } },
      { label: realtimeOn() ? 'Real time: on' : 'Real time: off', run: () => { closePanel(); keyAct(KEY.realtime); } },
      view('Change keys', 267),
      { label: 'Save', run: () => { closePanel(); keyAct(KEY.save, false, true); } },
      { label: 'New game', run: () => { closePanel(); newGame(); } },
      { label: 'Blood projects', href: '../' },
      { label: 'Source (GPL-3.0)', href: 'source.tar.gz' },
      { label: 'Close', run: () => closePanel() },
    ],
  };
}

function newGame() {
  if (!confirm('Delete the saved game and start again?')) return;
  if (!DEV_ROOM) try { localStorage.removeItem(SAVE_KEY); } catch {}
  location.reload();
}

function panelButton(b, on) {
  if (b.href) {
    const a = document.createElement('a');
    a.className = 'button';
    a.href = b.href;
    a.textContent = b.label;
    return a;
  }
  const el = button(b.label, () => b.run());
  el.classList.toggle('on', !!on);
  return el;
}

function renderPanel() {
  const spec = panelSpec();
  panel.hidden = !spec;
  if (!spec) {
    panel.replaceChildren();
    return;
  }
  const heading = document.createElement('h2');
  heading.textContent = spec.heading;
  const children = [heading];
  for (const text of spec.paragraphs ?? []) {
    const p = document.createElement('p');
    p.className = 'text';
    p.textContent = text;
    children.push(p);
  }
  for (const row of spec.rows ?? []) {
    const p = document.createElement('p');
    p.className = 'row';
    p.textContent = `${row.label}`;
    const v = document.createElement('b');
    v.textContent = row.value;
    p.append(v);
    children.push(p);
  }
  for (const group of spec.groups ?? []) {
    const h3 = document.createElement('h3');
    h3.textContent = group.title;
    children.push(h3, ...group.buttons.map((b) => panelButton(b)));
  }
  children.push(...spec.buttons.map((b) => panelButton(b, b.on)));
  panel.replaceChildren(...children);
  panel.querySelector('.on')?.scrollIntoView({ block: 'nearest' });
}

function moveChoice(delta) {
  if (!choices.length) return;
  choiceIndex = (choiceIndex + delta + choices.length) % choices.length;
  renderPanel();
}

function addKeyboardFocusGuard() {
  addEventListener('keydown', (event) => {
    if (document.activeElement?.tagName === 'BUTTON') document.activeElement.blur();
  }, true);
}

// ------------------------------------------------------------------ action wheel

function wheelEntries() {
  const entries = context.map((item) => ({
    label: item.label,
    run: () => act(() => wasm.umoria_context_do(game, item.id)),
  }));
  const fixed = [
    ['Inventory', () => keyAct(KEY.inventory)],
    ['Equipment', () => keyAct(KEY.equipment)],
    ['Map', () => keyAct(KEY.map)],
    ['Save', () => keyAct(KEY.save, false, true)],
    ['Quit', () => keyAct(KEY.quit, false, true)],
    ['Auto mode', () => act(() => wasm.umoria_auto_toggle(game))],
    ['Real time (F8)', () => keyAct(KEY.realtime)],
  ];
  return entries.concat(fixed.map(([label, run]) => ({ label, run })));
}

function clampTo(value, lo, hi) {
  return lo > hi ? (lo + hi) / 2 : Math.min(Math.max(value, lo), hi);
}

// Opens the wheel centred on (x, y), or on the view when no point is given. Playing only.
function openWheel(x, y) {
  if (!game || wheelOpen || screen !== 'playing') return;
  const box = canvas.getBoundingClientRect();
  wheelItems = wheelEntries();
  const n = wheelItems.length;
  const radius = Math.max(150, n * 22);
  const half = radius + 80;
  const cx = clampTo(x ?? (box.left + box.right) / 2, box.left + half, box.right - half);
  const cy = clampTo(y ?? (box.top + box.bottom) / 2, box.top + half, box.bottom - half);
  ring.style.left = `${cx}px`;
  ring.style.top = `${cy}px`;
  ring.replaceChildren();
  wheelItems.forEach((item, i) => {
    const angle = -Math.PI / 2 + (i * 2 * Math.PI) / n;
    const b = button(item.label, () => {
      closeWheel();
      item.run();
    });
    b.style.left = `${Math.cos(angle) * radius}px`;
    b.style.top = `${Math.sin(angle) * radius}px`;
    b.addEventListener('pointerenter', () => setWheelIndex(i));
    ring.append(b);
  });
  wheelOpen = true;
  wheel.classList.add('open');
  setWheelIndex(0);
}

function closeWheel() {
  wheelOpen = false;
  wheel.classList.remove('open');
  ring.replaceChildren();
}

function setWheelIndex(i) {
  const n = wheelItems.length;
  wheelIndex = ((i % n) + n) % n;
  [...ring.children].forEach((b, j) => b.classList.toggle('on', j === wheelIndex));
}

function runWheel() {
  const item = wheelItems[wheelIndex];
  closeWheel();
  item?.run();
}

wheel.addEventListener('click', (event) => {
  if (event.target === wheel || event.target === ring) closeWheel();
});
wheel.addEventListener('contextmenu', (event) => {
  event.preventDefault();
  closeWheel();
});

// ------------------------------------------------------------------ keyboard

addEventListener('keydown', (event) => {
  // Tab opens the action wheel and never moves browser focus.
  if (event.key === 'Tab') {
    event.preventDefault();
    if (wheelOpen) closeWheel();
    else openWheel();
    return;
  }
  if (wheelOpen) {
    event.preventDefault();
    if (event.key === 'Escape') closeWheel();
    else if (event.key === 'ArrowUp' || event.key === 'ArrowLeft') setWheelIndex(wheelIndex - 1);
    else if (event.key === 'ArrowDown' || event.key === 'ArrowRight') setWheelIndex(wheelIndex + 1);
    else if (event.key === 'Enter' || event.key === ' ') runWheel();
    return;
  }
  if (!game || event.metaKey || (event.altKey && !event.getModifierState('AltGraph'))) return;
  let code = NAMED[event.key];
  if (code === undefined) {
    if (event.key.length !== 1 || event.key.charCodeAt(0) > 126) return;
    code = event.key.charCodeAt(0);
  }
  // AltGr types characters on many European keyboards and reports Ctrl as well.
  const ctrl = event.ctrlKey && !event.getModifierState('AltGraph');
  // Leave the browser its own zoom, reload, tab and developer shortcuts.
  if (ctrl && !'gs'.includes(event.key.toLowerCase())) return;
  event.preventDefault();
  keyAct(code, event.shiftKey, ctrl);
});

// In the 3D room the camera buttons turn and zoom the view; the game's own keys do nothing there.
for (const b of document.querySelectorAll('button[data-key]')) {
  b.addEventListener('click', () => {
    b.blur();
    const code = Number(b.dataset.key);
    if (roomShown() && (code === 43 || code === 45)) {
      room.zoom(code === 43 ? -1 : 1);
      return;
    }
    keyAct(code, false, b.dataset.ctrl === '1');
  });
}
document.getElementById('turnLeft').addEventListener('click', () => (roomShown() ? room.rotate(-1) : turnBy(-1)));
document.getElementById('turnRight').addEventListener('click', () => (roomShown() ? room.rotate(1) : turnBy(1)));
document.getElementById('new').addEventListener('click', () => {
  if (!confirm('Delete the saved game and start again?')) return;
  if (!DEV_ROOM) try { localStorage.removeItem(SAVE_KEY); } catch {}
  location.reload();
});

// ------------------------------------------------------------------ pointer

function click(event, button) {
  if (!game) return;
  const box = canvas.getBoundingClientRect();
  const x = Math.floor((event.clientX - box.left) * canvas.width / box.width);
  const y = Math.floor((event.clientY - box.top) * canvas.height / box.height);
  act(() => wasm.umoria_click(game, canvas.width, canvas.height, x, y, button));
}

canvas.addEventListener('click', (event) => {
  if (suppressClick) {
    suppressClick = false;
    return;
  }
  click(event, 1);
});
// The board view highlights the square under the pointer; the game reads canvas pixels.
function hoverAt(event) {
  if (!game || mode !== 'board') return;
  const box = canvas.getBoundingClientRect();
  const x = Math.floor((event.clientX - box.left) * canvas.width / box.width);
  const y = Math.floor((event.clientY - box.top) * canvas.height / box.height);
  guard(() => {
    if (wasm.umoria_hover(game, canvas.width, canvas.height, x, y) & 1) redraw();
  });
}
canvas.addEventListener('pointerleave', () => {
  if (!game || mode !== 'board') return;
  guard(() => {
    if (wasm.umoria_hover(game, canvas.width, canvas.height, -1, -1) & 1) redraw();
  });
});
// The wheel zooms the board; elsewhere the page keeps its scrolling.
canvas.addEventListener('wheel', (event) => {
  if (!game || mode !== 'board') return;
  event.preventDefault();
  click({ clientX: event.clientX, clientY: event.clientY }, event.deltaY < 0 ? 4 : 5);
}, { passive: false });
canvas.addEventListener('contextmenu', (event) => {
  event.preventDefault();
  openWheel(event.clientX, event.clientY);
});

// Drag turns in the first-person view. A long press on touch opens the wheel.
canvas.addEventListener('pointerdown', (event) => {
  if (!game || event.button !== 0) return;
  press = { id: event.pointerId, x: event.clientX, y: event.clientY, last: event.clientX, accum: 0, timer: 0, held: false, followAt: 0 };
  if (event.pointerType === 'touch') {
    press.timer = setTimeout(() => {
      press.timer = 0;
      suppressClick = true;
      openWheel(press.x, press.y);
    }, LONG_PRESS_MS);
  }
});
canvas.addEventListener('pointermove', (event) => {
  hoverAt(event);
  if (!press || event.pointerId !== press.id) return;
  if (press.timer && Math.hypot(event.clientX - press.x, event.clientY - press.y) > 12) {
    clearTimeout(press.timer);
    press.timer = 0;
  }
  press.accum += event.clientX - press.last;
  press.last = event.clientX;
  // Real time, in the flat views: once the button has moved, the pointer's square is the new target.
  if (mode !== '3d' && screen === 'playing' && !press.timer && !wheelOpen && realtimeOn()) {
    if (!press.held && Math.hypot(event.clientX - press.x, event.clientY - press.y) > 10) press.held = true;
    if (press.held && event.timeStamp - press.followAt > FOLLOW_MS) {
      press.followAt = event.timeStamp;
      click(event, 1);
    }
  }
  if (mode !== '3d' || screen !== 'playing' || press.timer || wheelOpen) return;
  while (press.accum >= DRAG_PER_TURN) {
    turnBy(1);
    press.accum -= DRAG_PER_TURN;
  }
  while (press.accum <= -DRAG_PER_TURN) {
    turnBy(-1);
    press.accum += DRAG_PER_TURN;
  }
});
function endPress(event) {
  if (!press || event.pointerId !== press.id) return;
  clearTimeout(press.timer);
  press = null;
}
canvas.addEventListener('pointerup', endPress);
canvas.addEventListener('pointercancel', endPress);

addEventListener('resize', () => {
  redraw();
  refresh();
});

// ------------------------------------------------------------------ gamepad
// Standard mapping. Left stick or d-pad: move (2D) or walk (3D). Right stick, LB and RB: turn in
// 3D. A: context action or the highlighted choice. B: cancel. X: wheel. Y: inventory. View:
// equipment. Menu: help. RT with a direction runs. Lists and the wheel take the d-pad and stick
// as a highlight.

function pickPad() {
  const pads = navigator.getGamepads ? navigator.getGamepads() : [];
  return Array.from(pads ?? []).find((p) => p && p.buttons) ?? null;
}

// Fires `fire(key)` once when `key` changes, then, if `repeating`, again while it is held.
function repeat(name, key, now, repeating, fire) {
  const r = repeats[name];
  if (key === null) {
    r.key = null;
    return;
  }
  if (key !== r.key) {
    r.key = key;
    r.at = now + REPEAT_DELAY_MS;
    fire(key);
    return;
  }
  if (repeating && now >= r.at) {
    r.at = now + REPEAT_RATE_MS;
    fire(key);
  }
}

function moveKey(key, run) {
  const [dx, dy] = key.split(',').map(Number);
  if (mode === '3d') {
    if (dy) keyAct(dy < 0 ? 119 : 115, run && dy < 0);
    if (dx) keyAct(dx < 0 ? 97 : 100);
    return;
  }
  const code = DIGIT[key];
  if (code) keyAct(code, run);
}

function pollPad(now) {
  const pad = pickPad();
  if (!pad || !game || dead) {
    padPrev = [];
    for (const name of Object.keys(repeats)) repeat(name, null, now, false, () => {});
    return;
  }
  const down = pad.buttons.map((b) => !!b?.pressed);
  const was = padPrev;
  padPrev = down;
  const fresh = (i) => down[i] && !was[i];
  const axis = (i) => pad.axes[i] ?? 0;
  // A press while auto mode plays hands the character back, and the press is carried out.

  // Direction: the d-pad, else the left stick snapped to eight ways.
  const dx = Number(down[15]) - Number(down[14]);
  const dy = Number(down[13]) - Number(down[12]);
  let move = null;
  if (dx || dy) move = [dx, dy];
  else if (Math.hypot(axis(0), axis(1)) > STICK_DEAD) {
    const sector = (Math.round(Math.atan2(axis(1), axis(0)) / (Math.PI / 4)) + 8) % 8;
    move = DIRS[sector];
  }
  const moveKeyNow = move ? move.join(',') : null;

  // X toggles the wheel from any screen where it can open, and is how it is closed with a pad.
  if (fresh(2)) {
    if (wheelOpen) closeWheel();
    else openWheel();
    return;
  }

  if (wheelOpen) {
    repeat('menu', moveKeyNow, now, true, (k) => {
      const [x, y] = k.split(',').map(Number);
      setWheelIndex(wheelIndex + ((y || x) > 0 ? 1 : -1));
    });
    if (fresh(0)) runWheel();
    if (fresh(1)) closeWheel();
    return;
  }

  if (screen === 'playing') {
    repeat('move', moveKeyNow, now, true, (k) => moveKey(k, down[7]));
    const turn = axis(2) > STICK_DEAD ? 'r' : axis(2) < -STICK_DEAD ? 'l' : down[5] ? 'r' : down[4] ? 'l' : null;
    repeat('turn', turn, now, true, (k) => {
      if (mode === '3d' || mode === 'board') turnBy(k === 'r' ? 1 : -1);
    });
    if (fresh(0)) keyAct(KEY.space);
    if (fresh(3)) keyAct(KEY.inventory);
    if (fresh(8)) keyAct(KEY.equipment);
    if (fresh(9)) keyAct(KEY.help);
    return;
  }

  // Other screens: a direction prompt is a compass, other lists move a highlight, and screens
  // without a list just take A to confirm and B to back out.
  if (choices.length && screen === 'direction') {
    repeat('menu', moveKeyNow, now, false, (k) => {
      const code = DIGIT[k];
      if (code) keyAct(code);
    });
  } else if (choices.length) {
    repeat('menu', moveKeyNow, now, true, (k) => {
      const [x, y] = k.split(',').map(Number);
      moveChoice((y || x) > 0 ? 1 : -1);
    });
  }
  if (fresh(0)) {
    if (choices.length) chooseIndex(choiceIndex);
    else keyAct(KEY.enter);
  }
  if (fresh(1)) keyAct(KEY.esc);
}

// The clock. Real time passes whole ticks of the game's own length, however fast frames come,
// and never while the page is hidden. Menus pause it: the game refuses a tick there, and the
// time that was owed is then dropped.
function loop(now) {
  const dt = clockAt ? now - clockAt : 0;
  clockAt = now;
  if (game && !dead && !document.hidden) {
    // In real time nothing acts while the 3D room is still loading, not even the hero (see clockHeld).
    const held = realtimeOn() && clockHeld();
    if (realtimeOn() && !held) {
      owed = Math.min(owed + dt, CLOCK_CAP_MS);
      const ms = Number(wasm.umoria_realtime_ms(game));
      let ticked = 0;
      while (owed >= ms && ticked < 4) {
        const flags = guard(() => wasm.umoria_realtime_tick(game)) || 0;
        if (!flags) {
          owed = 0;
          break;
        }
        owed -= ms;
        ticked += 1;
        handle(flags);
      }
      if (ticked) refresh();
    } else {
      owed = 0;
    }
    // Auto mode acts on its own pace in turn-based play, and as fast as the clock allows in real time.
    if (autoOn() && !held && (realtimeOn() || now - autoAt >= AUTO_MS)) {
      autoAt = now;
      const flags = guard(() => wasm.umoria_auto_tick(game)) || 0;
      handle(flags);
      if (flags) refresh();
    } else if (!autoOn()) {
      autoAt = now;
    }
    // A walk started by a tap goes one step at a time, and any input stops it.
    if (walkingOn() && !held && (realtimeOn() || now - walkAt >= WALK_MS)) {
      walkAt = now;
      const flags = guard(() => wasm.umoria_walk_tick(game)) || 0;
      handle(flags);
      // A step may also end the walk by opening a shop or a menu, which sets no redraw flag.
      refresh();
    }
  }
  pollPad(now);
  requestAnimationFrame(loop);
}

// A hidden tab resumes without owing the time it was away.
document.addEventListener('visibilitychange', () => {
  clockAt = 0;
  owed = 0;
  autoAt = 0;
});

// ------------------------------------------------------------------ start

async function file(name) {
  const response = await fetch(name, { cache: 'no-cache' });
  if (!response.ok) throw new Error(`${name}: ${response.status}`);
  return new Uint8Array(await response.arrayBuffer());
}

async function start() {
  const [code, terrain, entities, items] = await Promise.all(
    ['umoria.wasm', 'atlas_terrain.rgba', 'atlas_entities.rgba', 'atlas_items.rgba'].map(file));
  wasm = (await WebAssembly.instantiate(code, {})).instance.exports;
  wasm.__wasm_call_ctors?.();
  const art = [terrain, entities, items].map(give);
  const seed = crypto.getRandomValues(new Uint32Array(1))[0];
  game = wasm.umoria_new(seed, ...art.flat());
  for (const [ptr, len] of art) wasm.blood_free(ptr, len);
  if (!game) throw new Error('the game could not start');

  let saved = null;
  if (!DEV_ROOM) try { saved = localStorage.getItem(SAVE_KEY); } catch {}
  if (DEV_ROOM) document.title = 'UMoria-Blood (developer room, not saved)';
  if (saved) {
    const [ptr, len] = give(new TextEncoder().encode(saved));
    wasm.umoria_load(game, ptr, len);
    wasm.blood_free(ptr, len);
  }
  note.hidden = true;
  addKeyboardFocusGuard();
  refresh();
  redraw();
  requestAnimationFrame(loop);
}

start().catch((error) => {
  console.error(error);
  note.textContent = `Could not load the game: ${error.message}`;
});
