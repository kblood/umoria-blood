// Casts a spell (Mage) or says a prayer (Priest) by taps or clicks only. The character comes from
// a save made here: the page's warrior, with the class changed, a spellbook added and three spells
// learnt. usage: node spells.js mouse|touch mage|priest
const { open, ready, state, fields, waitFor, OUT } = require('./harness.js');
const MODE = process.argv[2] || 'mouse';
const KIND = process.argv[3] || 'mage';
const TOUCH = MODE === 'touch';
const [W, H] = TOUCH ? [390, 844] : [1280, 800];
const say = (...a) => console.log(a.join(' '));
const ok = (cond, msg) => { say((cond ? 'PASS ' : 'FAIL ') + msg); if (!cond) process.exitCode = 1; };
async function hit(page, loc) { await loc.waitFor({ state: 'visible', timeout: 4000 }); if (TOUCH) await loc.tap({ timeout: 4000 }); else await loc.click({ timeout: 4000 }); await page.waitForTimeout(180); }
const choice = (page, text) => page.locator('#choices button', { hasText: text }).first();
const barBtn = (page, text) => page.locator('#actions button', { hasText: text }).first();
const choices = (page) => page.evaluate(() => [...document.querySelectorAll('#choices button')].map((b) => b.textContent));
const manaOf = (page) => page.evaluate(() => readText(wasm.umoria_status).split('\n').find((l) => l.startsWith('mana\t'))?.split('\t')[1]);
const turnOf = async (page) => Number((await fields(page)).turn);

// The warrior's save, changed into the caster.
function casterSave(text) {
  const lines = text.split('\n').filter((l) => l !== '');
  const out = [];
  const isBook = KIND === 'mage';
  for (const l of lines) {
    if (l.startsWith('class=')) { out.push(`class=${isBook ? 1 : 2}`); continue; }
    if (l.startsWith('mana=')) { out.push('mana=6,6,0'); continue; }
    // Fixed stats, so the maximum mana does not depend on the random ones of the warrior.
    if (l.startsWith('stats=')) { out.push('stats=' + Array(12).fill(16).join(',')); continue; }
    if (l.startsWith('spells=')) { out.push('spells=7,0,0,0'); out.push('spell=0', 'spell=1', 'spell=2'); continue; }
    out.push(l);
  }
  // A book in pack slot 2: the tval is 90 for magic and 91 for prayer books.
  const book = `item=2|300,${isBook ? 90 : 91},0,63,7,0,25,1,30,0,0,0,0,1,1,1,0,0,8,0|[${isBook ? 'Magic for Beginners' : 'Beginners Handbook'}]|`;
  out.push(book);
  return out.join('\n') + '\n';
}

(async () => {
  const { browser, page, errors } = await open(W, H, TOUCH);
  try {
    // Make the save with the warrior, then load the caster from it through the page's own storage.
    const box = await page.locator('#view').boundingBox();
    if (TOUCH) await page.touchscreen.tap(box.x + box.width / 2, box.y + box.height / 2); else await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
    await waitFor(async () => (await state(page)).screen === 'playing', 3000);
    const warrior = await page.evaluate(() => {
      const size = 1 << 22; const ptr = wasm.blood_alloc(size, 16) >>> 0;
      const n = Number(wasm.umoria_save(game, ptr, size));
      return new TextDecoder().decode(new Uint8Array(wasm.memory.buffer, ptr, n).slice());
    });
    await page.evaluate((text) => localStorage.setItem('umoria-blood.save', text), casterSave(warrior));
    await page.reload({ waitUntil: 'load' });
    await ready(page);
    const box2 = await page.locator('#view').boundingBox();
    const s0 = await state(page);
    ok(s0.screen === 'playing', `the ${KIND} is loaded from the save (${s0.screen})`);
    const mana0 = await manaOf(page);
    say('mana before', mana0);

    const cast = KIND === 'mage' ? 'Cast a spell' : 'Pray';
    const bookLine = KIND === 'mage' ? 'Magic for Beginners' : 'Beginners Handbook';
    await hit(page, barBtn(page, 'Commands'));
    await hit(page, choice(page, cast));
    // With one book the game opens its spells at once; with more it asks which book first.
    let spells = await choices(page);
    if (!spells.some((t) => t.includes('(level'))) {
      ok(spells.some((t) => t.includes(bookLine)), `${cast} lists the book by tap: ${JSON.stringify(spells)}`);
      await hit(page, choice(page, bookLine));
      spells = await choices(page);
    }
    ok(spells.length >= 2, `the book opens its spells: ${JSON.stringify(spells)}`);
    await page.screenshot({ path: `${OUT}/${MODE}-${KIND}-spells.png` });
    const pick = spells.find((t) => /Magic Missile|Call Light|Detect Evil|Minor Healing/.test(t)) ?? spells[0];
    const spellName = pick.replace(/^\w\)\s*/, '').split(' (')[0];
    await hit(page, choice(page, spellName));
    // A spell that hits needs a direction: aim it east.
    if ((await state(page)).screen === 'direction') {
      ok(true, `${spellName} asks for a direction by tap`);
      await hit(page, choice(page, 'East'));
    }
    const done = await waitFor(async () => (await state(page)).screen === 'playing', 3000);
    const mana1 = await manaOf(page);
    ok(done && mana1 !== mana0, `${spellName} is performed: mana ${mana0} -> ${mana1}, turn ${await turnOf(page)}`);
    await page.screenshot({ path: `${OUT}/${MODE}-${KIND}-after.png` });
  } catch (e) {
    say('ERROR', e.message.split('\n')[0]);
    process.exitCode = 1;
  } finally {
    say('errors', JSON.stringify(errors));
    await browser.close();
  }
})();
