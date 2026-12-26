/* Curocast, a page of its own (István 2026-12-26), as Curosound's and Curotrack's: its sidebar (Unread, Saved, Links, the feeds by
   keyword, All feeds, Settings), the list of articles and, beside it, the article (routers/curocast.py serves the JSON).
   The place is the hash (#/, #/all, #/saved, #/kw/<keyword>, #/feed/<uid>, #/links, #/feeds, #/settings), so Back and a reload keep
   it. Opening an article marks it read; its own page opens in a new tab. Nothing here is ever shared without an account. */
(function () {
  "use strict";
  const view = document.getElementById("view");
  if (!view) return;
  const { h } = cd;
  const t = (text, vars) => (window.t ? window.t(text, vars) : text);
  const icon = (name) => cd.icon(name);
  const field = document.querySelector("[data-search]");
  const sideFeeds = document.querySelector("[data-side-feeds]");
  const scrim = document.querySelector("[data-scrim]"), drawerButton = document.querySelector("[data-drawer]");
  const PHONE = window.matchMedia("(max-width:900px)");
  const TINTS = ["#D9650A", "#2f6f8f", "#6a579c", "#5f7a55", "#9a4b33", "#8E3B5A", "#3d6e9e", "#7a6a2f"];
  const STATES = { unread: "unread", all: "all", saved: "starred" };

  let side = { unread: 0, saved: 0, links: 0, feeds: [] };
  let place = { name: "unread" }, items = [], next = "", query = "", openUid = "", turn = 0;

  // ---- small helpers ----
  const host = (url) => { try { return new URL(url).hostname.replace(/^www\./, ""); } catch (e) { return url || ""; } };
  const safeUrl = (url) => (/^https?:\/\//i.test(url || "") ? url : "");
  const fail = (e) => cd.toast(e && e.message ? e.message : t("Something went wrong"), { variant: "error" });
  const tint = (key) => { let n = 0; for (const ch of String(key || "")) n = (n * 31 + ch.charCodeAt(0)) >>> 0; return TINTS[n % TINTS.length]; };
  const tile = (key, title, cls) => { const el = h("span", { class: "cst-tile" + (cls ? " " + cls : ""), "aria-hidden": "true" }, (title || "?").trim().charAt(0).toUpperCase()); el.style.background = tint(key); return el; };
  const keywordName = (k) => (k ? k.charAt(0).toUpperCase() + k.slice(1) : t("Not filed"));
  const iconBtn = (name, label, onclick, extra) => h("button", { type: "button", class: "icon-btn", title: label, "aria-label": label, onclick, ...(extra || {}) }, icon(name));

  async function call(method, url, body, raw) {
    const resp = await fetch(url, { method, credentials: "same-origin", headers: body && !raw ? { "Content-Type": "application/json" } : {}, body: raw ? body : body ? JSON.stringify(body) : undefined });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error((data.detail && data.detail.message) || t("Something went wrong"));
    return data;
  }

  const dayOf = (iso) => (iso ? String(iso).slice(0, 10) : "");
  function dayLabel(iso) {
    if (!iso) return t("Undated");
    const then = new Date(dayOf(iso) + "T00:00:00"), now = new Date();
    now.setHours(0, 0, 0, 0);
    const days = Math.round((now - then) / 86400000);
    if (days === 0) return t("Today");
    if (days === 1) return t("Yesterday");
    return then.toLocaleDateString(document.documentElement.lang || undefined, { weekday: "long", day: "numeric", month: "long" });
  }
  function ago(iso) {
    if (!iso) return "";
    const then = new Date(String(iso).replace(" ", "T") + (/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? "" : "Z"));
    const hours = Math.floor((Date.now() - then) / 3600000);
    if (hours < 1) return t("now");
    if (hours < 24) return t("%(num)s h", { num: hours });
    return then.toLocaleDateString(document.documentElement.lang || undefined, { day: "numeric", month: "short" });
  }
  const timeOf = (iso) => (iso && iso.length >= 16 ? iso.slice(11, 16) : "");

  // ---- the place, from the hash (the old #links, #starred, #feeds still open their place) ----
  function readPlace() {
    const raw = decodeURIComponent(location.hash.replace(/^#\/?/, ""));
    const [first, ...rest] = raw.split("/");
    const old = { starred: "saved" };
    const name = old[first] || first || "unread";
    if (name === "kw") return { name: "kw", keyword: rest.join("/") };
    if (name === "feed") return { name: "feed", uid: rest.join("/") };
    return ["unread", "all", "saved", "links", "feeds", "settings"].includes(name) ? { name } : { name: "unread" };
  }
  const isList = () => ["unread", "all", "saved", "kw", "feed"].includes(place.name);

  function markNav() {
    const here = place.name === "kw" ? "kw/" + place.keyword : place.name === "feed" ? "feed/" + place.uid : place.name;
    document.querySelectorAll("[data-nav]").forEach((a) => {
      const on = a.dataset.nav === here || (a.dataset.nav === "unread" && here === "all");
      if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
  }

  // ---- the sidebar: counts and the feeds by keyword ----
  async function loadSide() {
    try { side = await call("GET", "/curocast/data/side"); } catch (e) { return; }
    paintSide();
  }
  function paintSide() {
    const count = (name, n) => { const el = document.querySelector('[data-count="' + name + '"]'); if (el) el.textContent = n ? String(n) : ""; };
    count("unread", side.unread); count("saved", side.saved); count("links", side.links); count("feeds", side.feeds.length);
    const groups = new Map(), loose = [];
    side.feeds.forEach((f) => { const k = (f.keyword || "").trim().toLowerCase(); if (!k) loose.push(f); else (groups.get(k) || groups.set(k, []).get(k)).push(f); });
    const links = [...groups.entries()].map(([k, feeds]) => h("a", { href: "#/kw/" + encodeURIComponent(k), "data-nav": "kw/" + k, title: keywordName(k) },
      icon("folder"), h("span", {}, keywordName(k)), h("em", {}, String(feeds.reduce((n, f) => n + f.unread, 0) || ""))));
    loose.forEach((f) => links.push(h("a", { href: "#/feed/" + encodeURIComponent(f.uid), "data-nav": "feed/" + f.uid, title: f.title || host(f.url), class: f.failures >= 3 ? "is-failing" : null },
      tile(f.uid, f.title || host(f.url)), h("span", {}, f.title || host(f.url)), h("em", {}, String(f.unread || "")))));
    sideFeeds.replaceChildren(...links);
    markNav();
  }
  const feedOf = (uid) => side.feeds.find((f) => f.uid === uid);

  // ---- the list of articles and the article ----
  function listTitle() {
    if (place.name === "kw") return keywordName(place.keyword);
    if (place.name === "feed") { const f = feedOf(place.uid); return f ? f.title || host(f.url) : t("Feed"); }
    return { unread: t("Unread"), all: t("All articles"), saved: t("Saved") }[place.name];
  }
  function listCount() {
    if (place.name === "unread") return side.unread;
    if (place.name === "saved") return side.saved;
    if (place.name === "feed") { const f = feedOf(place.uid); return f ? f.unread : 0; }
    if (place.name === "kw") return side.feeds.filter((f) => (f.keyword || "").toLowerCase() === place.keyword).reduce((n, f) => n + f.unread, 0);
    return 0;
  }
  // A feed or a keyword shows its unread articles or all of them, as you pick; kept on this browser.
  const SHOW = "curocast-show-all";
  const showAll = () => { try { return localStorage.getItem(SHOW) === "1"; } catch (e) { return false; } };
  function stateNow() {
    if (place.name === "kw" || place.name === "feed") return showAll() ? "all" : "unread";
    return STATES[place.name] || "unread";
  }

  async function loadItems(append) {
    const mark = ++turn;
    const params = { state: stateNow(), q: query, before: append ? next : "" };
    if (place.name === "kw") params.keyword = place.keyword;
    if (place.name === "feed") params.source = place.uid;
    try {
      const got = await call("GET", "/curocast/data/items?" + new URLSearchParams(params));
      if (mark !== turn) return;
      items = append ? items.concat(got.items) : got.items;
      next = got.next;
      paintList();
    } catch (e) { if (mark === turn) fail(e); }
  }

  function listHead() {
    const tools = [];
    const unreadHere = place.name !== "saved" && stateNow() === "unread";
    if (unreadHere || place.name === "feed") tools.push(iconBtn("check-check", t("Mark all read"), markAllRead));
    if (place.name !== "saved") {
      const menuBtn = iconBtn("sliders-horizontal", t("What to show"), () => cd.menu(menuBtn, [
        { label: t("Unread articles"), checked: stateNow() === "unread", onSelect: () => show(false) },
        { label: t("All articles"), checked: stateNow() === "all", onSelect: () => show(true) }], { label: t("What to show") }));
      tools.push(menuBtn);
    }
    if (place.name === "feed") {
      const f = feedOf(place.uid);
      if (f) tools.push(iconBtn("ellipsis", t("More"), (e) => feedMenu(f, e.currentTarget)));
    }
    const n = listCount();
    return h("div", { class: "cst-list-head" }, h("h1", {}, listTitle(), n ? h("small", {}, String(n)) : null), ...tools);
  }
  function show(all) {
    if (place.name === "unread" || place.name === "all") { location.hash = all ? "#/all" : "#/"; return; }
    try { localStorage.setItem(SHOW, all ? "1" : ""); } catch (e) { /* storage blocked */ }
    loadItems();
  }
  async function markAllRead() {
    const scoped = place.name === "feed" ? place.uid : "";
    if (place.name === "kw") {  // a keyword: each of its feeds
      const feeds = side.feeds.filter((f) => (f.keyword || "").toLowerCase() === place.keyword && f.unread);
      try { for (const f of feeds) await call("POST", "/curocast/data/read-all", { source: f.uid }); } catch (e) { fail(e); }
    } else if (!scoped && !(await cd.confirm(t("Mark every unread article read?"), { confirmLabel: t("Mark all read") }))) {
      return;
    } else {
      try { await call("POST", "/curocast/data/read-all", { source: scoped }); } catch (e) { fail(e); return; }
    }
    cd.toast(t("Marked read"));
    await loadSide();
    loadItems();
  }

  function articleRow(a) {
    const row = h("li", { class: "cst-row" + (a.read ? " is-read" : "") + (a.uid === openUid ? " is-open" : ""), tabindex: "0", "data-uid": a.uid },
      h("div", { class: "cst-row-src" }, tile(a.source, a.source_title), h("span", {}, a.source_title || host(a.link))),
      h("div", { class: "cst-row-time" }, a.starred ? h("span", { class: "cst-row-saved", title: t("Saved") }, icon("bookmark-check")) : null, ago(a.published)),
      h("div", { class: "cst-row-title" }, a.title || host(a.link)),
      a.summary ? h("div", { class: "cst-row-text" }, a.summary) : null);
    row.addEventListener("click", () => openArticle(a));
    row.addEventListener("keydown", (e) => { if (e.key === "Enter") openArticle(a); });
    return row;
  }

  function paintList() {
    const list = h("section", { class: "cst-list", "aria-label": t("Articles") }, listHead());
    if (!items.length) {
      const none = query ? t("No articles match.") : place.name === "saved" ? t("No saved articles yet. Save one with the bookmark beside it.")
        : stateNow() === "unread" ? t("Nothing unread. You are up to date.") : t("No articles yet.");
      list.append(h("p", { class: "cst-none" }, none));
    }
    let day = null, ul = null;
    items.forEach((a) => {
      const label = dayLabel(a.published);
      if (label !== day) { day = label; list.append(h("div", { class: "cst-day" }, label)); ul = h("ul", { class: "cst-rows" }); list.append(ul); }
      ul.append(articleRow(a));
    });
    if (next) list.append(h("div", { class: "cst-more" }, h("button", { type: "button", class: "btn ghost", onclick: () => loadItems(true) }, t("Show more"))));
    const open = items.find((a) => a.uid === openUid);
    view.className = "cst-main" + (open ? " is-reading" : "");
    view.replaceChildren(list, open ? reader(open) : h("div", { class: "cst-read" }, h("div", { class: "cst-empty" }, icon("rss"), t("Pick an article to read it here."))));
  }

  async function setItem(a, fields) {
    const before = { read: a.read, starred: a.starred };
    Object.assign(a, await call("POST", "/curocast/data/items/" + encodeURIComponent(a.uid), fields));
    if (before.read !== a.read) { side.unread += a.read ? -1 : 1; const f = feedOf(a.source); if (f) f.unread += a.read ? -1 : 1; }
    if (before.starred !== a.starred) side.saved += a.starred ? 1 : -1;
    paintSide();
  }

  function reader(a) {
    const link = safeUrl(a.link);
    const save = iconBtn(a.starred ? "bookmark-check" : "bookmark", a.starred ? t("Saved") : t("Save"), () => toggleSave(a), { "aria-pressed": String(!!a.starred) });
    const bar = h("div", { class: "cst-read-bar" },
      iconBtn("arrow-left", t("Back to the list"), closeArticle), h("span", { class: "cst-grow" }), save,
      iconBtn("circle-dot", t("Mark unread"), async () => { try { await setItem(a, { read: false }); closeArticle(); } catch (e) { fail(e); } }),
      link ? h("a", { class: "icon-btn", href: link, target: "_blank", rel: "noopener noreferrer", title: t("Open the page"), "aria-label": t("Open the page") }, icon("external-link")) : null);
    const when = [dayLabel(a.published), timeOf(a.published)].filter(Boolean).join(", ");
    const article = h("div", { class: "cst-article" },
      h("div", { class: "cst-article-src" }, tile(a.source, a.source_title), h("span", {}, [a.source_title, when].filter(Boolean).join(" · "))),
      h("h2", {}, a.title || host(a.link)),
      a.author ? h("div", { class: "cst-article-by" }, a.author) : null,
      h("div", { class: "cst-article-body" }, a.summary || t("This feed sends no text with its articles.")),
      h("div", { class: "cst-article-foot" },
        link ? h("a", { class: "btn primary", href: link, target: "_blank", rel: "noopener noreferrer" }, icon("external-link"), " ", t("Read on the site")) : null,
        h("button", { type: "button", class: "btn ghost", onclick: () => toggleSave(a) }, icon(a.starred ? "bookmark-check" : "bookmark"), " ", a.starred ? t("Saved") : t("Save"))));
    return h("article", { class: "cst-read", "aria-live": "polite" }, bar, article);
  }
  async function toggleSave(a) {
    try { await setItem(a, { starred: !a.starred }); cd.toast(a.starred ? t("Saved") : t("No longer saved")); paintList(); } catch (e) { fail(e); }
  }

  async function openArticle(a) {
    const phoneOpen = PHONE.matches && !openUid;
    openUid = a.uid;
    if (phoneOpen) history.pushState({ ...(history.state || {}), cstRead: a.uid }, "");
    paintList();
    const pane = view.querySelector(".cst-read");
    if (PHONE.matches) window.scrollTo(0, 0); else if (pane) pane.scrollTop = 0;
    if (!a.read) { try { await setItem(a, { read: true }); paintList(); } catch (e) { fail(e); } }
  }
  function closeArticle() {
    if (!openUid) return;
    if (history.state && history.state.cstRead) { history.back(); return; }  // the phone's article was a step of its own
    const was = openUid;
    openUid = "";
    paintList();
    const row = view.querySelector('[data-uid="' + CSS.escape(was) + '"]');
    if (row) row.focus({ preventScroll: false });
  }
  window.addEventListener("popstate", () => {
    if (openUid && !(history.state && history.state.cstRead)) { openUid = ""; if (isList()) paintList(); }
  });

  // ---- the feeds ----
  function feedSub(f) {
    if (f.failures >= 3) return h("div", { class: "cst-line-sub is-bad" }, t("Could not be read %(num)s times in a row", { num: f.failures }) + (f.last_error ? " · " + f.last_error : ""));
    return h("div", { class: "cst-line-sub" }, [host(f.site_url || f.url), f.last_fetch ? t("checked %(when)s", { when: ago(f.last_fetch) }) : ""].filter(Boolean).join(" · "));
  }
  const feedItems = (f) => [
    { label: t("Look for new articles"), icon: "refresh-cw", onSelect: () => refreshFeed(f) },
    { label: t("Details"), icon: "settings-2", onSelect: () => feedWindow(f) },
    { label: t("Stop following"), icon: "trash", danger: true, onSelect: () => unfollow(f) }];
  function feedMenu(f, anchor) { cd.menu(anchor, feedItems(f), { label: f.title }); }
  async function refreshFeed(f) {
    try { const r = await call("POST", "/curocast/data/feeds/" + encodeURIComponent(f.uid) + "/refresh"); cd.toast(t("%(num)s new", { num: r.new })); await loadSide(); render(); } catch (e) { fail(e); }
  }
  async function unfollow(f) {
    if (!(await cd.confirm(t("Stop following %(name)s? Its saved articles stay.", { name: f.title || host(f.url) }), { confirmLabel: t("Stop following"), danger: true }))) return;
    try { await call("DELETE", "/curocast/data/feeds/" + encodeURIComponent(f.uid)); cd.toast(t("No longer followed")); await loadSide(); if (place.name === "feed") location.hash = "#/feeds"; else render(); } catch (e) { fail(e); }
  }
  function feedsPage() {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean);
    const feeds = side.feeds.filter((f) => words.every((w) => [f.title, f.url, f.keyword].join(" ").toLowerCase().includes(w)));
    const head = h("div", { class: "cst-head" }, h("h1", {}, t("All feeds")),
      h("button", { type: "button", class: "btn ghost", onclick: importOpml }, icon("download"), " ", t("Import OPML")),
      h("button", { type: "button", class: "btn primary", onclick: () => addWindow(true) }, icon("plus"), " ", t("Follow a feed")));
    const out = [head];
    if (!feeds.length) out.push(h("p", { class: "cst-none" }, query ? t("No feeds match.") : t("You follow no feeds yet. Follow one with the + above.")));
    const groups = new Map();
    feeds.forEach((f) => { const k = (f.keyword || "").trim().toLowerCase(); (groups.get(k) || groups.set(k, []).get(k)).push(f); });
    [...groups.keys()].sort((a, b) => (!a) - (!b) || a.localeCompare(b)).forEach((k) => {
      out.push(h("div", { class: "cst-group" }, keywordName(k)));
      out.push(h("ul", { class: "cst-lines" }, groups.get(k).map((f) => {
        const more = iconBtn("ellipsis", t("More"), (e) => { e.stopPropagation(); feedMenu(f, more); });
        const row = h("li", { class: "cst-line", tabindex: "0", "data-feed": f.uid }, tile(f.uid, f.title || host(f.url)),
          h("div", {}, h("div", { class: "cst-line-title" }, f.title || host(f.url)), feedSub(f)),
          h("span", { class: "cst-line-n" }, f.unread ? t("%(num)s unread", { num: f.unread }) : ""), more);
        row.addEventListener("click", () => { location.hash = "#/feed/" + encodeURIComponent(f.uid); });
        row.addEventListener("keydown", (e) => { if (e.key === "Enter") location.hash = "#/feed/" + encodeURIComponent(f.uid); });
        return row;
      })));
    });
    view.className = "cst-main is-wide";
    view.replaceChildren(...out);
  }

  // One window for a feed's details: its name, its keyword, how important it is and how many articles it keeps.
  function pick(label, choices, value, paint) {
    let current = value;
    const text = h("span", {}, paint(current));
    const b = h("button", { type: "button", class: "btn cst-select", "aria-haspopup": "true", "aria-label": label }, text, icon("chevron-down"));
    b.addEventListener("click", () => cd.menu(b, choices.map((c) => ({ label: paint(c), checked: c === current, onSelect: () => { current = c; text.textContent = paint(c); b.dispatchEvent(new Event("change")); } })), { label }));
    b.value = () => current;
    return b;
  }
  const importanceName = (v) => ({ high: t("High"), medium: t("Medium"), low: t("Low") }[v] || v);
  const keepName = (n) => t("%(num)s articles", { num: n });
  async function feedWindow(f) {
    let kept = { importance: ["high", "medium", "low"], keep: [50, 100, 200, 500, 1000] };
    try { kept = await call("GET", "/curocast/data/settings"); } catch (e) { /* the usual choices */ }
    const name = h("input", { type: "text", autocomplete: "off", value: f.title || "" });
    const keyword = h("input", { type: "text", autocomplete: "off", value: f.keyword || "", list: "cst-keywords" });
    const known = [...new Set(side.feeds.map((x) => x.keyword).filter(Boolean))];
    const datalist = h("datalist", { id: "cst-keywords" }, known.map((k) => h("option", { value: k })));
    const importance = pick(t("Importance"), kept.importance, f.importance, importanceName);
    const keep = pick(t("Articles kept"), [...new Set([...kept.keep, f.keep_limit])].sort((a, b) => a - b), f.keep_limit, keepName);
    const w = cd.window({ title: f.title || host(f.url), kind: "view", className: "cst-feed-window", done: t("Done"),
      menu: [{ label: t("Look for new articles"), icon: "refresh-cw", onSelect: () => refreshFeed(f) },
        { label: t("Stop following"), icon: "trash", danger: true, onSelect: () => { w.close(true); unfollow(f); } }],
      body: [cd.rows(null,
        cd.openRow("type", t("Name"), name),
        cd.openRow("folder", t("Keyword"), keyword, datalist),
        cd.openRow("flag", t("Importance"), importance),
        cd.openRow("archive", t("Articles kept"), keep),
        cd.openRow("rss", t("Address"), h("span", { class: "cst-line-sub" }, f.url)))],
      submit: async () => {
        await call("PATCH", "/curocast/data/feeds/" + encodeURIComponent(f.uid), { title: name.value.trim(), keyword: keyword.value.trim(), importance: importance.value(), keep_limit: keep.value() });
        await loadSide();
        render();
        return true;
      } });
  }

  // ---- the + : any address; a feed is followed, any other page is kept as a link ----
  function addWindow(feedOnly) {
    const address = h("input", { type: "url", autocomplete: "off", spellcheck: "false", inputmode: "url", placeholder: "https://" });
    cd.window({ title: feedOnly ? t("Follow a feed") : t("Follow a feed or save a link"), kind: "new", done: feedOnly ? t("Follow") : t("Add"),
      body: [cd.rows(null, cd.openRow("link", t("Address"), address)),
        h("p", { class: "cst-line-sub" }, feedOnly ? t("The address of a site or of its feed.") : t("A site with a feed is followed. Any other page is saved in Links."))],
      submit: async () => {
        const url = address.value.trim();
        if (!url) { address.focus(); return false; }
        if (feedOnly) {
          await call("POST", "/curocast/data/feeds", { url });
          cd.toast(t("Followed"));
        } else {
          const got = await call("POST", "/curocast/data/add", { url });
          cd.toast(got.kind === "feed" ? t("Followed %(name)s", { name: got.feed.title }) : t("Saved in Links"));
        }
        await loadSide();
        render();
        return true;
      } });
  }

  async function importOpml() {
    const chooser = h("input", { type: "file", accept: ".opml,.xml,text/xml,text/x-opml", hidden: true });
    chooser.addEventListener("change", async () => {
      const file = chooser.files[0];
      chooser.remove();
      if (!file) return;
      try {
        const done = await call("POST", "/curocast/data/opml", await file.arrayBuffer(), true);
        cd.toast(t("%(num)s feeds added", { num: done.added }) + (done.skipped.length ? " · " + t("%(num)s skipped", { num: done.skipped.length }) : ""));
        await loadSide();
        render();
      } catch (e) { fail(e); }
    });
    document.body.append(chooser);
    chooser.click();
  }

  // ---- saved links ----
  async function linksPage() {
    const mark = ++turn;
    let links = [];
    try { links = (await call("GET", "/curocast/data/links?q=" + encodeURIComponent(query))).items; } catch (e) { fail(e); }
    if (mark !== turn) return;
    const head = h("div", { class: "cst-head" }, h("h1", {}, t("Links")), h("button", { type: "button", class: "btn primary", onclick: () => addWindow(false) }, icon("plus"), " ", t("Save a link")));
    const rows = links.map((l) => {
      const link = safeUrl(l.url);
      const del = iconBtn("trash", t("Delete"), async (e) => {
        e.stopPropagation();
        try { await call("DELETE", "/curocast/data/links/" + encodeURIComponent(l.uid)); side.links -= 1; paintSide(); cd.toast(t("Link deleted")); render(); } catch (err) { fail(err); }
      });
      const row = h("li", { class: "cst-line cst-line-link", tabindex: "0" }, tile(host(l.url), host(l.url)),
        h("div", {}, h("div", { class: "cst-line-title" }, l.title || host(l.url)), h("div", { class: "cst-line-sub" }, [host(l.url), l.note || l.summary].filter(Boolean).join(" · "))), del);
      const open = () => { if (link) window.open(link, "_blank", "noopener,noreferrer"); };
      row.addEventListener("click", open);
      row.addEventListener("keydown", (e) => { if (e.key === "Enter") open(); });
      return row;
    });
    view.className = "cst-main is-wide";
    view.replaceChildren(head, rows.length ? h("ul", { class: "cst-lines" }, rows) : h("p", { class: "cst-none" }, query ? t("No links match.") : t("No saved links yet. Save one with the + above.")));
  }

  // ---- Curocast's own settings, rows as in Curo's Settings ----
  const badge = (name) => h("span", { class: "settings-row-badge", "aria-hidden": "true" }, icon(name));
  const label = (text, hint) => h("span", { class: "settings-field-label" }, text, hint ? h("span", { class: "settings-field-hint" }, hint) : null);
  const setRow = (name, text, hint, ...controls) => h("div", { class: "settings-field-row" }, badge(name), label(text, hint), h("span", { class: "spacer" }), ...controls);
  const setLink = (name, text, hint, href, onclick) => h(href ? "a" : "button", { class: "settings-field-row settings-link-row", href, type: href ? null : "button", onclick, download: href && href.endsWith(".opml") ? "" : null },
    badge(name), label(text, hint), h("span", { class: "spacer" }), icon("chevron-right"));
  const setGroup = (title, ...rows) => [h("div", { class: "section-row", role: "heading", "aria-level": "2" }, h("span", { class: "section-row-title" }, title)), h("div", { class: "card" }, ...rows)];
  async function settingsPage() {
    const mark = ++turn;
    view.className = "cst-main is-wide";
    let kept;
    try { kept = await call("GET", "/curocast/data/settings"); } catch (e) { fail(e); return; }
    if (mark !== turn) return;
    const save = async (fields) => { try { kept.new = (await call("POST", "/curocast/data/settings", fields)).new; cd.toast(t("Saved")); } catch (e) { fail(e); } };
    const importance = pick(t("Importance"), kept.importance, kept.new.importance, importanceName);
    importance.addEventListener("change", () => save({ importance: importance.value() }));
    const keep = pick(t("Articles kept"), kept.keep, kept.new.keep_limit, keepName);
    keep.addEventListener("change", () => save({ keep_limit: keep.value() }));
    view.replaceChildren(h("div", { class: "cst-head" }, h("h1", {}, t("Settings"))), h("div", { class: "cst-settings settings-stack" },
      ...setGroup(t("New feeds"),
        setRow("flag", t("Importance"), t("What a feed you follow starts with"), importance),
        setRow("archive", t("Articles kept"), t("The newest ones per feed; saved articles always stay"), keep)),
      ...setGroup(t("Your feeds"),
        setLink("download", t("Import OPML"), t("Follow the feeds another reader exported"), null, importOpml),
        setLink("upload", t("Export OPML"), t("Every feed you follow, with its keyword as a folder"), "/settings/feeds/export.opml")),
      ...setGroup(t("More"),
        setLink("settings", t("Curocast in Curo's settings"), t("Its own address and the link in the menu"), "/settings/web-apps/curocast"),
        setLink("palette", t("Theme and mode"), t("Set once in Curo, the same in every app"), "/settings/appearance"))));
  }

  // ---- drawing the place ----
  function render() {
    markNav();
    document.body.classList.toggle("cst-on-list", isList());
    if (isList()) { if (items.length) paintList(); else view.replaceChildren(h("p", { class: "cst-none" }, t("Loading…"))); return loadItems(); }
    if (place.name === "feeds") return feedsPage();
    if (place.name === "links") return linksPage();
    if (place.name === "settings") return settingsPage();
  }

  // The header's search looks in what the page shows: articles, links or feeds.
  if (field) {
    let timer = 0;
    field.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => { query = field.value.trim(); if (place.name === "settings") location.hash = "#/all"; else render(); }, 250); });
    field.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); clearTimeout(timer); query = field.value.trim(); render(); } });
  }
  document.querySelectorAll("[data-cst-add]").forEach((b) => b.addEventListener("click", () => addWindow(false)));
  document.querySelectorAll("[data-cst-follow]").forEach((b) => b.addEventListener("click", () => addWindow(true)));

  // ---- the sidebar: folded to the icon rail by the header's sidebar button (kept on this browser), a drawer on a phone ----
  const FOLDED = "curocast-side-folded";
  try { if (localStorage.getItem(FOLDED)) document.body.classList.add("app-rail"); } catch (e) { /* storage blocked */ }
  function drawer(on) {
    document.body.classList.toggle("cst-drawer-open", on);
    scrim.hidden = !on;
    if (drawerButton) drawerButton.setAttribute("aria-expanded", String(on));
  }
  if (drawerButton) drawerButton.addEventListener("click", () => {
    if (window.matchMedia("(min-width:721px)").matches) {
      const flip = () => { const fold = document.body.classList.toggle("app-rail"); try { localStorage.setItem(FOLDED, fold ? "1" : ""); } catch (e) { /* storage blocked */ } };
      if (window.ccMotion) window.ccMotion.glide([view], flip); else flip();
      return;
    }
    drawer(!document.body.classList.contains("cst-drawer-open"));
  });
  scrim.addEventListener("click", () => drawer(false));

  // j and k walk the list, s saves, Escape goes back to the list (none of them while typing or a window is open).
  document.addEventListener("keydown", (e) => {
    if (cd.window.isOpen() || cd.menu.isOpen() || e.ctrlKey || e.metaKey || e.altKey || e.target.closest("input, textarea, [contenteditable]")) return;
    if (e.key === "Escape") { if (document.body.classList.contains("cst-drawer-open")) drawer(false); else closeArticle(); return; }
    if (!isList() || !items.length) return;
    const at = items.findIndex((a) => a.uid === openUid);
    if (e.key === "j" || e.key === "k") { const go = items[Math.min(items.length - 1, Math.max(0, at + (e.key === "j" ? 1 : -1)))]; if (go && go.uid !== openUid) openArticle(go); }
    else if (e.key === "s" && at >= 0) toggleSave(items[at]);
  });

  window.addEventListener("hashchange", () => {
    const was = place;
    place = readPlace();
    drawer(false);
    if (was.name !== place.name || was.keyword !== place.keyword || was.uid !== place.uid) { openUid = ""; items = []; next = ""; }
    render();
    window.scrollTo(0, 0);
  });
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") loadSide().then(() => { if (isList() && !openUid) loadItems(); }); });

  // Right click and long press: the feed's ⋯ menu on a feed, an article's few actions on an article (rules/components.md).
  cd.contextMenu(view, (el) => {
    const feedRow = el.closest("[data-feed]");
    if (feedRow) { const f = feedOf(feedRow.dataset.feed); return f ? feedItems(f) : null; }
    const row = el.closest("[data-uid]");
    const a = row && items.find((x) => x.uid === row.dataset.uid);
    if (!a) return null;
    const link = safeUrl(a.link);
    return [{ label: t("Read"), icon: "book-open", onSelect: () => openArticle(a) },
      { label: a.starred ? t("No longer saved") : t("Save"), icon: a.starred ? "bookmark-x" : "bookmark", onSelect: () => toggleSave(a) },
      { label: a.read ? t("Mark unread") : t("Mark as read"), icon: "circle-dot", onSelect: async () => { try { await setItem(a, { read: !a.read }); paintList(); } catch (e) { fail(e); } } },
      link ? { label: t("Open the page"), icon: "external-link", onSelect: () => window.open(link, "_blank", "noopener,noreferrer") } : null].filter(Boolean);
  });

  place = readPlace();
  if (location.hash && !location.hash.startsWith("#/")) history.replaceState(null, "", "#/" + (place.name === "unread" ? "" : place.name));
  view.replaceChildren(h("p", { class: "cst-none" }, t("Loading…")));
  loadSide().then(render);
})();
