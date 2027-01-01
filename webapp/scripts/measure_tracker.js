#!/usr/bin/env node
// Tracker's page on a large library, as a person sees it (Curo 7, TR-1): how long each page and each view switch takes to
// draw, how many covers and nodes it leaves, and how soon the covers of a grid screen come (TR-2, limit 3x LIMIT). A script on a live preview, never a test (laws: no browser in the suite).
//
//   PYTHONPATH=src uv run python scripts/seed_preview_large.py /tmp/curo-large/curo.sqlite
//   CC_DB_PATH=/tmp/curo-large/curo.sqlite CC_SKIP_AUTH=1 CC_DEPLOY_MODE=local CC_MODULES=library \
//     uv run uvicorn src.main:app --port 8320 &
//   node scripts/measure_tracker.js http://127.0.0.1:8320        exits 1 when a step takes over LIMIT ms (default 300)
const { chromium } = require("playwright");

const BASE = (process.argv[2] || "http://127.0.0.1:8320").replace(/\/$/, "");
const LIMIT = Number(process.env.LIMIT || 300);
if (/:(8000|8300)$/.test(BASE)) { console.error("measure_tracker: not on a real server's port"); process.exit(2); }

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const slow = [];
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  async function timed(label, act) {
    const t0 = await page.evaluate(() => performance.now());
    await act();
    const ms = await page.evaluate(async (t) => {
      await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
      return performance.now() - t;
    }, t0);
    const [covers, nodes] = await page.evaluate(() => [document.querySelectorAll(".plk-cover").length, document.querySelectorAll("*").length]);
    console.log(`${label.padEnd(30)} ${String(Math.round(ms)).padStart(5)} ms  covers ${String(covers).padStart(4)}  nodes ${nodes}`);
    if (ms > LIMIT) slow.push(`${label}: ${Math.round(ms)} ms`);
  }
  const started = Date.now();
  await page.goto(`${BASE}/curotrack`, { waitUntil: "networkidle", timeout: 60000 });
  console.log(`${"open /curotrack".padEnd(30)} ${String(Date.now() - started).padStart(5)} ms  (with the library call)`);
  const smart = await page.evaluate(() => (document.querySelector('a[href^="#/collection/"]') || {}).getAttribute?.("href") || "");
  for (const hash of ["#/list/book", "#/list/film", "#/list/tv", smart, "#/collections", "#/browse", "#/"].filter(Boolean)) {
    await timed(`go ${hash.slice(0, 27)}`, () => page.evaluate((h) => { location.hash = h; }, hash));
    await page.waitForTimeout(300);
  }
  await page.evaluate(() => { location.hash = "#/list/book"; });
  await page.waitForTimeout(800);
  await page.locator('[aria-label="View, sort and filter"]').click();
  await page.waitForTimeout(300);
  for (const name of ["Table", "Grid", "List", "Title", "Year", "Rating", "No groups", "Finished", "Any"]) {
    const chip = page.locator(".cd-chip, button, [role=radio]").filter({ hasText: new RegExp(`^${name}$`) }).first();
    if (!(await chip.count())) { console.log(`(no ${name} in the view menu)`); continue; }
    await timed(`view ${name}`, () => chip.click());
    await page.waitForTimeout(250);
  }
  // Covers (TR-2): the grid, then three screens further down; how long until every cover on screen has come.
  const onScreen = () => page.waitForFunction(() => {
    const seen = [...document.querySelectorAll(".plk-cover img")].filter((i) => { const r = i.getBoundingClientRect(); return r.top < innerHeight && r.bottom > 0; });
    return seen.length && seen.every((i) => i.complete);
  }, null, { timeout: 60000 });
  const grid = page.locator(".cd-chip, button, [role=radio]").filter({ hasText: /^Grid$/ }).first();
  if (await grid.count()) {
    await grid.click();
    await page.keyboard.press("Escape");
    for (let n = 1; n <= 3; n++) {
      const t0 = Date.now();
      await page.mouse.wheel(0, 2500);
      await page.waitForTimeout(50);
      await onScreen();
      const ms = Date.now() - t0;
      console.log(`${("covers, screen " + n).padEnd(30)} ${String(ms).padStart(5)} ms`);
      if (ms > LIMIT * 3) slow.push(`covers, screen ${n}: ${ms} ms`);
    }
  }
  await browser.close();
  for (const e of errors) console.log(`page error: ${e}`);
  for (const s of slow) console.log(`slow: ${s}`);
  process.exit(slow.length || errors.length ? 1 : 0);
})();
