// Moving between the views of one app swaps the page in place instead of loading it whole (István 2026-12-27: "calendar switch
// from the sidebar should not refresh all page"). A page joins by marking its main data-swap-group="<app>": a click on a link to
// another page of the same group, from its header, its sidebar or anywhere in main, fetches that page and puts its main in place
// of this one; the address, the title and Back/Forward follow. Scripts the new page needs that this one did not load are loaded
// once; scripts both pages share hear "cd-page-swapped" and draw again on the new main. A link elsewhere, a page of another
// group, a window link or any failure loads the page as before.
(function () {
  let controller = null;
  let shown = window.location.pathname + window.location.search;  // the page on screen; a step to a #jump on it is not a swap

  const group = (root) => {
    const main = root.querySelector("main#main-content");
    return main ? main.getAttribute("data-swap-group") || "" : "";
  };

  // The scripts a page adds after the ones every page loads (base.html's extra_scripts), by address.
  const scriptsOf = (doc) => Array.from(doc.querySelectorAll("body > script[src]")).map((s) => s.getAttribute("src"));

  function load(src) {
    return new Promise((resolve) => {
      const tag = document.createElement("script");
      tag.src = src;
      tag.onload = tag.onerror = () => resolve();
      document.body.appendChild(tag);
    });
  }

  // A page of the same app, or a view tab of the header (Tasks' Habits lives at /habits); the fetched page says whether it is
  // of the same group, and loads whole when it is not.
  function swappable(url, link) {
    if (url.origin !== window.location.origin || !group(document)) return false;
    return url.pathname.split("/")[1] === window.location.pathname.split("/")[1] || !!(link && link.closest(".header-views"));
  }

  async function go(href, how) {
    const url = new URL(href, window.location.href);
    if (controller) controller.abort();
    controller = new AbortController();
    const main = document.querySelector("main#main-content");
    const endBusy = window.ccBusy ? window.ccBusy.begin() : null;
    const loading = setTimeout(() => main && main.setAttribute("aria-busy", "true"), 120);
    try {
      const resp = await fetch(url, { headers: { "X-Requested-With": "fetch" }, credentials: "same-origin", signal: controller.signal });
      if (!resp.ok) throw new Error("not this app");
      // A page that sends on to its remembered view (Transactions to this month) lands where the server says.
      if (resp.redirected) {
        const landed = new URL(resp.url);
        if (landed.origin !== window.location.origin || /^\/(login|setup)/.test(landed.pathname)) throw new Error("not this app");
        url.href = landed.href + (landed.hash ? "" : url.hash);
      }
      const parse = window.ccParsePage || ((html) => new DOMParser().parseFromString(html, "text/html"));
      const doc = parse(await resp.text());
      const next = doc.querySelector("main#main-content");
      if (!next || !main || group(doc) !== group(document)) throw new Error("another app");
      // Its own style sheets come first, so the new main never shows unstyled.
      const sheets = new Set(Array.from(document.querySelectorAll('link[rel="stylesheet"]')).map((l) => l.getAttribute("href")));
      await Promise.all(Array.from(doc.querySelectorAll('head link[rel="stylesheet"]')).filter((l) => !sheets.has(l.getAttribute("href"))).map((l) => new Promise((resolve) => {
        const tag = document.importNode(l, true);
        tag.onload = tag.onerror = () => resolve();
        document.head.appendChild(tag);
      })));
      // A page's settings handed to its scripts as JSON (the week's time allocations) come along before the scripts that read them.
      doc.querySelectorAll('body > script[type="application/json"][id]').forEach((data) => {
        const own = document.getElementById(data.id);
        if (own) own.textContent = data.textContent;
        else document.body.appendChild(document.importNode(data, true));
      });
      Array.from(main.attributes).forEach((at) => { if (at.name !== "id") main.removeAttribute(at.name); });
      Array.from(next.attributes).forEach((at) => main.setAttribute(at.name, at.value));
      main.innerHTML = next.innerHTML;
      document.title = doc.title;
      Array.from(doc.body.attributes).forEach((at) => { if (at.name.startsWith("data-")) document.body.setAttribute(at.name, at.value); });
      // The app's entry in the left sidebar stays lit as the new page lights it.
      document.querySelectorAll(".tabbar .tab-btn[data-tab]").forEach((a) => {
        a.classList.toggle("active", !!doc.querySelector('.tabbar .tab-btn.active[data-tab="' + a.dataset.tab + '"]'));
      });
      const path = url.pathname + url.search + url.hash;
      shown = url.pathname + url.search;
      if (how === "push") history.pushState({ cdSwap: true }, "", path);
      else if (how === "replace") history.replaceState({ cdSwap: true }, "", path);
      if (how === "push") window.scrollTo(window.scrollX, 0);
      const have = new Set(scriptsOf(document));
      for (const src of scriptsOf(doc)) if (!have.has(src)) await load(src);  // in order: a later script may use an earlier one
      if (window.ccPageHeader) window.ccPageHeader.init();
      document.dispatchEvent(new CustomEvent("cc-modal-content", { detail: { root: main } }));
      document.dispatchEvent(new CustomEvent("cd-page-swapped", { detail: { url: url.href } }));
    } catch (err) {
      if (err.name === "AbortError") return;
      if (how === "none") window.location.reload(); else window.location.href = url.href;
    } finally {
      clearTimeout(loading);
      if (main) main.removeAttribute("aria-busy");
      if (endBusy) endBusy();
    }
  }

  // On window, so a page's own swap (the Notebook's list, the calendar's dates) hears the click first and keeps it.
  window.addEventListener("click", function (e) {
    if (e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    const link = e.target.closest && e.target.closest("a[href]");
    if (!link || link.target || link.hasAttribute("download") || link.hasAttribute("data-modal") || link.hasAttribute("data-no-swap")) return;
    if (!link.closest("main#main-content[data-swap-group]")) return;
    const url = new URL(link.href, window.location.href);
    if (url.pathname === window.location.pathname && url.search === window.location.search && url.hash) return;  // a jump on the page
    if (!swappable(url, link)) return;
    e.preventDefault();
    go(url.href, "push");
  });

  // Back and Forward between pages of the group swap too; the page that started the visit has no state of ours, so any step that
  // lands on a page of the same group swaps.
  window.addEventListener("popstate", function () {
    if (!group(document)) return;
    const url = new URL(window.location.href);
    if (url.pathname + url.search === shown) return;
    // A page that steps through its own views (the Notebook's spaces and searches) takes Back between them itself.
    const main = document.querySelector("main#main-content");
    if (main && main.hasAttribute("data-swap-steps") && url.pathname === shown.split("?")[0]) { shown = url.pathname + url.search; return; }
    if (!swappable(url) && !document.querySelector('.header-views a[href^="' + url.pathname + '"]')) return;
    go(url.href, "none");
  });

  // go: swap to a page of the group. at: a script that put its own step in the history (the calendar's dates) says which page is
  // now on screen, so Back to the one before swaps it in.
  window.ccPageSwap = {
    go: (href) => go(href, "push"),
    at: (href) => { const u = new URL(href, window.location.href); shown = u.pathname + u.search; },
  };
})();
