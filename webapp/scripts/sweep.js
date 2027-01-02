// The bug sweep: opens every page of a preview at 1440, 900 and 390 pixels wide, light and dark, English and Romanian, and
// names what the rules forbid or what is plainly broken (Curo 7, István 2026-12-31: "hundreds of problems I cannot signal alone").
// Not part of the test suite: it needs a browser, and Playwright is no dependency of this repository (laws L7).
//
//   ./run.sh preview 8390
//   node scripts/sweep.js http://127.0.0.1:8390 [OUT_DIR]
//
// It writes OUT_DIR (default /tmp/curo-sweep): findings.json, findings.md (grouped by check, then by page) and a screenshot of each
// page, size, mode and language (shots/). Environment: ONLY=<words> only the pages whose address or app holds one of them;
// LANGS=en (default "en ro"); SIZES=1440,390; MODES=light; PASSES=look,act,fail (default all three); WORKERS=4.
//
// Checks of the look pass (every page, size, mode, language):
//   error      a script error, a console error, or a request of this server that answered 4xx/5xx (L3.5)
//   status     the page itself answered 4xx/5xx
//   wide       the page is wider than the window, so it scrolls sideways; names what sticks out
//   trapped    words below the window that nothing can scroll to (the page and its panes do not scroll)
//   bold       words drawn at weight 600 or more outside text a person wrote (F11)
//   cut        words cut off without an ellipsis (overflow hidden)
//   contrast   words whose contrast with what is behind them is under 3:1
//   loading    "Loading" still shown 2 s after the page went quiet
//   raw        undefined, null, NaN, [object Object], {{ }} or a translation key shown to a person
//   picture    a picture that did not load
//   english    (Romanian pass) words that are the same in both languages and read as English
//   tap        (390 px) a button or link smaller than 24 × 24 pixels
// The act pass (English, light, 1440 and 390): a right click on the first row opens a menu (A rules 4A), Escape closes it; a click on
// a row in view of the scrolled list opens something and Back comes back to the page (1A) at the same place (Q6); Escape closes a
// window that opened.
// The fail pass (English, light, 1440): every data request of the page answers 500; the page must say so, not stay blank or loading.
// It changes the preview's language, so it refuses port 8000 and 8300, where the real servers run.
const fs = require("fs");
const path = require("path");
const base = (process.argv[2] || "http://127.0.0.1:8390").replace(/\/$/, "");
if (!/^http:\/\/(127\.0\.0\.1|localhost):(?!8000$|8300$)\d+$/.test(base)) { console.error("Give the address of a local preview, not port 8000 or 8300."); process.exit(2); }
const OUT = process.argv[3] || "/tmp/curo-sweep";
const { chromium } = require(process.env.PLAYWRIGHT || "playwright");

// [app, address]. Windows that have an address of their own are pages too (1A).
const PAGES = [
  ["Secretary", "/"], ["Secretary", "/today"], ["Secretary", "/tasks"], ["Secretary", "/tasks/board"], ["Secretary", "/tasks/timeline"],
  ["Secretary", "/tasks/open"], ["Secretary", "/projects"], ["Secretary", "/habits"], ["Secretary", "/habits/archived"],
  ["Secretary", "/calendar"], ["Secretary", "/calendar/week"], ["Secretary", "/calendar/agenda"], ["Secretary", "/calendar/fourweek"],
  ["Secretary", "/calendar/plan"], ["Secretary", "/calendar/timetable"], ["Secretary", "/contacts"], ["Secretary", "/search?q=a"],
  ["Secretary", "/tasks/new"], ["Secretary", "/events/new"], ["Secretary", "/contacts/new"], ["Secretary", "/habits/new"],
  ["Secretary", "/tasks/task-0"], ["Secretary", "/events/ev-4"], ["Secretary", "/habits/habit-0"], ["Secretary", "/groups/People"],
  ["Notes", "/notebook"], ["Notes", "/notebook/find"], ["Notes", "/notebook/journal"], ["Notes", "/notebook/templates"], ["Notes", "/notebook/new"],
  ["Scholar", "/academic"], ["Scholar", "/academic/disciplines/Arheologie"], ["Scholar", "/teaching"], ["Scholar", "/notebook/sources"],
  ["Scholar", "/notebook/glossary"], ["Scholar", "/notebook/highlights"], ["Scholar", "/notebook/citations"],
  ["Documents", "/documents"], ["Documents", "/documents/all"], ["Documents", "/documents/new"],
  ["Money", "/finance/transactions"], ["Money", "/finance/accounts"], ["Money", "/finance/insights"], ["Money", "/finance/transactions/new"],
  ["Tracker", "/curotrack#/"], ["Tracker", "/curotrack#/browse"], ["Tracker", "/curotrack#/collections"], ["Tracker", "/curotrack#/list/book"],
  ["Tracker", "/curotrack#/list/tv"], ["Tracker", "/curotrack#/search"], ["Tracker", "/curotrack#/settings"], ["Tracker", "/curotrack#/author/Marc%20Bloch"],
  ["Library", "/curoread#/"], ["Library", "/curoread#/browse"], ["Library", "/curoread#/collections"], ["Library", "/curoread#/reading"],
  ["Library", "/curoread#/search"], ["Library", "/curoread#/settings"],
  ["Movies", "/curofinn#/"], ["Movies", "/curofinn#/browse"], ["Movies", "/curofinn#/collections"], ["Movies", "/curofinn#/reading"],
  ["Movies", "/curofinn#/search"], ["Movies", "/curofinn#/settings"],
  ["Music", "/sound#/"], ["Music", "/sound#/songs"], ["Music", "/sound#/albums"], ["Music", "/sound#/artists"], ["Music", "/sound#/playlists"],
  ["Music", "/sound#/liked"], ["Music", "/sound#/recent"], ["Music", "/sound#/mix/daily"], ["Music", "/sound#/game"], ["Music", "/sound#/settings"],
  ["Music", "/sound#/artist/Ana%20Pop"], ["Music", "/sound#/album/Ana%20Pop/Lumini"],
  ["Feeds", "/curocast#/"], ["Feeds", "/curocast#/unread"], ["Feeds", "/curocast#/saved"], ["Feeds", "/curocast#/feeds"],
  ["Feeds", "/curocast#/collections"], ["Feeds", "/curocast#/links"], ["Feeds", "/curocast#/podcasts"], ["Feeds", "/curocast#/settings"],
  ["Art", "/pineart"], ["Explorer", "/explorer"],
  ...["", "/general", "/appearance", "/plugins", "/calendar", "/tasks", "/notebook", "/academic", "/teaching", "/finance", "/feeds", "/music",
    "/library", "/libraries", "/web-apps", "/web-apps/plack", "/web-apps/sound", "/web-apps/curocast", "/web-apps/curoread", "/web-apps/curofinn",
    "/web-apps/pineart", "/connections", "/connections/phones", "/connections/computers", "/connections/api", "/connections/activity", "/api-access",
    "/backups", "/backups/snapshots", "/logs", "/storage", "/data-maintenance", "/groups", "/holidays", "/labels", "/tags", "/time-blocks",
    "/notifications", "/your-profile", "/advanced", "/documents", "/pdf-engine", "/pdf-engine/themes", "/pdf-engine/builds", "/frontmatter",
    "/projects", "/sync-conflicts"].map((s) => ["Settings", "/settings" + s]),
];
const SIZES = { 1440: { width: 1440, height: 900 }, 900: { width: 900, height: 900 }, 390: { width: 390, height: 844 } };
const env = (k, d) => (process.env[k] || d).split(/[ ,]+/).filter(Boolean);
const LANGS = env("LANGS", "en ro"), WANT = env("SIZES", "1440,900,390"), MODES = env("MODES", "light,dark"), PASSES = env("PASSES", "look,act,fail");
const ONLY = env("ONLY", "").map((w) => w.toLowerCase());
const WORKERS = +(process.env.WORKERS || 4);
const pages = PAGES.filter(([app, url]) => !ONLY.length || ONLY.some((w) => app.toLowerCase().includes(w) || url.toLowerCase().includes(w)));
const slug = (u) => u.replace(/^\//, "").replace(/[^a-z0-9]+/gi, "-").replace(/-+$/, "") || "home";

// Runs in the page: what is wrong with what it shows now.
const look = function ({ phone, lang }) {
  const W = innerWidth, H = innerHeight, out = {};
  const vis = (e) => { const r = e.getBoundingClientRect(); if (!r.width || !r.height) return false; const s = getComputedStyle(e);
    return s.visibility !== "hidden" && s.display !== "none" && +s.opacity > 0.05 && !e.closest("[hidden],[aria-hidden=true],.sr-only,template"); };
  const name = (e) => { let s = e.nodeName.toLowerCase(); if (e.id) s += "#" + e.id; const c = [...e.classList].slice(0, 2).join("."); if (c) s += "." + c;
    const p = e.parentElement; if (p && p !== document.body) { const pc = [...p.classList].slice(0, 1).join("."); s = (p.nodeName.toLowerCase() + (pc ? "." + pc : "")) + " > " + s; } return s; };
  const own = (e) => [...e.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join(" ").trim().replace(/\s+/g, " ");
  const writ = (e) => e.closest(".ProseMirror,.note-body,.markdown-body,.doc-paper,.tiptap,[contenteditable=true],textarea,.cm-editor,.paper,.print");
  const texts = [...document.querySelectorAll("body *")].filter((e) => !/^(SCRIPT|STYLE|NOSCRIPT|SVG|USE|PATH|OPTION)$/.test(e.nodeName) && own(e).length > 0 && vis(e));
  const add = (k, v) => { (out[k] = out[k] || []); if (out[k].length < 12 && !out[k].includes(v)) out[k].push(v); };
  // wide
  const se = document.scrollingElement;
  if (se.scrollWidth > W + 2) {
    for (const e of document.querySelectorAll("body *")) { const r = e.getBoundingClientRect(); if (r.right > W + 2 && r.width < W * 3 && vis(e)) {
      let a = e.parentElement, inScroller = false; while (a && a !== document.body) { const s = getComputedStyle(a); if (/(auto|scroll|hidden|clip)/.test(s.overflowX) && a.getBoundingClientRect().right <= W + 2) { inScroller = true; break; } a = a.parentElement; }
      if (!inScroller) add("wide", `${name(e)} ends at ${Math.round(r.right)} of ${W}`); } }
    if (!out.wide) add("wide", `page is ${se.scrollWidth} wide in ${W}`);
  }
  // trapped: words under the window that no scroller reaches
  const pageScrolls = se.scrollHeight > H + 2 && !/(hidden|clip)/.test(getComputedStyle(document.body).overflowY + getComputedStyle(document.documentElement).overflowY);
  if (!pageScrolls) for (const e of texts) { const r = e.getBoundingClientRect(); if (r.top < H + 2) continue;
    let a = e.parentElement, ok = false; while (a && a !== document.documentElement) { const s = getComputedStyle(a); if (/(auto|scroll)/.test(s.overflowY) && a.scrollHeight > a.clientHeight + 1) { ok = true; break; } if (s.position === "fixed" || s.position === "sticky") { ok = true; break; } a = a.parentElement; }
    if (!ok) add("trapped", `${name(e)} "${own(e).slice(0, 30)}" at y ${Math.round(r.top)} of ${H}`); }
  // Any CSS colour (oklab(), color-mix() results...) to rgb by painting one pixel: reading the numbers of oklab() as rgb said 2.0:1 for 5:1.
  const pixel = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const rgbOf = (c) => { if (/^rgba?\(/.test(c)) return c; pixel.clearRect(0, 0, 1, 1); pixel.fillStyle = "#000"; pixel.fillStyle = c; pixel.fillRect(0, 0, 1, 1); const [r, g, b] = pixel.getImageData(0, 0, 1, 1).data; return `rgb(${r}, ${g}, ${b})`; };
  const lum = (raw) => { const c = rgbOf(raw); const m = c.match(/[\d.]+/g); if (!m) return null; const k = c.startsWith("color(") ? 1 : 255; const [r, g, b] = m.slice(0, 3).map((v) => { v = v / k; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const alpha = (c) => { const m = c.replace(/^color\(\w+/, "").match(/[\d.]+/g); return m && m.length > 3 ? +m[3] : 1; };
  const behind = (e) => { let a = e; while (a) { const s = getComputedStyle(a); if (s.backgroundImage !== "none") return null; if (alpha(s.backgroundColor) > 0.9) return s.backgroundColor; a = a.parentElement; } return "rgb(255,255,255)"; };
  for (const e of texts) {
    const s = getComputedStyle(e), t = own(e).slice(0, 30);
    if (+s.fontWeight >= 600 && !writ(e) && !e.closest("kbd,code,pre")) add("bold", `${name(e)} "${t}" ${s.fontWeight}`);
    if (/(hidden|clip)/.test(s.overflowX) && e.scrollWidth > e.clientWidth + 1 && s.textOverflow !== "ellipsis" && e.clientWidth > 2 && !writ(e)) add("cut", `${name(e)} "${t}" ${e.scrollWidth}>${e.clientWidth}`);
    const bg = behind(e); if (bg && alpha(s.color) > 0.5 && !e.closest("[disabled],.disabled,[aria-disabled=true]")) { const a = lum(s.color), b = lum(bg); if (a != null && b != null) { const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05); if (ratio < 3) add("contrast", `${name(e)} "${t}" ${ratio.toFixed(1)}:1`); } }
    if (/^(loading|se încarcă)/i.test(own(e))) add("loading", `${name(e)} "${t}"`);
    if (/\b(undefined|NaN|\[object|null)\b|\{\{|\}\}|%\(|(?<![\w/.-])[a-z]+(\.[a-z_]+){2,}(?![\w/.-])/.test(own(e).replace(/\b[\w-]+\.(org|com|net|io|ro|example)\b\S*/g, "")) && !writ(e) && !e.closest("code,pre")) add("raw", `${name(e)} "${own(e).slice(0, 60)}"`);
  }
  for (const i of document.images) if (i.complete && i.naturalWidth === 0 && i.getAttribute("src") && vis(i)) add("picture", `${name(i)} ${i.getAttribute("src").slice(0, 60)}`);
  if (phone) for (const e of document.querySelectorAll("button,a[href],[role=button],input[type=checkbox],cd-switch")) { if (!vis(e) || e.closest(".ProseMirror,p") || (e.innerText || "").trim()) continue; const r = e.getBoundingClientRect();
    if ((r.width < 24 || r.height < 24) && r.top < H) add("tap", `${name(e)} [${(e.getAttribute("aria-label") || e.title || "").replace(/:.*/, "").slice(0, 24)}] ${Math.round(r.width)}×${Math.round(r.height)}`); }
  out._words = [...new Set(texts.filter((e) => !writ(e)).map(own).filter((t) => /[a-z]{3}/i.test(t) && t.length < 60))];
  return out;
};

// English words that never stand in Romanian text; a word list keeps names, titles and seed data out of the "english" check.
const EN = /^(the|and|add|new|edit|delete|remove|settings|search|open|close|save|done|cancel|show|hide|all|none|today|tomorrow|yesterday|week|month|year|day|days|hours?|minutes?|items?|songs?|albums?|artists?|playlists?|books?|feeds?|notes?|tasks?|events?|habits?|of|to|from|with|your|you|is|are|no|yes|more|less|back|next|previous|upload|choose|sort|filter|view|list|grid|name|title|unread|saved|read|reading|liked|recent|plays?|play|pause|collections?|browse|loading|nothing|empty|here|yet|by|on|off|at|for|in|this|that|there|was|were|will|can|could|not|page|pages|first|last|untitled|unknown|other|others|everything|anything|something|details?|kind|status|rating|progress|started|finished|planned|dropped|paused|watching|listening|accounts?|money|spent|income|budget|limits?|transactions?|title|list|board|timeline|reading|this|that)$/i;

(async () => {
  fs.mkdirSync(path.join(OUT, "shots"), { recursive: true });
  const browser = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
  const findings = []; // {check, app, url, lang, size, mode, what}
  const note = (f) => { findings.push(f); };
  const say = async (lang) => { const c = await browser.newContext(); const p = await c.newPage(); await p.goto(base + "/settings", { waitUntil: "domcontentloaded" });
    await p.evaluate((l) => { const f = new FormData(); f.append("language", l); return fetch("/settings/language/interface", { method: "POST", body: f }).then(() => 0); }, lang); await c.close(); };
  const open = async (size, mode, extra = {}) => { const phone = size === "390";
    return browser.newContext({ viewport: SIZES[size], colorScheme: mode, isMobile: phone, hasTouch: phone, deviceScaleFactor: 1, ...extra }); };
  const watch = (p, sink) => {
    p.on("pageerror", (e) => sink.push(`script: ${String(e.message).split("\n")[0].slice(0, 140)}`));
    p.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) sink.push(`console: ${m.text().split("\n")[0].slice(0, 140)}`); });
    p.on("response", (r) => { const u = r.url(); if (u.startsWith(base) && r.status() >= 400 && !/favicon/.test(u)) sink.push(`${r.status()} ${r.request().method()} ${u.slice(base.length).split("?")[0]}`); });
  };
  const settle = async (p) => { await p.waitForLoadState("networkidle", { timeout: 8000 }).catch(() => {}); await p.waitForTimeout(700); };
  const pool = async (jobs, fn) => { let i = 0; await Promise.all(Array.from({ length: WORKERS }, async () => { while (i < jobs.length) { const j = jobs[i++]; try { await fn(j); } catch (e) { console.log("  !", j.url, String(e.message).split("\n")[0]); } } })); };
  const words = {}; // en words per page, for the english check

  if (PASSES.includes("look")) for (const lang of LANGS) {
    await say(lang);
    const jobs = []; for (const [app, url] of pages) for (const size of WANT) for (const mode of MODES) jobs.push({ app, url, size, mode });
    let done = 0;
    await pool(jobs, async ({ app, url, size, mode }) => {
      const ctx = await open(size, mode), p = await ctx.newPage(), errs = [];
      watch(p, errs);
      const res = await p.goto(base + url, { waitUntil: "domcontentloaded", timeout: 20000 });
      await settle(p); await p.waitForTimeout(1300);
      const where = { app, url, lang, size, mode };
      if (res && res.status() >= 400) note({ check: "status", ...where, what: String(res.status()) });
      for (const e of new Set(errs)) note({ check: "error", ...where, what: e });
      const got = await p.evaluate(look, { phone: size === "390", lang });
      for (const [k, v] of Object.entries(got)) if (k !== "_words") for (const w of v) note({ check: k, ...where, what: w });
      if (lang === "en") words[url] = new Set([...(words[url] || []), ...got._words]);
      else for (const w of got._words) if ((words[url] || new Set()).has(w) && w.split(/\s+/).length <= 3 && w.split(/[\s,.:…]+/).filter(Boolean).every((x) => EN.test(x) && x.length > 1 || /^\d+$/.test(x))) note({ check: "english", ...where, what: `"${w}"` });
      if (lang === "en" || mode === "light") await p.screenshot({ path: path.join(OUT, "shots", `${slug(url)}-${size}-${mode}-${lang}.jpg`), type: "jpeg", quality: 60 });
      await ctx.close();
      if (++done % 25 === 0) console.log(`${lang} look ${done}/${jobs.length}`);
    });
  }
  if (LANGS.includes("ro")) await say("en");

  if (PASSES.includes("act")) {
    const jobs = []; for (const [app, url] of pages) for (const size of WANT.filter((s) => s !== "900")) jobs.push({ app, url, size });
    await pool(jobs, async ({ app, url, size }) => {
      const where = { app, url, lang: "en", size, mode: "light" };
      const ctx = await open(size, "light"), p = await ctx.newPage(), errs = [];
      watch(p, errs);
      await p.goto(base + url, { waitUntil: "domcontentloaded", timeout: 20000 }); await settle(p);
      const start = p.url();
      // the first row of the page's own list
      const ROW = "main :is(tr[data-href],tr[hx-get],li[data-uid],li[data-feed],li[data-collection],[data-i],.list-row,.row-link,.task-row,.note-row,.plk-card,.snd-tile,.snd-row,.cst-item,.card[href],a.card,.entity-row,.tx-row,.contact-row,.explorer-row,.event-row,.habit-row)";
      // a row that has a ⋯ menu comes first (a summary bar above the list, such as Money's spending limits, has none)
      const first = async () => { const all = [...await p.$$(ROW), ...await p.$$(ROW.replace(/^main /, "#app "))]; for (const r of all) if (await r.$("cd-menu")) return r; return all[0] || null; };
      const row = await first(), rowMenu = !!(row && await row.$("cd-menu"));
      const menuOpen = () => p.evaluate(() => [...document.querySelectorAll(".cd-floats.is-open,[role=menu].is-open,.context-menu.is-open,.cd-popover.is-open")].some((m) => { const r = m.getBoundingClientRect(); return r.width > 20 && r.height > 20 && getComputedStyle(m).visibility !== "hidden"; }));
      const winOpen = () => p.evaluate(() => [...document.querySelectorAll(".modal,cd-window,dialog[open]")].some((m) => { const r = m.getBoundingClientRect(); return r.width > 50 && r.height > 50 && getComputedStyle(m).visibility !== "hidden"; }));
      const startWin = await winOpen();
      if (row && await row.isVisible()) {
        const box = await row.boundingBox();
        if (box && size !== "390") {
          await p.mouse.click(box.x + Math.min(box.width / 2, 120), box.y + box.height / 2, { button: "right" }); await p.waitForTimeout(400);
          if (!await menuOpen()) note({ check: "rightclick", ...where, what: "a right click on the first row opens no menu" });
          else { await p.keyboard.press("Escape"); await p.waitForTimeout(250); if (await menuOpen()) note({ check: "rightclick", ...where, what: "Escape leaves the row menu open" }); }
        }
        await p.goto(start, { waitUntil: "domcontentloaded" }); await settle(p);
        // Keep your place (Q6, QA-7): the list is scrolled down first, a row in view is opened, and Back must bring the place back.
        const scrolled = await p.evaluate(() => {
          const box = [document.scrollingElement, ...document.querySelectorAll(".main-shell-body,#tasks-body,.plk-main,#app")].find((e) => e && e.scrollHeight > e.clientHeight + 400);
          if (!box) return null;
          box.scrollTop = 300;
          return box.scrollTop;
        });
        await p.waitForTimeout(300);
        let again = null;
        for (const r of await p.$$(ROW.replace(/^main /, ":is(main,#app) "))) { const rb = await r.boundingBox(); if (rb && rb.y > 60 && rb.y + rb.height < SIZES[size].height && (!rowMenu || await r.$("cd-menu"))) { again = r; break; } }
        const b2 = again && await again.boundingBox();
        if (b2 && !startWin) {
          await p.mouse.click(b2.x + Math.min(b2.width / 2, 120), b2.y + b2.height / 2); await settle(p);
          const moved = p.url() !== start, win = await winOpen();
          if (!moved && !win) { /* a click may select or play; not a finding by itself */ }
          if (win && !moved) note({ check: "back", ...where, what: "the row opens a window that has no address of its own (Back leaves the page)" });
          if (moved || win) {
            await p.goBack({ waitUntil: "domcontentloaded" }).catch(() => {}); await settle(p);
            if (p.url() !== start) note({ check: "back", ...where, what: `Back after opening the first row lands on ${p.url().slice(base.length)}` });
            else if (await winOpen() && !startWin) note({ check: "back", ...where, what: "Back leaves the opened window on screen" });
            else if (scrolled) {
              const now = await p.evaluate(() => { const box = [document.scrollingElement, ...document.querySelectorAll(".main-shell-body,#tasks-body,.plk-main,#app")].find((e) => e && e.scrollHeight > e.clientHeight + 400); return box ? box.scrollTop : 0; });
              if (Math.abs(now - scrolled) > 40) note({ check: "keep", ...where, what: `Back after opening a row scrolls to ${Math.round(now)} instead of ${Math.round(scrolled)}` });
            }
          }
        }
      }
      if (startWin) { await p.keyboard.press("Escape"); await p.waitForTimeout(400); if (await winOpen() && !/new$|\/new\b/.test(url)) note({ check: "escape", ...where, what: "Escape does not close the window" }); }
      for (const e of new Set(errs)) note({ check: "error", ...where, what: e + " (while clicking)" });
      await ctx.close();
    });
  }

  if (PASSES.includes("fail")) {
    await pool(pages.map(([app, url]) => ({ app, url })), async ({ app, url }) => {
      const where = { app, url, lang: "en", size: "1440", mode: "light" };
      const ctx = await open("1440", "light"), p = await ctx.newPage();
      await p.goto(base + url, { waitUntil: "domcontentloaded", timeout: 20000 }).catch(() => {}); await settle(p);
      // from now on every data request fails, as when the server goes away; then the page reloads its data (its own way back to it)
      await p.route((u) => u.href.startsWith(base) && !u.pathname.startsWith("/static/") && /\/api\/|\/data\/|\/regions|\/rows|\/panel|\/summary/.test(u.pathname), (r) => r.fulfill({ status: 500, body: "{}", contentType: "application/json" }));
      await p.reload({ waitUntil: "domcontentloaded" }).catch(() => {}); await p.waitForTimeout(3500);
      const s = await p.evaluate(() => { const t = (document.querySelector("main,#app,.page") || document.body).innerText || "";
        return { loading: /\b(loading|se încarcă)\b/i.test(t), said: /could not|couldn't|can't|failed|went wrong|try again|retry|unreadable|did not|didn't|nu s-a putut|reîncearcă/i.test(t + (document.querySelector("cd-toast,.toast,.toasts") || {}).innerText), len: t.trim().length }; });
      if (s.loading && !s.said) note({ check: "failure", ...where, what: "with the server failing the page keeps saying Loading" });
      else if (!s.said && s.len < 40) note({ check: "failure", ...where, what: "with the server failing the page is blank and says nothing" });
      await p.screenshot({ path: path.join(OUT, "shots", `${slug(url)}-fail.jpg`), type: "jpeg", quality: 60 });
      await ctx.close();
    });
  }
  await browser.close();

  fs.writeFileSync(path.join(OUT, "findings.json"), JSON.stringify(findings, null, 1));
  // findings.md: one line per (check, page, what), with the sizes, modes and languages it was seen in
  const keyOf = (f) => `${f.check}\u0000${f.app}\u0000${f.url}\u0000${f.what.replace(/\d+(\.\d)?(:1|>\d+| of \d+| wide in \d+|×\d+)/g, "#")}`;
  const groups = new Map(); for (const f of findings) { const k = keyOf(f); if (!groups.has(k)) groups.set(k, { ...f, where: new Set() }); groups.get(k).where.add(`${f.lang} ${f.size} ${f.mode}`); }
  const byCheck = {}; for (const g of groups.values()) (byCheck[g.check] = byCheck[g.check] || []).push(g);
  let md = `# Curo sweep of ${base}\n\n${findings.length} findings, ${groups.size} distinct, ${pages.length} pages.\n\n`;
  for (const [check, gs] of Object.entries(byCheck).sort()) { md += `## ${check} (${gs.length})\n\n`;
    for (const g of gs.sort((a, b) => (a.app + a.url).localeCompare(b.app + b.url))) md += `- ${g.app} \`${g.url}\`: ${g.what} _(${[...g.where].slice(0, 4).join(", ")}${g.where.size > 4 ? ` +${g.where.size - 4}` : ""})_\n`;
    md += "\n"; }
  fs.writeFileSync(path.join(OUT, "findings.md"), md);
  console.log(`${findings.length} findings (${groups.size} distinct) in ${OUT}/findings.md`);
  for (const [check, gs] of Object.entries(byCheck).sort()) console.log(`  ${check}: ${gs.length}`);
})();
