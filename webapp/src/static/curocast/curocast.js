/* Curocast: articles of the feeds you follow, your saved links and the feeds themselves (routers/curocast.py).
   The view is the hash (#unread, #all, #starred, #links, #feeds), so Back and a reload keep it. An article opens on the right;
   opening one marks it read, and its own page opens in a new tab. Nothing here is ever shared without an account. */
(function () {
  "use strict";
  const root = document.querySelector("[data-curocast]");
  if (!root) return;
  const { h } = cd;
  const t = (text, vars) => (window.t ? window.t(text, vars) : text);
  const icon = (name) => cd.icon(name);
  const rows = root.querySelector("[data-rows]"), tools = root.querySelector("[data-tools]"), more = root.querySelector("[data-more]");
  const reader = root.querySelector("[data-read]");
  const VIEWS = ["unread", "all", "starred", "links", "feeds"];
  let view = "unread", next = "", query = "", openUid = "", items = [];

  const host = (url) => { try { return new URL(url).hostname.replace(/^www\./, ""); } catch (e) { return url || ""; } };
  const day = (iso) => (iso ? String(iso).slice(0, 10) : "");
  const fail = (e) => cd.toast(e && e.message ? e.message : t("Something went wrong"), { variant: "error" });
  const safeUrl = (url) => (/^https?:\/\//i.test(url || "") ? url : "");

  async function call(method, url, body) {
    const resp = await fetch(url, { method, credentials: "same-origin", headers: body ? { "Content-Type": "application/json" } : {}, body: body ? JSON.stringify(body) : undefined });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error((data.detail && data.detail.message) || t("Something went wrong"));
    return data;
  }

  function markTabs() {
    document.querySelectorAll(".header-view").forEach((a) => {
      const on = a.getAttribute("href") === "#" + view;
      a.classList.toggle("active", on);
      if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
  }

  function closeReader() {
    openUid = "";
    reader.hidden = true;
    reader.replaceChildren();
    root.classList.remove("is-reading");
    rows.querySelectorAll(".is-open").forEach((r) => r.classList.remove("is-open"));
  }

  function toolBar() {
    tools.replaceChildren();
    if (view === "feeds") {
      const field = h("input", { type: "url", class: "input", placeholder: t("Address of a site or a feed"), "aria-label": t("Address of a site or a feed") });
      const add = h("button", { type: "button", class: "btn primary" }, icon("plus"), " ", t("Follow"));
      const go = async () => {
        if (!field.value.trim()) { field.focus(); return; }
        add.disabled = true;
        try { await call("POST", "/curocast/data/feeds", { url: field.value.trim() }); field.value = ""; cd.toast(t("Followed")); load(); } catch (e) { fail(e); } finally { add.disabled = false; }
      };
      add.addEventListener("click", go);
      field.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
      tools.append(field, add);
      return;
    }
    const search = h("input", { type: "search", class: "input", placeholder: view === "links" ? t("Search your links") : t("Search the articles"), value: query, "aria-label": t("Search") });
    let timer = 0;
    search.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => { query = search.value.trim(); load(); }, 250); });
    tools.append(search);
    if (view === "unread") {
      const all = h("button", { type: "button", class: "btn ghost", title: t("Mark every article read") }, icon("check-check"), " ", t("All read"));
      all.addEventListener("click", async () => { try { const r = await call("POST", "/curocast/data/read-all", {}); cd.toast(t("%(num)s marked read", { num: r.marked })); load(); } catch (e) { fail(e); } });
      tools.append(all);
    }
  }

  function empty(text) { rows.replaceChildren(h("li", { class: "cc-empty" }, text)); }

  function articleRow(a) {
    const star = h("button", { type: "button", class: "icon-btn", title: a.starred ? t("Saved") : t("Save"), "aria-label": a.starred ? t("Saved") : t("Save"), "aria-pressed": String(a.starred) }, icon(a.starred ? "bookmark-check" : "bookmark"));
    star.addEventListener("click", async (e) => { e.stopPropagation(); try { Object.assign(a, await call("POST", "/curocast/data/items/" + encodeURIComponent(a.uid), { starred: !a.starred })); paint(); } catch (err) { fail(err); } });
    const row = h("li", { class: "cc-row" + (a.read ? " is-read" : "") + (a.uid === openUid ? " is-open" : ""), tabindex: "0" },
      h("div", {}, h("div", { class: "cc-row-title" }, a.read ? null : h("span", { class: "cc-dot", "aria-label": t("Unread") }), a.title || host(a.link)),
        h("div", { class: "cc-row-sub" }, [a.source_title, day(a.published)].filter(Boolean).join(" · "))),
      h("div", { class: "cc-row-actions" }, star));
    const open = () => read(a);
    row.addEventListener("click", open);
    row.addEventListener("keydown", (e) => { if (e.key === "Enter") open(); });
    return row;
  }

  async function read(a) {
    openUid = a.uid;
    root.classList.add("is-reading");
    reader.hidden = false;
    const link = safeUrl(a.link);
    const back = h("button", { type: "button", class: "btn ghost" }, icon("arrow-left"), " ", t("Back"));
    back.addEventListener("click", () => { closeReader(); paint(); });
    const unread = h("button", { type: "button", class: "btn ghost" }, icon("circle-dot"), " ", t("Keep unread"));
    unread.addEventListener("click", async () => { try { Object.assign(a, await call("POST", "/curocast/data/items/" + encodeURIComponent(a.uid), { read: false })); closeReader(); paint(); } catch (e) { fail(e); } });
    reader.replaceChildren(
      h("h2", {}, a.title || host(a.link)),
      h("div", { class: "cc-read-sub" }, [a.source_title, a.author, day(a.published)].filter(Boolean).join(" · ")),
      h("div", { class: "cc-read-body" }, a.summary || t("This feed sends no text with its articles.")),
      h("div", { class: "cc-read-bar" }, link ? h("a", { class: "btn primary", href: link, target: "_blank", rel: "noopener noreferrer" }, icon("external-link"), " ", t("Open the article")) : null, unread, back));
    if (!a.read) {
      try { Object.assign(a, await call("POST", "/curocast/data/items/" + encodeURIComponent(a.uid), { read: true })); } catch (e) { fail(e); }
    }
    paint();
  }

  function linkRow(l) {
    const del = h("button", { type: "button", class: "icon-btn", title: t("Delete"), "aria-label": t("Delete") }, icon("trash-2"));
    del.addEventListener("click", async (e) => {
      e.stopPropagation();
      try { await call("DELETE", "/curocast/data/links/" + encodeURIComponent(l.uid)); load(); } catch (err) { fail(err); }
    });
    const link = safeUrl(l.url);
    const row = h("li", { class: "cc-row", tabindex: "0" },
      h("div", {}, h("div", { class: "cc-row-title" }, l.title || host(l.url)), h("div", { class: "cc-row-sub" }, [host(l.url), (l.keywords || []).join(", ")].filter(Boolean).join(" · "))),
      h("div", { class: "cc-row-actions" }, del));
    const open = () => { if (link) window.open(link, "_blank", "noopener,noreferrer"); };
    row.addEventListener("click", open);
    row.addEventListener("keydown", (e) => { if (e.key === "Enter") open(); });
    return row;
  }

  function feedRow(f) {
    const refresh = h("button", { type: "button", class: "icon-btn", title: t("Look for new articles"), "aria-label": t("Look for new articles") }, icon("refresh-cw"));
    refresh.addEventListener("click", async () => { try { const r = await call("POST", "/curocast/data/feeds/" + encodeURIComponent(f.uid) + "/refresh"); cd.toast(t("%(num)s new", { num: r.new })); } catch (e) { fail(e); } });
    const del = h("button", { type: "button", class: "icon-btn", title: t("Stop following"), "aria-label": t("Stop following") }, icon("trash-2"));
    del.addEventListener("click", async () => {
      const ok = cd.confirm ? await cd.confirm({ title: t("Stop following %(name)s?", { name: f.title }), confirmLabel: t("Stop following"), danger: true }) : true;
      if (!ok) return;
      try { await call("DELETE", "/curocast/data/feeds/" + encodeURIComponent(f.uid)); load(); } catch (e) { fail(e); }
    });
    return h("li", { class: "cc-row" },
      h("div", {}, h("div", { class: "cc-row-title" }, f.title || host(f.url)), h("div", { class: "cc-row-sub" }, [host(f.site_url || f.url), f.error ? t("Could not be read: %(why)s", { why: f.error }) : ""].filter(Boolean).join(" · "))),
      h("div", { class: "cc-row-actions" }, refresh, del));
  }

  function paint() {
    if (view === "feeds") {
      if (!items.length) return empty(t("You follow no feeds yet. Type the address of a site above."));
      rows.replaceChildren(...items.map(feedRow));
    } else if (view === "links") {
      if (!items.length) return empty(query ? t("No links match.") : t("No saved links yet."));
      rows.replaceChildren(...items.map(linkRow));
    } else {
      if (!items.length) return empty(query ? t("No articles match.") : view === "unread" ? t("Nothing unread. You are up to date.") : view === "starred" ? t("No saved articles yet.") : t("No articles yet."));
      rows.replaceChildren(...items.map(articleRow));
    }
    more.hidden = !next || view === "feeds" || view === "links";
  }

  async function load(append) {
    try {
      if (view === "feeds") { items = (await call("GET", "/curocast/data/feeds")).items; next = ""; }
      else if (view === "links") { items = (await call("GET", "/curocast/data/links?q=" + encodeURIComponent(query))).items; next = ""; }
      else {
        const got = await call("GET", "/curocast/data/items?" + new URLSearchParams({ state: view, q: query, before: append ? next : "" }));
        items = append ? items.concat(got.items) : got.items;
        next = got.next;
      }
      paint();
    } catch (e) { fail(e); }
  }

  function route() {
    const asked = location.hash.replace("#", "");
    view = VIEWS.includes(asked) ? asked : "unread";
    query = ""; next = ""; items = [];
    closeReader(); markTabs(); toolBar(); load();
  }

  more.addEventListener("click", () => load(true));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && openUid) { closeReader(); paint(); } });
  window.addEventListener("hashchange", route);
  route();
})();
