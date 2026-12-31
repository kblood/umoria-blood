// SPDX-License-Identifier: GPL-3.0-or-later
// Loads the game, draws its frames on the canvas and passes keys and clicks to it.
'use strict';

const canvas = document.getElementById('view');
const note = document.getElementById('note');
const ctx = canvas.getContext('2d');
const SAVE_KEY = 'umoria-blood.save';
const NAMED = {
  Enter: 256, Escape: 257, Backspace: 258, Tab: 259,
  ArrowUp: 260, ArrowDown: 261, ArrowLeft: 262, ArrowRight: 263,
  F1: 264, F2: 265, F3: 266, F4: 267, F5: 268,
};

let wasm = null;
let game = 0n;
let pending = false;
let dead = false;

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

function key(code, shift = false, ctrl = false) {
  handle(guard(() => wasm.umoria_key(game, code, shift, ctrl)) || 0);
}

addEventListener('keydown', (event) => {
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
  key(code, event.shiftKey, ctrl);
});

function click(event, button) {
  if (!game) return;
  const box = canvas.getBoundingClientRect();
  const x = Math.floor((event.clientX - box.left) * canvas.width / box.width);
  const y = Math.floor((event.clientY - box.top) * canvas.height / box.height);
  handle(guard(() => wasm.umoria_click(game, canvas.width, canvas.height, x, y, button)) || 0);
}

canvas.addEventListener('click', (event) => click(event, 1));
canvas.addEventListener('contextmenu', (event) => {
  event.preventDefault();
  click(event, 3);
});

for (const button of document.querySelectorAll('button[data-key]')) {
  button.addEventListener('click', () => {
    key(Number(button.dataset.key), false, button.dataset.ctrl === '1');
    button.blur();
  });
}
document.getElementById('new').addEventListener('click', () => {
  if (!confirm('Delete the saved game and start again?')) return;
  try { localStorage.removeItem(SAVE_KEY); } catch {}
  location.reload();
});

addEventListener('resize', redraw);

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
  redraw();
}

start().catch((error) => {
  console.error(error);
  note.textContent = `Could not load the game: ${error.message}`;
});
