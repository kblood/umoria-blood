// SPDX-License-Identifier: GPL-3.0-or-later
// The 3D room: draws the game's map, items and creatures with three.js. It makes no rules. Every
// fact comes from the game's snapshot (`umoria_room`) and its events; taps go back to the game.
// This file and three.js load the first time the room is shown (see `main.js`).
import {
  AnimationMixer, BoxGeometry, BufferAttribute, BufferGeometry, Box3, Color, ConeGeometry,
  CylinderGeometry, CanvasTexture, DirectionalLight, DoubleSide, Group, HemisphereLight, LoopOnce,
  Mesh, MeshLambertMaterial, PerspectiveCamera, Plane, PointLight, Raycaster, RingGeometry, Scene,
  SRGBColorSpace, Sprite, SpriteMaterial, Vector2, Vector3, WebGLRenderer, GLTFLoader, SkeletonUtils,
} from './three.js';

// One tile is one unit. Walls are this tall.
const WALL_H = 1.25;
// Remembered tiles and creatures out of the light are drawn at this brightness.
const DIM = 0.42;
// The model's height in tiles, by kind. Each GLB is scaled to it, whatever its own size.
const HEIGHT = { skeleton: 1.75, kobold: 1.15, hero: 1.8 };
// Each kind's clip when its model has none of its own, in seconds.
const CLIP_FALLBACK_S = { attack: 1.33, hit: 0.5, death: 1.5 };
// Creature names that use a model. Everything else is a placeholder.
const MODEL_OF = (name) => {
  if (/^Skeleton /.test(name)) return 'skeleton';
  if (/^(Large )?[Kk]obold$/.test(name)) return 'kobold';
  return null;
};
const CLAMP_ELEVATION = [0.3, 1.45];
const CLAMP_DISTANCE = [4, 20];
// Taps shorter than this, in time and in pixels, are taps. Longer or moved pointers turn the view.
const TAP_MS = 450;
const TAP_PX = 7;
const SLIDE_MAX_MS = 520;
const SLIDE_TURN_MS = 190;

const COLOR = {
  floor: 0x7a7060, rubble: 0x8c7c62, wall: 0x8e877b, wallTop: 0xa59e91, mineral: 0xa4835a,
  up: 0xeae4d0, down: 0x9aa6d8, open: 0xa9743f, door: 0xc2853f, store: 0x3fa39a, gold: 0xf2c94c,
  other: 0xc3a6ff, hero: 0x4fc3f7, heroRing: 0x8ee6ff, foe: 0xe0594f, foeRing: 0xff6b5e,
};

const TVAL_HUE = (tval) => (tval * 67) % 360;

function hueColor(hue, light) {
  return new Color().setHSL(hue / 360, 0.55, light);
}

// What the view keeps about a creature or the hero: where it stands, where it is going, what clip it
// plays and for how long, and whether it is still loading its model.
function newActor(uid, kind, name, root) {
  return { uid, kind, name, root, cell: null, body: null, mixer: null, actions: {}, current: null,
    clipSeconds: {}, from: null, to: null, slide: 0, slideMs: SLIDE_TURN_MS, sliding: false,
    want: 0, attackS: 0, hitS: 0, flash: 0, dying: 0, downed: false, loading: false, bob: Math.random() * 6 };
}

// The blue ring on the floor under the hero, which stays when the model replaces the placeholder.
function groundRing(color) {
  const flat = new Mesh(new RingGeometry(0.32, 0.42, 24), new MeshLambertMaterial({ color, side: DoubleSide }));
  flat.rotation.x = -Math.PI / 2;
  flat.position.y = 0.02;
  return flat;
}

// What an actor is doing, for the page's checks.
function describe(a) {
  const clip = a.current ? [...Object.entries(a.actions)].find(([, act]) => act === a.current)?.[0] : null;
  return { uid: a.uid, name: a.name, kind: a.kind, cell: a.cell, action: clip ?? null,
    sliding: !!a.sliding, attacking: a.attackS > 0, hit: a.hitS > 0, downed: !!a.downed, dying: !!a.dying,
    model: !!a.mixer, facing: a.root.rotation.y };
}

// The clip's length in seconds, from the model, or the fallback for its name.
function clipSeconds(actor, name) {
  return actor.clipSeconds[name] ?? CLIP_FALLBACK_S[name] ?? 0.5;
}

// The name of the clip an actor plays now, from what it is doing: dying, attacking, hit, walking or idle.
function pickAction(actor) {
  if (actor.downed) return 'death';
  if (actor.attackS > 0) return 'attack';
  if (actor.hitS > 0) return 'hit';
  return actor.sliding ? 'walk' : 'idle';
}

// Reads the snapshot: lines with tabs, as `room_snapshot` in core/room.blood writes them.
export function parseSnapshot(text) {
  const out = { seq: 0, realtime: false, tickMs: 200, h: 0, w: 0, hero: null, rows: [], lit: [],
    items: [], monsters: [], events: [] };
  for (const line of text.split('\n')) {
    if (!line) continue;
    const f = line.split('\t');
    switch (f[0]) {
      case 'mode': out.realtime = f[1] === 'realtime'; out.tickMs = Number(f[2]); break;
      case 'seq': out.seq = Number(f[1]); break;
      case 'size': out.h = Number(f[1]); out.w = Number(f[2]); break;
      case 'hero': out.hero = { y: Number(f[1]), x: Number(f[2]), hp: Number(f[3]), maxhp: Number(f[4]) }; break;
      case 'r': out.rows[Number(f[1])] = f[2]; break;
      case 'l': out.lit[Number(f[1])] = f[2]; break;
      case 'i': out.items.push({ y: Number(f[1]), x: Number(f[2]), kind: f[3], tval: Number(f[4]) }); break;
      case 'm': out.monsters.push({ uid: Number(f[1]), y: Number(f[2]), x: Number(f[3]), name: f[5] }); break;
      case 'e': out.events.push({ seq: Number(f[1]), kind: f[2], uid: Number(f[3]),
        fy: Number(f[4]), fx: Number(f[5]), ty: Number(f[6]), tx: Number(f[7]) }); break;
    }
  }
  return out;
}

// A label above a creature, drawn into a canvas texture. Long names are made smaller to fit.
function labelSprite(text, color) {
  const canvas = document.createElement('canvas');
  canvas.width = 512;
  canvas.height = 64;
  const g = canvas.getContext('2d');
  let size = 32;
  g.font = `bold ${size}px system-ui, sans-serif`;
  while (size > 16 && g.measureText(text).width > 480) {
    size -= 2;
    g.font = `bold ${size}px system-ui, sans-serif`;
  }
  g.fillStyle = 'rgba(11,11,14,0.72)';
  g.fillRect(0, 8, 512, 48);
  g.fillStyle = color;
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText(text, 256, 33);
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  const sprite = new Sprite(new SpriteMaterial({ map: texture, depthTest: false, transparent: true }));
  sprite.scale.set(1.3, 0.1625, 1);
  sprite.renderOrder = 10;
  return sprite;
}

export async function createRoom(canvas, host) {
  const renderer = new WebGLRenderer({ canvas, antialias: true, powerPreference: 'low-power' });
  renderer.setClearColor(0x0b0b0e, 1);
  const scene = new Scene();
  const camera = new PerspectiveCamera(42, 1, 0.1, 300);
  scene.add(new HemisphereLight(0xcad6ff, 0x3b3124, 1.15));
  const sun = new DirectionalLight(0xfff1dc, 1.5);
  sun.position.set(-6, 14, 9);
  scene.add(sun);
  // A torch that follows the hero.
  const torch = new PointLight(0xffc27a, 6, 11, 1.5);
  scene.add(torch);

  const world = new Group();
  scene.add(world);
  let mapMesh = null;
  let itemGroup = new Group();
  world.add(itemGroup);
  const actors = new Map();
  const models = new Map();
  // The hero is an actor, like the creatures. Its placeholder stands until its model has loaded.
  const heroRoot = new Group();
  const hero = newActor(0, 'hero', 'You', heroRoot);
  hero.body = placeholderBody(COLOR.hero, COLOR.heroRing, true);
  heroRoot.userData.actor = hero;
  heroRoot.add(hero.body);
  heroRoot.add(labelAt(labelSprite('You', '#8ee6ff'), HEIGHT.hero + 0.35));
  world.add(heroRoot);
  hero.loading = true;
  loadModel('hero')
    .then((gltf) => attachModel(hero, gltf))
    .catch((error) => console.error('3D room: hero model', error))
    .finally(() => { hero.loading = false; });
  let mapKey = '';
  let mapSize = { h: 0, w: 0 };
  let cells = null;
  let lastSeq = 0;
  let lastText = '';
  let shown = false;
  let sized = { w: 0, h: 0 };
  let raf = 0;
  let last = 0;
  let orbit = { azimuth: 0.7, elevation: 0.82, distance: 7.5 };
  const focus = new Vector3();
  const frames = [];
  // The time spent drawing each frame, as opposed to the gap between frames.
  const work = [];
  const raycaster = new Raycaster();
  const ground = new Plane(new Vector3(0, 1, 0), 0);
  const pointers = new Map();
  let drag = null;

  function labelAt(sprite, y) {
    sprite.position.y = y;
    return sprite;
  }

  // A simple stand-in for a creature: a cylinder with a ring under it.
  function placeholderBody(color, ring, nose) {
    const group = new Group();
    const body = new Mesh(new CylinderGeometry(0.26, 0.3, 1.0, 12),
      new MeshLambertMaterial({ color }));
    body.position.y = 0.6;
    group.add(body);
    const top = new Mesh(new CylinderGeometry(0.2, 0.2, 0.3, 12), new MeshLambertMaterial({ color }));
    top.position.y = 1.35;
    group.add(top);
    const flat = new Mesh(new RingGeometry(0.32, 0.42, 24), new MeshLambertMaterial({ color: ring, side: DoubleSide }));
    flat.rotation.x = -Math.PI / 2;
    flat.position.y = 0.02;
    group.add(flat);
    if (nose) {
      const cone = new Mesh(new ConeGeometry(0.11, 0.3, 10), new MeshLambertMaterial({ color: 0xffffff }));
      cone.rotation.x = Math.PI / 2;
      cone.position.set(0, 0.9, 0.38);
      group.add(cone);
    }
    return group;
  }

  // Creatures are drawn facing +Z in their own space; `root.rotation.y` turns them to their way.
  function makeActor(uid, cell, name) {
    const kind = MODEL_OF(name);
    const root = new Group();
    const actor = newActor(uid, kind, name, root);
    actor.cell = { ...cell };
    root.userData.actor = actor;
    root.position.set(cell.x + 0.5, 0, cell.y + 0.5);
    // Each kind of creature gets its own colour for its stand-in, from its name.
    let hash = 0;
    for (const ch of name) hash = (hash * 31 + ch.charCodeAt(0)) % 997;
    const hue = hash % 360;
    // The placeholder stands in until the model has loaded.
    actor.body = placeholderBody(hueColor(hue, 0.58).getHex(), COLOR.foeRing, false);
    root.add(actor.body);
    if (kind) {
      actor.loading = true;
      loadModel(kind).then((gltf) => {
        if (!actors.has(uid) || actor.kind !== kind) return;
        attachModel(actor, gltf);
      }).catch((error) => {
        console.error(`3D room: ${kind} model`, error);
      }).finally(() => { actor.loading = false; });
    }
    root.add(labelAt(labelSprite(name, '#ffd0c8'), kind ? HEIGHT[kind] + 0.35 : 1.75));
    world.add(root);
    return actor;
  }

  // Puts a loaded model in place of the actor's stand-in, scaled to its height in tiles. The hero
  // keeps a blue ring on the floor under the model.
  function attachModel(actor, gltf) {
    const model = SkeletonUtils.clone(gltf.scene);
    model.updateMatrixWorld(true);
    const box = new Box3().setFromObject(model);
    const s = HEIGHT[actor.kind] / Math.max(box.max.y - box.min.y, 1e-6);
    model.scale.setScalar(s);
    model.position.y = -box.min.y * s;
    model.traverse((o) => {
      if (o.isMesh) o.material = Array.isArray(o.material) ? o.material.map((m) => m.clone()) : o.material.clone();
    });
    actor.root.remove(actor.body);
    if (actor.kind === 'hero') actor.root.add(groundRing(COLOR.heroRing));
    actor.body = model;
    actor.root.add(model);
    actor.mixer = new AnimationMixer(model);
    for (const clip of gltf.animations) actor.actions[clip.name] = actor.mixer.clipAction(clip, model);
    actor.clipSeconds = Object.fromEntries(gltf.animations.map((c) => [c.name, c.duration]));
    playAction(actor, 'idle', false);
  }

  function loadModel(kind) {
    if (!models.has(kind)) {
      models.set(kind, new GLTFLoader().loadAsync(`./room/models/${kind}.glb`));
    }
    return models.get(kind);
  }

  // Attack, hit and death play once and hold their last pose.
  function playAction(actor, name, restart) {
    const action = actor.actions[name];
    if (!action) return;
    if (actor.current === action && !restart) return;
    const prev = actor.current;
    action.reset();
    if (name === 'attack' || name === 'hit' || name === 'death') {
      action.setLoop(LoopOnce, 1);
      action.clampWhenFinished = true;
    }
    action.fadeIn(0.12).play();
    if (prev && prev !== action) prev.fadeOut(0.12);
    actor.current = action;
  }

  // The map: floor, walls and mineral veins as shaded boxes, one mesh for the whole level.
  function buildMap(snap) {
    const h = snap.h;
    const w = snap.w;
    const pos = [];
    const nor = [];
    const col = [];
    const open = (y, x) => {
      if (y < 0 || x < 0 || y >= h || x >= w) return false;
      const c = (snap.rows[y] ?? ' ')[x] ?? ' ';
      return c === '.' || c === ':';
    };
    const quad = (a, b, c, d, n, color) => {
      for (const p of [a, b, c, a, c, d]) {
        pos.push(p[0], p[1], p[2]);
        nor.push(n[0], n[1], n[2]);
        col.push(color.r, color.g, color.b);
      }
    };
    const tint = (hex, lit) => new Color(hex).multiplyScalar(lit ? 1 : DIM);
    for (let y = 0; y < h; y++) {
      const row = snap.rows[y] ?? '';
      const litRow = snap.lit[y] ?? '';
      for (let x = 0; x < w; x++) {
        const c = row[x] ?? ' ';
        if (c === ' ') continue;
        const lit = litRow[x] === '1';
        if (c === '.' || c === ':') {
          quad([x, 0, y], [x, 0, y + 1], [x + 1, 0, y + 1], [x + 1, 0, y], [0, 1, 0],
            tint(c === ':' ? COLOR.rubble : COLOR.floor, lit));
          continue;
        }
        // Wall, or a mineral vein: its top and the faces that look onto open floor.
        const wall = tint(c === '%' ? COLOR.mineral : COLOR.wall, lit);
        const top = tint(COLOR.wallTop, lit);
        if (!(open(y, x + 1) || open(y, x - 1) || open(y + 1, x) || open(y - 1, x))) continue;
        quad([x, WALL_H, y], [x, WALL_H, y + 1], [x + 1, WALL_H, y + 1], [x + 1, WALL_H, y], [0, 1, 0], top);
        if (open(y, x + 1)) quad([x + 1, 0, y], [x + 1, 0, y + 1], [x + 1, WALL_H, y + 1], [x + 1, WALL_H, y], [1, 0, 0], wall);
        if (open(y, x - 1)) quad([x, 0, y], [x, WALL_H, y], [x, WALL_H, y + 1], [x, 0, y + 1], [-1, 0, 0], wall);
        if (open(y + 1, x)) quad([x, 0, y + 1], [x + 1, 0, y + 1], [x + 1, WALL_H, y + 1], [x, WALL_H, y + 1], [0, 0, 1], wall);
        if (open(y - 1, x)) quad([x, 0, y], [x, WALL_H, y], [x + 1, WALL_H, y], [x + 1, 0, y], [0, 0, -1], wall);
      }
    }
    const geometry = new BufferGeometry();
    geometry.setAttribute('position', new BufferAttribute(new Float32Array(pos), 3));
    geometry.setAttribute('normal', new BufferAttribute(new Float32Array(nor), 3));
    geometry.setAttribute('color', new BufferAttribute(new Float32Array(col), 3));
    const material = new MeshLambertMaterial({ vertexColors: true, side: DoubleSide });
    if (mapMesh) {
      world.remove(mapMesh);
      mapMesh.geometry.dispose();
      mapMesh.material.dispose();
    }
    mapMesh = new Mesh(geometry, material);
    world.add(mapMesh);
  }

  // Stairs, doors, gold and other floor items: small shapes, dimmed when remembered.
  function buildItems(snap) {
    world.remove(itemGroup);
    itemGroup = new Group();
    for (const it of snap.items) {
      const litRow = snap.lit[it.y] ?? '';
      const lit = litRow[it.x] === '1';
      const shade = lit ? 1 : DIM;
      const mat = (hex) => new MeshLambertMaterial({ color: new Color(hex).multiplyScalar(shade) });
      const g = new Group();
      g.position.set(it.x + 0.5, 0, it.y + 0.5);
      if (it.kind === 'up' || it.kind === 'down') {
        const base = it.kind === 'up' ? COLOR.up : COLOR.down;
        for (let k = 0; k < 3; k++) {
          const s = 0.9 - k * 0.24;
          const step = new Mesh(new BoxGeometry(s, 0.18, s), mat(base));
          step.position.y = 0.09 + k * 0.18;
          g.add(step);
        }
      } else if (it.kind === 'open') {
        const plate = new Mesh(new BoxGeometry(0.8, 0.05, 0.8), mat(COLOR.open));
        plate.position.y = 0.025;
        g.add(plate);
      } else if (it.kind === 'door') {
        const slab = new Mesh(new BoxGeometry(0.7, 0.95, 0.16), mat(COLOR.door));
        slab.position.y = 0.475;
        g.add(slab);
      } else if (it.kind === 'store') {
        const shop = new Mesh(new BoxGeometry(0.8, 0.9, 0.8), mat(COLOR.store));
        shop.position.y = 0.45;
        g.add(shop);
        const roof = new Mesh(new ConeGeometry(0.62, 0.5, 4), mat(0xd0564a));
        roof.rotation.y = Math.PI / 4;
        roof.position.y = 1.15;
        g.add(roof);
      } else if (it.kind === 'gold') {
        const coin = new Mesh(new CylinderGeometry(0.22, 0.22, 0.06, 14), mat(COLOR.gold));
        coin.position.y = 0.08;
        g.add(coin);
      } else {
        const box = new Mesh(new BoxGeometry(0.34, 0.34, 0.34), mat(hueColor(TVAL_HUE(it.tval), 0.6).getHex()));
        box.position.y = 0.17;
        g.add(box);
      }
      itemGroup.add(g);
    }
    world.add(itemGroup);
  }

  // Draws what the snapshot says: the map when it changed, the hero, the creatures, and the
  // events (moves turn a creature and set it sliding, attacks swing, hits flash, deaths fall).
  function apply(snap) {
    if (snap.h === 0) return;
    if (snap.seq < lastSeq) {
      // A new game: its events start again, and the old creatures are gone.
      for (const a of actors.values()) world.remove(a.root);
      actors.clear();
      lastSeq = 0;
      Object.assign(hero, { cell: null, sliding: false, downed: false, attackS: 0, hitS: 0, flash: 0 });
    }
    const key = snap.rows.join('\n') + '\n' + snap.lit.join('\n');
    if (key !== mapKey || snap.h !== mapSize.h || snap.w !== mapSize.w) {
      mapKey = key;
      mapSize = { h: snap.h, w: snap.w };
      buildMap(snap);
    }
    buildItems(snap);
    const here = new Set(snap.monsters.map((m) => m.uid));
    const died = new Set(snap.events.filter((e) => e.kind === 'die').map((e) => e.uid));
    for (const [uid, a] of actors) {
      if (a.dying) continue;
      if (here.has(uid)) continue;
      if (died.has(uid)) {
        a.dying = 1e-9;
        a.attackS = 0;
      } else {
        world.remove(a.root);
        actors.delete(uid);
      }
    }
    for (const m of snap.monsters) {
      let a = actors.get(m.uid);
      if (!a) {
        a = makeActor(m.uid, { y: m.y, x: m.x }, m.name);
        actors.set(m.uid, a);
        continue;
      }
      if (a.cell.y !== m.y || a.cell.x !== m.x) {
        a.cell = { y: m.y, x: m.x };
        a.from = { x: a.root.position.x, z: a.root.position.z };
        a.to = { x: m.x + 0.5, z: m.y + 0.5 };
        a.slide = 0;
        a.slideMs = snap.realtime ? Math.min(SLIDE_MAX_MS, snap.tickMs * 0.85) : SLIDE_TURN_MS;
        a.sliding = true;
      }
    }
    if (snap.hero) {
      const h = snap.hero;
      if (!hero.cell) {
        heroRoot.position.set(h.x + 0.5, 0, h.y + 0.5);
        hero.cell = { y: h.y, x: h.x };
      } else if (hero.cell.y !== h.y || hero.cell.x !== h.x) {
        // The hero slides to the new square and turns to face the way it went.
        hero.from = { x: heroRoot.position.x, z: heroRoot.position.z };
        hero.to = { x: h.x + 0.5, z: h.y + 0.5 };
        hero.slide = 0;
        hero.sliding = true;
        hero.slideMs = snap.realtime ? Math.min(SLIDE_MAX_MS, snap.tickMs * 0.85) : SLIDE_TURN_MS;
        turnTo(hero, h.x - hero.cell.x, h.y - hero.cell.y);
        hero.cell = { y: h.y, x: h.x };
      }
      hero.downed = h.hp <= 0;
    }
    // Events. The hero's own attacks and the blows it takes have uid 0, as the game records them.
    for (const e of snap.events) {
      if (e.seq <= lastSeq) continue;
      const a = e.uid === 0 ? hero : actors.get(e.uid);
      if (e.kind === 'move' && a) {
        turnTo(a, e.tx - e.fx, e.ty - e.fy);
      } else if (e.kind === 'attack' && a) {
        // A swing, hit or miss. The attacker turns to the square it strikes.
        turnTo(a, e.tx - e.fx, e.ty - e.fy);
        a.attackS = clipSeconds(a, 'attack');
        playAction(a, 'attack', true);
      } else if (e.kind === 'hit' && a) {
        a.flash = 0.25;
        if (a === hero) {
          // A flinch, unless the hero is mid-swing: the swing plays on.
          hero.hitS = clipSeconds(hero, 'hit');
          if (hero.attackS <= 0) playAction(hero, 'hit', true);
        }
      } else if (e.kind === 'die' && a) {
        a.dying = 1e-9;
        a.attackS = 0;
      }
    }
    lastSeq = snap.seq;
  }

  function turnTo(actor, dx, dz) {
    if (dx === 0 && dz === 0) return;
    actor.want = Math.atan2(dx, dz);
  }

  function stepFrame(now) {
    if (canvas.clientWidth !== sized.w || canvas.clientHeight !== sized.h) resize();
    const dt = last ? Math.min(0.1, (now - last) / 1000) : 0;
    if (last) frames.push(now - last);
    if (frames.length > 240) frames.splice(0, frames.length - 240);
    last = now;
    // The hero, then the creatures: slide, turn, animate, flash and fall.
    stepActor(hero, dt, now);
    for (const a of [...actors.values()]) stepActor(a, dt, now);
    // The hero is followed by the camera and the torch.
    const hx = heroRoot.position.x;
    const hz = heroRoot.position.z;
    torch.position.set(hx, 2.4, hz);
    focus.x += (hx - focus.x) * Math.min(1, dt * 7);
    focus.z += (hz - focus.z) * Math.min(1, dt * 7);
    focus.y = 0.9;
    placeCamera();
    renderer.render(scene, camera);
  }

  // One frame for one actor. A hero that is down holds its death pose, and a creature that has died
  // falls over and sinks, then is removed.
  function stepActor(a, dt, now) {
    if (a.sliding) {
      a.slide += dt * 1000;
      const t = Math.min(1, a.slide / a.slideMs);
      a.root.position.x = a.from.x + (a.to.x - a.from.x) * t;
      a.root.position.z = a.from.z + (a.to.z - a.from.z) * t;
      if (t >= 1) a.sliding = false;
    }
    a.root.rotation.y = lerpAngle(a.root.rotation.y, a.want, Math.min(1, dt * 12));
    if (a.attackS > 0) a.attackS -= dt;
    if (a.hitS > 0) a.hitS -= dt;
    if (a.mixer) {
      a.mixer.update(dt);
      playAction(a, pickAction(a), false);
    } else if (a.body) {
      a.body.position.y = Math.abs(Math.sin(now / 260 + a.bob)) * 0.04 * (a.sliding ? 1 : 0);
    }
    if (a.flash > 0) {
      // The hero's flash is softer, so that the hero stays readable when it is struck.
      a.flash -= dt;
      setEmissive(a.body ?? a.root, a.flash > 0 ? (a === hero ? 0.45 : 0.9) : 0);
    }
    if (a.dying) {
      a.dying += dt;
      const f = Math.min(1, a.dying / 0.6);
      a.root.rotation.x = -f * Math.PI / 2;
      a.root.position.y = -Math.max(0, a.dying - 0.9) * 0.6;
      if (a.dying > 1.6) {
        world.remove(a.root);
        actors.delete(a.uid);
      }
    }
  }

  function setEmissive(root, amount) {
    root.traverse((o) => {
      if (o.isMesh && o.material && o.material.emissive) {
        o.material.emissive.setRGB(amount, amount * 0.25, amount * 0.15);
      }
    });
  }

  function lerpAngle(a, b, t) {
    let d = (b - a) % (Math.PI * 2);
    if (d > Math.PI) d -= Math.PI * 2;
    if (d < -Math.PI) d += Math.PI * 2;
    return a + d * t;
  }

  function placeCamera() {
    const { azimuth, elevation } = orbit;
    // A narrow window (a phone held upright) shows less of each side, so the camera backs off.
    const distance = orbit.distance * Math.max(1, 0.9 / camera.aspect);
    const r = Math.cos(elevation) * distance;
    camera.position.set(focus.x + Math.sin(azimuth) * r, focus.y + Math.sin(elevation) * distance, focus.z + Math.cos(azimuth) * r);
    camera.lookAt(focus);
  }

  function resize() {
    const w = Math.max(1, canvas.clientWidth);
    const h = Math.max(1, canvas.clientHeight);
    sized = { w: canvas.clientWidth, h: canvas.clientHeight };
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }

  function loop(now) {
    if (!shown) { raf = 0; return; }
    const t0 = performance.now();
    stepFrame(now);
    work.push(performance.now() - t0);
    if (work.length > 240) work.splice(0, work.length - 240);
    raf = requestAnimationFrame(loop);
  }

  function setShown(on) {
    if (on === shown) return;
    shown = on;
    if (on) {
      resize();
      last = 0;
      if (!raf) raf = requestAnimationFrame(loop);
    }
  }

  // The tile under a point on the canvas, and the creature there, if any. Walls count as the
  // wall's own square, not the floor behind them.
  function pick(clientX, clientY) {
    const box = canvas.getBoundingClientRect();
    const ndc = new Vector2(((clientX - box.left) / box.width) * 2 - 1, -((clientY - box.top) / box.height) * 2 + 1);
    raycaster.setFromCamera(ndc, camera);
    const roots = [...actors.values()].filter((a) => !a.dying).map((a) => a.root);
    const targets = [...roots, heroRoot, mapMesh, itemGroup].filter(Boolean);
    const hit = raycaster.intersectObjects(targets, true)[0];
    if (hit) {
      let o = hit.object;
      while (o && !o.userData.actor) o = o.parent;
      if (o && o.userData.actor) return { y: o.userData.actor.cell.y, x: o.userData.actor.cell.x };
      if (hit.object === mapMesh || inGroup(hit.object, itemGroup)) {
        const n = hit.face ? hit.face.normal : new Vector3(0, 1, 0);
        const p = hit.point.clone().addScaledVector(n, -0.02);
        return { y: Math.floor(p.z), x: Math.floor(p.x) };
      }
    }
    const at = new Vector3();
    if (!raycaster.ray.intersectPlane(ground, at)) return null;
    return { y: Math.floor(at.z), x: Math.floor(at.x) };
  }

  function inGroup(object, group) {
    for (let o = object; o; o = o.parent) if (o === group) return true;
    return false;
  }

  function inside(cell) {
    return cell && cell.y >= 0 && cell.x >= 0 && cell.y < mapSize.h && cell.x < mapSize.w;
  }

  function onDown(event) {
    canvas.setPointerCapture?.(event.pointerId);
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY, button: event.button, t: performance.now() });
    if (pointers.size === 1) {
      drag = { moved: 0, t: performance.now(), button: event.button, x: event.clientX, y: event.clientY, pinch: 0 };
    } else if (pointers.size === 2) {
      drag.pinch = pinchDistance();
      drag.moved = Infinity;
    }
  }

  function pinchDistance() {
    const [a, b] = [...pointers.values()];
    return a && b ? Math.hypot(a.x - b.x, a.y - b.y) : 0;
  }

  function onMove(event) {
    const p = pointers.get(event.pointerId);
    if (!p) return;
    const dx = event.clientX - p.x;
    const dy = event.clientY - p.y;
    p.x = event.clientX;
    p.y = event.clientY;
    if (pointers.size >= 2) {
      const d = pinchDistance();
      if (drag.pinch > 0) zoomBy(drag.pinch / d);
      drag.pinch = d;
      return;
    }
    if (!drag) return;
    drag.moved = Math.max(drag.moved, Math.hypot(event.clientX - drag.x, event.clientY - drag.y));
    if (drag.moved > TAP_PX) {
      orbit.azimuth -= dx * 0.008;
      orbit.elevation = clamp(orbit.elevation + dy * 0.006, CLAMP_ELEVATION[0], CLAMP_ELEVATION[1]);
    }
  }

  function onUp(event) {
    const p = pointers.get(event.pointerId);
    pointers.delete(event.pointerId);
    if (!p || !drag || pointers.size > 0) {
      if (pointers.size === 0) drag = null;
      return;
    }
    const quick = performance.now() - drag.t < TAP_MS && drag.moved <= TAP_PX;
    const button = drag.button;
    drag = null;
    if (!quick) return;
    const cell = pick(event.clientX, event.clientY);
    if (!inside(cell)) return;
    // The primary button walks or attacks, the secondary looks, as on the 2D map.
    host.tap(cell.y, cell.x, button === 2 ? 3 : 1);
  }

  function zoomBy(factor) {
    orbit.distance = clamp(orbit.distance * factor, CLAMP_DISTANCE[0], CLAMP_DISTANCE[1]);
  }

  function clamp(v, lo, hi) {
    return Math.min(hi, Math.max(lo, v));
  }

  canvas.addEventListener('pointerdown', onDown);
  canvas.addEventListener('pointermove', onMove);
  canvas.addEventListener('pointerup', onUp);
  canvas.addEventListener('pointercancel', (event) => { pointers.delete(event.pointerId); drag = null; });
  canvas.addEventListener('contextmenu', (event) => event.preventDefault());
  canvas.addEventListener('wheel', (event) => {
    event.preventDefault();
    zoomBy(Math.exp(event.deltaY * 0.001));
  }, { passive: false });
  addEventListener('resize', () => { if (shown) resize(); });

  return {
    // Applies a snapshot from `umoria_room`. Text it has already seen is ignored.
    update(text) {
      if (!text || text === lastText) return;
      lastText = text;
      apply(parseSnapshot(text));
    },
    seq: () => lastSeq,
    setShown,
    // Turns the camera by `steps` quarter turns (negative: the other way).
    rotate(steps) {
      orbit.azimuth += steps * Math.PI / 4;
    },
    // Zooms in for negative `steps`, out for positive.
    zoom(steps) {
      zoomBy(steps > 0 ? 1.15 : 1 / 1.15);
    },
    // Screen position, in client pixels, of the middle of a square, for the page's checks.
    project(y, x) {
      const v = new Vector3(x + 0.5, 0.5, y + 0.5).project(camera);
      const box = canvas.getBoundingClientRect();
      return { x: box.left + (v.x + 1) / 2 * box.width, y: box.top + (1 - v.y) / 2 * box.height };
    },
    // What each creature in the room is doing, for the page's checks.
    debug() {
      return [...actors.values()].map(describe);
    },
    // The hero, for the page's checks: its model, the clip it plays and what it is doing.
    hero() {
      return describe(hero);
    },
    // True once the hero's model and the models of the creatures in view have loaded, or failed. The
    // page holds the clock until then, so no creature acts while its model is still loading.
    ready() {
      return !hero.loading && ![...actors.values()].some((a) => a.loading && !a.dying);
    },
    // Frame times over the last frames, in milliseconds, for the page's checks.
    stats() {
      const sorted = [...frames].sort((a, b) => a - b);
      const mean = sorted.reduce((s, v) => s + v, 0) / Math.max(1, sorted.length);
      const p95 = sorted[Math.floor(sorted.length * 0.95)] ?? 0;
      const drawn = [...work].sort((a, b) => a - b);
      const cost = drawn.reduce((s, v) => s + v, 0) / Math.max(1, drawn.length);
      return { frames: frames.length, meanMs: mean, p95Ms: p95, workMeanMs: cost,
        workP95Ms: drawn[Math.floor(drawn.length * 0.95)] ?? 0, actors: actors.size,
        triangles: renderer.info.render.triangles, calls: renderer.info.render.calls };
    },
  };
}
