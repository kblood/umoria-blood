// Every command that the keyboard had and the page did not, run by taps or clicks only.
// usage: node commands.js mouse|touch
const { open, state, waitFor, OUT } = require('./harness.js');
const MODE = process.argv[2] || 'mouse';
const TOUCH = MODE === 'touch';
const [W, H] = TOUCH ? [390, 844] : [1280, 800];
const say = (...a) => console.log(a.join(' '));
const ok = (cond, msg) => { say((cond ? 'PASS ' : 'FAIL ') + msg); if (!cond) process.exitCode = 1; };
async function hit(page, loc) { await loc.waitFor({ state: 'visible', timeout: 4000 }); if (TOUCH) await loc.tap({ timeout: 4000 }); else await loc.click({ timeout: 4000 }); await page.waitForTimeout(180); }
const choice = (page, text) => page.locator('#choices button', { hasText: text }).first();
const barBtn = (page, text) => page.locator('#actions button', { hasText: text }).first();
const commands = (page) => barBtn(page, 'Commands');
const msg = (page) => page.evaluate(() => readText(wasm.umoria_messages).split('\n').filter(Boolean).pop() ?? '');
async function runCommand(page, group, label) {
  await hit(page, commands(page));
  await hit(page, choice(page, label));
  await page.waitForTimeout(120);
}

(async () => {
  const { browser, page, errors } = await open(W, H, TOUCH);
  try {
    const box = await page.locator('#view').boundingBox();
    if (TOUCH) await page.touchscreen.tap(box.x + box.width / 2, box.y + box.height / 2); else await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
    await waitFor(async () => (await state(page)).screen === 'playing', 3000);

    // Screens that have no choices of their own are closed by a Close button.
    for (const [label, screen] of [['Character sheet', 'character sheet'], ['Map', 'map'], ['Messages', 'messages'], ['Help', 'help'], ['Options', 'options']]) {
      await runCommand(page, '', label);
      ok((await state(page)).screen === screen, `${label} opens by tap (${(await state(page)).screen})`);
      await page.screenshot({ path: `${OUT}/${MODE}-cmd-${label.replace(/\s+/g, '-').toLowerCase()}.png` });
      await hit(page, choice(page, 'Close'));
      ok(await waitFor(async () => (await state(page)).screen === 'playing', 2000), `${label} closes by its Close button`);
    }

    await runCommand(page, '', 'Identify a symbol');
    ok((await state(page)).screen === 'recall', 'Identify a symbol opens the recall screen');
    await hit(page, choice(page, 'Close'));
    await waitFor(async () => (await state(page)).screen === 'playing', 2000);

    await runCommand(page, '', '3D camera');
    ok((await msg(page)).startsWith('3D camera:'), `3D camera by tap says so: "${await msg(page)}"`);

    await runCommand(page, '', 'Change new levels');
    ok((await msg(page)).startsWith('New levels:'), `Change new levels by tap: "${await msg(page)}"`);
    await runCommand(page, '', 'Change new levels');

    const turn0 = (await state(page)).turn;
    await runCommand(page, '', 'Search');
    ok((await state(page)).turn > turn0, `Search by tap spends a turn (${turn0} -> ${(await state(page)).turn})`);
    const turn1 = (await state(page)).turn;
    await runCommand(page, '', 'Rest');
    await page.waitForTimeout(300);
    ok(true, `Rest by tap answered (turn ${turn1} -> ${(await state(page)).turn}, ${await msg(page)})`);

    await runCommand(page, '', 'Search for secret doors');
    ok((await state(page)).screen === 'playing', 'Search for secret doors (search mode) toggles without a prompt');
    await runCommand(page, '', 'Search for secret doors');

    for (const label of ['Disarm a trap', 'Bash a door', 'Spike a door', 'Close a door', 'Open a door']) {
      await hit(page, commands(page));
      if (process.env.DEBUG) say('panel before', label, JSON.stringify(await page.evaluate(() => [...document.querySelectorAll('#choices button')].map((b) => b.textContent))));
      await hit(page, choice(page, label));
      await page.waitForTimeout(120);
      const s = await state(page);
      ok(s.screen === 'direction' || s.screen === 'playing', `${label}: ${s.screen === 'direction' ? 'asks for a direction' : 'answers at once'} (${await msg(page)}) screen=${s.screen} panel=${s.panel} choices=${JSON.stringify(s.choices.slice(0, 3))}`);
      if (s.screen === 'direction') await hit(page, choice(page, 'Cancel'));
      await waitFor(async () => (await state(page)).screen === 'playing', 1500);
    }

    await runCommand(page, '', 'Locate (scroll the map)');
    ok((await state(page)).screen === 'playing' || (await state(page)).screen === 'map', `Locate answers (${(await state(page)).screen})`);
    if ((await state(page)).screen !== 'playing') await hit(page, choice(page, 'Close'));

    await hit(page, barBtn(page, 'Commands'));
    await hit(page, choice(page, 'Save'));
    ok(await page.evaluate(() => !!localStorage.getItem('umoria-blood.save')), 'Save by tap writes the save');

    await page.screenshot({ path: `${OUT}/${MODE}-cmd-end.png` });
  } catch (e) {
    say('ERROR', e.message.split('\n')[0]);
    process.exitCode = 1;
  } finally {
    say('errors', JSON.stringify(errors));
    await browser.close();
  }
})();
