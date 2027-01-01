  // src/router.ts
  var SETTINGS_TABS = ["general", "tags", "trash"];
  function parse2(hash) {
    const path = hash.split("?")[0].replace(/^#\/?/, "").split("/").filter(Boolean);  // ?q= is the search (cd.searchKeep)
    // Articles, bookmarks and links stayed in Curodav (Feeds) when Pineart became its own app again (2026-12-25): an old address
    // opens the boards.
    if (path[0] === "board" && path[1]) return { view: "board", id: Number(path[1]) };
    if (path[0] === "settings") {
      const tab = path[1] && SETTINGS_TABS.includes(path[1]) ? path[1] : "general";
      return { view: "settings", tab };
    }
    const sub = path[1] === "unorganized" ? "unorganized" : "organized";
    return { view: "boards", sub };
  }
  function href(route) {
    switch (route.view) {
      case "board":
        return `#/board/${route.id}`;
      case "settings":
        return `#/settings/${route.tab}`;
      case "boards":
        return `#/boards/${route.sub}`;
    }
  }
  function navigate(route) {
    const target = href(route);
    if (window.location.hash === target) window.dispatchEvent(new HashChangeEvent("hashchange"));
    else window.location.hash = target;
  }
  function onChange(handler) {
    window.addEventListener("hashchange", () => handler(parse2(window.location.hash)));
  }
  function current() {
    return parse2(window.location.hash);
  }

  // src/store.ts
  var Store = class {
    settings = null;
    tags = [];
    /** Co-occurrence pairs from `/api/tags/graph`, as `"a-b"` keys in both
     * directions for O(1) "have these two keywords ever appeared together?"
     * lookups — that's what search-filter gating (see `isConnected`) needs. */
    graphEdges = /* @__PURE__ */ new Set();
    listeners = /* @__PURE__ */ new Set();
    subscribe(listener) {
      this.listeners.add(listener);
      return () => this.listeners.delete(listener);
    }
    emit() {
      this.listeners.forEach((listener) => listener());
    }
    async loadSettings() {
      this.settings = await api.getSettings();
      this.emit();
      return this.settings;
    }
    async saveSettings(values) {
      this.settings = await api.putSettings(values);
      this.emit();
      return this.settings;
    }
    async loadTags() {
      this.tags = await api.listTags();
      this.emit();
      return this.tags;
    }
    /** Which keywords share a picture, so the search offers only the keywords that go with the ones picked. */
    async loadGraph() {
      const graph = await api.tagGraph();
      const edges = /* @__PURE__ */ new Set();
      for (const edge of graph.edges) {
        edges.add(`${edge.source}-${edge.target}`);
        edges.add(`${edge.target}-${edge.source}`);
      }
      this.graphEdges = edges;
      this.emit();
    }
    isConnected(tagIdA, tagIdB) {
      return this.graphEdges.has(`${tagIdA}-${tagIdB}`);
    }
    // ---------------------------------------------------------------------
    // "Remember last-used context" (advance.md §13) — small persisted bits of
    // state that make repeat visits less repetitive: the last board picked in
    // "add to board", the last sort/filter combination in Unorganized, the
    // last crop aspect ratio used. None of this is server state (it's specific
    // to this browser, not this collection), so plain localStorage rather than
    // a settings round-trip is the right layer for it.
    // ---------------------------------------------------------------------
    readLocal(key) {
      try {
        return localStorage.getItem(key);
      } catch {
        return null;
      }
    }
    writeLocal(key, value) {
      try {
        localStorage.setItem(key, value);
      } catch {
      }
    }
    get lastBoardId() {
      const raw = this.readLocal("artboard.lastBoardId");
      return raw ? Number(raw) : null;
    }
    set lastBoardId(id2) {
      this.writeLocal("artboard.lastBoardId", String(id2));
    }
    /** Last sort/filter query string used in Unorganized — distinct from the
     * `sessionStorage` "pendingQuery" used for a one-off jump from elsewhere
     * (e.g. clicking a tag in the graph); this is the everyday "same as last
     * time" default for opening the tab with nothing else asking for a
     * specific query. */
    get lastUnorganizedQuery() {
      return this.readLocal("artboard.lastUnorganizedQuery") ?? "";
    }
    set lastUnorganizedQuery(query) {
      this.writeLocal("artboard.lastUnorganizedQuery", query);
    }
    get lastCropAspect() {
      return this.readLocal("artboard.lastCropAspect");
    }
    set lastCropAspect(aspect) {
      this.writeLocal("artboard.lastCropAspect", aspect);
    }
  };
  var store = new Store();

  // src/components/cropModal.ts
  var PRESETS = {
    avatar: { title: window.t("Crop for avatar"), aspect: 1, round: true },
    banner: { title: window.t("Crop for banner"), aspect: 3.2, round: false },
    board_cover: { title: window.t("Crop for board cover"), aspect: 1.5, round: false }
  };
  var RATIO_CHOICES = [
    { label: window.t("Free"), value: "" },
    { label: "1:1", value: "1" },
    { label: "4:3", value: String(4 / 3) },
    { label: "3:2", value: String(3 / 2) },
    { label: "16:9", value: String(16 / 9) },
    { label: "3:4 (portrait)", value: String(3 / 4) },
    { label: "9:16 (portrait)", value: String(9 / 16) }
  ];
  // Curodav's crop editor does the cropping; Pineart adds its two switches under the tools.
  function openCropModal(options) {
    const preset = options.target ? PRESETS[options.target] : null;
    const canonicalToggle = toggleSwitch(true, void 0, window.t("Show this crop as the artwork's image"));
    const canonicalRow = el("div", { class: "cropper-switch" });
    canonicalRow.append(canonicalToggle.element, document.createTextNode(window.t("Show this crop as the artwork's image")));
    const resizeSwitch = toggleSwitch(false, void 0, window.t("Also resize the result"));
    const resizeRow = el("div", { class: "cropper-switch" });
    resizeRow.append(resizeSwitch.element, document.createTextNode(window.t("Also resize the result")));
    const sizeLine = el("div", { class: "cropper-switch" });
    const slider = cd("slider", { class: "crop-size", label: window.t("Output size"), value: 1 }); // 10 % to the full size
    const sizeText = el("span");
    sizeLine.append(slider, sizeText);
    let scale = 1;
    const syncResize = () => {
      sizeLine.hidden = !resizeSwitch.input.checked;
      sizeText.textContent = `${Math.round(scale * 100)} %`;
    };
    slider.addEventListener("input", () => { scale = 0.1 + slider.value * 0.9; syncResize(); });
    resizeSwitch.input.addEventListener("change", syncResize);
    syncResize();
    const extras = preset ? [resizeRow, sizeLine] : [canonicalRow, resizeRow, sizeLine];
    cd.crop({
      source: options.item.urls.display,
      title: preset ? preset.title : window.t("Crop / resize"),
      applyLabel: window.t("Apply crop"),
      output: "box",
      round: !!preset?.round,
      ratio: preset ? preset.aspect : Number(store.lastCropAspect ?? "") || 0,
      ratios: preset ? null : RATIO_CHOICES.map((c) => [c.label, c.value]),
      onRatio: (value) => { store.lastCropAspect = value; },
      extras
    }).then(guard(async (made) => {
      if (!made) return;
      const [x0, y0, x1, y1] = made.box;
      const w = Math.round((x1 - x0) * options.item.width);
      const derived = await api.crop(options.item.id, {
        x: Math.round(x0 * options.item.width),
        y: Math.round(y0 * options.item.height),
        w,
        h: Math.round((y1 - y0) * options.item.height),
        target: options.target,
        ...options.boardId ? { board_id: options.boardId } : {},
        ...resizeSwitch.input.checked && scale < 1 ? { output_width: Math.round(w * scale) } : {},
        ...preset ? {} : { make_canonical: canonicalToggle.input.checked }
      });
      options.onDone(derived);
    }));
  }

  // src/masonry.ts
  function gutter(container) {
    const raw = getComputedStyle(container).getPropertyValue("--gutter").trim();
    const parsed = Number.parseFloat(raw);
    return Number.isFinite(parsed) ? parsed : 14;
  }
  var MIN_COLUMNS = 2;
  function layout(container, entries, minColumnWidth = 190) {
    const visible = entries.filter((e) => e.el.style.display !== "none");
    if (!visible.length) {
      container.style.height = "0px";
      return;
    }
    const containerWidth = container.clientWidth;
    if (!containerWidth) return;
    const gap = gutter(container);
    const columns = Math.max(
      MIN_COLUMNS,
      Math.floor((containerWidth + gap) / (minColumnWidth + gap))
    );
    const columnWidth = (containerWidth - gap * (columns - 1)) / columns;
    const heights = new Array(columns).fill(0);
    for (const entry of visible) {
      let column = 0;
      for (let i = 1; i < columns; i++) if (heights[i] < heights[column]) column = i;
      const cardHeight = columnWidth / (entry.aspect || 1) + (entry.chrome ?? 0);
      entry.el.style.width = `${columnWidth}px`;
      entry.el.style.left = `${column * (columnWidth + gap)}px`;
      entry.el.style.top = `${heights[column]}px`;
      heights[column] += cardHeight + gap;
    }
    container.style.height = `${Math.max(0, ...heights)}px`;
  }
  function debounce(fn, ms) {
    let timer;
    return (...args) => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => fn(...args), ms);
    };
  }
  function observe(container, relayout) {
    const observer = new ResizeObserver(debounce(relayout, 60));
    observer.observe(container);
    return () => observer.disconnect();
  }

  // src/components/card.ts
  function makeCard(item2, options = {}) {
    const card = el("div", { class: `card${options.draggable ? " drag-item" : ""}` });
    card.dataset.itemId = String(item2.id);
    const img = el("img", {
      class: "art",
      src: item2.urls.thumb,
      alt: item2.title ?? "",
      loading: "lazy",
      decoding: "async"
    });
    img.style.aspectRatio = `${item2.width} / ${item2.height}`;
    img.style.background = item2.dominant_color ?? "var(--color-surface-2)";
    const stopShimmer = () => img.classList.add("loaded");
    if (img.complete) stopShimmer();
    else img.addEventListener("load", stopShimmer, { once: true });
    card.append(img);
    const toggleSelection = () => {
      const selected = card.classList.toggle("selected");
      options.onToggleSelect?.(item2, selected);
    };
    if (options.draggable) {
      card.append(el("div", { class: "handle" }, icon("drag", true)));
    }
    const overlay = el("div", { class: "overlay" });
    if (options.overlayAction) {
      const action = el("button", { class: "save-btn", type: "button" });
      action.textContent = options.overlayAction.label;
      action.addEventListener("click", (event) => {
        event.stopPropagation();
        options.overlayAction?.onClick(item2);
      });
      overlay.append(action);
    }
    card.append(overlay);
    const menuActions = [];
    if (options.withSelect) menuActions.push({ action: "__bulk_select", label: window.t("Bulk select") });
    (options.menuActions ?? []).forEach((action, index) => {
      menuActions.push(index === 0 && options.withSelect ? { ...action, dividerBefore: true } : action);
    });
    if (menuActions.length) {
      const wrap = el("div", { class: "kebab-wrap" });
      const button = el("button", { class: "kebab-btn", "aria-label": "More actions" }, icon("kebab", true));
      const menu = {
        trigger: button,
        ariaLabel: window.t("More actions"),
        sections: [{ items: menuActions }],
        onAction: (action) => {
          if (action === "__bulk_select") toggleSelection();
          else options.onMenuAction?.(action, item2);
        },
        onClose: () => wrap.classList.remove("open")
      };
      button.addEventListener("click", (event) => {
        event.stopPropagation();
        if (isActionMenuOpenFor(button)) { closeActionMenu(); return; }
        wrap.classList.add("open");
        openActionMenu(menu);
      });
      wrap.append(button);
      card.append(wrap);
      // Right click, a long press and Shift+F10 open the same menu.
      cd.contextMenu(card, () => ({ entries: menuEntries(menu), label: menu.ariaLabel }));
    }
    const extra = options.extra?.(item2);
    if (extra) card.append(extra);
    card.addEventListener("click", (event) => {
      const target = event.target;
      if (target.closest(".kebab-wrap") || target.closest(".trash-actions") || target.closest(".save-btn")) return;
      if (options.withSelect && (event.ctrlKey || event.metaKey || event.shiftKey)) {
        event.preventDefault();
        if (options.onModifierSelect) options.onModifierSelect(item2, { shiftKey: event.shiftKey });
        else toggleSelection();
        return;
      }
      if (options.withSelect && options.isSelecting?.()) {
        toggleSelection();
        return;
      }
      options.onOpen?.(item2);
    });
    return card;
  }

  // src/components/grid.ts
  var Grid = class {
    constructor(options) {
      this.options = options;
      this.root = el("div");
      this.container = el("div", { class: "masonry" });
      this.emptyEl = emptyStateMessage(options.emptyMessage ?? window.t("Nothing here yet"), options.emptyText);
      this.emptyEl.hidden = true;
      this.loadMoreBtn = el("button", { class: "btn outlined" });
      this.loadMoreBtn.textContent = window.t("Load more");
      this.loadMoreBtn.addEventListener("click", guard(() => this.loadMore()));
      this.footer = el("div", { style: "display:flex; gap:10px; justify-content:center; margin-top:22px;" });
      this.footer.append(this.loadMoreBtn);
      this.sentinel = el("div", { "aria-hidden": "true", style: "height:1px;" });
      this.root.append(this.container, this.emptyEl, this.sentinel, this.footer);
      this.disconnect = observe(this.container, () => this.relayout());
      this.container.addEventListener("click", (event) => {
        if (event.target !== this.container || this.marqueeDidDrag) return;
        if (event.clientY < this.contentBottom()) return;
        this.clearSelection();
      });
      if (options.infiniteScroll !== false) {
        this.sentinelObserver = new IntersectionObserver(
          (entries) => {
            if (entries.some((entry) => entry.isIntersecting)) {
              void this.loadMore().catch(() => void 0);
            }
          },
          { rootMargin: "600px 0px" }
        );
      }
      if (this.options.withSelect) this.wireMarqueeSelect();
      // Back, a reload or a drawing again brings the grid back to as many pictures as it showed (cd.keep).
      cd.keep.list("grid", { count: () => (this.container.isConnected ? this.items.length : 0),
        more: async () => { if (this.exhausted || !this.container.isConnected) return false; await this.loadMore(); return true; } });
    }
    root;
    container;
    footer;
    loadMoreBtn;
    emptyEl;
    entries = [];
    cursor = null;
    disconnect = null;
    sentinelObserver = null;
    sentinel;
    /** True while a page request is in flight. */
    loading = false;
    /**
     * Bumped by every reload. A response whose generation is stale is discarded
     * rather than appended: without this, changing the search while a page is in
     * flight lets the old page land on top of the new results.
     */
    generation = 0;
    /**
     * Ids already on screen. Infinite scroll makes overlapping requests far more
     * likely than a button ever did, and an item arriving twice would be rendered
     * twice — so membership is checked rather than assumed.
     */
    seen = /* @__PURE__ */ new Set();
    /** No further pages exist; stops the observer re-requesting the last one. */
    exhausted = false;
    /** The last card clicked with a modifier key — the anchor a Shift+click
     * range extends from. */
    lastClickedId = null;
    /**
     * Guards against the sentinel auto-firing before the caller's own first
     * load ever runs. The sentinel sits in an empty grid, which trivially
     * "intersects" the viewport, so the observer can fire on the very next
     * paint — before a caller who awaits something (e.g. fetching the board's
     * own metadata) ever gets to call `reload()`. When that race lands, the
     * observer's `loadMore()` sets `loading = true` first, so the caller's
     * later `reload()` no-ops against guard #1 in `loadMore()`, and the
     * observer's own response then gets discarded as stale by guard #2 — the
     * net result being zero completed fetches and a grid that never loads
     * until "Load more" is clicked by hand. Observing starts only once the
     * caller has actually completed one load of its own.
     */
    observing = false;
    items = [];
    total = 0;
    /** True for the click immediately following a marquee drag — set so that
     * click's own empty-background deselect doesn't immediately undo what the
     * drag just selected. */
    marqueeDidDrag = false;
    /** Click-drag across empty grid area draws a selection box and selects
     * every card it overlaps — the standard file-manager rubber-band pattern,
     * additive to whatever was already selected. */
    wireMarqueeSelect() {
      const MOVE_THRESHOLD = 4;
      this.container.addEventListener("mousedown", (event) => {
        if (event.button !== 0 || event.target !== this.container) return;
        const containerBox = this.container.getBoundingClientRect();
        const startX = event.clientX;
        const startY = event.clientY;
        let moved = false;
        let box = null;
        const onMove = (moveEvent) => {
          const dx = moveEvent.clientX - startX;
          const dy = moveEvent.clientY - startY;
          if (!moved && Math.hypot(dx, dy) < MOVE_THRESHOLD) return;
          if (!moved) {
            moved = true;
            this.marqueeDidDrag = true;
            box = el("div", { class: "marquee-box" });
            this.container.append(box);
          }
          const left = Math.min(startX, moveEvent.clientX) - containerBox.left;
          const top = Math.min(startY, moveEvent.clientY) - containerBox.top;
          const width = Math.abs(dx);
          const height = Math.abs(dy);
          box.style.left = `${left}px`;
          box.style.top = `${top}px`;
          box.style.width = `${width}px`;
          box.style.height = `${height}px`;
          const marqueeRect = box.getBoundingClientRect();
          for (const entry of this.entries) {
            const cardRect = entry.el.getBoundingClientRect();
            const overlaps = !(cardRect.right < marqueeRect.left || cardRect.left > marqueeRect.right || cardRect.bottom < marqueeRect.top || cardRect.top > marqueeRect.bottom);
            entry.el.classList.toggle("marquee-hover", overlaps);
          }
        };
        const onUp = () => {
          document.removeEventListener("mousemove", onMove);
          document.removeEventListener("mouseup", onUp);
          if (moved) {
            for (const entry of this.entries) {
              if (!entry.el.classList.contains("marquee-hover")) continue;
              entry.el.classList.remove("marquee-hover");
              if (!entry.el.classList.contains("selected")) {
                entry.el.classList.add("selected");
                const item2 = this.items[this.entries.indexOf(entry)];
                if (item2) this.options.onToggleSelect?.(item2, true);
              }
            }
            box?.remove();
            setTimeout(() => this.marqueeDidDrag = false, 0);
          }
        };
        document.addEventListener("mousemove", onMove);
        document.addEventListener("mouseup", onUp);
      });
    }
    /** Arms the infinite-scroll observer. Idempotent, and safe to call before
     * the observer exists (infiniteScroll: false leaves it null). */
    startObserving() {
      if (this.observing || !this.sentinelObserver) return;
      this.observing = true;
      this.sentinelObserver.observe(this.sentinel);
    }
    get element() {
      return this.root;
    }
    get gridElement() {
      return this.container;
    }
    /** Add a button beside "Load more" instead of in a row of its own. */
    addFooterAction(node) {
      this.footer.append(node);
    }
    /** Nothing to show: the empty state as on every Curo page (<cd-empty>), its actions (Surprise me) right under its words
     * instead of far below the empty grid (István 2026-12-27); with pictures they go back under the grid. */
    showEmpty(on) {
      this.emptyEl.hidden = !on;
      const actions = [...this.footer.children, ...this.emptyEl.querySelectorAll(":scope > [data-grid-action]")].filter((b) => b !== this.loadMoreBtn);
      actions.forEach((b) => { b.dataset.gridAction = ""; (on ? this.emptyEl : this.footer).append(b); });
      this.footer.hidden = on && this.loadMoreBtn.hidden;
    }
    /** Loads again after a change (Undo, tags added), keeping as many pictures and the place (cd.keep). */
    refresh() {
      return cd.keep.hold(() => this.reload());
    }
    async reload() {
      this.generation += 1;
      this.cursor = null;
      this.exhausted = false;
      this.items = [];
      this.seen.clear();
      this.entries.length = 0;
      this.container.replaceChildren();
      await this.loadMore();
      this.startObserving();
    }
    async loadMore() {
      if (this.loading || this.exhausted) return;
      this.loading = true;
      const generation = this.generation;
      this.loadMoreBtn.disabled = true;
      try {
        const page2 = await this.options.fetchPage(this.cursor);
        if (generation !== this.generation) return;
        this.total = page2.total;
        this.cursor = page2.next_cursor;
        this.exhausted = !page2.next_cursor;
        this.append(page2.items);
        this.loadMoreBtn.hidden = this.exhausted;
        this.showEmpty(this.items.length === 0);
      } finally {
        this.loading = false;
        this.loadMoreBtn.disabled = false;
      }
    }
    /** Adds items already in hand (used by "Surprise me", which is not paginated). */
    setItems(items, total = items.length) {
      this.generation += 1;
      this.items = [];
      this.seen.clear();
      this.entries.length = 0;
      this.container.replaceChildren();
      this.cursor = null;
      this.exhausted = true;
      this.total = total;
      this.loadMoreBtn.hidden = true;
      this.append(items);
      this.showEmpty(items.length === 0);
      this.startObserving();
    }
    append(items) {
      let index = 0;
      for (const item2 of items) {
        if (this.seen.has(item2.id)) continue;
        this.seen.add(item2.id);
        const card = makeCard(item2, {
          ...this.options,
          onModifierSelect: (clickedItem, event) => this.modifierSelect(clickedItem, event)
        });
        card.style.setProperty("--card-delay", `${Math.min(index, 10) * 25}ms`);
        index += 1;
        this.container.append(card);
        this.entries.push({ el: card, aspect: item2.width / item2.height });
        this.items.push(item2);
      }
      this.relayout();
    }
    /** Shift+click extends a range selection from the last-clicked card to this
     * one; Ctrl/Cmd+click toggles just this one. Both work without first
     * entering "selecting" mode through the ⋮ menu. */
    modifierSelect(item2, event) {
      const index = this.items.findIndex((i) => i.id === item2.id);
      if (index < 0) return;
      if (event.shiftKey && this.lastClickedId !== null) {
        const lastIndex = this.items.findIndex((i) => i.id === this.lastClickedId);
        if (lastIndex >= 0) {
          const [lo, hi] = lastIndex < index ? [lastIndex, index] : [index, lastIndex];
          for (let i = lo; i <= hi; i++) {
            const entry2 = this.entries[i];
            if (entry2 && !entry2.el.classList.contains("selected")) {
              entry2.el.classList.add("selected");
              this.options.onToggleSelect?.(this.items[i], true);
            }
          }
          this.lastClickedId = item2.id;
          return;
        }
      }
      const entry = this.entries[index];
      if (entry) {
        const selected = entry.el.classList.toggle("selected");
        this.options.onToggleSelect?.(item2, selected);
      }
      this.lastClickedId = item2.id;
    }
    /** The lowest bottom edge among all currently rendered cards, in viewport
     * coordinates — used to tell a click below the grid's content apart from a
     * click in a gutter between cards, since both land on `this.container` as
     * their `event.target`. Returns `-Infinity` when the grid is empty, so any
     * click counts as "outside". */
    contentBottom() {
      let maxBottom = -Infinity;
      for (const entry of this.entries) {
        maxBottom = Math.max(maxBottom, entry.el.getBoundingClientRect().bottom);
      }
      return maxBottom;
    }
    /** Clears every selected card and notifies the caller for each — used by
     * both the empty-background click and the marquee's own "start fresh"
     * cases where nothing is being explicitly deselected one at a time. */
    clearSelection() {
      for (const entry of this.entries) {
        if (!entry.el.classList.contains("selected")) continue;
        entry.el.classList.remove("selected");
        const item2 = this.items[this.entries.indexOf(entry)];
        if (item2) this.options.onToggleSelect?.(item2, false);
      }
    }
    removeItem(id2) {
      const index = this.items.findIndex((i) => i.id === id2);
      if (index < 0) return;
      this.seen.delete(id2);
      this.items.splice(index, 1);
      const [entry] = this.entries.splice(index, 1);
      this.total = Math.max(0, this.total - 1);
      this.showEmpty(this.items.length === 0);
      entry.el.classList.add("card-leaving");
      entry.el.addEventListener(
        "transitionend",
        () => {
          entry.el.remove();
          this.relayout();
        },
        { once: true }
      );
      setTimeout(() => {
        if (entry.el.isConnected) {
          entry.el.remove();
          this.relayout();
        }
      }, 260);
      this.relayout();
    }
    /** Re-reads the DOM order into the model — used after a SortableJS drop. */
    syncOrderFromDom() {
      const order = Array.from(this.container.children).map(
        (child) => Number(child.dataset.itemId)
      );
      const byId = new Map(this.items.map((item2) => [item2.id, item2]));
      const entryById = new Map(this.entries.map((entry) => [Number(entry.el.dataset.itemId), entry]));
      this.items = order.map((id2) => byId.get(id2)).filter(Boolean);
      this.entries.length = 0;
      for (const id2 of order) {
        const entry = entryById.get(id2);
        if (entry) this.entries.push(entry);
      }
      this.relayout();
      return order;
    }
    relayout() {
      layout(this.container, this.entries, this.options.minColumnWidth ?? 190);
    }
    destroy() {
      this.disconnect?.();
      this.disconnect = null;
      this.sentinelObserver?.disconnect();
      this.sentinelObserver = null;
    }
  };

  // src/components/pickers.ts
  function pickBoard(options = {}) {
    return new Promise((resolve) => {
      let settled = false;
      const modal = openModal({
        kind: "find",
        title: window.t("Add to board"),
        onClose: () => {
          if (!settled) resolve(null);
        }
      });
      const list = el("div", { class: "checkbox-list" });
      modal.body.append(list);
      modal.footer.append(cd.h("button", { type: "button", class: "btn ghost", onclick: () => modal.close() }, window.t("Cancel")));
      const finish = (board2) => {
        settled = true;
        store.lastBoardId = board2.id;
        resolve(board2);
        modal.close();
      };
      api.listBoards().then((boards) => {
        const usable = options.excludeDynamic ? boards.filter((b) => !b.is_dynamic) : boards;
        if (!usable.length) {
          const empty = el("p", { class: "hint" });
          empty.textContent = options.excludeDynamic ? window.t("No manual boards yet. Dynamic boards fill themselves from their keywords, so items cannot be added to them by hand.") : "No boards yet.";
          list.append(empty);
          return;
        }
        const lastId = store.lastBoardId;
        const ordered2 = lastId ? [...usable].sort((a, b) => a.id === lastId ? -1 : b.id === lastId ? 1 : 0) : usable;
        for (const board2 of ordered2) {
          const button = el("button", { class: "btn outlined", style: "justify-content:flex-start;" });
          button.textContent = board2.id === lastId ? `${board2.name} \xB7 ${board2.item_count} (last used)` : `${board2.name} \xB7 ${board2.item_count}`;
          button.addEventListener("click", () => finish(board2));
          list.append(button);
        }
      }).catch(() => {
        const failed = el("p", { class: "hint" });
        failed.textContent = window.t("Could not load boards.");
        list.append(failed);
      });
    });
  }
  function promptTags(title) {
    return new Promise((resolve) => {
      let settled = false;
      const modal = openModal({
        kind: "action",
        title,
        onClose: () => {
          if (!settled) resolve(null);
        }
      });
      const label = el("label");
      label.textContent = window.t("Keywords");
      const tagInput = new TagInput({ placeholder: "Start typing \u2014 suggestions appear as you go" });
      const submit = el("button", { class: "btn primary" });
      submit.append(cd.icon("check"), " " + window.t("Apply"));
      modal.body.append(label, tagInput.element);
      appendModalActions(modal, submit);
      tagInput.focus();
      const commit = () => {
        const names = [...tagInput.values, tagInput.pending].filter(Boolean);
        if (!names.length) return;
        settled = true;
        resolve(names);
        modal.close();
      };
      submit.addEventListener("click", commit);
    });
  }
  function openTagsEditorModal(item2, onChanged) {
    const modal = openModal({ kind: "view", title: window.t("Keywords") });
    const chipRow = el("div", { style: "margin: 12px 0;" });
    const runTagEditSerially = serialize();
    function renderChips(target) {
      chipRow.replaceChildren();
      if (!target.tags.length) {
        const empty = el("span", { class: "hint" });
        empty.textContent = window.t("No keywords yet.");
        chipRow.append(empty);
      }
      for (const tag2 of target.tags) {
        const chip = el("span", { class: "tag-chip" });
        const color = tagColor(tag2);
        chip.style.background = color;
        chip.style.color = readableTextColor(color);
        appendTagLabel(chip, tag2);
        const removeBtn = el("button", { type: "button", "aria-label": `Remove ${tag2.name}` }, "\xD7");
        removeBtn.addEventListener(
          "click",
          guard(
            () => runTagEditSerially(async () => {
              const updated = await api.patchItem(target.id, {
                tags: target.tags.filter((t) => t.id !== tag2.id).map((t) => t.name)
              });
              Object.assign(target, updated);
              renderChips(target);
              onChanged?.(updated);
            })
          )
        );
        chip.append(removeBtn);
        chipRow.append(chip);
      }
    }
    const label = el("label");
    label.textContent = window.t("Add a keyword");
    const tagInput = new TagInput({
      chips: false,
      placeholder: "keyword name",
      onPick: guard(
        (name) => runTagEditSerially(async () => {
          const updated = await api.patchItem(item2.id, {
            tags: [...item2.tags.map((t) => t.name), name]
          });
          Object.assign(item2, updated);
          renderChips(item2);
          onChanged?.(updated);
        })
      )
    });
    renderChips(item2);
    modal.body.append(chipRow, label, tagInput.element);
    appendDone(modal, cd.h("button", { type: "button", class: "btn primary", onclick: () => modal.close() }, window.t("Done")));
    tagInput.focus();
  }

  // src/components/itemModal.ts
  var ROLE_LABELS = {
    avatar: "Profile picture",
    banner: "Banner",
    board_cover: "Board cover"
  };
  // The picture window (István 2026-12-17, "as recommended"): the picture fills the left on a dark stage with arrows, a
  // count and full screen zoom; its variants are a strip under it. The right is a Curodav panel: the title as an
  // editable heading, calm rows (Boards, Tags, Source, Size, Added; Description behind Add a detail), then More like
  // this as a grid. Footer: one ⋯ menu and Add to board. It has its own address (?pin=<uid>): Back closes it and a
  // link opens it straight away.
  // The window makes its own history entry, so Back closes it; that entry carries the picture's address.
  function pinUrl(next) {
    const url = new URL(window.location.href);
    if (next) url.searchParams.set("pin", uid(next.id)); else url.searchParams.delete("pin");
    return url.pathname + url.search + url.hash;
  }
  function openItemModal(item2, options) {
    let current2 = item2;
    let index = options.siblings.findIndex((i) => i.id === item2.id);
    const runTagEditSerially = serialize();
    history.replaceState(history.state, "", pinUrl(null)); // opened from a link: the page behind has the plain address
    const modal = openModal({ bare: true, onClose: () => {
      document.removeEventListener("keydown", onKey);
      if (document.fullscreenElement) void document.exitFullscreen();
    } });
    modal.backdrop.classList.add("item-modal-overlay");
    modal.dialog.classList.add("item-modal", "pin-window");
    const stage = el("div", { class: "img-pane pin-stage" });
    const strip = el("div", { class: "pin-variants", role: "list", "aria-label": window.t("Variants") });
    const stageCol = el("div", { class: "pin-stage-col" });
    stageCol.append(stage, strip);
    const heading = el("h2", { class: "pin-title", tabindex: "0", role: "button" });
    const shut = el("button", { type: "button", class: "icon-btn", title: window.t("Close"), "aria-label": window.t("Close") }, icon("close", true));
    shut.addEventListener("click", () => modal.close());
    const head = el("div", { class: "pin-head" });
    head.append(heading, shut);
    const infoPane = el("div", { class: "info-pane" });
    const rightCol = el("div", { class: "item-modal-right" });
    rightCol.append(head, infoPane);
    const contentRow = el("div", { class: "item-modal-content" });
    contentRow.append(stageCol, rightCol);
    const footer = el("div", { class: "modal-footer" });
    modal.dialog.append(contentRow, footer);

    const go = (by) => {
      const to = index + by;
      if (!options.siblings.length || to < 0 || to >= options.siblings.length) return;
      index = to;
      render2(options.siblings[index]);
    };
    function onKey(event) {
      if (isTypingTarget(event)) return;
      if (event.key === "ArrowRight") go(1);
      else if (event.key === "ArrowLeft") go(-1);
    }
    document.addEventListener("keydown", onKey);
    {
      let startX = 0;
      let startY = 0;
      let tracking = false;
      const SWIPE_THRESHOLD = 60;
      stage.addEventListener("touchstart", (event) => {
        if (event.touches.length !== 1) return;
        startX = event.touches[0].clientX;
        startY = event.touches[0].clientY;
        tracking = true;
      }, { passive: true });
      stage.addEventListener("touchend", (event) => {
        if (!tracking) return;
        tracking = false;
        const touch = event.changedTouches[0];
        if (!touch) return;
        const dx = touch.clientX - startX;
        const dy = touch.clientY - startY;
        if (Math.abs(dy) > Math.abs(dx) && dy > SWIPE_THRESHOLD) modal.close();
        else if (Math.abs(dx) > Math.abs(dy) && Math.abs(dx) > SWIPE_THRESHOLD) go(dx < 0 ? 1 : -1);
      }, { passive: true });
    }

    // The stage: the picture (or a variant being looked at), arrows, the count; a click opens it full screen, where a
    // click zooms to the real size and the picture can be scrolled.
    function paintStage(next, shown) {
      const picture = el("img", { src: (shown ?? next).urls.display, alt: next.title ?? "", draggable: "false" });
      const parts = [picture];
      if (options.siblings.length > 1) {
        const prev = el("button", { type: "button", class: "pin-nav prev", "aria-label": window.t("Previous") }, icon("chevronLeft", true));
        const nextBtn = el("button", { type: "button", class: "pin-nav next", "aria-label": window.t("Next") }, icon("chevronRight", true));
        prev.disabled = index <= 0;
        nextBtn.disabled = index >= options.siblings.length - 1;
        prev.addEventListener("click", (e) => { e.stopPropagation(); go(-1); });
        nextBtn.addEventListener("click", (e) => { e.stopPropagation(); go(1); });
        const count = el("span", { class: "pin-count" });
        count.textContent = window.t("%(n)s of %(all)s", { n: index + 1, all: options.siblings.length });
        parts.push(prev, nextBtn, count);
      }
      stage.replaceChildren(...parts);
      stage.classList.remove("is-zoomed");
      stage.title = window.t("Full screen");
    }
    stage.addEventListener("click", (event) => {
      if (event.target.closest("button")) return;
      if (document.fullscreenElement === stage) { stage.classList.toggle("is-zoomed"); return; }
      void stage.requestFullscreen?.().catch(() => {});
    });
    document.addEventListener("fullscreenchange", () => { if (!document.fullscreenElement) stage.classList.remove("is-zoomed"); });

    // The variants: the original first, then crops and uploaded files. A click looks at one; its ⋯ (or right click)
    // shows it in the feed, names it or deletes it. "+" crops a copy or adds a file.
    const addInput = el("input", { type: "file", accept: "image/*" });
    addInput.hidden = true;
    function cropCopy(next) {
      openCropModal({ item: next, target: null, onDone: guard(async () => {
        const refreshed = await api.getItem(next.id);
        Object.assign(next, refreshed);
        render2(next);
        options.onChanged?.(refreshed);
        toast("New variant created");
      }) });
    }
    addInput.addEventListener("change", () => {
      const file = addInput.files?.[0];
      addInput.value = "";
      if (!file) return;
      const next = current2;
      void guard(async () => {
        await api.addVersion(next.id, file);
        const refreshed = await api.getItem(next.id);
        Object.assign(next, refreshed);
        render2(next);
        toast("Variant added");
      })();
    });
    async function paintVariants(next) {
      let got;
      try { got = await api.listVersions(next.id); } catch { got = null; }
      if (current2 !== next) return;
      strip.replaceChildren();
      const versions = got ? got.versions : [];
      // Only a picture with variants shows the strip; crops and files are added from ⋯.
      strip.hidden = versions.length < 2;
      let looking = got ? got.canonical_id : next.id;
      const cells = [];
      const menuFor = (version, anchor) => {
        const isRoot = version.id === got.artwork_id;
        return { label: window.t("Variant"), entries: [
          { label: window.t("Show this one in the feed"), icon: "eye", hidden: version.id === got.canonical_id, onSelect: guard(async () => {
            await api.setCanonical(got.artwork_id, version.id);
            const refreshed = await api.getItem(got.artwork_id);
            Object.assign(next, refreshed);
            options.onChanged?.(refreshed);
            render2(next);
            toast("Displayed variant changed");
          }) },
          // Named in place, under its thumbnail (no window over the window).
          { label: window.t("Name it…"), icon: "pencil", onSelect: () => {
            const input = el("input", { type: "text", class: "pin-variant-name", autocomplete: "off", "aria-label": window.t("Name this variant") });
            input.value = version.variant_label ?? "";
            anchor.after(input);
            input.focus();
            let done = false;
            const finish = guard(async (keep) => {
              if (done) return;
              done = true;
              input.remove();
              const name = input.value.trim();
              if (!keep || name === (version.variant_label ?? "")) return;
              const updated = await api.patchItem(version.id, { variant_label: name });
              version.variant_label = updated.variant_label;
              toast("Variant named");
              paintVariants(next);
            });
            input.addEventListener("keydown", (e) => {
              if (e.key === "Enter") { e.preventDefault(); finish(true); }
              else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); finish(false); }
            });
            input.addEventListener("blur", () => finish(true));
          } },
          { label: window.t("Download"), icon: "download", onSelect: () => el("a", { href: version.urls.download ?? version.urls.display, download: "" }).click() },
          { label: window.t("Delete"), icon: "trash", danger: true, hidden: isRoot, onSelect: guard(async () => {
            if (!await confirmDialog("Delete this variant? The artwork's other files are not affected.", "Delete variant")) return;
            await api.deleteItem(version.id);
            const refreshed = await api.getItem(got.artwork_id);
            Object.assign(next, refreshed);
            options.onChanged?.(refreshed);
            render2(next);
            toast("Variant deleted");
          }) },
        ].filter((e) => !e.hidden) };
      };
      for (const version of versions) {
        const cell = el("button", { type: "button", class: "pin-variant", role: "listitem" });
        const label = version.variant_label || (version.id === got.artwork_id ? window.t("Original") : ROLE_LABELS[version.derivative_target] || window.t("Variant"));
        cell.title = `${label} · ${version.width}×${version.height}${version.id === got.canonical_id ? " · " + window.t("shown in the feed") : ""}`;
        cell.setAttribute("aria-label", cell.title);
        cell.append(el("img", { src: version.urls.thumb, alt: "" }));
        if (version.id === got.canonical_id) cell.append(el("span", { class: "pin-variant-dot", "aria-hidden": "true" }));
        cell.addEventListener("click", () => { looking = version.id; cells.forEach((c) => c.classList.toggle("is-on", c === cell)); paintStage(next, version); });
        cd.contextMenu(cell, () => menuFor(version, cell));
        cell.classList.toggle("is-on", version.id === looking);
        cells.push(cell);
        strip.append(cell);
      }
      const plus = el("button", { type: "button", class: "pin-variant pin-variant-add", title: window.t("Add a variant"), "aria-label": window.t("Add a variant") }, icon("plus", true));
      plus.addEventListener("click", () => cd.menu(plus, [
        { label: window.t("Crop a copy…"), icon: "crop", onSelect: () => cropCopy(next) },
        { label: window.t("Upload a file…"), icon: "upload", onSelect: () => addInput.click() },
      ], { label: window.t("Add a variant") }));
      strip.append(plus, addInput);
    }

    function paintHeading(next) {
      heading.replaceChildren();
      heading.classList.toggle("is-empty", !next.title);
      heading.textContent = next.title || window.t("Untitled");
      heading.title = window.t("Rename");
    }
    function editHeading() {
      const next = current2;
      const input = el("input", { type: "text", class: "pin-title-input", "aria-label": window.t("Title"), autocomplete: "off" });
      input.value = next.title ?? "";
      heading.replaceWith(input);
      input.focus();
      input.select();
      let done = false;
      const finish = async (keep) => {
        if (done) return;
        done = true;
        const value = input.value.trim();
        input.replaceWith(heading);
        if (!keep || value === (next.title ?? "")) { paintHeading(next); return; }
        heading.textContent = value || window.t("Untitled");
        const sign = cd.saving(head);
        try {
          const updated = await api.patchItem(next.id, { title: value });
          Object.assign(next, updated);
          options.onChanged?.(updated);
          sign.done();
        } catch (error) { sign.failed(); toast(error.message || "Could not save that change", "error"); }
        paintHeading(next);
      };
      input.addEventListener("keydown", (e) => {
        if (e.key === "Enter") { e.preventDefault(); void finish(true); }
        else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); void finish(false); }
      });
      input.addEventListener("blur", () => void finish(true));
    }
    heading.addEventListener("click", editHeading);
    heading.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); editHeading(); } });

    function render2(next) {
      current2 = next;
      history.replaceState(history.state, "", pinUrl(next));
      paintStage(next);
      paintHeading(next);
      void paintVariants(next);
      // Curodav's view rows : click a value to edit it; it saves at once (Saving, then Saved).
      const rows = cd("inspector").make();
      const patch = (key) => async (value) => {
        const updated = await api.patchItem(next.id, { [key]: value });
        Object.assign(next, updated);
        options.onChanged?.(updated);
        return updated[key] ?? value;
      };
      const boardsBox = el("span", { class: "pin-chips" });
      const paintBoards = async () => {
        let list = [];
        try { list = await api.boardsOf(next.id); } catch { list = []; }
        if (current2 !== next) return;
        boardsBox.replaceChildren(...list.map((b) => {
          const chip = el("button", { type: "button", class: "chip pin-board-chip" });
          chip.textContent = b.name;
          chip.addEventListener("click", () => {
            history.replaceState(history.state, "", pinUrl(null));
            modal.close();
            navigate({ view: "board", id: b.id });
          });
          return chip;
        }));
        if (!list.length) boardsBox.append(Object.assign(el("span", { class: "vi-empty" }), { textContent: window.t("On no board yet") }));
      };
      rows.add({ key: "boards", icon: "layout-grid", label: window.t("Boards"), value: true, show: () => boardsBox });
      const tagBox = el("span", { class: "pin-chips" });
      renderTags(tagBox, next);
      rows.add({ key: "tags", icon: "tag", label: window.t("Keywords"), value: true, show: () => tagBox });
      const describe = () => ({ key: "description", icon: "align-left", label: window.t("Description"), value: next.description, edit: "long", save: patch("description") });
      const sourceRow = () => ({ key: "source", icon: "link", label: window.t("Source"), value: next.source_url, edit: "text", save: patch("source_url"),
        show: (v) => { const a = el("a", { href: /^https?:\/\//i.test(v) ? v : "#", target: "_blank", rel: "noopener noreferrer" }); a.textContent = v.replace(/^https?:\/\/(www\.)?/i, ""); a.title = v; return a; } });
      if (next.description) rows.add(describe());
      if (next.source_url) rows.add(sourceRow());
      // What a photo said about itself when it was added (read only: the file is the source).
      if (next.taken_at) rows.add({ key: "taken", icon: "camera", label: window.t("Taken"), value: formatDate(next.taken_at) });
      if (next.place) rows.add({ key: "place", icon: "map-pin", label: window.t("Place"), value: next.place });
      if (next.camera) rows.add({ key: "camera", icon: "aperture", label: window.t("Camera"), value: next.camera });
      rows.add({ key: "size", icon: "ruler", label: window.t("Size"), value: `${next.width} \xD7 ${next.height} \xB7 ${formatBytes(next.filesize)}` });
      rows.add({ key: "added", icon: "calendar", label: window.t("Added"), value: formatDate(next.added_at) });
      rows.addDetail([
        { key: "description", label: window.t("Description"), icon: "align-left", add: describe },
        { key: "source", label: window.t("Source"), icon: "link", add: sourceRow },
      ]);
      void paintBoards();

      const addToBoard = el("button", { type: "button", class: "btn primary" }, `${icon("addBoard", true)} ${window.t("Add to board")}`);
      addToBoard.addEventListener("click", guard(async () => {
        const board2 = await pickBoard({ excludeDynamic: true });
        if (!board2) return;
        await api.bulk({ item_ids: [next.id], action: "add_to_board", board_id: board2.id });
        toast(`Added to ${board2.name}`);
        void paintBoards();
      }));
      const more = el("button", { type: "button", class: "btn ghost icon-only", title: window.t("More"), "aria-label": window.t("More"), "aria-haspopup": "menu" }, icon("more", true));
      const moreEntries = () => [
        { label: window.t("Download"), icon: "download", onSelect: () => el("a", { href: next.urls.download, download: "" }).click() },
        { label: window.t("Crop a copy…"), icon: "crop", onSelect: () => cropCopy(next) },
        { label: window.t("Add a variant from a file…"), icon: "upload", onSelect: () => addInput.click() },
        { label: window.t("Copy link"), icon: "link", onSelect: () => {
          const url = new URL(window.location.href);
          url.searchParams.set("pin", uid(next.id));
          void navigator.clipboard?.writeText(url.href).then(() => toast("Link copied"), () => toast("The link could not be copied", "error"));
        } },
        null,
        { label: window.t("Delete"), icon: "trash", danger: true, onSelect: guard(async () => {
          if (!await confirmDialog("Move this item to the trash?", "Move to trash")) return;
          await api.deleteItem(next.id);
          options.onDeleted?.(next);
          toast("Moved to trash", "info", { label: window.t("Undo"), onClick: guard(async () => { await api.restoreItem(next.id); toast("Restored"); }) });
          modal.close();
        }) },
      ];
      more.addEventListener("click", () => cd.menu(more, moreEntries(), { label: window.t("More") }));
      cd.contextMenu(stage, moreEntries); // the picture itself: the same menu
      footer.replaceChildren(more, el("div", { class: "spacer" }), addToBoard);

      const recHead = el("h3", { class: "pin-section" });
      recHead.textContent = window.t("More like this");
      const recGrid = el("div", { class: "pin-more" });
      infoPane.replaceChildren(rows, recHead, recGrid);
      infoPane.scrollTop = 0;
      api.recommendations(next.id).then((recommended) => {
        if (current2.id !== next.id) return;
        if (!recommended.length) {
          recGrid.replaceChildren(Object.assign(el("p", { class: "vi-empty" }), { textContent: window.t("Nothing related yet: give a few more pictures keywords and they show up here.") }));
          return;
        }
        for (const rec of recommended) {
          const tile = el("button", { type: "button", class: "pin-more-tile", "aria-label": rec.title || window.t("Picture") });
          tile.append(el("img", { src: rec.urls.thumb, alt: "", loading: "lazy" }));
          tile.addEventListener("click", () => { index = options.siblings.findIndex((i) => i.id === rec.id); render2(rec); });
          recGrid.append(tile);
        }
      }).catch(() => {
        recGrid.replaceChildren(Object.assign(el("p", { class: "vi-empty" }), { textContent: window.t("Could not load recommendations.") }));
      });
    }
    function renderTags(container, target) {
      container.replaceChildren();
      for (const tag2 of target.tags) {
        const chip = el("span", { class: "tag-chip" });
        const color = tagColor(tag2);
        chip.style.background = color;
        chip.style.color = readableTextColor(color);
        if (tag2.link_url) {
          const link2 = el("a", { href: tag2.link_url, target: "_blank", rel: "noopener" });
          appendTagLabel(link2, tag2);
          link2.title = tag2.link_url;
          const linkIcon = el("span");
          linkIcon.innerHTML = icon("extlink", true);
          chip.append(link2, linkIcon);
        } else {
          appendTagLabel(chip, tag2);
        }
        const removeBtn = el("button", { type: "button", "aria-label": `Remove ${tag2.name}` }, "\xD7");
        removeBtn.addEventListener(
          "click",
          guard(
            () => runTagEditSerially(async () => {
              const updated = await api.patchItem(target.id, {
                tags: target.tags.filter((t) => t.id !== tag2.id).map((t) => t.name)
              });
              Object.assign(target, updated);
              renderTags(container, target);
              options.onChanged?.(updated);
            })
          )
        );
        chip.append(removeBtn);
        container.append(chip);
      }
      const addTag = el("button", { type: "button", class: "chip pin-add-tag", "aria-label": window.t("Add a keyword"), title: window.t("Add a keyword") }, `${icon("plus", true)}`);
      addTag.addEventListener("click", () => {
        const tagInput = new TagInput({
          chips: false,
          placeholder: "keyword name",
          onPick: guard(
            (name) => runTagEditSerially(async () => {
              const updated = await api.patchItem(target.id, {
                tags: [...target.tags.map((t) => t.name), name]
              });
              Object.assign(target, updated);
              renderTags(container, target);
              options.onChanged?.(updated);
            })
          )
        });
        tagInput.element.classList.add("inline");
        addTag.replaceWith(tagInput.element);
        tagInput.focus();
        tagInput.input.addEventListener("blur", () => {
          window.setTimeout(() => {
            if (tagInput.element.isConnected) tagInput.element.replaceWith(addTag);
          }, 200);
        });
      });
      container.append(addTag);
    }
    render2(current2);
  }

  // src/components/sortable.ts
  function sortableGrid(grid, handlers) {
    let held = null;
    let dragging = false;
    let from = { x: 0, y: 0 };
    let timer = 0;
    const cardAt = (target) => {
      let node = target;
      while (node && node.parentElement !== grid) node = node.parentElement;
      return node;
    };
    const start = () => {
      if (!held || dragging) return;
      dragging = true;
      held.classList.add("sortable-ghost");
      handlers.onStart();
    };
    const move = (event) => {
      if (!held) return;
      const far = Math.hypot(event.clientX - from.x, event.clientY - from.y) > 8;
      if (!dragging) {
        if (event.pointerType === "touch") {
          if (far) stop();
          return;
        }
        if (!far) return;
        start();
      }
      const over = cardAt(document.elementFromPoint(event.clientX, event.clientY));
      if (over && over !== held) {
        const after = Boolean(held.compareDocumentPosition(over) & Node.DOCUMENT_POSITION_FOLLOWING);
        grid.insertBefore(held, after ? over.nextSibling : over);
      }
    };
    const stop = () => {
      window.clearTimeout(timer);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", stop);
      window.removeEventListener("pointercancel", stop);
      if (dragging) {
        held?.classList.remove("sortable-ghost");
        const swallow = (event) => {
          event.stopPropagation();
          event.preventDefault();
        };
        grid.addEventListener("click", swallow, { capture: true, once: true });
        window.setTimeout(() => grid.removeEventListener("click", swallow, { capture: true }), 50);
        handlers.onEnd(true);
      }
      held = null;
      dragging = false;
    };
    const down = (event) => {
      if (event.button !== 0 || event.target.closest("button")) return;
      held = cardAt(event.target);
      if (!held) return;
      from = { x: event.clientX, y: event.clientY };
      if (event.pointerType === "touch") timer = window.setTimeout(start, 350);
      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", stop);
      window.addEventListener("pointercancel", stop);
    };
    const noNativeDrag = (event) => event.preventDefault();
    const noScroll = (event) => {
      if (dragging) event.preventDefault();
    };
    grid.addEventListener("pointerdown", down);
    grid.addEventListener("dragstart", noNativeDrag);
    grid.addEventListener("touchmove", noScroll, { passive: false });
    return () => {
      stop();
      grid.removeEventListener("pointerdown", down);
      grid.removeEventListener("dragstart", noNativeDrag);
      grid.removeEventListener("touchmove", noScroll);
    };
  }

