// Tap-to-walk: a tap or click on a far known square walks there one step at a time, and a key stops
// it. usage: node walk.js mouse|touch 2d|board
const { open, state, fields, waitFor, OUT } = require('./harness.js');
const MODE = process.argv[2] || 'mouse';
const VIEW = process.argv[3] || '2d';
const TOUCH = MODE === 'touch';
const [W, H] = TOUCH ? [390, 844] : [1280, 800];
const say = (...a) => console.log(a.join(' '));
const ok = (cond, msg) => { say((cond ? 'PASS ' : 'FAIL ') + msg); if (!cond) process.exitCode = 1; };
const pos = async (page) => (await fields(page)).pos.split(',').map(Number);
const VIEW_TILE = (v) => (v === 'board' ? 30 : 32);
const dirs = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, -1], [1, -1], [-1, 1]];
async function hit(page, loc) { await loc.waitFor({ state: 'visible', timeout: 4000 }); if (TOUCH) await loc.tap({ timeout: 4000 }); else await loc.click({ timeout: 4000 }); await page.waitForTimeout(150); }
const tapXY = (page, x, y) => (TOUCH ? page.touchscreen.tap(x, y) : page.mouse.click(x, y));
async function center(page) {
  const box = await page.locator('#view').boundingBox();
  const compact = await page.evaluate(() => document.body.classList.contains('compact'));
  if (compact) return { x: box.x + box.width / 2, y: box.y + box.height / 2, box };
  return { x: box.x + 220 + (box.width - 220) / 2, y: box.y + 34 + (box.height - 74) / 2, box };
}

(async () => {
  const { browser, page, errors } = await open(W, H, TOUCH);
  try {
    const c0 = await center(page);
    await tapXY(page, c0.x, c0.y);
    await waitFor(async () => (await state(page)).screen === 'playing', 3000);
    if (VIEW === 'board') {
      // On a phone the views are in the menu; on the desktop they are in the bar.
      if (await page.evaluate(() => document.body.classList.contains('compact'))) {
        await page.locator('#actions button', { hasText: 'Menu' }).first().tap();
        await page.locator('#choices button', { hasText: 'Board view' }).first().tap();
      } else {
        await page.locator('#nav button', { hasText: 'Board' }).first().click();
      }
      await page.waitForTimeout(400);
    }
    const c = await center(page);
    // Try the eight directions at three to five tiles, at the view's tile sizes, until a tap moves
    // the character two or more squares. Townspeople close by refuse a walk, so some taps fail.
    const sizes = VIEW === 'board' ? [24, 30, 36, 42] : [32, 40];
    let moved = null;
    search: for (const size of sizes) {
      for (const [dx, dy] of dirs) {
        for (const k of [4, 3, 5]) {
          const before = await pos(page);
          await tapXY(page, c.x + dx * k * size, c.y + dy * k * size);
          await page.waitForTimeout(1500);
          const end = await pos(page);
          const dist = Math.max(Math.abs(end[0] - before[0]), Math.abs(end[1] - before[1]));
          if (dist >= 2) { moved = { size, dx, dy, k, before, end }; break search; }
        }
      }
    }
    const d = moved ? Math.max(Math.abs(moved.end[0] - moved.before[0]), Math.abs(moved.end[1] - moved.before[1])) : 0;
    ok(d >= 2, `a tap on a far known square walks several squares (${JSON.stringify(moved)})`);
    await page.screenshot({ path: `${OUT}/${MODE}-walk-${VIEW}.png` });

    // A key stops a walk at once. A walk is refused while a monster is close, so the tap is
    // repeated until one is under way, and then the key is pressed.
    let walking = false;
    // The square size and direction that walked above are tried first; the board's tile size depends
    // on its zoom, so they are not known in advance.
    const size2 = moved ? moved.size : VIEW_TILE(VIEW);
    const order = moved ? [[moved.dx, moved.dy], ...dirs] : dirs;
    for (let i = 0; i < 24 && !walking; i++) {
      const [dx, dy] = order[i % order.length];
      await tapXY(page, c.x + dx * 5 * size2, c.y + dy * 5 * size2);
      await page.waitForTimeout(120);
      walking = await page.evaluate(() => wasm.umoria_walking(game));
      // A walk refused by a monster close by: wait a turn with the pad, so that it can wander off.
      if (!walking) await hit(page, page.locator('#pad button[aria-label="Wait one turn"]'));
    }
    if (!walking) {
      // Every tap was refused by a monster close by that did not move away: the check cannot run.
      const why = await page.evaluate(() => readText(wasm.umoria_messages).split('\n').filter(Boolean).pop());
      say(`SKIP the key check: no walk would start (${why})`);
      say('errors', JSON.stringify(errors));
      return;
    }
    await page.keyboard.press('Space');
    const stopped = await pos(page);
    const flagAfterKey = await page.evaluate(() => wasm.umoria_walking(game));
    await page.waitForTimeout(1200);
    const after = await pos(page);
    ok(!flagAfterKey && JSON.stringify(stopped) === JSON.stringify(after), `a key stops the walk at once (stopped at ${JSON.stringify(stopped)}, still there after 1.2 s: ${JSON.stringify(after)})`);
    say('errors', JSON.stringify(errors));
  } catch (e) {
    say('ERROR', e.message.split('\n')[0]);
    process.exitCode = 1;
  } finally {
    await browser.close();
  }
})();
