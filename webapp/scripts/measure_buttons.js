// The button budget (CQ-8, #132; István 2026-12-11: premium-app minimalism, an added feature adds no buttons). Opens each page of a
// preview at 1440×900 and counts the buttons a person sees at once: in the header bar, and in the page's body on the first screen.
// Each page has a number in scripts/button_budget.json it may not go over; the numbers only shrink (like the plugin-imports ratchet).
// Not part of the test suite: it needs a browser (laws: no Playwright in tests). Run it before an interface change is shown:
//   ./run.sh preview 8190
//   node scripts/measure_buttons.js http://127.0.0.1:8190          exit code 1 when a page is over its number
//   LOWER=1 node scripts/measure_buttons.js http://127.0.0.1:8190  also writes the lower numbers a page now keeps to
// A button is what takes a click as one: <button>, a link drawn as a button (.btn, .icon-btn, .header-view, .header-add),
// [role=button], a switch or a <summary>, when it is drawn, not hidden, and at least partly on the first screen.
const fs = require("fs");
const path = require("path");
const base = (process.argv[2] || "http://127.0.0.1:8190").replace(/\/$/, "");
if (!/^http:\/\/(127\.0\.0\.1|localhost):(?!8000$|8300$)\d+$/.test(base)) { console.error("Give the address of a local preview, not port 8000 or 8300."); process.exit(2); }
const { chromium } = require(process.env.PLAYWRIGHT || "playwright");
const BUDGET = path.join(__dirname, "button_budget.json");
const PAGES = [["Home", "/"], ["Tasks", "/tasks"], ["Habits", "/habits"], ["Calendar", "/calendar"], ["Notes", "/notebook"],
  ["Documents", "/documents"], ["Explorer", "/explorer"], ["Contacts", "/contacts"], ["Money", "/finance/transactions"],
  ["Academic", "/academic"], ["Teaching", "/teaching"], ["Search", "/search?q=a"], ["Settings", "/settings"],
  ["Tracker", "/curotrack"], ["Music", "/sound"], ["Feeds", "/curocast"], ["Art", "/pineart"]];

const count = () => {
  const CLICK = "button, a.btn, a.icon-btn, a.header-view, a.header-add, [role=button], cd-switch, summary";
  const seen = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < innerHeight && r.right > 0
    && r.left < innerWidth && getComputedStyle(e).visibility !== "hidden" && !e.closest("[hidden], .sr-only, template, cd-window, .modal"); };
  // One control is one click: a button inside another counted one (a switch's own button, a menu's trigger) is not counted twice.
  const all = [...document.querySelectorAll(CLICK)].filter(seen).filter((e) => !e.parentElement.closest(CLICK));
  const header = all.filter((e) => e.closest("cd-header-bar, .page-header-narrow"));
  const side = all.filter((e) => e.closest(".main-sidebar, #main-sidebar, .app-sidebar, nav.sidebar") && !header.includes(e));
  return { header: header.length, body: all.length - header.length - side.length };
};

(async () => {
  const budget = fs.existsSync(BUDGET) ? JSON.parse(fs.readFileSync(BUDGET, "utf8")) : {};
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
  await p.request.post(base + "/settings/language/interface", { multipart: { language: "en" } }).catch(() => null);
  const over = [], lower = {};
  for (const [name, at] of PAGES) {
    const r = await p.goto(base + at, { waitUntil: "load" }).catch(() => null);
    if (!r || r.status() >= 400) { console.log(`${name.padEnd(10)} -  (${r ? r.status() : "no answer"})`); continue; }
    await p.waitForTimeout(1500);
    const got = await p.evaluate(count);
    const cap = budget[name] || {};
    const flag = (k) => (cap[k] !== undefined && got[k] > cap[k] ? ` OVER ${cap[k]}` : cap[k] !== undefined && got[k] < cap[k] ? ` (budget ${cap[k]})` : "");
    console.log(`${name.padEnd(10)} header ${String(got.header).padStart(2)}${flag("header")}   body ${String(got.body).padStart(2)}${flag("body")}`);
    ["header", "body"].forEach((k) => {
      if (cap[k] !== undefined && got[k] > cap[k]) over.push(`${name} ${k} ${got[k]} > ${cap[k]}`);
      lower[name] = lower[name] || { ...cap };
      if (cap[k] === undefined || got[k] < cap[k]) lower[name][k] = got[k];
    });
  }
  await b.close();
  if (process.env.LOWER) { const all = { ...budget, ...lower };
    fs.writeFileSync(BUDGET, "{\n" + Object.entries(all).map(([k, v]) => ` ${JSON.stringify(k)}: ${JSON.stringify(v)}`).join(",\n") + "\n}\n"); console.log("Wrote the numbers to " + BUDGET); }
  if (over.length) { console.log("\nOver the button budget:\n  " + over.join("\n  ")); process.exit(1); }
})();
