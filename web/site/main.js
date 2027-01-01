// SPDX-License-Identifier: GPL-3.0-or-later
// Loads the game, draws its frames on the canvas and passes keys, clicks, buttons and gamepad
// input to it. The game decides what each input means; this file only names the inputs.
'use strict';

const canvas = document.getElementById('view');
const note = document.getElementById('note');
const bar = document.getElementById('actions');
const panel = document.getElementById('choices');
const wheel = document.getElementById('wheel');
const demoButton = document.getElementById('demo');
const ring = document.getElementById('ring');
const ctx = canvas.getContext('2d');
const SAVE_KEY = 'umoria-blood.save';
const NAMED = {
  Enter: 256, Escape: 257, Backspace: 258, Tab: 259,
  ArrowUp: 260, ArrowDown: 261, ArrowLeft: 262, ArrowRight: 263,
  F1: 264, F2: 265, F3: 266, F4: 267, F5: 268, F6: 269, F7: 270,
};
// The demo plays one action this often, whatever the frame rate.
const DEMO_MS = 250;
// Keys that are only held down, so they never stop the demo on their own.
const MODIFIER_KEYS = new Set(['Shift', 'Control', 'Alt', 'Meta', 'AltGraph', 'CapsLock']);
const KEY = { space: 32, enter: 256, esc: 257, inventory: 105, equipment: 99, help: 63, map: 109, save: 115, quit: 113 };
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
  direction: 'Direction', quit: 'Quit?',
};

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
let suppressClick = false;
let press = null;
let padPrev = [];
let demoAt = 0;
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

// Whether the demo is playing. Its game is on screen while it does, and the player's is kept.
function demoOn() {
  return !!game && !dead && !!wasm.umoria_demo_on(game);
}

// Any input stops a running demo, and is not acted on: this is how it stops.
function stopDemo() {
  act(() => wasm.umoria_demo_stop(game));
}

function button(label, onClick) {
  const b = document.createElement('button');
  b.type = 'button';
  b.textContent = label;
  b.addEventListener('click', () => {
    b.blur();
    if (demoOn()) {
      stopDemo();
      return;
    }
    onClick();
  });
  return b;
}

// Reads the game's screen and lists, then redraws the bar and the choice panel.
function refresh() {
  if (!game || dead) return;
  const state = Object.fromEntries(readText(wasm.umoria_state).split('\n').filter(Boolean).map((l) => l.split('\t')));
  screen = state.screen ?? '';
  mode = state.mode ?? '';
  document.body.dataset.screen = screen;
  document.body.dataset.mode = mode;
  context = screen === 'playing' ? items(readText(wasm.umoria_context)) : [];
  choices = items(readText(wasm.umoria_choices));
  if (screen !== screenKey) {
    screenKey = screen;
    // Quit defaults to No, and a direction prompt to waiting, so a stray A does not quit or move.
    const preferred = screen === 'quit' ? 110 : 53;
    choiceIndex = Math.max(0, choices.findIndex((c) => c.id === preferred));
  }
  if (choiceIndex >= choices.length) choiceIndex = 0;
  if (wheelOpen && screen !== 'playing') closeWheel();
  demoButton.textContent = demoOn() ? 'Stop demo' : 'Demo';
  renderBar();
  renderPanel();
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
  buttons.push(
    button('Inventory', () => keyAct(KEY.inventory)),
    button('Equipment', () => keyAct(KEY.equipment)),
    button('Actions', () => openWheel()),
    button('Help', () => keyAct(KEY.help)),
  );
  bar.replaceChildren(...buttons);
}

function renderPanel() {
  panel.hidden = choices.length === 0;
  if (panel.hidden) {
    panel.replaceChildren();
    return;
  }
  const heading = document.createElement('h2');
  heading.textContent = SCREEN_NAMES[screen] ?? screen;
  const buttons = choices.map((c, i) => {
    const b = button(c.label, () => keyAct(c.id));
    b.classList.toggle('on', i === choiceIndex);
    return b;
  });
  panel.replaceChildren(heading, ...buttons);
  panel.children[choiceIndex + 1]?.scrollIntoView({ block: 'nearest' });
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
    ['Demo mode', () => act(() => wasm.umoria_demo_toggle(game))],
  ];
  return entries.concat(fixed.map(([label, run]) => ({ label, run })));
}

function clampTo(value, lo, hi) {
  return lo > hi ? (lo + hi) / 2 : Math.min(Math.max(value, lo), hi);
}

// Opens the wheel centred on (x, y), or on the view when no point is given. Playing only.
function openWheel(x, y) {
  if (demoOn()) {
    stopDemo();
    return;
  }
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
  if (demoOn() && event.key !== 'F6' && !MODIFIER_KEYS.has(event.key)) {
    event.preventDefault();
    stopDemo();
    return;
  }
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

for (const b of document.querySelectorAll('button[data-key]')) {
  b.addEventListener('click', () => {
    b.blur();
    if (demoOn()) {
      stopDemo();
      return;
    }
    keyAct(Number(b.dataset.key), false, b.dataset.ctrl === '1');
  });
}
demoButton.addEventListener('click', () => {
  demoButton.blur();
  if (demoOn()) stopDemo();
  else act(() => wasm.umoria_demo_toggle(game));
});
document.getElementById('new').addEventListener('click', () => {
  if (demoOn()) {
    stopDemo();
    return;
  }
  if (!confirm('Delete the saved game and start again?')) return;
  try { localStorage.removeItem(SAVE_KEY); } catch {}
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
  if (demoOn()) {
    stopDemo();
    suppressClick = true;
    return;
  }
  if (!game || event.button !== 0) return;
  press = { id: event.pointerId, x: event.clientX, y: event.clientY, last: event.clientX, accum: 0, timer: 0 };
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

addEventListener('resize', redraw);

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
  if (demoOn()) {
    if (down.some((v, i) => v && !was[i]) || Math.hypot(axis(0), axis(1)) > STICK_DEAD) stopDemo();
    return;
  }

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
    if (choices.length) keyAct(choices[choiceIndex].id);
    else keyAct(KEY.enter);
  }
  if (fresh(1)) keyAct(KEY.esc);
}

function loop(now) {
  if (demoOn()) {
    if (now - demoAt >= DEMO_MS) {
      demoAt = now;
      act(() => wasm.umoria_demo_tick(game));
    }
  } else {
    demoAt = now;
  }
  pollPad(now);
  requestAnimationFrame(loop);
}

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
  try { saved = localStorage.getItem(SAVE_KEY); } catch {}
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
