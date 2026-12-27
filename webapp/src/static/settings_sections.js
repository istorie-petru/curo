// Settings pages: every section heading folds its section away (István 2026-12-27, Settings audit 3). The important sections
// start open; a section the page marks as minor (section_row(collapsed=true), data-collapsed) starts closed. What the person opens
// or closes is kept for that page on this device. The heading's CSS hides the first block under a closed heading before this runs,
// so a closed section never flashes; this hides the rest up to the next heading and keeps it in step after a page swap or refresh.
(function () {
  "use strict";
  const KEY = "cd-settings-sections";
  const read = () => { try { return JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { return {}; } };
  const write = (all) => { try { localStorage.setItem(KEY, JSON.stringify(all)); } catch (e) { /* private mode: not kept */ } };
  const nameOf = (row) => row.id || (row.querySelector(".section-row-title") || row).textContent.trim();

  function blocks(row) {
    const out = [];
    for (let el = row.nextElementSibling; el && !el.classList.contains("section-row"); el = el.nextElementSibling) out.push(el);
    return out;
  }

  function show(row, open) {
    row.classList.toggle("is-closed", !open);
    const btn = row.querySelector(".section-row-toggle");
    if (btn) btn.setAttribute("aria-expanded", open ? "true" : "false");
    blocks(row).forEach((el) => { el.classList.toggle("section-folded", !open); });
  }

  function setup(root) {
    const main = (root && root.closest && root.closest("main.settings-page")) || document.querySelector("main.settings-page");
    if (!main) return;
    const kept = read()[location.pathname] || {};
    main.querySelectorAll(".section-row").forEach((row) => {
      if (row.closest("cd-window, dialog")) return;
      if (!row.querySelector(".section-row-toggle")) {
        const title = row.querySelector(".section-row-title");
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "section-row-toggle";
        while (title && title.firstChild) btn.appendChild(title.firstChild);
        if (title) title.appendChild(btn);
      }
      const name = nameOf(row);
      show(row, name in kept ? kept[name] : !row.hasAttribute("data-collapsed"));
    });
  }

  document.addEventListener("click", (e) => {
    const btn = e.target.closest && e.target.closest("main.settings-page .section-row-toggle");
    if (!btn) return;
    const row = btn.closest(".section-row");
    const open = row.classList.contains("is-closed");
    show(row, open);
    const all = read();
    all[location.pathname] = Object.assign(all[location.pathname] || {}, { [nameOf(row)]: open });
    write(all);
  });

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setup());
  else setup();
  ["cd-page-swapped", "cc-region-refreshed"].forEach((ev) => document.addEventListener(ev, () => setup()));
  document.addEventListener("cc-modal-content", (e) => setup(e.detail && e.detail.root));
})();
