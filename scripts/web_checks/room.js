// The 3D room in the browser: it opens on a developer game (?dev=room, which never saves), taps and
// clicks creatures to walk up to them and attack, in turn-based and then real-time play, and reports
// how the creatures animate and how long a frame takes. Each mode starts from a fresh developer room,
// since the fights leave the hero hurt. usage: node room.js mouse|touch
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
  const debug = (page) => page.evaluate(() => room.debug());
  const messages = (page) => page.evaluate(() => readText(wasm.umoria_messages));
  const tap = (page, p) => (TOUCH ? page.touchscreen.tap(p.x, p.y) : page.mouse.click(p.x, p.y));
  // The creature to attack: a skeleton if there is one, and where it is on the screen now.
  const target = async (page) => {
    const list = await debug(page);
    const foe = list.find((c) => c.kind === 'skeleton') ?? list[0];
    return foe ? { foe, at: await page.evaluate(([y, x]) => room.project(y, x), [foe.cell.y, foe.cell.x]) } : null;
  };

  try {
    // ---- turn-based play
    let page = await newPage();
    ok(await openRoom(page), `${MODE}: the 3D room opens (developer game)`);
    await sleep(1500);
    let creatures = await debug(page);
    ok(creatures.some((c) => c.kind === 'skeleton' && c.model), 'skeletons use the skeleton model');
    ok(creatures.some((c) => c.kind === 'kobold' && c.model), 'kobolds use the kobold model');
    ok(creatures.length >= 4, `the developer room has its creatures (${creatures.length})`);
    await page.screenshot({ path: `${OUT}/${MODE}-room-start.png` });

    const seen = new Set();
    let shot = false;
    const sample = async () => {
      for (const c of await debug(page)) {
        if (c.attacking) seen.add(`${c.kind}:attack`);
        if (c.sliding) seen.add(`${c.kind}:walk`);
        if (!c.attacking && !c.sliding) seen.add(`${c.kind}:idle`);
        if (c.attacking && !shot) { shot = true; await page.screenshot({ path: `${OUT}/${MODE}-room-attack.png` }); }
      }
    };
    const startPos = await pos(page);
    const before = (await messages(page)).length;
    // In turn-based play each tap is one step or one blow, so taps repeat until a blow lands.
    for (let i = 0; i < 16; i++) {
      const t = await target(page);
      if (!t) break;
      await tap(page, t.at);
      for (let k = 0; k < 4; k++) { await sleep(120); await sample(); }
      if (HIT.test((await messages(page)).slice(before))) break;
    }
    const endPos = await pos(page);
    const text = await messages(page);
    ok(JSON.stringify(startPos) !== JSON.stringify(endPos), `a tap on a creature walks the hero towards it (${startPos} -> ${endPos})`);
    ok(/You (hit|miss)/.test(text), 'the hero swings at the creature after walking up to it');
    ok(seen.has('skeleton:walk') || seen.has('kobold:walk'), `creatures show their walk while sliding (${[...seen].join(', ')})`);
    ok([...seen].some((s) => s.endsWith(':attack')), 'creatures show their attack animation');
    ok([...seen].some((s) => s.endsWith(':idle')), 'creatures stand idle between their moves');
    // Views: F2 goes back to the 2D map and F9 returns to the room. Saving is off in a developer game.
    // The view turns with a drag and zooms with the wheel (mouse only: touch drags are not scripted).
    if (!TOUCH) {
      const [hy, hx] = await pos(page);
      const a = await page.evaluate(([y, x]) => room.project(y, x), [hy + 3, hx]);
      await page.mouse.move(W / 2, H / 2);
      await page.mouse.down();
      await page.mouse.move(W / 2 + 120, H / 2, { steps: 6 });
      await page.mouse.up();
      await sleep(200);
      const b = await page.evaluate(([y, x]) => room.project(y, x), [hy + 3, hx]);
      ok(Math.hypot(a.x - b.x, a.y - b.y) > 20, `a drag turns the view (${Math.round(a.x)},${Math.round(a.y)} -> ${Math.round(b.x)},${Math.round(b.y)})`);
      const near = await page.evaluate(([y, x]) => { const p = room.project(y, x); return p; }, [hy + 3, hx]);
      await page.mouse.move(near.x, near.y);
      for (let k = 0; k < 4; k++) await page.mouse.wheel(0, 200);
      await sleep(300);
      const z = await page.evaluate(([y, x]) => room.project(y, x), [hy + 3, hx]);
      ok(Math.abs(z.y - b.y) > 5 || Math.abs(z.x - b.x) > 5, 'the wheel zooms the view');
    }
    await page.keyboard.press('F2');
    await sleep(400);
    ok(!(await page.evaluate(() => document.body.classList.contains('room-on'))) && (await state(page)).mode === '2d', 'F2 shows the 2D map again');
    await page.keyboard.press('F9');
    await sleep(400);
    ok(await page.evaluate(() => document.body.classList.contains('room-on')), 'F9 shows the 3D room again');
    await page.keyboard.press('Control+s');
    await sleep(300);
    ok((await page.evaluate(() => localStorage.getItem('umoria-blood.save'))) === null, 'a developer game is never saved');
    await sleep(1500);
    const stats = await page.evaluate(() => room.stats());
    say(`stats ${MODE}: ${JSON.stringify(stats)}`);
    ok(stats.frames > 10 && stats.meanMs > 0, `frames are drawn (gap ${stats.meanMs.toFixed(1)} ms, p95 ${stats.p95Ms.toFixed(1)} ms; drawing ${stats.workMeanMs.toFixed(1)} ms, p95 ${stats.workP95Ms.toFixed(1)} ms)`);
    await page.close();

    // ---- real time: the clock is on, and one tap carries on as a pursuit
    page = await newPage();
    ok(await openRoom(page), `${MODE}: the room opens again in real time`);
    await sleep(1000);
    await page.keyboard.press('F8');
    await sleep(400);
    ok(await page.evaluate(() => wasm.umoria_realtime_on(game)), 'real time is on');
    // The creature that moves is awake; tapping it is not held up by the sleeping ones. The hero
    // would otherwise stand still while it strikes.
    const rtBefore = (await messages(page)).length;
    const first = await debug(page);
    await sleep(900);
    const later = await debug(page);
    const mover = later.find((c) => { const b = first.find((x) => x.uid === c.uid); return b && (b.cell.y !== c.cell.y || b.cell.x !== c.cell.x); });
    const foe = mover ?? later[0];
    if (foe) await tap(page, await page.evaluate(([y, x]) => room.project(y, x), [foe.cell.y, foe.cell.x]));
    const rtSeen = new Set();
    for (let k = 0; k < 30; k++) {
      await sleep(150);
      for (const c of await debug(page)) if (c.attacking) rtSeen.add(`${c.kind}:attack`);
    }
    const rtText = (await messages(page)).slice(rtBefore);
    const rtOk = HIT.test(rtText) || /You (hit|miss)/.test(await messages(page));
    if (!rtOk) say('real-time messages:', JSON.stringify(rtText));
    ok(rtOk, 'in real time a tap on a creature also walks up to it and attacks');
    await page.screenshot({ path: `${OUT}/${MODE}-room-realtime.png` });
    await page.close();

    const glbs = requests.filter((u) => /\.glb$|three\.js$/.test(u));
    say('loaded:', glbs.map((u) => u.replace('http://127.0.0.1:8765/', '')).join(', '));
    ok(errors.length === 0, `no errors on the page (${errors.join(' | ') || 'none'})`);
  } finally {
    await browser.close();
  }
})().catch((e) => { console.error(e); process.exitCode = 1; });
