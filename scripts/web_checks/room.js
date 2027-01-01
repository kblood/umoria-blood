// The 3D room in the browser. It opens on a developer game (?dev=room, which never saves) in real time,
// checks that the hero and the creatures have their models, and fights: in real time a tap on a
// skeleton is a pursuit, and the hero and the monsters should each play their attack clip, with
// screenshots taken mid-attack. Then F8 turns real time off inside the room, F2 leaves it with the
// clock the player had before, and a turn-based fight is checked with taps. It also reports how long a
// frame takes. usage: node room.js mouse|touch
// The server must serve web/site on 127.0.0.1:8765. Screenshots go to $SHOTS.
const { chromium } = require(process.env.PLAYWRIGHT_CORE || 'playwright-core');
const fs = require('fs');
const EXE = process.env.CHROME_EXE || undefined;
const OUT = process.env.SHOTS || '/tmp/claude-1000/web-checks';
fs.mkdirSync(OUT, { recursive: true });
const MODE = process.argv[2] || 'mouse';
const TOUCH = MODE === 'touch';
const [W, H] = TOUCH ? [390, 844] : [1280, 800];
const say = (...a) => console.log(a.join(' '));
const ok = (cond, msg) => { say((cond ? 'PASS ' : 'FAIL ') + msg); if (!cond) process.exitCode = 1; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const HIT = /You (hit|miss)|slain/;
// The number key that steps in each direction (x, y), with y growing downwards, as on the numpad.
const DIGIT = { '-1,1': '1', '0,1': '2', '1,1': '3', '-1,0': '4', '1,0': '6', '-1,-1': '7', '0,-1': '8', '1,-1': '9' };
// Whether two squares touch, diagonals included.
const near = (a, b) => Math.max(Math.abs(a.y - b.y), Math.abs(a.x - b.x)) === 1;
const MODEL_KIND = (c) => c.kind === 'skeleton' || c.kind === 'kobold';
// The difference between two angles, in radians, wrapped to (-pi, pi].
const angleDiff = (a, b) => Math.atan2(Math.sin(a - b), Math.cos(a - b));

// Opens the developer room on `page`: starts the game with a click or tap, and waits for the room.
async function openRoom(page) {
  await page.goto('http://127.0.0.1:8765/index.html?dev=room', { waitUntil: 'load' });
  await page.waitForFunction(() => { try { return !!wasm && typeof game === 'bigint' && game !== 0n; } catch { return false; } }, null, { timeout: 20000 });
  const view = await page.locator('#view').boundingBox();
  if (TOUCH) await page.touchscreen.tap(view.x + view.width / 2, view.y + view.height / 2);
  else await page.mouse.click(view.x + view.width / 2, view.y + view.height / 2);
  return page.waitForFunction(() => document.body.classList.contains('room-on') && typeof room === 'object' && room !== null, null, { timeout: 30000 }).then(() => true, () => false);
}

(async () => {
  const browser = await chromium.launch({ executablePath: EXE, args: ['--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const errors = [];
  const requests = [];
  const newPage = async () => {
    const ctx = await browser.newContext({ viewport: { width: W, height: H }, hasTouch: TOUCH, isMobile: TOUCH, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
    page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
    page.on('requestfinished', (r) => requests.push(r.url()));
    return page;
  };
  const state = (page) => page.evaluate(() => Object.fromEntries(readText(wasm.umoria_state).split('\n').filter(Boolean).map((l) => l.split('\t'))));
  const pos = async (page) => (await state(page)).pos.split(',').map(Number);
  const realtimeOn = (page) => page.evaluate(() => wasm.umoria_realtime_on(game));
  const roomOn = (page) => page.evaluate(() => document.body.classList.contains('room-on'));
  const debug = (page) => page.evaluate(() => room.debug());
  const hero = (page) => page.evaluate(() => room.hero());
  const messages = (page) => page.evaluate(() => readText(wasm.umoria_messages));
  const tap = (page, p) => (TOUCH ? page.touchscreen.tap(p.x, p.y) : page.mouse.click(p.x, p.y));
  const at = (page, c) => page.evaluate(([y, x]) => room.project(y, x), [c.cell.y, c.cell.x]);
  // Waits until `test` is true in the page, up to `ms`. Resolves to whether it became true.
  const until = (page, test, ms) => page.waitForFunction(test, null, { timeout: ms, polling: 100 }).then(() => true, () => false);

  try {
    // ---- 0. the clock waits while the hero's model loads: no turn passes, and none is owed from the wait
    let page = await newPage();
    await page.route('**/room/models/hero.glb', async (route) => { await sleep(3500); await route.continue(); });
    ok(await openRoom(page), `${MODE}: the 3D room opens while the hero's model is held back`);
    const turnAt = async () => Number((await state(page)).turn);
    const t0 = await turnAt();
    await sleep(2000);
    const held = await page.evaluate(() => !room.ready());
    const t1 = await turnAt();
    ok(held && t1 === t0, `no turn passes while the hero's model loads (turn ${t0} -> ${t1}, ready ${!held})`);
    ok(await until(page, () => room.ready(), 20000), 'the room becomes ready once the model has loaded');
    await sleep(1500);
    ok((await turnAt()) > t1, 'the clock runs again once the room is ready');
    await page.close();

    // ---- 1. the developer room opens in real time, with its models, and it fights
    page = await newPage();
    ok(await openRoom(page), `${MODE}: the 3D room opens (developer game)`);
    ok(await realtimeOn(page), `${MODE}: the 3D room opens in real time`);
    ok(await until(page, () => room.hero().model, 30000), `${MODE}: the hero has its model`);
    await sleep(1500);
    let creatures = await debug(page);
    ok(creatures.some((c) => c.kind === 'skeleton' && c.model), 'skeletons use the skeleton model');
    ok(creatures.some((c) => c.kind === 'kobold' && c.model), 'kobolds use the kobold model');
    ok(creatures.length >= 4, `the developer room has its creatures (${creatures.length})`);
    const moved = (await debug(page)).map((c) => `${c.uid}@${c.cell.y},${c.cell.x}`);
    await sleep(1500);
    const later = await debug(page);
    ok(later.some((c) => !moved.includes(`${c.uid}@${c.cell.y},${c.cell.x}`)), 'the creatures are awake: some move with no input');
    await page.screenshot({ path: `${OUT}/${MODE}-room-start.png` });

    // The fight, in real time. A monster that comes beside the hero is tapped, which is an attack: the
    // game refuses a pursuit while another awake monster is within three squares, so the tap waits for
    // the creatures to come. Sample the clips, and take a screenshot of the hero and of a model
    // monster while each one is attacking.
    const seen = new Set();
    const heroActions = new Set();
    const monsterActions = new Set();
    const shots = {};
    const startMessages = (await messages(page)).length;
    let lastTap = 0;
    let swung = false;
    let faced = false;
    let tapped = null;
    const deadline = Date.now() + 40000;
    while (Date.now() < deadline && !(shots.hero && shots.monster && faced)) {
      await sleep(60);
      const h = await hero(page);
      if (h.attacking) {
        seen.add('hero:attack');
        heroActions.add(h.action);
        // The log keeps only its newest lines, so the swing's message is read while the swing plays.
        if (HIT.test(await messages(page))) swung = true;
        if (!shots.hero) {
          shots.hero = { path: `${OUT}/${MODE}-hero-attack.png`, state: h };
          await page.screenshot({ path: shots.hero.path });
        }
      }
      const list = await debug(page);
      for (const c of list) {
        if (!c.attacking) continue;
        seen.add(`${c.kind}:attack`);
        monsterActions.add(`${c.kind}:${c.action}`);
        if (MODEL_KIND(c) && !shots.monster) {
          shots.monster = { path: `${OUT}/${MODE}-monster-attack.png`, state: c };
          await page.screenshot({ path: shots.monster.path });
        }
      }
      const adjacent = list.find((c) => near(c.cell, h.cell));
      // While it swings, the hero faces the creature it struck (x is the side, y the depth, as in the yaw).
      const target = tapped && list.find((c) => c.uid === tapped.uid);
      if (h.attacking && target && near(target.cell, h.cell)) {
        const want = Math.atan2(target.cell.x - h.cell.x, target.cell.y - h.cell.y);
        if (Math.abs(angleDiff(h.facing, want)) < 0.5) faced = true;
      }
      if (adjacent && !h.attacking && Date.now() - lastTap > 500) {
        lastTap = Date.now();
        tapped = adjacent;
        await tap(page, await at(page, adjacent));
      }
    }
    ok(swung, 'real time: the hero swings at a creature (its hit or miss is in the log during the swing)');
    ok(faced, 'the hero turns to face the creature it swings at');
    ok(heroActions.has('attack'), `the hero's attack clip plays when it attacks (${[...heroActions].join(', ') || 'none'})`);
    ok([...monsterActions].some((s) => /^(skeleton|kobold):attack$/.test(s)), `a skeleton's or kobold's attack clip plays when it attacks (${[...monsterActions].join(', ') || 'none'})`);
    ok(!!shots.hero, `a screenshot was taken while the hero attacks (${shots.hero?.path ?? 'none'})`);
    ok(!!shots.monster, `a screenshot was taken while a monster attacks (${shots.monster?.path ?? 'none'})`);
    if (shots.hero) fs.writeFileSync(`${OUT}/${MODE}-hero-attack.json`, JSON.stringify(shots.hero.state, null, 1));
    if (shots.monster) fs.writeFileSync(`${OUT}/${MODE}-monster-attack.json`, JSON.stringify(shots.monster.state, null, 1));
    ok((await hero(page)).model === true, 'the hero model is still in place after the fight');

    // ---- 2. F8 inside the room turns real time off; F2 leaves with the clock from before the room
    await page.keyboard.press('F8');
    await sleep(300);
    ok(!(await realtimeOn(page)) && (await roomOn(page)), 'F8 turns real time off inside the room');
    await page.keyboard.press('F2');
    await sleep(400);
    let st = await state(page);
    ok(!(await roomOn(page)) && st.mode === '2d' && !(await realtimeOn(page)), 'F2 leaves the room with turn-based play (the clock it had before)');
    await page.keyboard.press('F9');
    await sleep(400);
    ok((await roomOn(page)) && (await realtimeOn(page)), 'F9 opens the room in real time again');
    // A real-time clock from before the room comes back on leaving it.
    await page.keyboard.press('F2');
    await sleep(300);
    await page.keyboard.press('F8');
    await sleep(300);
    ok(await realtimeOn(page), 'F8 turns real time on in the 2D view');
    await page.keyboard.press('F9');
    await sleep(400);
    await page.keyboard.press('F8');
    await sleep(300);
    await page.keyboard.press('F2');
    await sleep(400);
    st = await state(page);
    ok(st.mode === '2d' && (await realtimeOn(page)), 'F2 puts back the real time the player had before the room');
    await page.keyboard.press('F9');
    await sleep(400);
    ok(await roomOn(page), 'F9 shows the 3D room again');
    // A developer game is never saved.
    await page.keyboard.press('Control+s');
    await sleep(300);
    ok((await page.evaluate(() => localStorage.getItem('umoria-blood.save'))) === null, 'a developer game is never saved');
    await sleep(800);
    const stats = await page.evaluate(() => room.stats());
    say(`stats ${MODE}: ${JSON.stringify(stats)}`);
    ok(stats.frames > 10 && stats.meanMs > 0, `frames are drawn (gap ${stats.meanMs.toFixed(1)} ms, p95 ${stats.p95Ms.toFixed(1)} ms; drawing ${stats.workMeanMs.toFixed(1)} ms, p95 ${stats.workP95Ms.toFixed(1)} ms)`);
    await page.close();

    // ---- 3. turn-based play: number keys step the hero and each step is a walk; a monster beside it is
    // tapped, which is a swing. Each creature's attack clip should play when it strikes.
    page = await newPage();
    ok(await openRoom(page), `${MODE}: the room opens again (developer game)`);
    await page.keyboard.press('F8');
    await sleep(300);
    ok(!(await realtimeOn(page)), 'turn-based: real time is off');
    await sleep(800);
    const seenTurn = new Set();
    let shotTurn = false;
    const sample = async () => {
      for (const c of await debug(page)) {
        if (c.attacking) seenTurn.add(`${c.kind}:attack`);
        if (c.sliding) seenTurn.add(`${c.kind}:walk`);
        if (!c.attacking && !c.sliding) seenTurn.add(`${c.kind}:idle`);
        if (c.attacking && MODEL_KIND(c) && !shotTurn) { shotTurn = true; await page.screenshot({ path: `${OUT}/${MODE}-room-attack.png` }); }
      }
      const h = await hero(page);
      if (h.attacking) seenTurn.add('hero:attack');
      if (h.sliding) seenTurn.add('hero:walk');
    };
    const startPos = await pos(page);
    let blocked = 0;
    let turnedToStep = false;
    for (let i = 0; i < 40; i++) {
      const h = await hero(page);
      const list = await debug(page);
      const adjacent = list.find((c) => near(c.cell, h.cell));
      if (adjacent) {
        await tap(page, await at(page, adjacent));
        for (let k = 0; k < 4; k++) { await sleep(120); await sample(); }
        if (HIT.test(await messages(page)) && seenTurn.has('hero:attack')) {
          // Keep going until a creature has struck back, or the fight ends.
          if ([...seenTurn].some((s) => /^(skeleton|kobold):attack$/.test(s))) break;
        }
        continue;
      }
      const foe = list.filter((c) => MODEL_KIND(c)).sort((a, b) => Math.max(Math.abs(a.cell.y - h.cell.y), Math.abs(a.cell.x - h.cell.x)) - Math.max(Math.abs(b.cell.y - h.cell.y), Math.abs(b.cell.x - h.cell.x)))[0];
      if (!foe) break;
      const dx = Math.sign(foe.cell.x - h.cell.x);
      const dy = Math.sign(foe.cell.y - h.cell.y);
      const from = await pos(page);
      await page.keyboard.press(DIGIT[`${dx},${dy}`]);
      for (let k = 0; k < 5; k++) { await sleep(60); await sample(); }
      const to = await pos(page);
      if (JSON.stringify(from) === JSON.stringify(to)) {
        blocked += 1;
      } else if (Math.abs(angleDiff((await hero(page)).facing, Math.atan2(to[1] - from[1], to[0] - from[0]))) < 0.3) {
        turnedToStep = true;
      }
      if (blocked > 12) break;
    }
    const endPos = await pos(page);
    const text = await messages(page);
    ok(JSON.stringify(startPos) !== JSON.stringify(endPos), `number keys step the hero (${startPos} -> ${endPos})`);
    ok(/You (hit|miss)/.test(text), 'the hero swings at a creature beside it');
    ok(seenTurn.has('hero:walk'), "the hero's walk clip plays on a step");
    ok(turnedToStep, 'the hero turns to face the way it steps');
    ok(seenTurn.has('hero:attack'), "the hero's attack clip plays on a swing (turn-based)");
    ok([...seenTurn].some((s) => /^(skeleton|kobold):attack$/.test(s)), `a skeleton's or kobold's attack clip plays (turn-based) (${[...seenTurn].join(', ')})`);
    ok([...seenTurn].some((s) => s.endsWith(':idle')), 'creatures stand idle between their moves');
    await page.close();

    // The view turns with a drag and zooms with the wheel (mouse only: touch drags are not scripted).
    if (!TOUCH) {
      page = await newPage();
      ok(await openRoom(page), `${MODE}: the room opens for the view checks`);
      await page.keyboard.press('F8');
      await sleep(300);
      const [hy, hx] = await pos(page);
      const a = await page.evaluate(([y, x]) => room.project(y, x), [hy + 3, hx]);
      await page.mouse.move(W / 2, H / 2);
      await page.mouse.down();
      await page.mouse.move(W / 2 + 120, H / 2, { steps: 6 });
      await page.mouse.up();
      await sleep(200);
      const b = await page.evaluate(([y, x]) => room.project(y, x), [hy + 3, hx]);
      ok(Math.hypot(a.x - b.x, a.y - b.y) > 20, `a drag turns the view (${Math.round(a.x)},${Math.round(a.y)} -> ${Math.round(b.x)},${Math.round(b.y)})`);
      const near = await page.evaluate(([y, x]) => room.project(y, x), [hy + 3, hx]);
      await page.mouse.move(near.x, near.y);
      for (let k = 0; k < 4; k++) await page.mouse.wheel(0, 200);
      await sleep(300);
      const z = await page.evaluate(([y, x]) => room.project(y, x), [hy + 3, hx]);
      ok(Math.abs(z.y - b.y) > 5 || Math.abs(z.x - b.x) > 5, 'the wheel zooms the view');
    }
    await page.close();

    const glbs = requests.filter((u) => /\.glb$|three\.js$/.test(u));
    say('loaded:', glbs.map((u) => u.replace('http://127.0.0.1:8765/', '')).join(', '));
    ok(errors.length === 0, `no errors on the page (${errors.join(' | ') || 'none'})`);
  } finally {
    await browser.close();
  }
})().catch((e) => { console.error(e); process.exitCode = 1; });
