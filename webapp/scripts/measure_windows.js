// Opens every window of a preview at 1280, 900 and 390 pixels, in English and Romanian, and names each row with more than one
// input and each text that is cut or leaves its row (rules/modals-and-inputs.md, M13). With ROWS=1 it also clicks every closed row and
// names each one that looks different once open: its height, its label, its chevron, or where and how its words are drawn (M13). Not part of the test suite: it needs a
// browser, and Playwright is no dependency of this repository.
// It also opens the plugins' windows, which scripts draw (Feeds, Tracker, Music: PLUGIN below), and in every View window names two rule
// breaks, which make it end with exit code 1 (rules/working-in-threads.md P7, István 2026-12-31):
//   kit      a control in a row that is not the kit's own: a hand-made button or select, or a box with its own border, beside
//            borderless rows (M5, M13: a choice is <cd-choice>, a yes or no <cd-switch>, a day <cd-date-field>, words a plain input)
//   picture  a picture or cover inside a View: a Picture row, a cover or picture button, a file input or an upload zone; pictures are
//            set from the window's ⋯ menu (cd.pictureEntries, István 2026-12-29), never from its body
//            (kit also names a Cancel in a View's footer: a View has Done alone, M1)
//   ./run.sh preview 8190                     (seeds Feeds, Tracker and Music too: scripts/seed_preview_plugins.py)
//   [PLAYWRIGHT=/path/to/node_modules/playwright] [CHROME=/path/to/chrome] node scripts/measure_windows.js http://127.0.0.1:8190
//   ONLY=plugins (or pages) opens only those; PICK=Feeds only the plugin windows whose name holds it; LANGS=en one language. In the cloud, require("playwright") finds the browser by itself.
// It changes the preview's language, so it refuses port 8000 and 8300, where the real servers run.
const base = (process.argv[2] || "http://127.0.0.1:8190").replace(/\/$/, "");
if (!/^http:\/\/(127\.0\.0\.1|localhost):(?!8000$|8300$)\d+$/.test(base)) { console.error("Give the address of a local preview, not port 8000 or 8300."); process.exit(2); }
const { chromium } = require(process.env.PLAYWRIGHT || "playwright");
const START = ["/", "/tasks", "/calendar", "/contacts", "/habits", "/finance/transactions", "/notebook", "/library", "/notebook/glossary", "/explorer",
  "/settings/labels", "/settings/holidays", "/settings/time-blocks", "/settings/finance-accounts", "/settings/library", "/settings/academic", "/published-lists",
  "/teaching", "/university", "/accounts", "/tasks/new", "/tasks/new?habit=1", "/events/new", "/contacts/new", "/contacts/new?kind=org", "/library/new", "/groups/new",
  "/finance/transactions/new", "/finance/accounts/new", "/notebook/glossary/new", "/settings/labels/new", "/settings/holidays/new", "/settings/time-blocks/new",
  "/settings/notebook?view=entry-types", "/settings/notebook?view=subjects", "/settings/notebook?view=fields"];
// The plugins' windows, which their scripts draw: each opened from the page as a person would (scripts/seed_preview_plugins.py gives
// them something to show). A step is [go, address] (an address may be a function run in the page that returns one), [click, css],
// [menu, css, item] (a click on css, then the menu item), [context, css, item] (a right click) or [run, function run in the page].
// An item is the icon name of a kit menu item (icon:pencil) or its English words, which the page translates.
const firstHref = (css) => `() => { const a = document.querySelector(${JSON.stringify(css)}); return a ? new URL(a.getAttribute("href"), location.href).pathname + new URL(a.getAttribute("href"), location.href).hash : null; }`;
const TRACKER_ITEM = [["go", "/curotrack"], ["go", firstHref("a[href*='#/collection/']")], ["go", "() => { const c = document.querySelector('.plk-card[data-uid]'); return c ? '/curotrack#/item/' + c.dataset.uid : null; }"]];
const PLUGIN = [
  ["Feeds: a feed's Details", ["go", "/curocast#/feeds"], ["context", "li[data-feed]", "icon:settings-2"]],
  ["Feeds: the collections a feed sits in", ["go", "/curocast#/feeds"], ["context", "li[data-feed]", "icon:layers"]],
  ["Feeds: a collection", ["go", "/curocast#/collections"], ["context", "li[data-collection]", "icon:pencil"]],
  ["Feeds: New collection", ["go", "/curocast#/collections"], ["run", "() => document.querySelector('[data-cst-new-collection]').click()"]],
  ["Feeds: reader settings", ["go", "/curocast#/feeds"], ["go", `async () => { const got = await (await fetch("/curocast/data/items?state=all", { headers: { "X-Requested-With": "fetch" } })).json();
      const side = await (await fetch("/curocast/data/side", { headers: { "X-Requested-With": "fetch" } })).json(); const pics = new Set(side.feeds.filter((f) => f.shape === "pictures").map((f) => f.uid));
      const it = got.items.find((i) => pics.has(i.source)); return it ? "/curocast#/read/" + it.uid : null; }`], ["click", ".cst-comic-bar button:has(use[href='#icon-a-large-small'])"]],
  ["Tracker: an entry's details", ...TRACKER_ITEM, ["click", "button[aria-label]:has(use[href='#icon-pencil'])"]],
  ["Tracker: an entry's Rate window", ...TRACKER_ITEM, ["click", ".plk-rating-pill"]],
  ["Tracker: an entry's progress", ...TRACKER_ITEM, ["click", ".plk-status-pill:not(.plk-rating-pill)"]],
  ["Tracker: a collection", ["go", "/curotrack"], ["go", firstHref("a[href*='#/collection/']")], ["context", "a[href*='#/collection/']", "icon:pencil"]],
  ["Tracker: New collection", ["go", "/curotrack#/settings"], ["run", "() => { const b = [...document.querySelectorAll('button')].find((x) => x.offsetParent && x.querySelector(\"use[href='#icon-plus']\") && /collection|colec/i.test(x.innerText)); if (b) b.click(); }"]],
  ["Tracker: Rating criteria", ["go", "/curotrack#/settings"], ["click", ":is(a,button,[role=button],[tabindex]):has(use[href='#icon-sliders-horizontal'])"]],
  ["Tracker: Genres", ["go", "/curotrack#/settings"], ["click", ":is(a,button,[role=button],[tabindex]):has(use[href='#icon-tags'])"]],
  ["Music: a song's details", ["go", "/sound#/songs"], ["context", "[data-i]", "Edit details…"]],
  ["Music: a playlist", ["go", "/sound#/playlists"], ["go", firstHref("a.snd-tile[href*='#/playlist/']")], ["menu", "button.icon-btn:has(use[href='#icon-more'])", "Edit"]],
  ["Music: New playlist", ["go", "/sound#/playlists"], ["run", "() => window.ccSound.playlistWindow()"]],
  ["Music: Add to playlist", ["go", "/sound#/songs"], ["context", "[data-i]", "Add to playlist…"]],
  ["Music: Genres", ["go", "/sound#/settings"], ["click", ":is(a,button,[role=button],[tabindex]):has(use[href='#icon-tags'])"]],
];
const shape = (u) => u.replace(/[0-9a-f]{8}-[0-9a-f-]{27}|[0-9a-f]{32}|\d+/g, "N");

// Runs in the page: what is wrong in the window on top.
const measure = function(only){
 const vis=e=>e&&e.getClientRects().length>0&&getComputedStyle(e).visibility!=='hidden'&&!e.closest('.sr-only,[hidden]');
 const roots=[...document.querySelectorAll('.modal')].filter(vis);const m=roots.pop()||document.querySelector('.explorer-info');if(!m)return null;
 const out={title:(m.querySelector('h1,h2,.modal-title')||{innerText:''}).innerText.slice(0,40),multi:[],over:[],wrap:[],kit:[],picture:[]};
 const body=m.querySelector('.modal-body')||m;const txt=e=>(e.value!==undefined&&e.value!==''&&typeof e.value==='string'&&/INPUT|TEXTAREA/.test(e.nodeName)?e.value:(e.innerText||e.placeholder||e.getAttribute('aria-label')||'')).trim().replace(/\s+/g,' ').slice(0,60);
 // one entry per control
 const CTRL='cd-date-field,cd-time-field,.dtf,.multiselect-trigger,.custom-select,.snd-select,.plk-select,cd-stepper,cd-switch,cd-tags,cd-look,.look-trigger,cd-segmented,cd-search-field,input,textarea,select';
 let c=[...body.querySelectorAll(CTRL)].filter(vis).filter(e=>!e.matches('input[type=hidden],input[type=radio],input[type=file]'));
 c=c.filter(e=>!c.some(o=>o!==e&&o.contains(e)));
 c=c.filter(e=>!e.closest('.toolbar,.iv-tools,[role=toolbar],.player,.table-scroll thead'));
 const seen=new Set();
 const name=e=>e.getAttribute('name')||(e.querySelector&&e.querySelector('[name]')||{name:''}).name||e.getAttribute('aria-label')||e.className||e.nodeName;
 for(const r of body.querySelectorAll('.vi-row,.vf-part')){if(only&&!r.matches('.aud-row'))continue;const k=c.filter(e=>e.closest('.vi-row,.vf-part')===r);if(k.length>1){k.forEach(e=>seen.add(e));out.multi.push('ROW '+txt(r.querySelector('.vi-k')||r).slice(0,24)+': '+k.map(e=>String(name(e)).slice(0,24)).join(' + '))}}
 const pane=e=>e.closest('.find-side,.find-main,.modal-split-side,.modal-split-main,.modal-split > *,.find-cols > *,.add-details,.add-search');
 const used=new Set();
 for(const a of c){if(seen.has(a)||used.has(a))continue;const A=a.getBoundingClientRect();const same=c.filter(b=>{if(b===a||seen.has(b)||pane(a)!==pane(b))return false;const R=b.getBoundingClientRect();const o=Math.min(A.bottom,R.bottom)-Math.max(A.top,R.top);return o>Math.min(A.height,R.height)*.5});
  if(same.length){[a,...same].forEach(x=>used.add(x));out.multi.push('SIDE '+[a,...same].map(e=>String(name(e)).slice(0,24)).join(' + '))}}
 const mr=m.getBoundingClientRect();
 for(const e of m.querySelectorAll('*')){if(!vis(e)||e.closest('svg,.toast,cd-menu template')||e.matches('input,textarea,.ProseMirror,iframe,video,canvas'))continue;const cs=getComputedStyle(e);if(cs.position==='absolute'&&(e.clientWidth<=2))continue;const r=e.getBoundingClientRect();if(r.width<3)continue;
  const own=[...e.childNodes].some(n=>n.nodeType===3&&n.textContent.trim());
  if(cs.display!=='inline'&&!(e.matches('.vi-row')&&cs.overflowX==='visible'&&e.scrollWidth-e.clientWidth<=8)&&e.scrollWidth>e.clientWidth+1&&e.clientWidth>0&&!e.matches('.table-scroll,.md-field *,.modal-body *[data-scroll-x]')){const kids=[...e.children].some(k=>vis(k)&&k.scrollWidth>k.clientWidth+1&&getComputedStyle(k).display!=='inline'&&k.clientWidth>0);if(!kids&&!(cs.textOverflow==='ellipsis'&&!e.closest('.vi-k,.btn,button,.look-row,.multiselect-trigger')))out.over.push((cs.overflowX==='visible'?'SPILL ':'CUT ')+(e.className&&e.className.baseVal===undefined?'.'+String(e.className).split(' ')[0]:e.nodeName)+' «'+txt(e)+'» '+(e.scrollWidth-e.clientWidth)+'px')}
  const card=e.closest('.vi-rows,.card,.detail-section-body');if(card&&card!==e){const R=card.getBoundingClientRect();if(r.right>R.right+1.5&&!e.closest('.table-scroll'))out.over.push('OUT .'+String(e.className).split(' ')[0]+' «'+txt(e)+'» '+Math.round(r.right-R.right)+'px')}
  if(own&&e.matches('.vi-k,.btn,.btn *,label,h1,th,.multiselect-trigger *,.vi-k *,.field > label')){const g=document.createRange();g.selectNodeContents(e);const tops=new Set([...g.getClientRects()].filter(x=>x.width>1).map(x=>Math.round(x.top/8)));const lh=parseFloat(cs.lineHeight)||20;const H=g.getBoundingClientRect().height;if(H>lh*1.7&&!e.closest('.switch-row p'))out.wrap.push((e.closest('.vi-k')?'LABEL':e.nodeName)+' «'+txt(e)+'»')}
 }
 // Only in a View window: the kit's controls and no pictures (the two rule breaks that end the run with exit code 1).
 if(m.dataset.modalKind==='view'){
  const KIT='cd-choice,cd-switch,cd-date-field,cd-date-time-field,cd-time-field,cd-stepper,cd-tags,cd-look,cd-parts,cd-slider,cd-segmented,cd-search-field,cd-recurrence,cd-reminders,cd-pill,cd-menu,.multiselect-trigger,.dtf,.look-trigger';
  const ROW='.vi-row,.vf-row,cd-row,[data-vf-row]';
  const label=e=>{const r=e.closest(ROW);return r?txt(r.querySelector('.vi-k')||r).slice(0,24):'(body)'};
  const what=e=>e.nodeName.toLowerCase()+(e.className&&typeof e.className==='string'&&e.className.trim()?'.'+e.className.trim().split(/\s+/).join('.'):'');
  const framed=e=>{const cs=getComputedStyle(e);const line=['Top','Right','Bottom','Left'].some(k=>parseFloat(cs['border'+k+'Width'])>0&&cs['border'+k+'Style']!=='none'&&!/rgba\(.*,\s*0\)$|transparent/.test(cs['border'+k+'Color']));return line||(cs.boxShadow&&cs.boxShadow!=='none'&&!/inset/.test(cs.boxShadow))};
  const PICWORDS=/\b(picture|cover|image|photo|poz[ăa]|copert[ăa]|imagine|fotografie)\b/i;
  for(const e of body.querySelectorAll('button,select,a.btn,[role=button],input,textarea')){
   if(!vis(e)||e.closest(KIT)||e.closest('.vi-k,.vi-v,.vf-v,.vf-add-detail,.toolbar,[role=toolbar],.cd-table-row,.cst-ticks')||e.matches('input[type=hidden],input[type=checkbox],input[type=radio]'))continue;
   const row=e.closest(ROW);
   if(e.matches('input[type=file]')){out.picture.push('FILE '+label(e)+': '+what(e));continue}
   const words=(e.getAttribute('aria-label')||'')+' '+(e.title||'')+' '+(e.innerText||'');
   if(e.matches('button,a,[role=button]')&&(e.querySelector('img,cd-picture')||PICWORDS.test(words))){out.picture.push('BUTTON '+label(e)+': '+what(e)+' «'+txt(e)+'»');continue}
   if(e.matches('button,a.btn,[role=button]')&&!e.matches('.icon-btn')&&(row||e.matches('.btn'))){out.kit.push('BUTTON '+label(e)+': '+what(e)+' «'+txt(e)+'»'+(framed(e)?' (own border)':''));continue}
   if(e.matches('select')){out.kit.push('SELECT '+label(e)+': '+what(e));continue}
   if(row&&e.matches('input,textarea')&&framed(e))out.kit.push('BOX '+label(e)+': '+what(e)+' has its own border');
  }
  for(const e of body.querySelectorAll('cd-picture,cd-upload,cd-uploads,cd-page-drop,[data-upload-zone],.drop-zone')){if(vis(e))out.picture.push('UPLOAD '+label(e)+': '+what(e))}
  for(const k of body.querySelectorAll('.vi-k')){if(vis(k)&&PICWORDS.test(k.innerText))out.picture.push('ROW '+txt(k).slice(0,24))}
  // A View has Done alone in its footer (M1, M13): Cancel beside it is the footer of a form.
  const cancelWord=(window.t?window.t('Cancel'):'Cancel');for(const e of m.querySelectorAll('.modal-footer button, .modal-footer a')){if(vis(e)&&!e.matches('.modal-done')&&e.innerText.trim()===cancelWord){out.kit.push('FOOTER Cancel beside Done');break}}
 }
 for(const k of ['over','wrap','kit','picture'])out[k]=[...new Set(out[k])];return out;};

// Runs in the page: where a row's label and words sit, and how the words look. An open row is measured on its input.
const rowLook = function(row){
 const cs=(e)=>getComputedStyle(e);
 const words=(e)=>{ if(!e)return null;
  if(/INPUT|TEXTAREA/.test(e.nodeName)){const r=e.getBoundingClientRect(),s=cs(e),pad=(a,b)=>parseFloat(s[a])+parseFloat(s[b]);
   const lh=parseFloat(s.lineHeight)||(e.nodeName==='INPUT'?r.height-pad('paddingTop','paddingBottom')-pad('borderTopWidth','borderBottomWidth'):parseFloat(s.fontSize)*1.34);
   return {x:r.left+pad('borderLeftWidth','paddingLeft'),y:e.nodeName==='INPUT'?r.top+(r.height-lh)/2:r.top+pad('borderTopWidth','paddingTop'),font:s.fontSize+' '+s.fontWeight,color:e.value?s.color:cs(e,'::placeholder').color}}
  const t=[...e.querySelectorAll('*'),e].map(x=>[...x.childNodes].find(n=>n.nodeType===3&&n.textContent.trim())).find(Boolean);if(!t)return null;
  const g=document.createRange();g.selectNodeContents(t);const r=g.getClientRects()[0];if(!r)return null;const s=cs(t.parentElement),lh=parseFloat(s.lineHeight)||r.height;
  return {x:r.left,y:r.top+(r.height-lh)/2,font:s.fontSize+' '+s.fontWeight,color:s.color}};
 const ed=row.matches('.is-open')&&row.querySelector(':scope > .vf-editor');
 const v=ed?words([...ed.querySelectorAll('input:not([type=hidden]):not([type=checkbox]):not([type=radio]),textarea,.ms-summary,.parts-text,.look-name,.tiptap p')].find(x=>x.getClientRects().length)):words(row.querySelector(':scope > .vf-v'));
 const k=row.querySelector('.vi-k'),R=row.getBoundingClientRect(),K=k&&k.getBoundingClientRect();
 const c=[...row.querySelectorAll('.vf-chev, .vf-inline .filter-caret, .vf-inline .dtf-btn')].find((x)=>x.getClientRects().length&&!x.closest('[hidden]')),C=c&&c.getBoundingClientRect();
 return {h:R.height,k:K?[K.left,K.top]:null,v,c:C?[C.left,C.top]:null};
};
const rowChange=(a,b)=>{const d=[],n=(x)=>Math.round(x*10)/10,far=(x,y)=>Math.abs(x-y)>0.5;
 if(far(a.h,b.h))d.push('height '+n(b.h-a.h));
 if(a.k&&b.k&&(far(a.k[0],b.k[0])||far(a.k[1],b.k[1])))d.push('label moves');
 if(a.v&&b.v){if(far(a.v.x,b.v.x))d.push('words x '+n(b.v.x-a.v.x));if(far(a.v.y,b.v.y))d.push('words y '+n(b.v.y-a.v.y));if(a.v.font!==b.v.font)d.push(a.v.font+' → '+b.v.font);if(a.v.color!==b.v.color)d.push('colour')}
 else if(a.v||b.v)d.push('words '+(a.v?'gone':'appear'));
 if(a.c&&b.c&&(far(a.c[0],b.c[0])||far(a.c[1],b.c[1])))d.push('chevron moves');else if(!a.c!==!b.c)d.push('chevron '+(a.c?'gone':'appears'));return d};

(async () => {
  const browser = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
  const page = await browser.newPage();
  const say = (lang) => page.evaluate((l) => { const f = new FormData(); f.append("language", l); return fetch("/settings/language/interface", { method: "POST", body: f }).then(() => 0); }, lang);
  const total = { windows: 0, missed: 0, multi: 0, over: 0, wrap: 0, kit: 0, picture: 0, rows: 0, opened: 0 };
  // Each closed row of the window on top, clicked and put back with Esc: the rows that look different once open.
  const clickRows = async (lang, width, url) => {
    const n = await page.evaluate(() => { const m = [...document.querySelectorAll(".modal")].filter((x) => x.offsetParent).pop();
      window.__rows = m ? [...m.querySelectorAll("[data-vf-row]:not(.is-open):not([data-always])")].filter((r) => r.offsetParent && r.querySelector(":scope > .vf-v")) : []; return window.__rows.length; });
    let changed = 0;
    for (let i = 0; i < n; i++) {
      const before = await page.evaluate(([f, i]) => { const r = window.__rows[i]; return r && r.isConnected && r.offsetParent ? { label: (r.querySelector(".vi-k") || r).innerText.trim(), look: eval("(" + f + ")")(r) } : null; }, [rowLook.toString(), i]);
      if (!before) continue;
      await page.evaluate((i) => window.__rows[i].querySelector(":scope > .vf-v").click(), i);
      await page.waitForTimeout(250);
      const after = await page.evaluate(([f, i]) => { const r = window.__rows[i]; return r.matches(".is-open") ? eval("(" + f + ")")(r) : null; }, [rowLook.toString(), i]);
      await page.keyboard.press("Escape");
      await page.waitForTimeout(150);
      if (!after) continue;
      total.opened += 1;
      const d = rowChange(before.look, after);
      if (d.length) { changed += 1; console.log(`${lang} ${width} ${url}: row ${before.label} changes: ${d.join("; ")}`); }
      if (!(await page.evaluate(() => [...document.querySelectorAll(".modal")].some((x) => x.offsetParent)))) break; // Esc closed the window
    }
    return changed;
  };
  // The server's windows: every page of START and every window its links open.
  const pages = async (lang) => {
    const seen = new Set(), queue = [...START];
    while (queue.length) {
      const url = queue.shift();
      if (seen.has(shape(url)) || /\/delete|\/settings\/backups/.test(url)) continue;
      seen.add(shape(url));
      const got = await page.evaluate(async (u) => {
        const r = await fetch(u);
        if (!r.ok || !/html/.test(r.headers.get("content-type") || "")) return null;
        const d = new DOMParser().parseFromString(await r.text(), "text/html");
        return { window: !!d.querySelector("cd-window#modal-target"), links: [...d.querySelectorAll("[data-modal]")].map((a) => a.getAttribute("data-modal") || a.getAttribute("href") || "").filter((h) => h.startsWith("/")) };
      }, url);
      if (!got) continue;
      queue.push(...got.links);
      if (!got.window) continue;
      try {
        await page.goto(base + "/settings/labels");
        await page.evaluate((u) => cd.window.open(u), url);
        await page.waitForSelector("#modal-overlay.is-open", { timeout: 4000 });
      } catch (e) { console.log(`${lang} ${url}: did not open`); continue; }
      total.windows += 1;
      await report(lang, url);
    }
  };
  const KINDS = ["multi", "over", "wrap", "kit", "picture"];
  const report = async (lang, url) => {
    for (const width of [1280, 900, 390]) {
      await page.setViewportSize({ width, height: 900 });
      await page.waitForTimeout(400);
      const found = await page.evaluate(measure);
      for (const kind of KINDS) for (const line of (found || {})[kind] || []) { total[kind] += 1; console.log(`${lang} ${width} ${url}: ${kind} ${line}`); }
      if (process.env.ROWS) total.rows += await clickRows(lang, width, url);
    }
    await page.setViewportSize({ width: 1280, height: 900 });
  };
  const windowOpen = () => page.evaluate(() => [...document.querySelectorAll(".modal")].some((x) => x.offsetParent));
  // A menu item of the menu on top: by its icon (icon:pencil) or by its English words, translated by the page.
  const pickItem = (item) => page.evaluate((item) => {
    const panel = [...document.querySelectorAll(".action-menu-panel")].filter((x) => x.getClientRects().length).pop();
    if (!panel) return false;
    const words = item.startsWith("icon:") ? null : (window.t ? window.t(item) : item);
    const it = [...panel.querySelectorAll("[role^=menuitem]")].find((x) => (words ? x.innerText.trim() === words || x.innerText.trim() === item : x.querySelector(`use[href="#icon-${item.slice(5)}"]`)));
    if (it) it.click();
    return !!it;
  }, item);
  const visibleOne = (css) => page.evaluate((css) => { const all = [...document.querySelectorAll(css)].filter((x) => x.getClientRects().length && !x.closest(".modal"));
    window.__hit = all.sort((a, b) => a.getBoundingClientRect().width * a.getBoundingClientRect().height - b.getBoundingClientRect().width * b.getBoundingClientRect().height)[0]; return !!window.__hit; }, css);
  const step = async ([kind, a, b]) => {
    if (kind === "go") {
      const to = typeof a === "string" && a.startsWith("/") ? a : await page.evaluate(`(${a})()`);
      if (!to) return "nothing to go to";
      await page.goto(base + to);
      await page.waitForLoadState("networkidle").catch(() => 0);
      await page.waitForTimeout(500);
      return "";
    }
    if (kind === "run") { await page.evaluate(`(${a})()`); await page.waitForTimeout(500); return ""; }
    if (kind === "item") return (await pickItem(a)) ? "" : `no menu item ${a}`;
    for (let i = 0; i < 10 && !(await visibleOne(a)); i++) await page.waitForTimeout(300);
    if (!(await visibleOne(a))) return `nothing matches ${a}`;
    if (kind === "click") { await page.evaluate(() => window.__hit.click()); await page.waitForTimeout(500); return ""; }
    const box = await page.evaluate(() => { const r = window.__hit.getBoundingClientRect(); return { x: r.left + Math.min(20, r.width / 2), y: r.top + r.height / 2 }; });
    if (kind === "context") await page.mouse.click(box.x, box.y, { button: "right" });
    else await page.mouse.click(box.x, box.y); // menu: its trigger
    await page.waitForTimeout(300);
    return (await pickItem(b)) ? "" : `no menu item ${b}`;
  };
  // Closes every window: Escape, and a question to discard what changed is answered Discard.
  const closeAll = async () => {
    for (let i = 0; i < 6 && (await windowOpen()); i++) {
      await page.keyboard.press("Escape");
      await page.waitForTimeout(250);
      await page.evaluate(() => { const q = [...document.querySelectorAll('.modal[data-modal-kind="question"]')].filter((x) => x.offsetParent).pop(); const d = q && q.querySelector(".modal-footer .btn.danger, .modal-footer .btn-primary"); if (d) d.click(); });
    }
  };
  const langs = (process.env.LANGS || "en,ro").split(",");
  for (const lang of langs) {
    await page.goto(base + "/settings/general");
    await say(lang);
    if (process.env.ONLY !== "plugins") await pages(lang);
    if (process.env.ONLY === "pages") continue;
    for (const [name, ...steps] of PLUGIN.filter(([name]) => name.includes(process.env.PICK || ""))) {
      let why = "";
      for (const s of steps) { why = await step(s); if (why) break; }
      if (!why) { for (let i = 0; i < 12 && !(await windowOpen()); i++) await page.waitForTimeout(250); if (!(await windowOpen())) why = "no window came"; }
      if (why) { total.missed += 1; console.log(`${lang} ${name}: did not open (${why})`); await closeAll(); continue; }
      total.windows += 1;
      await report(lang, name);
      await closeAll();
    }
  }
  await page.goto(base + "/settings/general");
  await say("en");
  await browser.close();
  console.log(`${total.windows} windows opened` + (total.missed ? ` (${total.missed} plugin windows did not open)` : "") + `; rows with several inputs ${total.multi}, texts cut or spilling ${total.over}, labels on two lines ${total.wrap}` + (process.env.ROWS ? `; rows clicked ${total.opened}, rows that look different once open ${total.rows}` : "")
    + `; in View windows: controls that are not the kit's ${total.kit}, pictures in the body ${total.picture}`);
  if (total.kit || total.picture || total.missed) process.exitCode = 1;
})();
