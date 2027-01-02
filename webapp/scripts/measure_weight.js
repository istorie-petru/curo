// Q7 Light pages (QA-8): what each page of a preview sends on a first visit, by kind (HTML, script, style, picture, font), how
// much of its script and style the page leaves unused at load, and every picture sent at more than twice the size it is shown.
// Not part of the test suite: it needs a browser (laws L7). Pages are the sweep's list (scripts/sweep.js).
//
//   ./run.sh preview 8390
//   node scripts/measure_weight.js http://127.0.0.1:8390 [ONLY=<words>]
//
// Targets (docs/laws.md Q7): at most 250 KB of unused script and 100 KB of unused style at first load, no picture over 2x.
const fs = require("fs");
const path = require("path");
const base = (process.argv[2] || "http://127.0.0.1:8390").replace(/\/$/, "");
if (!/^http:\/\/(127\.0\.0\.1|localhost):\d+$/.test(base)) { console.error("Give the address of a local preview."); process.exit(2); }
const { chromium } = require(process.env.PLAYWRIGHT || "playwright");
const sweep = fs.readFileSync(path.join(__dirname, "sweep.js"), "utf8");
const ONLY = (process.env.ONLY || "").split(/[ ,]+/).filter(Boolean);
const pages = [...new Set([...sweep.matchAll(/\["([^"]+)", "(\/[^"]*)"\]/g)].map((m) => m[2]))]
  .filter((u) => !/\/new$|\/edit$/.test(u) && (!ONLY.length || ONLY.some((w) => u.includes(w))));
const kb = (n) => Math.round(n / 1024);

(async () => {
  const browser = await chromium.launch();
  const rows = [], big = [];
  for (const url of pages) {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const page = await ctx.newPage();
    const sent = { document: 0, script: 0, stylesheet: 0, image: 0, font: 0, other: 0 };
    page.on("response", async (r) => {
      if (!r.url().startsWith(base)) return;
      const kind = r.request().resourceType();
      const body = await r.body().catch(() => null);
      if (body) sent[kind in sent ? kind : "other"] += body.length;
    });
    const cdp = await ctx.newCDPSession(page);
    await cdp.send("Profiler.enable"); await cdp.send("Profiler.startPreciseCoverage", { callCount: false, detailed: true });
    const sheets = new Map();
    cdp.on("CSS.styleSheetAdded", (e) => { if ((e.header.sourceURL || "").startsWith(base)) sheets.set(e.header.styleSheetId, e.header.length); });
    await cdp.send("DOM.enable"); await cdp.send("CSS.enable"); await cdp.send("CSS.startRuleUsageTracking");
    try { await page.goto(base + url, { waitUntil: "networkidle", timeout: 20000 }); } catch (e) { /* counted as far as it got */ }
    const js = (await cdp.send("Profiler.takePreciseCoverage")).result;
    let jsUnused = 0;
    for (const s of js) {
      if (!s.url.startsWith(base)) continue;
      const size = Math.max(0, ...s.functions.flatMap((f) => f.ranges.map((r) => r.endOffset)));
      const unused = s.functions.flatMap((f) => f.ranges.filter((r) => r.count === 0)).reduce((n, r) => n + (r.endOffset - r.startOffset), 0);
      jsUnused += Math.min(size, unused);
    }
    const css = (await cdp.send("CSS.stopRuleUsageTracking")).ruleUsage;
    const usedCss = css.filter((r) => r.used && sheets.has(r.styleSheetId)).reduce((n, r) => n + (r.endOffset - r.startOffset), 0);
    const cssUnused = Math.max(0, [...sheets.values()].reduce((n, l) => n + l, 0) - usedCss);
    const pictures = await page.evaluate(() => [...document.images].filter((i) => i.complete && i.naturalWidth && i.clientWidth)
      .map((i) => ({ src: i.currentSrc.replace(location.origin, ""), natural: i.naturalWidth, shown: i.clientWidth }))
      .filter((p) => p.natural > 2 * p.shown * (window.devicePixelRatio || 1)));
    for (const p of pictures) big.push(`${url}: ${p.src} is ${p.natural} px wide, shown at ${p.shown}`);
    rows.push({ url, html: kb(sent.document), js: kb(sent.script), css: kb(sent.stylesheet), img: kb(sent.image), font: kb(sent.font),
                jsUnused: kb(jsUnused), cssUnused: kb(cssUnused) });
    await ctx.close();
  }
  await browser.close();
  console.log("page".padEnd(34), "html", "  js", " css", " img", "font", "js unused", "css unused");
  for (const r of rows) console.log(r.url.slice(0, 33).padEnd(34), String(r.html).padStart(4), String(r.js).padStart(4), String(r.css).padStart(4),
    String(r.img).padStart(4), String(r.font).padStart(4), String(r.jsUnused).padStart(9), String(r.cssUnused).padStart(10));
  const over = rows.filter((r) => r.jsUnused > 250 || r.cssUnused > 100).length;
  console.log(`\n${rows.length} pages (KB); ${over} over Q7's unused targets (250 KB script, 100 KB style); ${big.length} pictures sent over 2x`);
  for (const b of big) console.log("  " + b);
})();
