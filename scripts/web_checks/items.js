// Wear a torch from its item menu, then take it off from the equipment list. Taps or clicks only.
// usage: node items.js mouse|touch
const { open, state, waitFor, OUT } = require('./harness.js');
const MODE = process.argv[2] || 'mouse';
const TOUCH = MODE === 'touch';
const [W, H] = TOUCH ? [390, 844] : [1280, 800];
const say = (...a) => console.log(a.join(' '));
const ok = (cond, msg) => { say((cond ? 'PASS ' : 'FAIL ') + msg); if (!cond) process.exitCode = 1; };
async function hit(page, loc) { await loc.waitFor({ state: 'visible', timeout: 4000 }); if (TOUCH) await loc.tap({ timeout: 4000 }); else await loc.click({ timeout: 4000 }); await page.waitForTimeout(180); }
const choice = (page, text) => page.locator('#choices button', { hasText: text }).first();
const barBtn = (page, text) => page.locator('#actions button', { hasText: text }).first();
// On a phone the bar has no Equipment button; the menu has it.
async function openEquipment(page) {
  if (await page.evaluate(() => document.body.classList.contains('compact'))) {
    await hit(page, barBtn(page, 'Menu'));
    await hit(page, choice(page, 'Equipment'));
  } else {
    await hit(page, barBtn(page, 'Equipment'));
  }
}
const choices = (page) => page.evaluate(() => [...document.querySelectorAll('#choices button')].map((b) => b.textContent));

(async () => {
  const { browser, page, errors } = await open(W, H, TOUCH);
  try {
    const box = await page.locator('#view').boundingBox();
    if (TOUCH) await page.touchscreen.tap(box.x + box.width / 2, box.y + box.height / 2); else await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
    await waitFor(async () => (await state(page)).screen === 'playing', 3000);

    await hit(page, barBtn(page, 'Inventory'));
    await hit(page, choice(page, 'Torches'));
    const menu = await choices(page);
    ok(menu.includes('Wear or wield'), `a torch offers Wear or wield: ${JSON.stringify(menu)}`);
    await hit(page, choice(page, 'Wear or wield'));
    ok(await waitFor(async () => (await state(page)).screen === 'playing', 2000), 'Wear or wield returns to the map');

    await openEquipment(page);
    const worn = await choices(page);
    ok(worn.some((t) => /Torch/.test(t)), `the torch is now worn: ${JSON.stringify(worn)}`);
    await shot(page, '01-equipment');
    // Tapping a worn item offers its commands, and does not take it off at once.
    await hit(page, choice(page, 'Torch'));
    const wornMenu = await choices(page);
    ok(wornMenu.includes('Take off') && (await state(page)).screen === 'equipment', `a worn item offers Take off, and waits: ${JSON.stringify(wornMenu)}`);
    await hit(page, choice(page, 'Take off'));
    ok(await waitFor(async () => (await state(page)).screen === 'playing', 2000), 'Take off returns to the map');
    await openEquipment(page);
    ok(!(await choices(page)).some((t) => /Torch/.test(t)), 'the torch is off again');
    await hit(page, choice(page, 'Cancel'));
    await waitFor(async () => (await state(page)).screen === 'playing', 2000);
  } catch (e) {
    say('ERROR', e.message.split('\n')[0]);
    process.exitCode = 1;
  } finally {
    say('errors', JSON.stringify(errors));
    await browser.close();
  }
})();

async function shot(page, name) { await page.screenshot({ path: `${OUT}/${MODE}-items-${name}.png` }); }
