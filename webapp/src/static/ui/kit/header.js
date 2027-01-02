// The header bar of every page and every web app (canon 2.2, rules/components.md "Header bar"). One shape everywhere:
//   sidebar · Back Forward (or the page's period arrows, or Undo Redo) · Up (only where the page has a parent) ·
//   the search field with Filters inside it · the page's few buttons · its view tabs · Add · the bell and the avatar.
//
//   <cd-header-bar side="main" up-href="/settings" up-label="Up to Settings" action="/tasks" placeholder="Search in Tasks"
//                  label="Search tasks" value="" filters='[...]' keep='[["space","x"]]'>
//     <button slot="tools">…</button> <a slot="views" class="header-view">List</a> <a slot="add" class="header-add">+</a>
//     <div slot="end">bell and avatar</div>
//   </cd-header-bar>
//
// Attributes (read once): side ("main" for the main sidebar, else a selector of the app's own side-panel button), plain (a
// note's page and Settings: a Back chevron, no search), back-href/back-label/back-history (that chevron), up-href/up-label/
// up-history, today (JSON {href, label, current}: a Today button in Up's place, the calendar's), nav (JSON, two {href, label, class} that replace Back and Forward), undo (the attribute name a page's Undo and
// Redo carry), banner (the header picture's address), app (a web app's key: its search never offers "everything").
// Search: action, placeholder, label, value, live (searches as you type and never leaves the page), mirror (a selector the
// typing is copied into), filters-attr (the Filters button opens the page's own filters), view-attr (a View, sort and filter
// button instead of Filters), everything (offers "Search everything instead"), field (JSON of extra attributes for the input),
// filters (JSON: [{name, label, value, default, options: [[value, label]]}]), keep (JSON pairs kept by a search), more (JSON
// {href, label, count}: a link at the foot of the Filters panel).
// The search as a filter station (István 2026-12-27, Home first): station (the Filters panel opens as soon as the field is
// focused), filter-action (a picked filter goes to this page with it, ?name=value, while Enter still searches at action), an
// option's third item (an address: picking it goes there, a space of Home), narrow (JSON {items, groups, text}: typing hides the
// page's items whose words do not match, and a group left with none, in place; the words stay in the address, cd.searchKeep).
// Children by slot: tools, views, add, end, bar (a page's own navigation bar instead of Back/Forward/search: the explorer's
// address), search (a page's own field inside the search box), title (beside the bar, the bulk count).
(function () {
  "use strict";
  const { h, icon } = cd;
  const json = (text, fallback) => { try { return text ? JSON.parse(text) : fallback; } catch (e) { return fallback; } };
  // An attribute string a template hands over for a button ('data-filters aria-pressed="false"'): set each on the element.
  const attrs = (el, text) => { (text || "").replace(/([\w:-]+)(?:="([^"]*)")?/g, (all, name, value) => { el.setAttribute(name, value || ""); return ""; }); return el; };
  const iconBtn = (props, name) => h(props.href ? "a" : "button", { class: "icon-btn", type: props.href ? null : "button", title: props.label, "aria-label": props.label, ...props, label: null }, icon(name));

  class HeaderBar extends cd.Element {
    build() {
      // Computed styles a template wrote as data-style (the avatar's colour): pages without dynamic_styles.js, the web apps, need
      // them set here, through the CSSOM, which the CSP allows.
      this.querySelectorAll("[data-style]").forEach((el) => el.dataset.style.split(";").forEach((d) => {
        const at = d.indexOf(":");
        if (at > 0) el.style.setProperty(d.slice(0, at).trim(), d.slice(at + 1).trim());
      }));
      // A child without a slot is one of the page's buttons; the explorer's own address bar takes the search's place; the search
      // itself is described by the <template slot="search-spec"> header_bar() writes (its data-hb holds the attributes above).
      [...this.children].forEach((c) => {
        if (c.hasAttribute("slot")) return;
        const quiet = c.matches("script, .cal-nav-label") || (c.matches("form") && !c.querySelector(":not(input[type=hidden])"));
        c.setAttribute("slot", c.matches(".explorer-bar") ? "bar" : quiet ? "keep" : c.matches(".header-add, .header-add-menu") ? "add"
          : c.matches(".header-bell, .header-profile") ? "end"
          : c.matches(".filter-dropdown") ? "filters" : c.matches(".header-rsb-btn:not([data-header-fold])") ? "panel" : "tools");
      });
      const kids = (slot) => [...this.children].filter((c) => c.getAttribute("slot") === slot).map((c) => { c.removeAttribute("slot"); return c; });
      const spec = kids("search-spec")[0];
      const own = spec ? json(spec.getAttribute("data-hb"), {}) : {};
      const a = (n) => {
        if (!(n in own)) return this.getAttribute(n);
        const v = own[n];
        return v === true ? "" : v === false || v == null ? null : typeof v === "object" ? JSON.stringify(v) : String(v);
      };
      this.flag = (n) => { const v = a(n); return v != null && v !== "false"; };
      const plain = this.flag("plain");
      const bar = h("div", { class: "page-header-narrow" + (a("app") ? " app-header" : "") + (a("banner") ? " has-banner" : "") });
      if (plain) bar.setAttribute("data-plain", "");
      if (a("banner")) bar.append(h("img", { class: "page-header-narrow-bg", src: a("banner"), alt: "", referrerpolicy: "no-referrer" }));

      const side = a("side");
      if (side === "main") bar.append(iconBtn({ class: "icon-btn header-sidebar-btn", "data-sidebar-toggle": "", "aria-pressed": "false", label: cd.tr("Show or hide the side panel") }, "sidebar"));
      else if (side) bar.append(iconBtn({ class: "icon-btn header-sidebar-btn", "data-header-side": side, label: cd.tr("Show or hide the side panel") }, "sidebar"));

      const actions = h("div", { class: "page-header-narrow-actions" });
      const ownBar = kids("bar");
      if (plain) {
        if (a("back-href")) bar.append(iconBtn({ href: a("back-href"), class: "icon-btn page-header-narrow-back", "data-back-history": this.flag("back-history") ? "" : null, label: a("back-label") }, "chevron-left"));
      } else if (ownBar.length) actions.append(...ownBar);
      // A page button marked data-header-fold is kept in the Filters panel, not in the bar (FR-3: Notes' Search inside notes,
      // Documents' defaults), so the bar holds one order on every page; it stays in the bar where the page has no Filters panel.
      const tools = kids("tools");
      const searching = !plain && !ownBar.length && (spec || this.hasAttribute("action") || this.hasAttribute("placeholder"));
      const folded = searching && !a("filters-attr") && !a("view-attr") ? tools.filter((c) => c.hasAttribute("data-header-fold")) : [];
      if (searching) actions.append(this.searchBar(a, kids("search"), kids("filters"), folded));
      bar.append(...kids("title"), h("div", { class: "spacer" }));
      actions.append(...tools.filter((c) => !folded.includes(c)));
      if (actions.children.length) bar.append(actions);
      const views = kids("views");
      if (views.length) {
        const nav = h("nav", { class: "header-views", "aria-label": cd.tr("Views") }, views);
        bar.append(nav);
        // Many views (Home's spaces, 2026-12-26) scroll sideways: the lit one is brought into sight.
        const on = nav.querySelector(".active");
        if (on) requestAnimationFrame(() => { if (nav.scrollWidth > nav.clientWidth) nav.scrollLeft = on.offsetLeft - (nav.clientWidth - on.offsetWidth) / 2; });
      }
      // A phone shows the page's buttons from More, so More is there only when the page has a button to show.
      if (!plain && [...actions.children].some((c) => !c.matches(".header-bar, .explorer-bar, [hidden], input[type=hidden]") && (c.children.length || c.textContent.trim()))) {
        bar.append(iconBtn({ class: "icon-btn header-more-btn", "data-header-more": "", "aria-expanded": "false", label: cd.tr("More") }, "ellipsis"));
      }
      const end = kids("end").flatMap((c) => (c.classList.contains("header-end") ? [...c.children] : [c]));
      const quietEnd = end.filter((c) => c.matches("script"));
      bar.append(...kids("add"), ...kids("panel"), ...end.filter((c) => !quietEnd.includes(c)));
      this.replaceChildren(bar, h("div", { class: "page-header-rows" }), ...kids("keep"), ...quietEnd);
      this.classList.add("page-header-region");
    }

    searchBar(a, ownField, extra, folded) {
      const flag = (n) => this.flag(n);
      const strip = h("div", { class: "explorer-bar header-bar", role: "toolbar", "aria-label": cd.tr("Navigation") });
      const nav = json(a("nav"), null);
      if (a("undo")) {
        strip.append(iconBtn({ [a("undo")]: "undo", disabled: "", label: cd.tr("Undo") , title: cd.tr("Undo (Ctrl+Z)") }, "undo-2"),
          iconBtn({ [a("undo")]: "redo", disabled: "", label: cd.tr("Redo"), title: cd.tr("Redo (Ctrl+Shift+Z)") }, "redo-2"));
      } else if (nav) {
        nav.forEach((n, i) => strip.append(iconBtn({ href: n.href, class: "icon-btn " + (n.class || ""), label: n.label }, i ? "chevron-right" : "chevron-left")));
      } else {
        strip.append(iconBtn({ "data-history-back": "", label: cd.tr("Back") }, "chevron-left"), iconBtn({ "data-history-forward": "", label: cd.tr("Forward") }, "chevron-right"));
      }
      // The calendar's Today in the Up slot (István 2026-12-22): back to the period holding now, dimmed when it is on screen.
      const today = json(a("today"), null);
      if (today) strip.append(iconBtn({ href: today.href, class: "icon-btn header-today" + (today.current ? " is-current" : ""), "data-header-today": "", "aria-current": today.current ? "date" : null, label: today.label, title: today.label + " (T)" }, "crosshair"));
      else if (a("up-href")) strip.append(iconBtn({ href: a("up-href"), class: "icon-btn page-header-narrow-back", "data-back-history": flag("up-history") ? "" : null, label: a("up-label") }, "arrow-up"));

      const filters = json(a("filters"), []);
      const active = filters.filter((f) => f.value && f.value !== (f.default || ""));
      const names = new Set(filters.map((f) => f.name));
      const form = h("form", { class: "explorer-address header-bar-search", method: "get", action: a("action") || "/search", role: "search", "data-header-form": "" });
      if (a("app") || a("action") !== "/search") form.setAttribute("data-header-scoped", "");
      if (flag("live")) form.setAttribute("data-header-live", "");
      if (a("mirror")) form.setAttribute("data-header-mirror", a("mirror"));
      if (flag("station")) form.setAttribute("data-header-station", "");
      if (a("narrow")) form.setAttribute("data-header-narrow", a("narrow"));
      const going = a("filter-action");
      if (going) form.dataset.filterAction = going;
      form.dataset.filterValues = JSON.stringify(Object.fromEntries(active.map((f) => [f.name, f.value])));
      json(a("keep"), []).forEach(([k, v]) => { if (v && !names.has(k)) form.append(h("input", { type: "hidden", name: k, value: v, "data-header-keep": "" })); });
      form.append(h("span", { class: "hb-lead", "aria-hidden": "true" }, icon("search")));
      active.forEach((f) => {
        const opt = (f.options || []).find((o) => String(o[0]) === String(f.value));
        // With filter-action the filter belongs to the page's address, not to the search Enter sends.
        if (!going) form.append(h("input", { type: "hidden", name: f.name, value: f.value, "data-header-filter-input": "" }));
        form.append(h("button", { type: "button", class: "header-filter-chip", "data-filter-clear": f.name, title: cd.tr("Remove this filter") }, opt ? opt[1] : f.value, icon("x")));
      });
      // A dropdown's choices before it is drawn (cd-option) or after (its boxes): [label, ticked].
      const ticks = (c) => (c.inputs && c.inputs().length ? c.inputs().filter((i) => !i.disabled).map((i) => [(i.closest("label") || i).textContent.trim(), i.checked])
        : [...c.querySelectorAll("cd-option:not([disabled])")].map((o) => [o.textContent.trim(), o.hasAttribute("checked")]));
      const some = (c) => { const t = ticks(c), on = t.filter((x) => x[1]).length; return on > 0 && on < t.length; };
      // A page's dropdown of several (Contacts' tags) with only some ticked is a chip too; its × ticks them all again.
      extra.filter((c) => ["multi", "filter"].includes(c.getAttribute("mode"))).forEach((c) => {
        const opts = ticks(c), on = opts.filter((x) => x[1]);
        if (!on.length || on.length === opts.length) return;
        const text = on.length <= 2 ? on.map((x) => x[0]).join(", ") : `${c.getAttribute("label") || ""} · ${on.length}`;
        const chip = h("button", { type: "button", class: "header-filter-chip", title: cd.tr("Remove this filter") }, text, icon("x"));
        chip.addEventListener("click", (e) => {
          e.stopPropagation();
          const inputs = c.inputs ? c.inputs() : [];
          inputs.forEach((i) => { i.checked = true; });
          if (inputs.length) inputs[inputs.length - 1].dispatchEvent(new Event("change", { bubbles: true }));
        });
        form.append(chip);
      });
      if (ownField.length) form.append(...ownField);
      else {
        const label = a("label") || cd.tr("Search everything");
        const input = h("input", { type: "search", name: "q", value: a("value") || "", "aria-label": label, title: label + " (/)", autocomplete: "off",
          enterkeyhint: "search", spellcheck: "false", "data-header-search": "", placeholder: a("placeholder") || cd.tr("Search everything"), ...json(a("field"), {}) });
        form.append(input, iconBtn({ class: "icon-btn hb-clear", "data-header-clear": "", hidden: input.value ? null : "", label: cd.tr("Clear") }, "x"));
      }
      const more = json(a("more"), null);
      // A page's own dropdown (a tag to show, several tags) joins the Filters panel; a chosen single one counts as a filter.
      const picked = extra.filter((c) => (c.getAttribute("mode") === "single" && c.querySelector("cd-option[checked]:not([value=''])")) || (["multi", "filter"].includes(c.getAttribute("mode")) && some(c))).length;
      const count = active.length + picked + ((more && more.count) || 0);
      if (a("view-attr")) {
        strip.append(form, attrs(h("button", { type: "button", class: "icon-btn explorer-view-trigger", title: cd.tr("View, sort and filter"), "aria-label": cd.tr("View, sort and filter") }, icon("filter")), a("view-attr")));
        return strip;
      }
      const fbtn = h("button", { type: "button", class: "header-filters-btn" + (count ? " is-on" : ""), title: cd.tr("Filters"), "aria-label": cd.tr("Filters") }, icon("filter"), count ? h("span", {}, String(count)) : null);
      if (a("filters-attr")) attrs(fbtn, a("filters-attr"));
      else { fbtn.setAttribute("data-header-filters", ""); fbtn.setAttribute("aria-haspopup", "dialog"); fbtn.setAttribute("aria-expanded", "false"); }
      form.append(fbtn);
      strip.append(form);
      // A page with filters of its own (Sound, Curotrack, Captures) fills an empty panel itself.
      strip.append(a("filters-attr") ? h("div", { class: "header-filters-panel", role: "dialog", "aria-label": cd.tr("Filters"), "data-header-filters-panel": "", hidden: "" })
        : this.filtersPanel(filters, more, flag("everything") && !a("app"), extra, folded));
      return strip;
    }

    filtersPanel(filters, more, everything, extra, folded) {
      const panel = h("div", { class: "header-filters-panel", role: "dialog", "aria-label": cd.tr("Filters"), "data-header-filters-panel": "", hidden: "" });
      filters.forEach((f) => {
        const on = String(f.value || f.default || "");
        panel.append(h("div", { class: "header-filters-group" }, h("div", { class: "header-filters-label" }, f.label),
          h("div", { class: "header-filters-options" }, (f.options || []).map(([v, l, href]) => href
            ? h("a", { class: "header-filter-opt", href, "aria-current": on === String(v) ? "page" : null, "aria-pressed": String(on === String(v)) }, l)
            : h("button", { type: "button", class: "header-filter-opt", "data-filter-name": f.name, "data-filter-value": v, "aria-pressed": String(on === String(v)) }, l)))));
      });
      (extra || []).forEach((c) => panel.append(h("div", { class: "header-filters-group" }, h("div", { class: "header-filters-label" }, c.getAttribute("label") || ""), pillsFor(c) || c)));
      if (more) panel.append(h("div", { class: "header-filters-group" }, h("a", { class: "btn ghost btn-sm btn-keep-label", href: more.href, "data-modal": "" }, icon("sliders-horizontal"), " " + more.label + (more.count ? ` (${more.count})` : ""))));
      if ((folded || []).length) panel.append(h("div", { class: "header-filters-group header-filters-tools" }, folded.map((c) => {
        c.classList.remove("icon-btn");
        c.classList.add("btn", "btn-ghost", "btn-sm", "btn-keep-label");
        c.append(" ", h("span", { class: "hb-fold-label" }, c.getAttribute("aria-label") || c.title || "")); // a toggle (the right panel's) writes its own again
        return c;
      })));
      if (!more && !filters.length && !(extra || []).length && !(folded || []).length) panel.append(h("p", { class: "header-filters-none" }, cd.tr("This page has no filters of its own.")));
      const anyOn = filters.some((f) => f.value && f.value !== (f.default || ""));
      panel.append(h("div", { class: "header-filters-foot" },
        anyOn ? h("button", { type: "button", class: "btn btn-ghost btn-sm btn-keep-label", "data-filter-clear-all": "" }, cd.tr("Clear all")) : null,
        everything ? h("button", { type: "button", class: "btn btn-ghost btn-sm btn-keep-label", "data-look-in": "everything" }, cd.tr("Search everything instead")) : null,
        h("span", { class: "spacer" }),
        h("button", { type: "button", class: "btn btn-sm primary btn-keep-label", "data-filters-done": "" }, cd.tr("Done"))));
      return panel;
    }

    wire() {
      this.strip = this.querySelector(".page-header-narrow");
      sync();
      if (window.ResizeObserver) new ResizeObserver(() => publish(this)).observe(this);
      publish(this);
    }
  }

  // ---- behaviour shared by every header bar (listeners on the document, so a header swapped in place keeps working) ----
  const DESKTOP = window.matchMedia("(min-width: 721px)");
  // The sidebar and the page sit under the header: its height is --hdr-h, and with its extra rows (the notes toolbar) --hdr-total.
  function publish(region) {
    if (!DESKTOP.matches || !region.isConnected || !region.strip) return;
    const root = document.documentElement.style;
    root.setProperty("--hdr-h", region.strip.getBoundingClientRect().height + "px");
    root.setProperty("--hdr-total", region.getBoundingClientRect().height + "px");
  }
  function sync() { document.querySelectorAll("[data-history-back]").forEach((b) => { b.disabled = window.history.length <= 1; }); }
  const formOf = (el) => el.closest(".header-bar, cd-header-bar, .header-filters-panel").querySelector("[data-header-form]") || (open && open.form);
  const submit = (form) => (form.requestSubmit ? form.requestSubmit() : form.submit());

  function everything(form) {
    form.action = "/search";
    form.querySelectorAll("[data-header-keep], [data-header-filter-input], .header-filter-chip").forEach((el) => el.remove());
    form.removeAttribute("data-header-scoped");
    const field = form.querySelector("[data-header-search]");
    if (field) { field.placeholder = cd.tr("Search everything"); field.setAttribute("aria-label", cd.tr("Search everything")); }
    if (field && field.value.trim()) submit(form); else if (field) field.focus();
  }
  // A filter that belongs to the page's address (filter-action): the page again with it set or taken away, the others kept.
  function goFilter(form, name, value) {
    const to = new URL(form.dataset.filterAction, location.href);
    const values = json(form.dataset.filterValues, {});
    if (value) values[name] = value; else delete values[name];
    Object.entries(values).forEach(([k, v]) => to.searchParams.set(k, v));
    location.href = to.pathname + to.search;
  }
  function setFilter(form, name, value) {
    form.querySelectorAll(`[data-header-filter-input][name="${CSS.escape(name)}"], [data-header-keep][name="${CSS.escape(name)}"]`).forEach((el) => el.remove());
    if (value) form.prepend(h("input", { type: "hidden", name, value, "data-header-filter-input": "" }));
  }
  const mirrorOf = (form) => (form && form.dataset.headerMirror ? document.querySelector(form.dataset.headerMirror) : null);

  // The Filters panel floats under the search box (cd.popover); a choice applies at once and the panel opens again on the page
  // that comes back, so several can be picked in a row.
  let open = null;
  function openFilters(btn) {
    const header = btn.closest("cd-header-bar") || document;
    const panel = header.querySelector("[data-header-filters-panel]") || (open && open.panel);
    if (!panel) return;
    const form = btn.closest("[data-header-form]");
    panel.hidden = false;
    panel.style.width = Math.min(460, window.innerWidth - 16) + "px";
    const pop = cd.popover({ panel, anchor: form, focusTo: btn, gap: 6, home: true, onClose: () => { panel.hidden = true; btn.setAttribute("aria-expanded", "false"); open = null; } });
    btn.setAttribute("aria-expanded", "true");
    open = { ...pop, panel, form, btn };
  }
  const REOPEN = "cc-filters-reopen";
  // A page's dropdown whose choices fit on a line or two (István 2026-12-21: "the tags should show if they fit") shows them as the
  // same pills as the other filters; the dropdown stays, hidden, and a pill ticks its box, so the page sends the same form.
  function pillsFor(c) {
    if (!c.inputs || c.getAttribute("mode") === "custom" || c.hasAttribute("remote")) return null;
    const inputs = c.inputs().filter((i) => !i.disabled && !i.closest("[hidden]"));
    const label = (i) => (i.closest("label") || i).textContent.trim();
    // Up to two dozen short ones wrap as pills (István 2026-12-27: the search is the filter station, Contacts' tags included).
    if (!inputs.length || inputs.length > 24 || inputs.map(label).join("").length > 260) return null;
    return h("div", { class: "header-filters-options" }, h("span", { hidden: "" }, c), inputs.map((input) => {
      // Every box ticked is no filter at all, so no pill is lit (as Home's tags): a wall of lit pills read as a choice.
      const lit = (i) => String(i.checked && !(input.type !== "radio" && inputs.every((x) => x.checked)));
      const pill = h("button", { type: "button", class: "header-filter-opt", "aria-pressed": lit(input) }, label(input));
      pill.addEventListener("click", () => {
        if (input.type === "radio") input.checked = true;
        else if (inputs.every((i) => i.checked)) inputs.forEach((i) => { i.checked = i === input; }); // all shown: a pick shows only that one
        else { input.checked = !input.checked; if (!inputs.some((i) => i.checked)) inputs.forEach((i) => { i.checked = true; }); } // none left: all again
        pill.parentElement.querySelectorAll(".header-filter-opt").forEach((b, n) => b.setAttribute("aria-pressed", lit(inputs[n])));
        keepOpen();
        input.dispatchEvent(new Event("change", { bubbles: true }));
      });
      return pill;
    }));
  }
  function keepOpen() { try { sessionStorage.setItem(REOPEN, String(Date.now())); } catch (e) { /* closes as before */ } }
  function reopen() {
    let at = 0;
    try { at = parseInt(sessionStorage.getItem(REOPEN) || "0", 10); sessionStorage.removeItem(REOPEN); } catch (e) { return; }
    const btn = document.querySelector("[data-header-filters]");
    if (at && Date.now() - at < 8000 && btn) openFilters(btn);
  }

  document.addEventListener("submit", (e) => {
    const form = e.target.closest && e.target.closest("[data-header-live]");
    if (form && form.hasAttribute("data-header-scoped")) e.preventDefault();
  }, true);
  // ---- the filter station: Filters open on focus, typing narrows the page in place ----
  document.addEventListener("focusin", (e) => {
    const field = e.target.matches && e.target.matches("[data-header-search]") ? e.target : null;
    const form = field && field.closest("[data-header-station]");
    const btn = form && form.querySelector(".header-filters-btn");
    if (!btn) return;
    if (btn.hasAttribute("data-header-filters")) {
      // A page with nothing to pick (Habits: typing narrows it) opens no empty panel.
      const panel = (btn.closest("cd-header-bar") || document).querySelector("[data-header-filters-panel]");
      if (panel && panel.querySelector(".header-filters-none")) return;
      if (!(open && open.btn === btn)) openFilters(btn);
      return;
    }
    // An app's own Filters (filters-attr: Curotrack, Curosound): its button opens them, the cursor stays in the field. A click
    // that focused the field would close them again as a click outside, so they open once that click is over.
    const go = () => { if (btn.getAttribute("aria-expanded") !== "true") { btn.click(); field.focus({ preventScroll: true }); } };
    if (pressed === field) field.addEventListener("click", () => setTimeout(go, 0), { once: true }); else go();
  });
  let pressed = null;
  document.addEventListener("pointerdown", (e) => { pressed = e.target.closest ? e.target.closest("[data-header-search]") : null; }, true);
  function narrow(form, words) {
    const spec = json(form.dataset.headerNarrow, null);
    if (!spec || !spec.items) return;
    const fold = (text) => (text || "").normalize("NFD").replace(/\p{Mn}/gu, "").toLowerCase();
    const parts = fold(words).split(/\s+/).filter(Boolean);
    // The words a row shows (spec.text, its title), not what it hides (a menu, a screen reader's label).
    const words_ = (el) => fold((spec.text && el.querySelector(spec.text) || el).innerText || "");
    // A class that lays a row out (display:flex) wins over [hidden], so the narrowing hides with its own attribute.
    const out = (el, gone) => el.toggleAttribute("data-narrowed-out", gone);
    document.querySelectorAll(spec.items).forEach((el) => out(el, parts.length > 0 && !parts.every((p) => words_(el).includes(p))));
    if (spec.groups) document.querySelectorAll(spec.groups).forEach((g) => {
      const items = g.querySelectorAll(spec.items);
      out(g, parts.length > 0 && items.length > 0 && [...items].every((el) => el.hasAttribute("data-narrowed-out")));
    });
  }
  function narrowAll() {
    document.querySelectorAll("[data-header-narrow]").forEach((form) => {
      const field = form.querySelector("[data-header-search]");
      const q = cd.searchKeep ? cd.searchKeep.read() : "";
      if (field && q && !field.value) { field.value = q; const clear = form.querySelector("[data-header-clear]"); if (clear) clear.hidden = false; }
      if (field) narrow(form, field.value);
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", narrowAll, { once: true }); else setTimeout(narrowAll, 0);
  window.addEventListener("pageshow", narrowAll);
  document.addEventListener("input", (e) => {
    const nf = e.target.matches && e.target.matches("[data-header-search]") && e.target.closest("[data-header-narrow]");
    if (nf) { narrow(nf, e.target.value); if (cd.searchKeep) cd.searchKeep.write(e.target.value); }
  });
  document.addEventListener("input", (e) => {
    if (!e.target.matches || !e.target.matches("[data-header-search]")) return;
    const form = e.target.closest("[data-header-form]");
    const clear = form && form.querySelector("[data-header-clear]");
    if (clear) clear.hidden = !e.target.value;
    const to = form && form.hasAttribute("data-header-scoped") ? mirrorOf(form) : null;
    if (to && to !== e.target) { to.value = e.target.value; to.dispatchEvent(new Event("input", { bubbles: true })); }
  });

  document.addEventListener("click", (e) => {
    const t = e.target.closest ? e.target : null;
    if (!t) return;
    if (t.closest("[data-history-back]")) { window.history.back(); return; }
    if (t.closest("[data-history-forward]")) { window.history.forward(); return; }
    const side = t.closest("[data-header-side]");
    if (side) { const own = document.querySelector(side.dataset.headerSide); if (own) own.click(); return; }
    const clear = t.closest("[data-header-clear]");
    if (clear) {
      const form = clear.closest("[data-header-form]");
      const field = form.querySelector("[data-header-search]");
      field.value = "";
      clear.hidden = true;
      field.dispatchEvent(new Event("input", { bubbles: true }));
      if (!form.hasAttribute("data-header-live") && new URL(location.href).searchParams.get("q")) submit(form); else field.focus();
      return;
    }
    const more = t.closest("[data-header-more]");
    if (more) {
      const on = more.closest(".page-header-narrow").classList.toggle("is-more-open");
      more.setAttribute("aria-expanded", String(on));
      return;
    }
    const fbtn = t.closest("[data-header-filters]");
    if (fbtn) { if (open && open.btn === fbtn) open.close(); else openFilters(fbtn); return; }
    const chip = t.closest("[data-filter-clear]");
    if (chip) {
      const form = chip.closest("[data-header-form]");
      if (form.dataset.filterAction) { goFilter(form, chip.dataset.filterClear, ""); return; }
      setFilter(form, chip.dataset.filterClear, ""); submit(form); return;
    }
    if (!open || !open.panel.contains(t)) return;
    const { form } = open;
    if (t.closest("[data-look-in]")) { open.close(); everything(form); return; }
    if (t.closest("[data-header-fold]")) { open.close(); return; } // its own link or window does the rest
    if (t.closest("[data-filters-done]")) { open.close(true); return; }
    const opt = t.closest("[data-filter-name]");
    if (opt && form.dataset.filterAction) { open.close(); goFilter(form, opt.dataset.filterName, opt.dataset.filterValue); return; }
    if (opt) { setFilter(form, opt.dataset.filterName, opt.dataset.filterValue); keepOpen(); open.close(); submit(form); return; }
    if (t.closest("[data-filter-clear-all]") && form.dataset.filterAction) { open.close(); location.href = new URL(form.dataset.filterAction, location.href).pathname; return; }
    if (t.closest("[data-filter-clear-all]")) { form.querySelectorAll("[data-header-filter-input]").forEach((el) => el.remove()); keepOpen(); open.close(); submit(form); }
  });

  // The page's keys (FR-5), never while something is being typed into or a window or menu is open: "/" puts the cursor in the
  // search field, N presses the header's Add (its window or its menu), ? lists the keys. Ctrl+K is command_palette.js's, Escape
  // the window's and the menu's own.
  const typing = (at) => at && (at.matches("input, textarea, select, [contenteditable]") || at.isContentEditable);
  const covered = () => (cd.window.isOpen && cd.window.isOpen()) || (cd.floating && cd.floating.isOpen()) || (cd.confirm.isOpen && cd.confirm.isOpen());
  const addButton = () => document.querySelector("cd-header-bar .header-add, cd-header-bar [slot=add] button");
  function keysWindow() {
    const row = (label, ...keys) => h("div", { class: "vi-row hb-key-row" }, h("span", { class: "vi-k" }, label), h("span", { class: "hb-keys" }, keys.map((k) => h("kbd", { class: "ctx-key" }, k))));
    const rows = [row(cd.tr("Find or add"), "Ctrl K"), row(cd.tr("Search"), "/")];
    if (addButton()) rows.push(row(cd.tr("Add"), "N"));
    if (document.querySelector("[data-header-today]")) rows.push(row(cd.tr("Today"), "T"));
    rows.push(row(cd.tr("Close"), "Esc"), row(cd.tr("Keys"), "?"));
    cd.window({ title: cd.tr("Keys"), kind: "view", className: "hb-keys-window", cancel: false, body: [h("div", { class: "vi-rows" }, rows)] });
  }
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented || typing(document.activeElement)) return;
    if (e.key === "/") {
      const field = document.querySelector("[data-header-search]");
      if (!field) return;
      e.preventDefault();
      field.focus();
      field.select();
    } else if ((e.key === "n" || e.key === "N") && !e.shiftKey && !covered()) {
      const add = addButton();
      if (!add) return;
      e.preventDefault();
      add.click();
    } else if (e.key === "?" && !covered()) {
      e.preventDefault();
      keysWindow();
    }
  });

  // A page's back arrow that means "back where I came from" (a note's): when the last page was one of ours it walks the history
  // like the browser's Back; opened from outside (a bookmark, a new tab) it follows its own link.
  document.addEventListener("click", (e) => {
    const link = e.target.closest && e.target.closest("a[data-back-history]");
    if (!link || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    let from = null;
    try { from = document.referrer ? new URL(document.referrer) : null; } catch (err) { from = null; }
    if (!from || from.origin !== location.origin || from.href === location.href || history.length <= 1) return;
    e.preventDefault();
    history.back();
  });

  document.addEventListener("cc-region-refreshed", () => { open = null; sync(); reopen(); });
  DESKTOP.addEventListener("change", () => document.querySelectorAll("cd-header-bar").forEach(publish));
  // Old callers (a page that swaps its header in place) asked page_header_bar.js to set the new one up; the element does it itself.
  window.ccPageHeader = { init() { document.querySelectorAll("cd-header-bar").forEach(publish); } };
  cd.define("header-bar", HeaderBar);
  cd.onContent(() => reopen()); // after the bars are built: the Filters button it reopens is theirs
})();
