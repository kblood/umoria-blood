// Shared helpers for the browser checks. They drive the page through clicks and taps, and read the
// game state through the page's own exports. The server must serve web/site on 127.0.0.1:8765.
const { chromium } = require(process.env.PLAYWRIGHT_CORE || 'playwright-core');
const fs = require('fs');
const path = require('path');
const EXE = process.env.CHROME_EXE || undefined;
const OUT = process.env.SHOTS || '/tmp/claude-1000/web-checks';
fs.mkdirSync(OUT, { recursive: true });

// The page is ready when its module is loaded and the game has started.
async function ready(page) {
  await page.waitForFunction(() => { try { return !!wasm && typeof game === 'bigint' && game !== 0n; } catch { return false; } }, null, { timeout: 20000 });
  await page.waitForTimeout(200);
}

async function open(W, H, touch) {
  const browser = await chromium.launch({ executablePath: EXE, args: ['--no-sandbox'] });
  const ctx = await browser.newContext({ viewport: { width: W, height: H }, hasTouch: !!touch, isMobile: !!touch, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
  page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
  await page.goto('http://127.0.0.1:8765/index.html', { waitUntil: 'load' });
  await ready(page);
  return { browser, page, errors };
}
const fields = (page) => page.evaluate(() => Object.fromEntries(readText(wasm.umoria_state).split('\n').filter(Boolean).map((l) => l.split('\t'))));
const state = async (page) => {
  const o = await fields(page);
  return { screen: o.screen, mode: o.mode, turn: Number(o.turn), hp: Number(o.hp), pos: o.pos, panel: await page.evaluate(() => document.querySelector('#choices h2')?.textContent ?? null),
    choices: await page.evaluate(() => [...document.querySelectorAll('#choices button')].map((b) => b.textContent)),
    compact: await page.evaluate(() => document.body.classList.contains('compact')) };
};
async function waitFor(fn, ms = 6000) {
  const t = Date.now();
  while (Date.now() - t < ms) { if (await fn()) return true; await new Promise((r) => setTimeout(r, 100)); }
  return false;
}
module.exports = { open, ready, state, fields, waitFor, OUT, path };
