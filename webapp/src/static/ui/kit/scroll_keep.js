// Where a page was scrolled survives its reload (István 2027-01-01: after Done, the list you were deep in, not its top).
// A page whose list scrolls inside a box (#tasks-body, .main-shell-body...) loses that box's place when a save reloads it or
// Back loads it again: the browser puts back only the window's own scroll. This keeps the boxes' places per address in
// sessionStorage as the page is left, and puts them back when the same address loads by a reload or by Back and Forward,
// or right after cd.scrollKeep.next() (a save that loads the same address again). Pages that draw themselves (the players,
// Curotrack) keep their place with cd.searchKeep.
//
//   cd.scrollKeep.next()   the next load of this address is the same page again: put its scroll back
(function () {
  "use strict";
  const KEY = "cd-box-scroll", NEXT = "cd-box-scroll-next";
  const here = () => {
    const u = new URL(location.href);
    u.searchParams.delete("open"); // an open window's address is the page's own
    return u.pathname + u.search + u.hash;
  };
  const read = (key) => { try { return JSON.parse(sessionStorage.getItem(key) || "null"); } catch (e) { return null; } };
  const write = (key, value) => { try { sessionStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* storage blocked */ } };

  // The boxes worth keeping: a scrolled element outside the windows, named by its id or as the page's main body.
  function nameOf(el) {
    if (el.id) return "#" + CSS.escape(el.id);
    if (el.classList.contains("main-shell-body")) return ".main-shell-body";
    return "";
  }
  function boxes() {
    const out = {};
    document.querySelectorAll("body [id], body .main-shell-body").forEach((el) => {
      if (!el.scrollTop || el.closest("#modal-overlay, dialog, .cd-floating")) return;
      const name = nameOf(el);
      if (name && !(name in out)) out[name] = el.scrollTop;
    });
    return out;
  }
  function save() {
    const kept = read(KEY) || {};
    const found = boxes();
    if (Object.keys(found).length) kept[here()] = found; else delete kept[here()];
    const keys = Object.keys(kept);
    if (keys.length > 40) keys.slice(0, keys.length - 40).forEach((k) => delete kept[k]);
    write(KEY, kept);
  }
  window.addEventListener("pagehide", save);

  // The page's rows can arrive a moment later (a region, pictures): up to two seconds to reach the place, and a wheel,
  // touch or key of the reader's own stops it.
  function restore(places) {
    const started = Date.now();
    let timer = 0;
    const stop = () => { clearInterval(timer); ["wheel", "touchstart", "keydown", "pointerdown"].forEach((t) => window.removeEventListener(t, stop, true)); };
    const step = () => {
      let left = 0;
      Object.entries(places).forEach(([name, y]) => {
        const el = document.querySelector(name);
        if (!el) { left += 1; return; }
        if (Math.abs(el.scrollTop - y) >= 2) { el.scrollTop = y; if (Math.abs(el.scrollTop - y) >= 2) left += 1; }
      });
      if (!left || Date.now() - started > 2000) stop();
    };
    ["wheel", "touchstart", "keydown", "pointerdown"].forEach((t) => window.addEventListener(t, stop, true));
    timer = setInterval(step, 60);
    step();
  }
  function arrived() {
    let how = "";
    try { how = (performance.getEntriesByType("navigation")[0] || {}).type || ""; } catch (e) { /* no timing */ }
    const next = read(NEXT);
    if (next) sessionStorage.removeItem(NEXT);
    if (how !== "reload" && how !== "back_forward" && next !== here()) return;
    const places = (read(KEY) || {})[here()];
    if (places) restore(places);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", arrived, { once: true }); else arrived();

  window.cd = window.cd || {};
  window.cd.scrollKeep = { next: () => write(NEXT, here()) };
})();
