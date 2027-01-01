// Holding the mouse button in real time makes the character follow the pointer: each move of the
// pointer while the button is down sets the walk's target to the square under it. Mouse only, since
// the test browser's touch API cannot hold a drag. usage: node hold.js
const { open, state, fields, waitFor, OUT } = require('./harness.js');
const say = (...a) => console.log(a.join(' '));
const ok = (cond, msg) => { say((cond ? 'PASS ' : 'FAIL ') + msg); if (!cond) process.exitCode = 1; };
const DIRS = [[1, 0], [0, 1], [-1, 0], [0, -1], [1, 1], [-1, -1], [1, -1], [-1, 1]];
(async () => {
  const { browser, page, errors } = await open(1280, 800, false);
  try {
    const box = await page.locator('#view').boundingBox();
    const cx = box.x + 220 + (box.width - 220) / 2, cy = box.y + 34 + (box.height - 74) / 2;
    await page.mouse.click(cx, cy);
    await waitFor(async () => (await state(page)).screen === 'playing', 3000);
    await page.locator('#realtime').click();
    await page.waitForTimeout(150);
    ok(await page.evaluate(() => realtimeOn()), 'real time is on');
    let passed = null;
    for (const [dx, dy] of DIRS) {
      const p0 = (await fields(page)).pos.split(',').map(Number);
      // Press at the centre, drag four tiles in this direction in steps, and hold there.
      await page.mouse.move(cx, cy);
      await page.mouse.down();
      for (let i = 1; i <= 8; i++) { await page.mouse.move(cx + dx * i * 10, cy + dy * i * 10); await page.waitForTimeout(70); }
      await page.waitForTimeout(900);
      const goal = (await page.evaluate(() => readText(wasm.umoria_goal))).split(',').map(Number);
      const held = (await fields(page)).pos.split(',').map(Number);
      const msgs = await page.evaluate(() => readText(wasm.umoria_messages).split('\n').filter(Boolean).slice(-1)[0]);
      await page.mouse.up();
      await page.waitForTimeout(300);
      // The character moved along the drag, from the start, by two squares or more.
      const along = (held[0] - p0[0]) * dy + (held[1] - p0[1]) * dx;
      say(`  drag (${dx},${dy}): start ${p0} held ${held} goal ${goal} last message "${msgs}"`);
      if (along >= 2) { passed = { dx, dy, p0, held, goal }; break; }
    }
    ok(!!passed, `holding and dragging makes the character follow the pointer (${JSON.stringify(passed)})`);
    ok(errors.length === 0, `no page errors (${JSON.stringify(errors)})`);
  } catch (e) {
    say('ERROR', e.message.split('\n')[0]);
    process.exitCode = 1;
  } finally {
    await browser.close();
  }
})();
