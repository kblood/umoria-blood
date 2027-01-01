// Mouse-only or touch-only run of the item, command and shop flows. Clicks and taps only.
// usage: node flows.js mouse|touch
const { open, state, fields, waitFor, OUT } = require('./harness.js');
const MODE = process.argv[2] || 'mouse';
const TOUCH = MODE === 'touch';
const [W, H] = TOUCH ? [390, 844] : [1280, 800];
let step = 'start';
const say = (...a) => console.log(a.join(' '));
const shot = (page, name) => page.screenshot({ path: `${OUT}/${MODE}-${name}.png` });
async function hit(page, loc) {
  await loc.waitFor({ state: 'visible', timeout: 4000 });
  if (TOUCH) await loc.tap({ timeout: 4000 }); else await loc.click({ timeout: 4000 });
  await page.waitForTimeout(160);
}
const choice = (page, text) => page.locator('#choices button', { hasText: text }).first();
const barBtn = (page, text) => page.locator('#actions button', { hasText: text }).first();
const choices = (page) => page.evaluate(() => [...document.querySelectorAll('#choices button')].map((b) => b.textContent));
async function pos(page) { return (await fields(page)).pos.split(',').map(Number); }
async function center(page) {
  const box = await page.locator('#view').boundingBox();
  if (await page.evaluate(() => document.body.classList.contains('compact'))) return { x: box.x + box.width / 2, y: box.y + box.height / 2, tile: 32 };
  return { x: box.x + 220 + (box.width - 220) / 2, y: box.y + 34 + (box.height - 74) / 2, tile: 40 };
}
const gold = async (page) => (await page.evaluate(() => readText(wasm.umoria_status))).split('\n').find((l) => l.startsWith('gold\t'));
const ok = (cond, msg) => { say((cond ? 'PASS ' : 'FAIL ') + msg); if (!cond) process.exitCode = 1; };

(async () => {
  const { browser, page, errors } = await open(W, H, TOUCH);
  try {
    step = 'start';
    const box = await page.locator('#view').boundingBox();
    if (TOUCH) await page.touchscreen.tap(box.x + box.width / 2, box.y + box.height / 2); else await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
    ok(await waitFor(async () => (await state(page)).screen === 'playing', 3000), `${MODE}: the game starts on a tap or click`);

    step = 'inventory';
    await hit(page, barBtn(page, 'Inventory'));
    ok((await state(page)).screen === 'inventory', 'Inventory opens from the bar');
    await hit(page, choice(page, 'Rations'));
    const menu = await choices(page);
    ok(menu.includes('Eat') && !menu.some((t) => /Wear/.test(t)), `tapping an item opens its commands, not use: ${JSON.stringify(menu)}`);
    ok((await state(page)).screen === 'inventory', 'the item is not used at once');
    await shot(page, '02-item-menu');
    const turn0 = (await state(page)).turn;
    await hit(page, choice(page, 'Eat'));
    ok(await waitFor(async () => (await state(page)).screen === 'playing', 2000), 'Eat returns to the map');
    ok((await state(page)).turn > turn0, `Eat spends a turn (${turn0} -> ${(await state(page)).turn})`);
    await hit(page, barBtn(page, 'Inventory'));
    ok((await choices(page)).some((t) => t.includes('4 Rations')), 'one ration was eaten (4 left)');
    await hit(page, choice(page, 'Cancel'));
    await waitFor(async () => (await state(page)).screen === 'playing', 2000);

    step = 'commands';
    await hit(page, barBtn(page, 'Commands'));
    ok((await state(page)).panel === 'Commands', 'Commands opens from the bar');
    await hit(page, choice(page, 'Run'));
    ok((await state(page)).panel === 'Run which way?', 'Run asks for a direction by tap');
    const p0 = await pos(page);
    await hit(page, choice(page, 'East'));
    await waitFor(async () => (await state(page)).panel === null, 1500);
    const moved = JSON.stringify(await pos(page)) !== JSON.stringify(p0);
    ok((await state(page)).screen === 'playing' && (await state(page)).panel === null, `run east answered by tap and closed the panel (moved ${moved}: ${p0} -> ${await pos(page)})`);
    await hit(page, barBtn(page, 'Commands'));
    await hit(page, choice(page, 'Look around'));
    ok((await state(page)).screen === 'playing', 'Look around takes no direction and stays on the map');
    await hit(page, barBtn(page, 'Commands'));
    await hit(page, choice(page, 'Tunnel'));
    ok((await state(page)).screen === 'direction', 'Tunnel asks for a direction');
    ok((await choices(page)).includes('East'), 'the direction prompt offers directions by tap');
    await hit(page, choice(page, 'Cancel'));
    await waitFor(async () => (await state(page)).screen === 'playing', 1500);

    step = 'walk to shop';
    const doors = (await page.evaluate(() => readText(wasm.umoria_doors))).split('\n').filter(Boolean).map((l) => l.split(',').map(Number));
    const [py, px] = await pos(page);
    const dist = (d) => Math.max(Math.abs(d[0] - py), Math.abs(d[1] - px));
    doors.sort((a, b) => dist(a) - dist(b));
    ok(doors.length > 0, `store doors seen: ${doors.length}, nearest at distance ${doors[0] && dist(doors[0])}`);
    const c = await center(page);
    const door = doors[0];
    // A walk is refused while a monster is within three squares, as a safety rule. Townspeople
    // wander, so the tap is repeated until the shop opens. Each tap aims at the door, or at the
    // visible square in its direction when the door is off the screen.
    let entered = false;
    let refusals = 0;
    let taps = 0;
    let which = 0;
    let noWay = 0;
    for (let attempt = 0; attempt < 60 && !entered; attempt++) {
      const [qy, qx] = await pos(page);
      // A door with no known way to it is given up for the next nearest one.
      const door = doors[which];
      const dy = door[0] - qy, dx = door[1] - qx;
      const maxX = (box.width / 2 - 24) / c.tile, maxY = (box.height / 2 - 24) / c.tile;
      const k = Math.min(1, maxX / Math.max(Math.abs(dx), 1), maxY / Math.max(Math.abs(dy), 1));
      const tx = Math.round(dx * k), ty = Math.round(dy * k);
      if (tx === 0 && ty === 0) break;
      const x = c.x + tx * c.tile, y = c.y + ty * c.tile;
      if (TOUCH) await page.touchscreen.tap(x, y); else await page.mouse.click(x, y);
      taps += 1;
      await waitFor(async () => (await state(page)).screen === 'store' || !(await page.evaluate(() => wasm.umoria_walking(game))), 12000);
      await page.waitForTimeout(200);
      entered = (await state(page)).screen === 'store';
      if (!entered) {
        const last = await page.evaluate(() => readText(wasm.umoria_messages).split('\n').filter(Boolean).pop());
        if (/No known way/i.test(last)) {
          noWay += 1;
          if (noWay >= 2 && which + 1 < doors.length) { which += 1; noWay = 0; }
        }
        if (/close|stopped/i.test(last)) {
          refusals += 1;
          // Wait a turn with the pad's wait button, so the townsperson close by can wander off.
          await hit(page, page.locator('#pad button[aria-label="Wait one turn"]'));
        }
        await page.waitForTimeout(300);
      }
    }
    say(`taps toward the door: ${taps}, refused by a nearby monster: ${refusals}, door used: ${JSON.stringify(doors[which])}`);
    ok(entered, `a tap on a far door walks there and enters the shop (pos now ${await pos(page)})`);
    if (!entered) return;
    await shot(page, '03-shop');

    step = 'buy';
    await page.waitForTimeout(400);
    say('debug game choices:', JSON.stringify((await page.evaluate(() => readText(wasm.umoria_choices))).slice(0, 80)), 'panel hidden', await page.evaluate(() => document.getElementById('choices').hidden), 'screen', (await state(page)).screen);
    say('shop panel:', JSON.stringify((await state(page)).panel), JSON.stringify((await choices(page)).slice(0, 4)));
    const g0 = await gold(page);
    // The cheapest item the character can afford, by its price on the shelf.
    const have = Number(g0.split('\t')[1]);
    const priced = (await choices(page)).map((t, i) => ({ i, cost: Number((t.match(/for (\d+) gp/) || [])[1] ?? 1e9) }))
      .filter((p) => p.cost <= have).sort((a, b) => a.cost - b.cost);
    ok(priced.length > 0, `an item costs no more than the ${have} gold held`);
    await hit(page, page.locator('#choices button').nth(priced[0].i));
    const g1 = await gold(page);
    ok(g0 !== g1, `buying by one tap spends gold (${g0} -> ${g1})`);

    step = 'sell';
    // Each pack line is offered in turn, until the shop buys one: a shop only buys its own kinds.
    let sold = false;
    const lines = (await (async () => { await hit(page, choice(page, 'Sell an item')); return choices(page); })()).filter((t) => !/Cancel|Sell/.test(t));
    ok((await state(page)).screen === 'item', `Sell an item lists the pack by tap (${lines.length} items)`);
    for (let i = 0; i < lines.length && !sold; i++) {
      if ((await state(page)).screen !== 'item') { await hit(page, choice(page, 'Sell an item')); }
      const before = await gold(page);
      await hit(page, page.locator('#choices button').nth(i));
      await waitFor(async () => (await state(page)).screen === 'store', 2000);
      const after = await gold(page);
      if (after !== before) { sold = true; say(`sold "${lines[i]}": gold ${before} -> ${after}`); }
    }
    ok(sold, 'selling by tap pays gold for a pack item the shop buys');
    const g2 = await gold(page);
    await shot(page, '04-shop-after-sale');
    await hit(page, choice(page, 'Cancel'));
    ok(await waitFor(async () => (await state(page)).screen === 'playing', 2000), 'Cancel leaves the shop');
    await shot(page, '05-after-shop');
  } catch (e) {
    say('ERROR at step', step, e.message.split('\n')[0]);
    process.exitCode = 1;
  } finally {
    say('errors', JSON.stringify(errors));
    await browser.close();
  }
})();
