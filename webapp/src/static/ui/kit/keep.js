// Where you were, kept (István 2027-01-01: "a more universal problem, on all the webapps ... a standardized and easy way").
// One part for every page, drawn by the server or by a script: after Done, after a save that reloads, after Back or Forward,
// the list is as long as it was and scrolled where it was. It keeps, per address and for this tab (sessionStorage), the
// place of the window or the page's scrolling box, of every other scrolled box (#tasks-body, .main-shell-body...), and the
// length of every list that grows (Load more, Show more, endless scroll).
//
// A page drawn by the server needs nothing: a reload or Back puts its boxes back by itself. A page drawn by a script:
//
//   cd.keep.scrollIn(el)                the page scrolls inside el, not the window
//   cd.keep.list(name, { count, more }) a list that grows: count() says how many rows it shows, more() brings the next
//                                       part (it may return a promise) and answers false when there is no more
//   cd.keep.restore()                   each time the page's first rows are drawn after arriving at an address: after Back,
//                                       Forward or a reload the lists grow back and it scrolls to where the address was left;
//                                       after a click it starts at the top
//   cd.keep.hold(redraw)                draws the page again in place (after Done, a window's save): the lists grow back
//                                       and the place stays; redraw may return a promise
//   cd.keep.mark()                      before something covers the list on the same address (a phone's article): gives
//                                       back a function that puts the list's length and place back
//   cd.keep.traverse()                  true while the page in view was reached by Back or Forward, not by a click
//   cd.keep.next()                      the next load of this address is the same page again (a save that reloads it)
(function () {
  "use strict";
  const KEY = "cd-kept-places", NEXT = "cd-kept-next", MOST = 60;
  const address = () => {
    const u = new URL(location.href);
    u.searchParams.delete("open"); // an open window's address is the page's own
    return u.pathname + u.search + u.hash;
  };
  const read = (key, empty) => { try { return JSON.parse(sessionStorage.getItem(key) || "null") || empty; } catch (e) { return empty; } };
  const write = (key, value) => { try { sessionStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* storage blocked: Back starts at the top */ } };

  // Back and Forward: the Navigation API names them where the browser has it; elsewhere a history step that no link click
  // started is one. A page opened by Back from another page (a full load) counts too, for its first drawing.
  const hashPath = (hash) => (hash || "").replace(/^#/, "").split("?")[0];
  let traversedTo = "", clickedAt = 0, loadedBy = "";
  try { loadedBy = (performance.getEntriesByType("navigation")[0] || {}).type || ""; } catch (e) { /* no timing: a plain load */ }
  if (loadedBy === "back_forward") traversedTo = location.href;
  if (window.navigation && typeof window.navigation.addEventListener === "function") {
    window.navigation.addEventListener("navigate", (e) => {
      if (e.navigationType === "traverse") traversedTo = e.destination.url;
      else if (e.navigationType === "push") traversedTo = "";
    });
  } else {
    document.addEventListener("click", (e) => { if (e.target.closest && e.target.closest("a[href]")) clickedAt = Date.now(); }, true);
    window.addEventListener("popstate", () => { traversedTo = Date.now() - clickedAt > 500 ? location.href : ""; });
  }
  // Words typed after arriving (cd.searchKeep) change the address but not the visit.
  const traverse = () => !!traversedTo && (traversedTo === location.href || hashPath(new URL(traversedTo).hash) === hashPath(location.hash));

  // ---- what is kept ----
  let area = null;
  const lists = new Map();
  const main = () => (area && area.isConnected ? area : document.scrollingElement);
  // A box is named by its id, else by a class no other element on the page has.
  function nameOf(el) {
    if (el.id) return "#" + CSS.escape(el.id);
    for (const c of el.classList) {
      const name = "." + CSS.escape(c);
      if (document.querySelectorAll(name).length === 1) return name;
    }
    return "";
  }
  function boxes() {
    const out = {};
    document.querySelectorAll("body *").forEach((el) => {
      if (!el.scrollTop || el === area || el === document.scrollingElement || el.closest("#modal-overlay, dialog")) return;
      const name = nameOf(el);
      if (name && !(name in out)) out[name] = el.scrollTop;
    });
    return out;
  }
  function counts() {
    const out = {};
    lists.forEach((l, name) => { const n = Number(l.count()) || 0; if (n) out[name] = n; });
    return out;
  }
  const placeNow = () => ({ y: main().scrollTop, boxes: boxes(), lists: counts() });

  // Taken the moment it changes, under the address it belongs to: a click that leaves the page comes after.
  let places = read(KEY, {}), timer = 0, restoring = false;
  function keep(at, place) {
    places = read(KEY, {});
    delete places[at];
    places[at] = place; // the newest last, so the oldest go first
    const keys = Object.keys(places);
    if (keys.length > MOST) keys.slice(0, keys.length - MOST).forEach((k) => delete places[k]);
    write(KEY, places);
  }
  function note() {
    if (restoring) return;
    const at = address();
    clearTimeout(timer);
    timer = setTimeout(() => { if (!restoring && address() === at) keep(at, placeNow()); }, 120);
  }
  function noteNow() {
    if (restoring) return;
    clearTimeout(timer);
    keep(address(), placeNow());
  }
  document.addEventListener("scroll", note, { capture: true, passive: true });
  document.addEventListener("pointerdown", noteNow, true); // a Load more pressed, or a link about to leave
  window.addEventListener("pagehide", noteNow);

  // ---- putting it back ----
  const USER = ["wheel", "touchstart", "keydown", "pointerdown"];
  // A list may still be drawing its first part when the page asks for its place back: each list gets a few seconds to show
  // rows, then grows part by part (a part that brings nothing is asked again a couple of times, as it may be loading).
  const pause = (ms) => new Promise((done) => setTimeout(done, ms));
  async function grow(want) {
    const until = Date.now() + 8000;
    for (const [name, n] of Object.entries(want || {})) {
      let l = lists.get(name);
      while ((!l || !(Number(l.count()) > 0)) && Date.now() < until - 5000) { await pause(50); l = lists.get(name); }
      if (!l) continue;
      let idle = 0;
      while (Number(l.count()) < n && Date.now() < until && idle < 3) {
        const before = Number(l.count());
        if ((await l.more()) === false) break;
        if (Number(l.count()) > before) idle = 0; else { idle += 1; await pause(150); }
      }
    }
  }
  // The rows can still be arriving (pictures, a region): up to two seconds to reach the place; the reader's own wheel,
  // touch or key stops it.
  function scrollTo(place) {
    return new Promise((done) => {
      const started = Date.now();
      let tick = 0;
      const stop = () => { clearInterval(tick); USER.forEach((t) => window.removeEventListener(t, stop, true)); done(); };
      const step = () => {
        let left = 0;
        const set = (el, y) => { if (!el) { left += 1; return; } if (Math.abs(el.scrollTop - y) >= 2) { el.scrollTop = y; if (Math.abs(el.scrollTop - y) >= 2) left += 1; } };
        set(main(), place.y || 0);
        Object.entries(place.boxes || {}).forEach(([name, y]) => set(document.querySelector(name), y));
        if (!left || Date.now() - started > 2000) stop();
      };
      USER.forEach((t) => window.addEventListener(t, stop, true));
      tick = setInterval(step, 50);
      step();
    });
  }
  let putting = 0;
  async function putBack(place) {
    restoring = true;
    putting += 1;
    try {
      await grow(place.lists);
      await scrollTo(place);
    } finally { restoring = false; putting -= 1; }
  }
  // Arriving by Back or Forward, or the first drawing after a reload or a next(), puts the place back; a click starts at the top.
  let first = true;
  function restore() {
    const again = first && (loadedBy === "reload" || sameAgain);
    first = false;
    const place = (traverse() || again) && read(KEY, {})[address()];
    if (!place) { main().scrollTop = 0; return Promise.resolve(); }
    return putBack(place);
  }
  function mark() {
    const place = placeNow();
    return () => putBack(place);
  }
  async function hold(redraw) {
    if (putting) { await redraw(); return; } // the place is still being put back: it goes on after this drawing
    const back = mark();
    restoring = true;
    try { await redraw(); } finally { restoring = false; }
    return back();
  }

  // A page drawn by the server: a reload, Back, Forward or next() put its boxes back (the browser does the window's own).
  const next = read(NEXT, "");
  if (next) sessionStorage.removeItem(NEXT);
  const sameAgain = next === address();
  function arrived() {
    if (loadedBy !== "reload" && loadedBy !== "back_forward" && !sameAgain) return;
    const place = read(KEY, {})[address()];
    if (place && !area) putBack({ y: main().scrollTop, boxes: place.boxes, lists: place.lists });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", arrived, { once: true }); else arrived();

  window.cd = window.cd || {};
  window.cd.keep = {
    scrollIn: (el) => { area = el; },
    list: (name, how) => { lists.set(name, how); },
    restore, hold, mark, traverse,
    next: () => write(NEXT, address()),
  };
})();
