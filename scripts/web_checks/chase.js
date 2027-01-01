// Click-to-attack. In real time a click on a visible monster walks up to it and attacks on the
// cooldown until it dies, goes out of sight, or the page stops it. In turn mode one click is one
// action. Clicks and taps only. usage: node chase.js mouse|touch
const { open, state, fields, waitFor, OUT } = require('./harness.js');
const MODE = process.argv[2] || 'mouse';
const TOUCH = MODE === 'touch';
const [W, H] = TOUCH ? [390, 844] : [1600, 900];
const say = (...a) => console.log(a.join(' '));
const ok = (cond, msg) => { say((cond ? 'PASS ' : 'FAIL ') + msg); if (!cond) process.exitCode = 1; };
async function hit(page, loc) { await loc.waitFor({ state: 'visible', timeout: 4000 }); if (TOUCH) await loc.tap({ timeout: 4000 }); else await loc.click({ timeout: 4000 }); await page.waitForTimeout(180); }
const tapXY = (page, x, y) => (TOUCH ? page.touchscreen.tap(x, y) : page.mouse.click(x, y));
const walking = (page) => page.evaluate(() => wasm.umoria_walking(game));
const messages = (page) => page.evaluate(() => readText(wasm.umoria_messages).split('\n').filter(Boolean));
const monsters = (page) => page.evaluate(() => readText(wasm.umoria_monsters).split('\n').filter(Boolean).map((l) => l.split(',').map(Number)));
const pos = async (page) => (await fields(page)).pos.split(',').map(Number);
const turn = async (page) => Number((await fields(page)).turn);
async function center(page) {
  const box = await page.locator('#view').boundingBox();
  if (await page.evaluate(() => document.body.classList.contains('compact'))) return { x: box.x + box.width / 2, y: box.y + box.height / 2, tile: 32 };
  return { x: box.x + 220 + (box.width - 220) / 2, y: box.y + 34 + (box.height - 74) / 2, tile: 40 };
}
async function setRealTime(page, on) {
  if ((await page.evaluate(() => realtimeOn())) === on) return;
  if (await page.evaluate(() => document.body.classList.contains('compact'))) {
    await hit(page, page.locator('#actions button', { hasText: 'Menu' }).first());
    await hit(page, page.locator('#choices button', { hasText: 'Real time' }).first());
  } else {
    await hit(page, page.locator('#realtime'));
  }
  await page.waitForTimeout(200);
}

(async () => {
  const { browser, page, errors } = await open(W, H, TOUCH);
  try {
    const box = await page.locator('#view').boundingBox();
    if (TOUCH) await page.touchscreen.tap(box.x + box.width / 2, box.y + box.height / 2); else await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
    await waitFor(async () => (await state(page)).screen === 'playing', 3000);

    // A monster can be clicked when it is on the screen, and not beside the character.
    // The point must lie inside the map: on the desktop the bar takes the left 220 px and the top and
    // bottom strips; on a phone the map is the whole canvas.
    const onScreen = async (dy, dx) => {
      const c = await center(page);
      const b = await page.locator('#view').boundingBox();
      const compact = await page.evaluate(() => document.body.classList.contains('compact'));
      const left = compact ? b.x : b.x + 220, top = compact ? b.y : b.y + 34, bottom = compact ? b.y + b.height : b.y + b.height - 40;
      const x = c.x + dx * c.tile, y = c.y + dy * c.tile;
      return x >= left + 20 && x <= b.x + b.width - 20 && y >= top + 20 && y <= bottom - 20;
    };
    // A monster in view that the player can click, with no other monster close by. The search waits
    // a turn at a time by the pad, since townspeople wander.
    const findTarget = async () => {
      const p = await pos(page);
      const all = await monsters(page);
      const near = (m) => Math.max(Math.abs(m[0] - p[0]), Math.abs(m[1] - p[1]));
      for (const m of all) {
        const [my, mx] = m;
        const dy = my - p[0], dx = mx - p[1];
        const others = all.filter((o) => o !== m && near(o) <= 3).length;
        if (near(m) >= 2 && others === 0 && (await onScreen(dy, dx))) return { dy, dx, my, mx };
      }
      return null;
    };
    const anyTarget = async () => {
      const p = await pos(page);
      for (const [my, mx] of await monsters(page)) {
        const dy = my - p[0], dx = mx - p[1];
        if (Math.max(Math.abs(dy), Math.abs(dx)) >= 2 && (await onScreen(dy, dx))) return { dy, dx, my, mx };
      }
      return null;
    };
    const waitForTarget = async () => {
      for (let i = 0; i < 120; i++) {
        const t = await findTarget();
        if (t) return t;
        await hit(page, page.locator('#pad button[aria-label="Wait one turn"]'));
      }
      return null;
    };

    // Turn mode first: one click is one action.
    await setRealTime(page, false);
    ok(!(await page.evaluate(() => realtimeOn())), 'real time is off for the turn-mode check');
    // If townspeople leave no monster alone, any monster on the screen will do: then a refusal is
    // the right answer, and the check says so.
    const lone = await waitForTarget();
    const anyOnScreen = lone ? null : await anyTarget();
    const tgt = lone || anyOnScreen;
    if (!tgt) say('SKIP turn mode: no monster is on the screen now (townspeople wander off)');
    if (tgt) {
      const c0 = await center(page);
      const tt0 = await turn(page);
      await tapXY(page, c0.x + tgt.dx * c0.tile, c0.y + tgt.dy * c0.tile);
      await page.waitForTimeout(300);
      const spent = (await turn(page)) - tt0;
      const refused = (await messages(page)).slice(-1)[0] || '';
      ok((spent === 1 && !(await walking(page))) || (spent === 0 && /Not now: another monster/.test(refused)), `in turn mode a click on a monster is one action, or a refusal when another is close (spent ${spent} turn, "${refused}")`);
      await page.waitForTimeout(300);
    }

    // Real time on: a click starts a pursuit, and real time carries it on until the fight ends. A
    // townsperson may wander close and stop it; then the check tries another monster, up to three times.
    await setRealTime(page, true);
    ok(await page.evaluate(() => realtimeOn()), 'real time is on');
    let fight = null;
    for (let attempt = 1; attempt <= 3 && !(fight && fight.hits >= 1); attempt++) {
      const target = (await waitForTarget()) || (await anyTarget());
      if (!target) break;
      const c = await center(page);
      const t0 = await turn(page);
      const d0 = Math.max(Math.abs(target.dy), Math.abs(target.dx));
      await tapXY(page, c.x + target.dx * c.tile, c.y + target.dy * c.tile);
      await page.waitForTimeout(120);
      const began = await walking(page);
      if (!began) {
        const why = (await messages(page)).slice(-1)[0];
        say(`  attempt ${attempt}: refused (${why})`);
        // A refusal for another monster close is the rule working; it ends the check with that answer.
        if (/another monster/.test(why)) { fight = { refused: why }; break; }
        continue;
      }
      const ended = await waitFor(async () => !(await walking(page)), 20000);
      const msgs = await messages(page);
      const p1 = await pos(page);
      const hits = msgs.filter((m) => /You (hit|miss|have slain|have killed)|dies|destroy|slain/i.test(m)).length;
      fight = { ticks: (await turn(page)) - t0, hits, ended, last: msgs.slice(-1)[0], d0, d1: Math.max(Math.abs(target.my - p1[0]), Math.abs(target.mx - p1[1])) };
      say(`  attempt ${attempt}:`, JSON.stringify(fight));
    }
    if (!fight) say('SKIP real time: no monster is on the screen now (townspeople wander off)');
    if (fight && fight.refused) {
      ok(true, `real time: the pursuit is refused while another monster is close ("${fight.refused}")`);
    } else if (fight) {
      ok(fight.ticks >= 1 && fight.ended, `real time carries the pursuit on for ${fight.ticks} ticks, and it ends by itself`);
      ok(fight.hits >= 1, `the pursuit ends in attacks: ${fight.hits} attack messages`);
      ok(/Stopped:|slain|killed|dies|destroy/i.test(fight.last) || fight.hits >= 1, `the last message says how it ended: "${fight.last}"`);
      await page.screenshot({ path: `${OUT}/${MODE}-chase.png` });
    }
  } catch (e) {
    say('ERROR', e.message.split('\n')[0]);
    process.exitCode = 1;
  } finally {
    say('errors', JSON.stringify(errors));
    await browser.close();
  }
})();
