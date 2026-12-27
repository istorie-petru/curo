// Search that survives Back (István 2026-12-27): a page that searches as you type (Curoread and the other players, Curotrack,
// Curosound, Curocast) keeps the words in its own address, so Back, Forward and a reload bring the search back with its
// results, and every address remembers where it was scrolled. Pages whose search is a form already keep ?q= in the address.
//
//   cd.searchKeep.read()        the words in the address: ?q= in the hash's own query (#/search?q=…), else the page's ?q=
//   cd.searchKeep.write(q)      puts them there without a new history entry (replaceState), or takes them away when empty
//   cd.searchKeep.traverse()    true while the page in view was reached by Back or Forward, not by a click
//   cd.searchKeep.restore()     scrolls to where this address was left; waits a little for results that arrive later
//   cd.searchKeep.scrollIn(el)  the page scrolls inside el (Curosound's view), not the window
(function () {
  "use strict";
  const KEY = "cd-scroll-kept";
  const here = () => location.pathname + location.search + location.hash;
  const hashParts = (hash) => {
    const [path, query = ""] = (hash || "").replace(/^#/, "").split("?");
    return { path, params: new URLSearchParams(query) };
  };
  const inHash = () => location.hash.startsWith("#/");

  function read() {
    if (inHash()) return hashParts(location.hash).params.get("q") || "";
    return new URLSearchParams(location.search).get("q") || "";
  }
  function addressWith(q) {
    if (inHash()) {
      const { path, params } = hashParts(location.hash);
      if (q) params.set("q", q); else params.delete("q");
      const rest = params.toString();
      return location.pathname + location.search + "#" + path + (rest ? "?" + rest : "");
    }
    const params = new URLSearchParams(location.search);
    if (q) params.set("q", q); else params.delete("q");
    const rest = params.toString();
    return location.pathname + (rest ? "?" + rest : "") + location.hash;
  }
  function write(q) {
    const to = addressWith(String(q || "").trim());
    if (to !== here()) history.replaceState(history.state, "", to);
  }

  // Back and Forward: the Navigation API names them where the browser has it; elsewhere a history step that no link click
  // started is one. A page opened by Back from another page (a full load) counts too, for its first drawing.
  let traversedTo = "", clickedAt = 0;
  try {
    const nav = performance.getEntriesByType("navigation")[0];
    if (nav && nav.type === "back_forward") traversedTo = location.href;
  } catch (e) { /* no timing: a plain load */ }
  if (window.navigation && typeof window.navigation.addEventListener === "function") {
    window.navigation.addEventListener("navigate", (e) => {
      if (e.navigationType === "traverse") traversedTo = e.destination.url;
      else if (e.navigationType === "push") traversedTo = "";
    });
  } else {
    document.addEventListener("click", (e) => { if (e.target.closest && e.target.closest("a[href]")) clickedAt = Date.now(); }, true);
    window.addEventListener("popstate", () => { traversedTo = Date.now() - clickedAt > 500 ? location.href : ""; });
  }
  // The words typed after arriving belong to the same visit: the address changed by write() is still the one Back reached.
  const traverse = () => !!traversedTo && (traversedTo === location.href || hashParts(new URL(traversedTo).hash).path === hashParts(location.hash).path);

  // Where each address was left, for this tab (sessionStorage), the last 60 kept.
  let kept = {};
  try { kept = JSON.parse(sessionStorage.getItem(KEY) || "{}"); } catch (e) { kept = {}; }
  let saveTimer = 0, restoring = 0, area = null;
  const scroller = () => (area && area.isConnected ? area : document.scrollingElement);
  function save() {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => {
      if (restoring) return;
      kept[here()] = scroller().scrollTop;
      const keys = Object.keys(kept);
      if (keys.length > 60) keys.slice(0, keys.length - 60).forEach((k) => delete kept[k]);
      try { sessionStorage.setItem(KEY, JSON.stringify(kept)); } catch (e) { /* storage blocked: Back starts at the top */ }
    }, 120);
  }
  document.addEventListener("scroll", (e) => { if (e.target === document || e.target === scroller()) save(); }, { capture: true, passive: true });

  // The page's own drawing comes first; results that arrive later (a source's answer) get up to two seconds to fill the page.
  function restore() {
    const y = kept[here()] || 0;
    const box = scroller();
    clearInterval(restoring);
    if (!y) { box.scrollTop = 0; restoring = 0; return; }
    const started = Date.now();
    const stop = () => { clearInterval(restoring); restoring = 0; ["wheel", "touchstart", "keydown", "pointerdown"].forEach((t) => window.removeEventListener(t, stop, true)); };
    ["wheel", "touchstart", "keydown", "pointerdown"].forEach((t) => window.addEventListener(t, stop, true));
    const step = () => {
      box.scrollTop = y;
      if (Math.abs(box.scrollTop - y) < 2 || Date.now() - started > 2000) stop();
    };
    restoring = setInterval(step, 50);
    step();
  }

  // A header search that hands its words to the page's own field (data-header-mirror, Pineart) shows the words the page took
  // from the address: on load, and after Back or Forward drew another page.
  function showInHeader() {
    document.querySelectorAll("[data-header-form][data-header-mirror]").forEach((form) => {
      const field = form.querySelector("[data-header-search]");
      const q = read();
      if (!field || field.value === q || document.activeElement === field) return;
      field.value = q;
      const clear = form.querySelector("[data-header-clear]");
      if (clear) clear.hidden = !q;
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", showInHeader, { once: true }); else showInHeader();
  window.addEventListener("hashchange", () => setTimeout(showInHeader, 0));

  window.cd = window.cd || {};
  window.cd.searchKeep = { read, write, traverse, restore, scrollIn: (el) => { area = el; } };
})();
