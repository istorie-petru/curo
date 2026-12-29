  // src/components/colorPicker.ts
  function createColorPicker(current2, onChange2, ariaLabel = "Color", opts = {}) {
    const palette = opts.palette ?? TAG_PALETTE.map((hex) => ({ hex }));
    const trigger = el("button", { type: "button", class: "color-swatch-trigger" });
    trigger.setAttribute("aria-haspopup", "true");
    trigger.setAttribute("aria-expanded", "false");
    trigger.setAttribute("aria-label", ariaLabel);
    let value = current2;
    const paint = () => {
      trigger.style.background = value;
    };
    paint();
    trigger.addEventListener("click", (event) => {
      event.stopPropagation();
      if (isActionMenuOpenFor(trigger)) {
        closeActionMenu();
        return;
      }
      openActionMenu({
        trigger,
        align: "left",
        ariaLabel,
        renderContent: (panel) => {
          const grid = el("div", { class: "color-swatch-grid" });
          for (const { hex, name } of palette) {
            const swatch = el("button", {
              type: "button",
              class: `action-menu-item color-swatch-option${hex === value ? " selected" : ""}`,
              style: `background:${hex};`,
              title: name ?? hex,
              "aria-label": name ?? hex
            });
            swatch.addEventListener("click", () => {
              value = hex;
              paint();
              closeActionMenu();
              onChange2?.(value);
            });
            grid.append(swatch);
          }
          panel.append(grid);
        }
      });
    });
    return {
      element: trigger,
      getValue: () => value,
      setValue: (hex) => {
        value = hex;
        paint();
      }
    };
  }

  // src/components/iconPicker.ts
  function createIconPicker(keys, initial, onPick, opts = {}) {
    const trigger = el("button", { type: "button", class: "icon-swatch-trigger" });
    trigger.setAttribute("aria-haspopup", "true");
    trigger.setAttribute("aria-expanded", "false");
    if (opts.ariaLabel) trigger.setAttribute("aria-label", opts.ariaLabel);
    let chosen = initial ?? null;
    const paint = () => {
      trigger.innerHTML = chosen ? icon(chosen, true) : "\u2014";
    };
    paint();
    trigger.addEventListener("click", (event) => {
      event.stopPropagation();
      if (isActionMenuOpenFor(trigger)) {
        closeActionMenu();
        return;
      }
      openActionMenu({
        trigger,
        align: "left",
        ariaLabel: opts.ariaLabel,
        renderContent: (panel) => {
          const grid = el("div", { class: "icon-swatch-grid" });
          if (opts.allowNone) {
            const noneSwatch = el("button", {
              type: "button",
              class: `action-menu-item icon-swatch-option${chosen === null ? " selected" : ""}`,
              title: window.t("No icon"),
              "aria-label": "No icon"
            });
            noneSwatch.textContent = "\u2014";
            noneSwatch.addEventListener("click", () => {
              chosen = null;
              paint();
              closeActionMenu();
              onPick?.(chosen);
            });
            grid.append(noneSwatch);
          }
          for (const key of keys) {
            const swatch = el("button", {
              type: "button",
              class: `action-menu-item icon-swatch-option${key === chosen ? " selected" : ""}`,
              title: key,
              "aria-label": key
            });
            swatch.insertAdjacentHTML("beforeend", icon(key, true));
            swatch.addEventListener("click", () => {
              chosen = key;
              paint();
              closeActionMenu();
              onPick?.(chosen);
            });
            grid.append(swatch);
          }
          panel.append(grid);
        }
      });
    });
    return {
      element: trigger,
      get: () => chosen,
      set: (key) => {
        chosen = key;
        paint();
      }
    };
  }

  // src/components/categoryModal.ts
  function openCategoryModal(category2, onSaved) {
    const modal = openModal({
      className: "rows-modal-body",
      kind: category2 ? "view" : "new",
      menu: category2 ? deleteEntry(() => remove()) : null,
      maxWidth: category2 ? "380px" : void 0,
      title: category2 ? "Edit category" : "New category"
    });
    const nameInput = el("input", { type: "text", name: "name", placeholder: "e.g. Character" });
    nameInput.value = category2?.name ?? "";
    const colorPicker = createColorPicker(category2?.color ?? "#457b9d", void 0, "Color");
    const iconPicker = createIconPicker(DECORATIVE_ICON_KEYS, category2?.icon, void 0, {
      allowNone: true,
      ariaLabel: "Icon"
    });
    const links = toggleSwitch(category2?.links_enabled ?? false, void 0, "Tags can link out");
    // Art, Pictures or Inspiration (or a collection of one's own): its pictures show in that collection too. None by default.
    const sortsSelect = createSelect([{ value: "", label: window.t("None") }, ...collectionsList.map((c) => ({ value: c.uid, label: c.name }))],
      collectionsList.some((c) => c.uid === category2?.collection) ? category2.collection : "", void 0, { ariaLabel: window.t("Sorts into") });
    const save = category2 ? el("button", { class: "btn primary" }, window.t("Done")) : createButton("Create");
    const remove = guard(async () => {
          if (!await confirmDialog(
            `Delete "${category2.name}"? Tags under it become uncategorized \u2014 they are not deleted.`,
            "Delete"
          )) {
            return;
          }
          await api.deleteTagCategory(category2.id);
          modal.close();
          onSaved();
        });
    modal.body.append(cd.rows(window.t("Category"), cd.openRow("type", window.t("Name"), nameInput), cd.openRow("palette", window.t("Color"), colorPicker.element), cd.openRow("sparkles", window.t("Icon"), iconPicker.element), cd.openRow("link", window.t("Tags link out"), links.element), cd.openRow("folder", window.t("Sorts into"), sortsSelect.element)),
      Object.assign(el("p", { class: "hint" }), { textContent: window.t("Pictures with a tag of this category show in that collection.") }));
    if (category2) appendDone(modal, save); else appendModalActions(modal, save);
    save.addEventListener(
      "click",
      guardForm(modal.body, async () => {
        const name = nameInput.value.trim();
        if (!name) {
          toast("Name is required", "error");
          return;
        }
        save.disabled = true;
        const chosenIcon = iconPicker.get();
        try {
          if (category2) {
            await api.patchTagCategory(category2.id, {
              name,
              color: colorPicker.getValue(),
              links_enabled: links.input.checked,
              icon: chosenIcon,
              collection: sortsSelect.getValue()
            });
          } else {
            await api.createTagCategory(name, colorPicker.getValue(), links.input.checked, chosenIcon, sortsSelect.getValue());
          }
          modal.close();
          onSaved();
        } finally {
          save.disabled = false;
        }
      })
    );
    nameInput.focus();
  }

  // src/components/graphRuleModal.ts
  function categoryField(labelText, categories, selectedId, fieldName) {
    const select = createSelect(
      categories.map((category2) => ({ value: String(category2.id), label: category2.name })),
      selectedId !== void 0 ? String(selectedId) : String(categories[0]?.id ?? ""),
      void 0,
      { ariaLabel: labelText, name: fieldName }
    );
    return { row: cd.openRow("folder", labelText, select.element), select };
  }
  function openGraphRuleModal(rule2, categories, onSaved) {
    const modal = openModal({
      className: "rows-modal-body",
      kind: rule2 ? "view" : "new",
      menu: rule2 ? deleteEntry(() => remove()) : null,
      maxWidth: rule2 ? "420px" : void 0,
      title: rule2 ? "Edit rule" : "New rule"
    });
    const nameInput = el("input", {
      type: "text",
      name: "name",
      placeholder: "e.g. Hide Category\u2192Character"
    });
    nameInput.value = rule2 && rule2.name.includes(" \u2715 ") && rule2.name.includes(" via ") ? "" : rule2?.name ?? "";
    const from = categoryField(window.t("Between"), categories, rule2?.from_category.id, "from_category_id");
    const to = categoryField(window.t("And"), categories, rule2?.to_category.id, "to_category_id");
    const via = categoryField(window.t("Through"), categories, rule2?.via_category.id, "via_category_id");
    const hint = el("p", { class: "hint", style: "margin:10px 0;" });
    hint.textContent = window.t("Hides the direct edge between the first two categories whenever a tag also connects through the third.");
    const save = rule2 ? el("button", { class: "btn primary" }, window.t("Done")) : createButton("Create");
    const remove = guard(async () => {
          if (!await confirmDialog("Delete this rule?", "Delete")) return;
          await api.deleteGraphRule(rule2.id);
          modal.close();
          onSaved();
        });
    modal.body.append(cd.rows(window.t("Rule"), cd.openRow("type", window.t("Name"), nameInput), from.row, to.row, via.row), hint);
    if (rule2) appendDone(modal, save); else appendModalActions(modal, save);
    save.addEventListener(
      "click",
      guardForm(modal.body, async () => {
        const fromId = Number(from.select.getValue());
        const toId = Number(to.select.getValue());
        const viaId = Number(via.select.getValue());
        if (fromId === toId || fromId === viaId || toId === viaId) {
          toast("Pick three different categories", "error");
          return;
        }
        const name = nameInput.value.trim();
        save.disabled = true;
        try {
          if (rule2) {
            await api.patchGraphRule(rule2.id, {
              name,
              from_category_id: fromId,
              to_category_id: toId,
              via_category_id: viaId
            });
          } else {
            await api.createGraphRule(fromId, toId, viaId, name);
          }
          modal.close();
          onSaved();
        } finally {
          save.disabled = false;
        }
      })
    );
  }

  // src/components/force.ts
  function simulation(nodes, edges, width, height, initial, tick) {
    let forces = initial;
    let alpha = 1;
    let frame = 0;
    nodes.forEach((n, i) => {
      const angle = i * 2.4;
      const reach = 12 * Math.sqrt(i + 1);
      n.x = width / 2 + reach * Math.cos(angle);
      n.y = height / 2 + reach * Math.sin(angle);
      n.vx = 0;
      n.vy = 0;
    });
    const step = () => {
      for (let i = 0; i < nodes.length; i++) {
        const a = nodes[i];
        for (let j = i + 1; j < nodes.length; j++) {
          const b = nodes[j];
          let dx = b.x - a.x;
          let dy = b.y - a.y;
          if (!dx && !dy) {
            dx = 0.5 - Math.random();
            dy = 0.5 - Math.random();
          }
          const d2 = dx * dx + dy * dy;
          const push = forces.chargeStrength * alpha / Math.max(d2, 100);
          a.vx += dx * push;
          a.vy += dy * push;
          b.vx -= dx * push;
          b.vy -= dy * push;
          const room = a.radius + b.radius + 40;
          const d = Math.sqrt(d2);
          if (d < room) {
            const apart = (room - d) / Math.max(d, 1) * 0.2;
            a.vx -= dx * apart;
            a.vy -= dy * apart;
            b.vx += dx * apart;
            b.vy += dy * apart;
          }
        }
      }
      for (const edge of edges) {
        const a = edge.source;
        const b = edge.target;
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const d = Math.max(1, Math.hypot(dx, dy));
        const rest = Math.max(50, forces.linkDistance - edge.weight * 6);
        const pull = (d - rest) / d * forces.linkStrength * alpha * 0.5;
        a.vx += dx * pull;
        a.vy += dy * pull;
        b.vx -= dx * pull;
        b.vy -= dy * pull;
      }
      for (const n of nodes) {
        n.vx += (width / 2 - n.x) * forces.centerStrength * alpha;
        n.vy += (height / 2 - n.y) * forces.centerStrength * alpha;
        n.vx *= 0.68;
        n.vy *= 0.68;
        if (n.fixed) {
          n.x = n.fixed.x;
          n.y = n.fixed.y;
          n.vx = 0;
          n.vy = 0;
        } else {
          n.x += n.vx;
          n.y += n.vy;
        }
      }
    };
    const run = () => {
      step();
      tick();
      alpha *= 0.99;
      frame = alpha > 5e-3 ? window.requestAnimationFrame(run) : 0;
    };
    const heat = (value) => {
      alpha = Math.max(alpha, value);
      if (!frame) frame = window.requestAnimationFrame(run);
    };
    return {
      start() {
        tick();
        heat(1);
      },
      heat,
      forces(next) {
        forces = next;
        heat(0.3);
      },
      stop() {
        window.cancelAnimationFrame(frame);
        frame = 0;
      }
    };
  }

  // src/components/tagGraph.ts
  var DEFAULT_GRAPH_FORCES = {
    chargeStrength: -420,
    linkDistance: 110,
    linkStrength: 0.2,
    // Matches settings_store.DEFAULTS. A tag with no edges at all is held only
    // by this force and pushed only by charge, so it needs to be strong enough
    // on its own — a lower value here let isolated tags drift toward the edge
    // of the canvas with nothing pulling them back.
    centerStrength: 0.1
  };
  function renderTagGraph(container, data2, onSelect, forces = DEFAULT_GRAPH_FORCES, options = {}) {
    container.replaceChildren();
    const width = container.clientWidth || 700;
    const height = container.clientHeight || 460;
    const categoryGroups = /* @__PURE__ */ new Map();
    if (options.showCategories) {
      for (const tagNode of data2.nodes) {
        if (!tagNode.category) continue;
        const group = categoryGroups.get(tagNode.category.id) ?? {
          category: tagNode.category,
          usage: 0,
          tagIds: []
        };
        group.usage += tagNode.usage_count;
        group.tagIds.push(tagNode.id);
        categoryGroups.set(tagNode.category.id, group);
      }
    }
    const maxUsage = Math.max(
      1,
      ...data2.nodes.map((n) => n.usage_count),
      ...[...categoryGroups.values()].map((g) => g.usage)
    );
    const nodes = data2.nodes.map((node) => ({
      ...node,
      kind: "tag",
      graphId: `t${node.id}`,
      radius: 12 + 18 * Math.sqrt(node.usage_count / maxUsage)
    }));
    const edges = data2.edges.map((edge) => ({
      source: `t${edge.source}`,
      target: `t${edge.target}`,
      weight: edge.weight,
      kind: "cooccurrence"
    }));
    for (const group of categoryGroups.values()) {
      nodes.push({
        kind: "category",
        graphId: `c${group.category.id}`,
        id: group.category.id,
        name: group.category.name,
        color: group.category.color,
        usage_count: group.usage,
        link_url: null,
        nsfw: false,
        icon: group.category.icon ?? null,
        categoryRecord: group.category,
        radius: 12 + 18 * Math.sqrt(group.usage / maxUsage)
      });
      for (const tagId2 of group.tagIds) {
        edges.push({ source: `c${group.category.id}`, target: `t${tagId2}`, weight: 1, kind: "category" });
      }
    }
    const NS = "http://www.w3.org/2000/svg";
    const make = (tag2, attrs = {}) => {
      const node = document.createElementNS(NS, tag2);
      for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, String(value));
      return node;
    };
    const svg = make("svg", { width: "100%", height: "100%", viewBox: `0 0 ${width} ${height}` });
    const root = make("g");
    svg.append(root);
    container.append(svg);
    const view = { x: 0, y: 0, k: 1 };
    const applyView = () => root.setAttribute("transform", `translate(${view.x},${view.y}) scale(${view.k})`);
    const screen = (event) => {
      const matrix = svg.getScreenCTM();
      if (!matrix) return { x: event.clientX, y: event.clientY };
      const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
      return { x: point.x, y: point.y };
    };
    svg.addEventListener("wheel", (event) => {
      event.preventDefault();
      const at2 = screen(event);
      const k = Math.min(3, Math.max(0.4, view.k * Math.exp(-event.deltaY / 500)));
      view.x = at2.x - (at2.x - view.x) * k / view.k;
      view.y = at2.y - (at2.y - view.y) * k / view.k;
      view.k = k;
      applyView();
    }, { passive: false });
    svg.addEventListener("pointerdown", (event) => {
      if (event.target !== svg) return;
      const from = screen(event);
      const start = { x: view.x, y: view.y };
      svg.setPointerCapture(event.pointerId);
      const move = (next) => {
        const at2 = screen(next);
        view.x = start.x + at2.x - from.x;
        view.y = start.y + at2.y - from.y;
        applyView();
      };
      svg.addEventListener("pointermove", move);
      svg.addEventListener("lostpointercapture", () => svg.removeEventListener("pointermove", move), { once: true });
    });
    const recenterBtn = el(
      "button",
      { type: "button", class: "icon-btn graph-recenter-btn", title: window.t("Recenter"), "aria-label": "Recenter graph" },
      icon("focus", true)
    );
    recenterBtn.addEventListener("click", () => {
      Object.assign(view, { x: 0, y: 0, k: 1 });
      applyView();
    });
    container.append(recenterBtn);
    const linkLayer = make("g");
    const nodeLayer = make("g");
    root.append(linkLayer, nodeLayer);
    const byId = new Map(nodes.map((n) => [n.graphId, n]));
    const joined = edges.filter((e) => byId.has(e.source) && byId.has(e.target));
    for (const edge of joined) {
      edge.source = byId.get(edge.source);
      edge.target = byId.get(edge.target);
    }
    const lines = joined.map((edge) => {
      const source = edge.source;
      const line = make("line", { stroke: edge.kind === "category" ? source.color ?? "#999" : "#999", "stroke-width": 1.5 });
      line.style.strokeOpacity = edge.kind === "category" ? "0.35" : "0.45";
      if (edge.kind === "category") line.setAttribute("stroke-dasharray", "4,3");
      linkLayer.append(line);
      return line;
    });
    const sim = simulation(nodes, joined, width, height, forces, () => {
      joined.forEach((edge, i) => {
        const a = edge.source;
        const b = edge.target;
        lines[i].setAttribute("x1", String(a.x));
        lines[i].setAttribute("y1", String(a.y));
        lines[i].setAttribute("x2", String(b.x));
        lines[i].setAttribute("y2", String(b.y));
      });
      nodes.forEach((n, i) => groups[i].setAttribute("transform", `translate(${n.x},${n.y})`));
    });
    const groups = nodes.map((d) => {
      const group = make("g", { class: d.kind === "category" ? "graph-node graph-node--category" : "graph-node" });
      group.style.cursor = "pointer";
      const circle = make("circle", { r: d.radius });
      circle.style.fill = tagColor(d);
      if (d.kind === "category") {
        circle.style.stroke = "var(--color-surface)";
        circle.style.strokeWidth = "3";
      }
      const label = make("text", { dy: d.radius + 13, "text-anchor": "middle" });
      label.textContent = d.name;
      group.append(circle, label);
      nodeLayer.append(group);
      let wasDragged = false;
      group.addEventListener("pointerdown", (event) => {
        wasDragged = false;
        const from = screen(event);
        const start = { x: d.x, y: d.y };
        group.setPointerCapture(event.pointerId);
        d.fixed = { x: d.x, y: d.y };
        const move = (next) => {
          const at2 = screen(next);
          if (Math.hypot(at2.x - from.x, at2.y - from.y) > 3) wasDragged = true;
          d.fixed = { x: start.x + (at2.x - from.x) / view.k, y: start.y + (at2.y - from.y) / view.k };
          sim.heat(0.3);
        };
        group.addEventListener("pointermove", move);
        group.addEventListener("lostpointercapture", () => {
          group.removeEventListener("pointermove", move);
          d.fixed = void 0;
          if (wasDragged) return;
          if (d.kind === "category") {
            if (d.categoryRecord) options.onSelectCategory?.(d.categoryRecord);
          } else onSelect(d);
        }, { once: true });
      });
      group.addEventListener("pointerenter", () => {
        const near = /* @__PURE__ */ new Set([d]);
        for (const edge of joined) {
          if (edge.source === d) near.add(edge.target);
          if (edge.target === d) near.add(edge.source);
        }
        nodes.forEach((n, i) => {
          groups[i].style.opacity = near.has(n) ? "1" : "0.15";
        });
        joined.forEach((edge, i) => {
          lines[i].style.opacity = edge.source === d || edge.target === d ? "1" : "0.1";
        });
      });
      group.addEventListener("pointerleave", () => {
        groups.forEach((g) => {
          g.style.opacity = "1";
        });
        lines.forEach((l) => {
          l.style.opacity = "1";
        });
      });
      return group;
    });
    sim.start();
    return {
      updateNode(id2, changes) {
        const index = nodes.findIndex((n) => n.kind === "tag" && n.id === id2);
        if (index < 0) return;
        const target = nodes[index];
        if (changes.name !== void 0) target.name = changes.name;
        if (changes.color !== void 0) target.color = changes.color;
        if (changes.category !== void 0) target.category = changes.category;
        groups[index].querySelector("text").textContent = target.name;
        groups[index].querySelector("circle").style.fill = tagColor(target);
      },
      updateForces(next) {
        sim.forces(next);
      },
      destroy() {
        sim.stop();
        container.replaceChildren();
      }
    };
  }

  // src/views/settings.ts
  function graphForcesFromSettings() {
    const settings = store.settings;
    return DEFAULT_GRAPH_FORCES;
    return {
      chargeStrength: settings["tagGraph.charge_strength"] ?? DEFAULT_GRAPH_FORCES.chargeStrength,
      linkDistance: settings["tagGraph.link_distance"] ?? DEFAULT_GRAPH_FORCES.linkDistance,
      linkStrength: settings["tagGraph.link_strength"] ?? DEFAULT_GRAPH_FORCES.linkStrength,
      centerStrength: settings["tagGraph.center_strength"] ?? DEFAULT_GRAPH_FORCES.centerStrength
    };
  }
  function showCategoriesFromSettings() {
    return store.settings?.["tagGraph.show_categories"] ?? false;
  }
  var PANELS = [
    // Only what matters (István 2026-12-13): the profile and the look are Curodav's own, the browsing knobs are gone.
    { id: "general", label: window.t("General"), desc: "" },
    { id: "tags", label: window.t("Tags"), desc: "" },
    { id: "trash", label: window.t("Bin"), desc: "" }
  ];
  function renderSettings(root, activeTab) {
    const section = el("section", { class: "view active settings-view" });
    const shell = el("div", { class: "settings-shell" });
    const nav = el("nav", { class: "settings-nav" });
    const content = el("div", { class: "settings-content" });
    shell.append(nav, content);
    section.append(shell);
    root.replaceChildren(section);
    const navButtons = /* @__PURE__ */ new Map();
    const panelEls = /* @__PURE__ */ new Map();
    for (const { id: id2, label } of PANELS) {
      const button = el("button", { type: "button", class: "settings-nav-item", "data-tab": id2 });
      button.textContent = label;
      button.addEventListener("click", () => navigate({ view: "settings", tab: id2 }));
      nav.append(button);
      navButtons.set(id2, button);
      const panel = el("div", { class: "subview settings-panel" });
      content.append(panel);
      panelEls.set(id2, panel);
    }
    const loadedSettings = store.settings;
    if (!loadedSettings) {
      content.replaceChildren(el("p", { class: "hint" }, "Settings are still loading\u2026"));
      return { destroy: () => void 0, setTab: () => void 0 };
    }
    const settings = loadedSettings;
    function panelHeader(panelInfo) {
      const form = el("div", { class: "settings-form" });
      const heading = el("h2", { class: "view-title" });
      heading.textContent = panelInfo.label;
      form.append(heading);
      return form;
    }
    let graph = null;
    let trashGrid = null;
    let trashIntro = null;
    function buildGeneralPanel(panel) {
      const form = panelHeader(PANELS.find((p) => p.id === "general"));
      const privacy = el("div", { class: "settings-group" }, `<h4>${window.t("Privacy")}</h4>`);
      const nsfwRow = toggleRow(
        window.t("NSFW mode"),
        Boolean(settings["collection.nsfw_mode"]),
        async (value) => {
          await store.saveSettings({ "collection.nsfw_mode": value });
          await store.loadTags();
          await store.loadGraph();
        }
      );
      const nsfwHint = el("p", { class: "hint" });
      nsfwHint.textContent = window.t("Off hides the tags marked NSFW; on shows only them, until this tab closes.");
      privacy.append(nsfwRow, nsfwHint);
      // Feed shows only (István 10:52): the Feed keeps pictures with any of these tags; none = every picture. Collections and Boards
      // are not narrowed by it. Kept on this browser like the other look-and-feel settings.
      const feedGroup = el("div", { class: "settings-group" }, `<h4>${window.t("Feed")}</h4>`);
      const feedOnly = new TagInput({ placeholder: window.t("Every picture") });
      for (const name of settings["feed.only"] || []) feedOnly.commit(name);
      feedOnly.options.onChange = (values) => void guard(async () => {
        await store.saveSettings({ "feed.only": values });
      })();
      const feedRow = el("div", { class: "field-row pa-feed-only" });
      const feedLabel = el("span");
      feedLabel.textContent = window.t("Feed shows only");
      feedRow.append(feedLabel, feedOnly.element);
      const feedHint = el("p", { class: "hint" });
      feedHint.textContent = window.t("Pictures with any of these tags. Empty shows every picture. Collections and Boards are not filtered by it.");
      feedGroup.append(feedRow, feedHint);
      const cleanup = el("div", { class: "settings-group" }, `<h4>${window.t("Cleanup")}</h4>`);
      const duplicatesRow = el("div", { class: "field-row" });
      const duplicatesLabel = el("span");
      duplicatesLabel.textContent = window.t("Near-duplicate pictures");
      const duplicates = el("button", { type: "button", class: "btn outlined btn-fixed" });
      duplicates.textContent = window.t("Check duplicates");
      duplicates.addEventListener("click", openDuplicatesModal);
      duplicatesRow.append(duplicatesLabel, duplicates);
      const unusedRow = el("div", { class: "field-row" });
      const unusedLabel = el("span");
      const unusedBtn = el("button", { type: "button", class: "btn outlined btn-fixed" });
      unusedBtn.textContent = window.t("Delete them");
      unusedRow.append(unusedLabel, unusedBtn);
      let unused = [];
      async function countUnused() {
        unused = await api.unusedTags();
        unusedLabel.textContent = unused.length ? window.tn("%(num)s tag is on no picture", "%(num)s tags are on no picture", unused.length) : window.t("Every tag is on a picture");
        unusedBtn.hidden = !unused.length;
      }
      unusedBtn.addEventListener(
        "click",
        guard(async () => {
          const ok = await confirmDialog(`${window.t("Delete the tags on no picture?")} ${unused.map((t) => t.name).join(", ")}`, window.t("Delete unused tags"));
          if (!ok) return;
          for (const tag2 of unused) await api.deleteTag(tag2.id);
          await store.loadTags();
          await countUnused();
          toast(window.t("Unused tags deleted"));
        })
      );
      void countUnused();
      cleanup.append(duplicatesRow, unusedRow);
      form.append(privacy, feedGroup, cleanup);
      panel.append(form);
    }
    async function buildTagsPanel(panel) {
      const info = PANELS.find((p) => p.id === "tags");
      const heading = el("h2", { class: "view-title" });
      heading.textContent = info.label;
      panel.append(heading);
      const canvas = el("div", { id: "tagGraph" });
      const sidebar = el("div", { class: "tags-sidebar" });
      const sidebarTabs = el("div", { class: "tags-sidebar-tabs" });
      const sidebarPanels = /* @__PURE__ */ new Map();
      const SIDEBAR_TABS = [
        { id: "edit", label: window.t("Edit tag") },
        { id: "categories", label: window.t("Categories") },
      ];
      for (const tab of SIDEBAR_TABS) {
        const button = el("button", { type: "button", "data-tab": tab.id });
        button.textContent = tab.label;
        button.addEventListener("click", () => activateSidebarTab(tab.id));
        sidebarTabs.append(button);
        const sidebarPanel = el("div", { class: "tags-sidebar-panel" });
        sidebarPanels.set(tab.id, sidebarPanel);
      }
      function activateSidebarTab(tabId) {
        sidebarTabs.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabId));
        sidebarPanels.forEach((sidebarPanel, id2) => sidebarPanel.classList.toggle("active", id2 === tabId));
      }
      const showCategoriesRow = el("div", { class: "field-row" });
      const showCategoriesLabel = el("span");
      showCategoriesLabel.textContent = window.t("Show categories in graph");
      const showCategoriesSwitch = toggleSwitch(showCategoriesFromSettings(), void 0, "Show categories in graph");
      showCategoriesRow.append(showCategoriesLabel, showCategoriesSwitch.element);
      showCategoriesSwitch.input.addEventListener(
        "change",
        guard(async () => {
          const showCategories = showCategoriesSwitch.input.checked;
          await store.saveSettings({ "tagGraph.show_categories": showCategories });
          await refreshGraph();
          toast(showCategories ? "Categories shown in graph" : "Categories hidden from graph");
        })
      );
      const categoriesHint = el("p", { class: "view-desc", style: "margin-top:0;" });
      categoriesHint.textContent = "Group tags into supercategories \u2014 Character, Show, Media type, or anything else. A tag's color follows its category unless it has one of its own; board search lists tags under these headings.";
      const categoryListEl = el("div", { class: "sidebar-list" });
      const addCategoryBtn = el("button", { class: "btn outlined btn-block" }, `${icon("plus", true)} Add category`);
      const rulesHint = el("p", { class: "view-desc", style: "margin-top:0;" });
      rulesHint.textContent = 'Hide a direct edge between two categories when a tag on one side already connects through a third. Example: don\u2019t connect "Category" to "Character" when that character already connects via "Show".';
      const rulesList = el("div", { class: "sidebar-list" });
      const addRuleBtn = el("button", { class: "btn outlined btn-block" }, `${icon("plus", true)} Add rule`);
      const editor = el("div");
      editor.hidden = true;
      const nameRow = el("div", { class: "field-col" });
      const nameLabel = el("label");
      nameLabel.textContent = window.t("Name");
      const nameInput = el("input", { type: "text" });
      nameRow.append(nameLabel, nameInput);
      const categoryRow = el("div", { class: "field-col" });
      const categoryRowLabel = el("label");
      categoryRowLabel.textContent = window.t("Category");
      let handleCategoryChange = () => {
      };
      const categorySelect = createSelect(
        [{ value: "", label: "\u2014 none \u2014" }],
        "",
        (value) => handleCategoryChange(value),
        { ariaLabel: window.t("Category") }
      );
      categoryRow.append(categoryRowLabel, categorySelect.element);
      const linkRow = el("div", { class: "field-col" });
      const linkRowLabel = el("label");
      linkRowLabel.textContent = window.t("Link");
      const linkInput = el("input", { type: "url", placeholder: "https://\u2026" });
      linkRow.append(linkRowLabel, linkInput);
      linkRow.hidden = true;
      const hideRow = el("div", { class: "field-row" });
      const hideRowLabel = el("span");
      hideRowLabel.textContent = window.t("NSFW tag");
      const hideSwitch = toggleSwitch(false, void 0, "NSFW tag");
      const hideInput = hideSwitch.input;
      hideRow.append(hideRowLabel, hideSwitch.element);
      const hideHint = el("p", { class: "hint", style: "margin-top:-4px;" });
      hideHint.textContent = "Hidden from the Feed and boards by default \u2014 switch on NSFW mode in Collection settings to see it.";
      const linkRowWrap = el("div", { class: "field-col", style: "margin-top:10px;" });
      const linkRowLabel2 = el("label");
      linkRowLabel2.textContent = window.t("Link to (existing or new tag)");
      const linkToInput = new TagInput({
        chips: false,
        placeholder: "tag name",
        onPick: guard(async (name) => {
          if (!selectedTag) return;
          const result = await api.linkTag(selectedTag.id, name);
          await store.loadTags();
          toast(`Linked \u2014 ${result.items_tagged} item(s) also tagged "${result.linked_tag.name}"`);
        })
      });
      linkRowWrap.append(linkRowLabel2, linkToInput.element);
      const mergeRow = el("div", { class: "field-col", style: "margin-top:10px;" });
      const mergeRowLabel = el("label");
      mergeRowLabel.textContent = window.t("Merge into");
      const mergeSelect = createSelect([], "", void 0, { ariaLabel: window.t("Merge into") });
      mergeRow.append(mergeRowLabel, mergeSelect.element);
      const mergeBtn = el("button", {
        class: "btn outlined btn-block",
        style: "margin-top:6px;"
      }, `${icon("merge", true)} Merge tag`);
      const appearanceRow = el("div", { class: "field-grid", style: "margin-top:14px;" });
      const colorCol = el("div");
      const colorLabel = el("span", { class: "hint", style: "display:block; margin-bottom:6px;" });
      colorLabel.textContent = window.t("Color");
      let handleColorChange = () => {
      };
      const colorPicker = createColorPicker("#457b9d", (hex) => handleColorChange(hex), "Color");
      colorCol.append(colorLabel, colorPicker.element);
      const iconCol = el("div");
      const iconColLabel = el("span", { class: "hint", style: "display:block; margin-bottom:6px;" });
      iconColLabel.textContent = window.t("Icon");
      const tagIconPicker = createIconPicker(
        DECORATIVE_ICON_KEYS,
        null,
        guard(async (key) => {
          if (!selectedTag) return;
          const updated = await api.patchTag(selectedTag.id, { icon: key });
          selectedTag.icon = updated.icon;
          await store.loadTags();
          toast(key ? "Tag icon updated" : "Tag icon cleared");
        }),
        { allowNone: true, ariaLabel: window.t("Icon") }
      );
      iconCol.append(iconColLabel, tagIconPicker.element);
      appearanceRow.append(colorCol, iconCol);
      const viewImages = el("button", {
        class: "btn tonal btn-block",
        style: "margin-top:14px;"
      }, `${icon("search", true)} View images`);
      const deleteTagBtn = el("button", {
        class: "btn danger subtle btn-block",
        style: "margin-top:10px;"
      }, `${icon("trash", true)} Delete tag`);
      editor.append(
        // Identity, classification, behavior — the descriptive fields.
        nameRow,
        categoryRow,
        linkRow,
        hideRow,
        hideHint,
        // Appearance (color + icon) is the true last field, per the
        // "color and icons should always be at the end of the list" rule.
        appearanceRow,
        // Actions below this point, not fields — merge-into stays paired
        // with its own Merge button rather than separated by appearanceRow,
        // the same "pick a target, act on it immediately below" pattern as
        // View images/Delete tag. Link-to comes first, as the non-destructive
        // sibling of merge just below it.
        linkRowWrap,
        mergeRow,
        mergeBtn,
        viewImages,
        deleteTagBtn
      );
      const emptyHint = el("p", { class: "view-desc", style: "margin-top:0;" });
      emptyHint.textContent = window.t("Click a tag in the graph to edit its name or color, or jump to its filtered collection.");
      sidebarPanels.get("edit").append(emptyHint, editor);
      const clearColorsHint = el("p", { class: "view-desc" });
      clearColorsHint.textContent = "Removes every color assigned directly to a tag. Category colors are untouched \u2014 affected tags fall back to their category's color, or the default palette.";
      const clearColorsBtn = el(
        "button",
        { class: "btn outlined btn-block" },
        `${icon("palette", true)} Clear all tag colors`
      );
      clearColorsBtn.addEventListener(
        "click",
        guard(async () => {
          const ok = await confirmDialog(
            "Remove every color assigned directly to a tag? Category colors are untouched. This cannot be undone.",
            "Clear colors"
          );
          if (!ok) return;
          const result = await api.clearTagColors();
          await store.loadTags();
          if (selectedTag) {
            selectedTag.color = null;
            colorPicker.setValue("#457b9d");
          }
          await refreshGraph();
          toast(`Cleared color from ${result.cleared} tag(s)`);
        })
      );
      // Graph rules sit with the categories they join; the physics sliders are gone (István 2026-12-13).
      sidebarPanels.get("categories").append(
        categoriesHint,
        categoryListEl,
        addCategoryBtn,
        el("div", { class: "tags-sidebar-divider" }),
        showCategoriesRow,
        rulesHint,
        rulesList,
        addRuleBtn,
        el("div", { class: "tags-sidebar-divider" }),
        clearColorsHint,
        clearColorsBtn
      );
      sidebar.append(sidebarTabs, ...sidebarPanels.values());
      activateSidebarTab("edit");
      const graphCol = el("div", { class: "tags-graph-col" });
      graphCol.append(canvas);
      const layout2 = el("div", { class: "tags-layout" });
      layout2.append(graphCol, sidebar);
      panel.append(layout2);
      let categories = [];
      function renderCategoryList() {
        categoryListEl.replaceChildren();
        if (!categories.length) {
          const hint = el("span", { class: "hint" });
          hint.textContent = window.t("No categories yet.");
          categoryListEl.append(hint);
          return;
        }
        for (const category2 of categories) {
          const row = el("div", { class: "sidebar-list-row" });
          const name = el("span", { class: "row-name" });
          const dot = el("span", { class: "tag-dot" });
          dot.style.background = category2.color;
          name.append(dot);
          if (category2.icon) name.insertAdjacentHTML("beforeend", icon(category2.icon, true));
          name.append(document.createTextNode(category2.name));
          if (category2.links_enabled) name.insertAdjacentHTML("beforeend", icon("extlink", true));
          const actions = el("div", { class: "row-actions" });
          const editBtn = el("button", { type: "button", "aria-label": `Edit ${category2.name}` }, icon("edit", true));
          editBtn.addEventListener("click", () => {
            openCategoryModal(category2, guard(async () => {
              await loadCategories();
              await refreshGraph();
            }));
          });
          const removeBtn = el("button", { type: "button", "aria-label": `Delete ${category2.name}` }, icon("trash", true));
          removeBtn.addEventListener(
            "click",
            guard(async () => {
              const ok = await confirmDialog(
                `Delete "${category2.name}"? Tags under it become uncategorized \u2014 they are not deleted.`,
                "Delete"
              );
              if (!ok) return;
              await api.deleteTagCategory(category2.id);
              await loadCategories();
              await refreshGraph();
              toast("Category deleted");
            })
          );
          actions.append(editBtn, removeBtn);
          row.append(name, actions);
          categoryListEl.append(row);
        }
      }
      function refreshCategorySelect(currentId) {
        categorySelect.setOptions(
          [
            { value: "", label: "\u2014 none \u2014" },
            ...categories.map((category2) => ({ value: String(category2.id), label: category2.name }))
          ],
          currentId ? String(currentId) : ""
        );
      }
      async function renderGraphRules() {
        rulesList.replaceChildren();
        addRuleBtn.disabled = categories.length < 3;
        if (categories.length < 3) {
          const hint = el("span", { class: "hint" });
          hint.textContent = window.t("Add at least three categories to write a rule.");
          rulesList.append(hint);
          return;
        }
        const rules = await api.listGraphRules();
        if (!rules.length) {
          const hint = el("span", { class: "hint" });
          hint.textContent = "No rules yet \u2014 every co-occurrence draws an edge.";
          rulesList.append(hint);
          return;
        }
        for (const rule2 of rules) {
          const row = el("div", { class: "sidebar-list-row" });
          const name = el("span", { class: "row-name" });
          name.textContent = rule2.name;
          const actions = el("div", { class: "row-actions" });
          const editBtn = el("button", { type: "button", "aria-label": `Edit ${rule2.name}` }, icon("edit", true));
          editBtn.addEventListener("click", () => {
            openGraphRuleModal(rule2, categories, guard(async () => {
              await renderGraphRules();
              await refreshGraph();
            }));
          });
          const removeBtn = el("button", { type: "button", "aria-label": `Delete ${rule2.name}` }, icon("trash", true));
          removeBtn.addEventListener(
            "click",
            guard(async () => {
              if (!await confirmDialog(`Delete the "${rule2.name}" rule?`, "Delete")) return;
              await api.deleteGraphRule(rule2.id);
              await renderGraphRules();
              await refreshGraph();
              toast("Rule deleted");
            })
          );
          actions.append(editBtn, removeBtn);
          row.append(name, actions);
          rulesList.append(row);
        }
      }
      addRuleBtn.addEventListener("click", () => {
        openGraphRuleModal(null, categories, guard(async () => {
          await renderGraphRules();
          await refreshGraph();
        }));
      });
      addCategoryBtn.addEventListener("click", () => {
        openCategoryModal(null, guard(async () => {
          await loadCategories();
          await refreshGraph();
        }));
      });
      async function loadCategories() {
        categories = await api.listTagCategories();
        renderCategoryList();
        if (!editor.hidden) refreshCategorySelect(selectedTag?.category?.id ?? null);
        await renderGraphRules();
      }
      let selectedTag = null;
      let refreshGraph = async () => {
      };
      const data2 = await api.tagGraph(true);
      await loadCategories();
      if (!data2.nodes.length) {
        canvas.replaceChildren(
          emptyStateMessage(window.t("No tags yet"), window.t("Tag a few pictures and the graph fills in."), "tag")
        );
        return;
      }
      function tagGraphOptions() {
        return {
          showCategories: showCategoriesFromSettings(),
          onSelectCategory: (category2) => {
            openCategoryModal(category2, guard(async () => {
              await loadCategories();
              await refreshGraph();
            }));
          }
        };
      }
      refreshGraph = async () => {
        const fresh = await api.tagGraph(true);
        graph?.destroy();
        graph = renderTagGraph(canvas, fresh, select, graphForcesFromSettings(), tagGraphOptions());
      };
      const select = (node) => {
        selectedTag = node;
        editor.hidden = false;
        emptyHint.hidden = true;
        activateSidebarTab("edit");
        nameInput.value = node.name;
        colorPicker.setValue(node.color ?? "#457b9d");
        refreshCategorySelect(node.category?.id ?? null);
        linkRow.hidden = !node.category?.links_enabled;
        linkInput.value = node.link_url ?? "";
        hideInput.checked = node.nsfw ?? false;
        tagIconPicker.set(node.icon ?? null);
        const mergeTargets = store.tags.filter((other) => other.id !== node.id);
        mergeSelect.setOptions(
          mergeTargets.map((other) => ({ value: String(other.id), label: other.name })),
          mergeTargets[0] ? String(mergeTargets[0].id) : ""
        );
      };
      graph = renderTagGraph(canvas, data2, select, graphForcesFromSettings(), tagGraphOptions());
      nameInput.addEventListener(
        "change",
        guard(async () => {
          if (!selectedTag) return;
          const updated = await api.patchTag(selectedTag.id, { name: nameInput.value.trim() });
          graph?.updateNode(selectedTag.id, { name: updated.name });
          selectedTag.name = updated.name;
          await store.loadTags();
          toast("Tag renamed");
        })
      );
      handleColorChange = guard(async (hex) => {
        if (!selectedTag) return;
        const updated = await api.patchTag(selectedTag.id, { color: hex });
        graph?.updateNode(selectedTag.id, { color: updated.color ?? void 0 });
        selectedTag.color = updated.color;
        await store.loadTags();
        toast("Tag color updated");
      });
      handleCategoryChange = guard(async (value) => {
        if (!selectedTag) return;
        const updated = await api.patchTag(
          selectedTag.id,
          value ? { category_id: Number(value) } : { clear_category: true }
        );
        graph?.updateNode(selectedTag.id, { color: updated.color, category: updated.category });
        selectedTag.category = updated.category;
        linkRow.hidden = !updated.category?.links_enabled;
        await store.loadTags();
        toast("Category updated");
      });
      linkInput.addEventListener(
        "change",
        guard(async () => {
          if (!selectedTag) return;
          const updated = await api.patchTag(selectedTag.id, { link_url: linkInput.value.trim() });
          selectedTag.link_url = updated.link_url;
          linkInput.value = updated.link_url ?? "";
          await store.loadTags();
          toast("Link updated");
        })
      );
      hideInput.addEventListener(
        "change",
        guard(async () => {
          if (!selectedTag) return;
          const updated = await api.patchTag(selectedTag.id, { nsfw: hideInput.checked });
          selectedTag.nsfw = updated.nsfw;
          toast(hideInput.checked ? "Marked as NSFW" : "No longer marked as NSFW");
        })
      );
      viewImages.addEventListener("click", () => {
        if (!selectedTag) return;
        const slug = store.tags.find((t) => t.id === selectedTag.id)?.slug ?? selectedTag.name;
        sessionStorage.setItem("artboard.pendingQuery", `tag:${slug}`);
        navigate({ view: "boards", sub: "unorganized" });
      });
      mergeBtn.addEventListener(
        "click",
        guard(async () => {
          if (!selectedTag) return;
          const targetId = Number(mergeSelect.getValue());
          if (!targetId) {
            toast("Add another tag first \u2014 there's nothing to merge into yet");
            return;
          }
          const targetName = mergeSelect.getLabel() || "that tag";
          const ok = await confirmDialog(
            `Merge "${selectedTag.name}" into "${targetName}"? Every item carrying "${selectedTag.name}" will carry "${targetName}" instead, and "${selectedTag.name}" is deleted. This cannot be undone.`,
            "Merge tag"
          );
          if (!ok) return;
          const result = await api.mergeTag(selectedTag.id, targetId);
          selectedTag = null;
          editor.hidden = true;
          emptyHint.hidden = false;
          await store.loadTags();
          await refreshGraph();
          toast(`Merged \u2014 ${result.items_reassigned} item(s) reassigned`);
        })
      );
      deleteTagBtn.addEventListener(
        "click",
        guard(async () => {
          if (!selectedTag) return;
          const ok = await confirmDialog(
            `Permanently delete the "${selectedTag.name}" tag? It is removed from every item that carries it. This cannot be undone.`,
            "Delete tag"
          );
          if (!ok) return;
          await api.deleteTag(selectedTag.id);
          selectedTag = null;
          editor.hidden = true;
          emptyHint.hidden = false;
          await store.loadTags();
          await refreshGraph();
          toast("Tag deleted");
        })
      );
    }
    async function buildTrashPanel(panel) {
      const info = PANELS.find((p) => p.id === "trash");
      const heading = el("h2", { class: "view-title" });
      heading.textContent = info.label;
      const retention = store.settings?.["storage.trash_retention_days"] ?? 30;
      trashIntro = el("p", { class: "view-desc" });
      trashIntro.textContent = window.t("Deleted pictures stay here for %(n)s days.", { n: retention });
      const headRow = el("div", { class: "bin-head" });
      const purgeAll = el("button", { type: "button", class: "icon-btn", "aria-label": window.t("More"), title: window.t("More") }, icon("kebab", true));
      headRow.append(heading, purgeAll);
      trashGrid = new Grid({
        minColumnWidth: 190,
        emptyMessage: window.t("The bin is empty"),
        fetchPage: (cursor) => api.trash(cursor),
        extra: (item2) => {
          const actions = el("div", { class: "trash-actions" });
          const restore = el("button", { class: "btn tonal" }, `${icon("restore", true)} Restore`);
          restore.addEventListener(
            "click",
            guard(async () => {
              await api.restoreItem(item2.id);
              trashGrid?.removeItem(item2.id);
              toast("Restored");
            })
          );
          const purge = el("button", { class: "btn danger subtle" }, `${icon("trash", true)} Purge`);
          purge.addEventListener(
            "click",
            guard(async () => {
              const ok = await confirmDialog(
                "Permanently delete this image? The file is removed from disk and this cannot be undone.",
                "Delete permanently"
              );
              if (!ok) return;
              await api.purgeItem(item2.id);
              trashGrid?.removeItem(item2.id);
              toast("Permanently deleted");
            })
          );
          actions.append(restore, purge);
          return actions;
        }
      });
      trashGrid.gridElement.classList.add("trash-masonry");
      const emptyBin = guard(async () => {
        const ok = await confirmDialog(
          window.t("Delete everything in the bin for good? The picture files are removed from disk."),
          window.t("Empty the bin")
        );
        if (!ok) return;
        const result = await api.purge(true);
        await trashGrid?.reload();
        toast(window.tn("%(num)s picture deleted for good", "%(num)s pictures deleted for good", result.purged));
      });
      purgeAll.addEventListener("click", (event) => {
        event.stopPropagation();
        toggleActionMenu({
          trigger: purgeAll,
          ariaLabel: window.t("More"),
          sections: [{ items: [{ action: "empty", label: window.t("Empty the bin"), icon: "trash", danger: true }] }],
          onAction: (action) => {
            if (action === "empty") void emptyBin();
          }
        });
      });
      panel.append(headRow, trashIntro, trashGrid.element);
      await trashGrid.reload();
      trashGrid.gridElement.querySelectorAll(".card").forEach((card) => card.classList.add("trash-card"));
    }
    const built = /* @__PURE__ */ new Set();
    async function ensureBuilt(tab) {
      if (tab === "trash") {
        if (built.has("trash")) {
          const retention = store.settings?.["storage.trash_retention_days"] ?? 30;
          if (trashIntro) trashIntro.textContent = window.t("Deleted pictures stay here for %(n)s days.", { n: retention });
          await trashGrid?.reload();
          return;
        }
        built.add("trash");
        await buildTrashPanel(panelEls.get("trash"));
        return;
      }
      if (built.has(tab)) return;
      built.add(tab);
      switch (tab) {
        case "general":
          buildGeneralPanel(panelEls.get("general"));
          break;
        case "tags":
          await buildTagsPanel(panelEls.get("tags"));
          break;
      }
    }
    function setTab(tab) {
      const resolved = SETTINGS_TABS.includes(tab) ? tab : "general";
      for (const { id: id2 } of PANELS) {
        navButtons.get(id2).classList.toggle("active", id2 === resolved);
        panelEls.get(id2).classList.toggle("active", id2 === resolved);
      }
      shell.classList.toggle("settings-shell--wide", resolved === "tags" || resolved === "trash");
      void ensureBuilt(resolved);
    }
    setTab(activeTab);
    return {
      destroy: () => {
        graph?.destroy();
        trashGrid?.destroy();
      },
      setTab
    };
  }
  function groupNearDuplicates(pairs) {
    const parent = /* @__PURE__ */ new Map();
    const itemsById = /* @__PURE__ */ new Map();
    const find2 = (id2) => {
      let root = id2;
      while (parent.get(root) !== root) root = parent.get(root);
      let cursor = id2;
      while (parent.get(cursor) !== root) {
        const next = parent.get(cursor);
        parent.set(cursor, root);
        cursor = next;
      }
      return root;
    };
    for (const pair of pairs) {
      for (const item2 of [pair.a, pair.b]) {
        if (!parent.has(item2.id)) {
          parent.set(item2.id, item2.id);
          itemsById.set(item2.id, item2);
        }
      }
      const rootA = find2(pair.a.id);
      const rootB = find2(pair.b.id);
      if (rootA !== rootB) parent.set(rootA, rootB);
    }
    const groups = /* @__PURE__ */ new Map();
    for (const id2 of parent.keys()) {
      const root = find2(id2);
      const list = groups.get(root);
      if (list) list.push(itemsById.get(id2));
      else groups.set(root, [itemsById.get(id2)]);
    }
    return [...groups.values()];
  }
  function highestQuality(items) {
    return [...items].sort((a, b) => b.width * b.height - a.width * a.height || b.filesize - a.filesize)[0];
  }
  async function renderNearDuplicatesInto(container, toolbarSlot) {
    container.replaceChildren(el("span", { class: "hint" }, "Scanning\u2026"));
    const pairs = await api.nearDuplicates();
    container.replaceChildren();
    if (!pairs.length) {
      container.append(el("span", { class: "hint" }, "No near-duplicates found."));
      return;
    }
    const groups = groupNearDuplicates(pairs).sort((a, b) => b.length - a.length);
    const resolvers = [];
    const extraCount = groups.reduce((sum, group) => sum + group.length - 1, 0);
    const resolveAllBtn = el(
      "button",
      { class: "btn tonal btn-fixed" },
      `${icon("trash", true)} Trash all extras (${extraCount})`
    );
    resolveAllBtn.addEventListener(
      "click",
      guard(async () => {
        const pending = [...resolvers];
        resolvers.length = 0;
        resolveAllBtn.remove();
        const counts = await Promise.all(pending.map((resolve) => resolve()));
        const total = counts.reduce((sum, n) => sum + n, 0);
        toast(total === 1 ? "Moved 1 duplicate to trash" : `Moved ${total} duplicates to trash`);
      })
    );
    let removeToolbar;
    if (toolbarSlot) {
      resolveAllBtn.style.marginRight = "auto";
      toolbarSlot.prepend(resolveAllBtn);
      removeToolbar = () => resolveAllBtn.remove();
    } else {
      const toolbar = el("div", { class: "duplicates-toolbar row-actions" });
      toolbar.append(resolveAllBtn);
      container.append(toolbar);
      removeToolbar = () => toolbar.remove();
    }
    for (const group of groups) {
      let paintSelection2 = function() {
        for (const [id2, thumbEl] of thumbEls) thumbEl.classList.toggle("selected", id2 === keptId);
      };
      var paintSelection = paintSelection2;
      const best = highestQuality(group);
      let keptId = best.id;
      const row = el("div", { class: "dupe-group" });
      const count = el("p", { class: "hint", style: "margin:0 0 8px;" });
      count.textContent = group.length === 2 ? "2 copies of the same picture \u2014 pick one to keep, the other goes to trash." : `${group.length} copies of the same picture \u2014 pick one to keep, the rest go to trash.`;
      const thumbs = el("div", { class: "dupe-group-thumbs" });
      const thumbEls = /* @__PURE__ */ new Map();
      for (const item2 of group) {
        const thumb = el("div", {
          class: "dupe-group-thumb",
          role: "radio",
          tabindex: "0",
          "aria-label": `Keep ${item2.title ?? "this copy"}`
        });
        const img = el("img", { src: item2.urls.thumb, loading: "lazy", alt: item2.title ?? "" });
        const meta = el("div", { class: "dupe-group-meta" });
        meta.textContent = `${item2.width}\xD7${item2.height}`;
        const preview = el(
          "button",
          { type: "button", class: "dupe-group-preview", title: window.t("Open full size"), "aria-label": "Open full size" },
          icon("search", true)
        );
        preview.addEventListener("click", (event) => {
          event.stopPropagation();
          openItemModal(item2, { siblings: group });
        });
        thumb.append(img, preview, meta);
        if (item2.id === best.id) thumb.append(el("span", { class: "quality-badge" }, "Highest quality"));
        const select = () => {
          keptId = item2.id;
          paintSelection2();
        };
        thumb.addEventListener("click", select);
        thumb.addEventListener("keydown", (event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            select();
          }
        });
        thumbEls.set(item2.id, thumb);
        thumbs.append(thumb);
      }
      paintSelection2();
      const resolveGroup = async () => {
        const toTrash = group.filter((item2) => item2.id !== keptId);
        await Promise.all(toTrash.map((item2) => api.deleteItem(item2.id)));
        const index = resolvers.indexOf(resolveGroup);
        if (index !== -1) resolvers.splice(index, 1);
        row.remove();
        if (!resolvers.length) removeToolbar();
        return toTrash.length;
      };
      resolvers.push(resolveGroup);
      const actions = el("div", { class: "row-actions", style: "margin-top:10px;" });
      const resolve = el("button", { class: "btn tonal btn-fixed" }, "Keep selected, trash the rest");
      resolve.addEventListener(
        "click",
        guard(async () => {
          const trashedCount = await resolveGroup();
          toast(trashedCount === 1 ? "Moved 1 duplicate to trash" : `Moved ${trashedCount} duplicates to trash`);
        })
      );
      actions.append(resolve);
      row.append(count, thumbs, actions);
      container.append(row);
    }
  }
  function openDuplicatesModal() {
    const modal = openModal({ kind: "view", maxWidth: "560px", className: "duplicates-modal-body", title: window.t("Check & merge duplicates") });
    const subhead = el("p", { class: "hint" });
    subhead.textContent = "Pick which copy to keep for each match below \u2014 the rest move to trash.";
    modal.body.append(subhead);
    const list = el("div", { class: "sidebar-list" });
    modal.body.append(list);
    appendDone(modal, cd.h("button", { type: "button", class: "btn primary", onclick: () => modal.close() }, window.t("Done")));
    void renderNearDuplicatesInto(list, modal.footer);
  }
  function toggleRow(label, value, onChange2) {
    const row = el("div", { class: "field-row" });
    const text = el("span");
    text.textContent = label;
    const commit = guard(async (checked) => {
      await onChange2(checked);
      toast("Saved");
    });
    row.append(text, toggleSwitch(value, commit, label).element);
    return row;
  }

  // src/main.ts
  var app = qs("#app");
  var bottomTabbar = qs("#bottomTabbar");
  var teardown = null;
  var boardsHandle = null;
  var settingsHandle = null;
  var authenticated = true;
  // The whole page again (a kept Feed/Boards view would show its old boards): after a collection is picked.
  function redraw() {
    teardown?.();
    teardown = null;
    boardsHandle = null;
    settingsHandle = null;
    render(current());
  }
  function render(route) {
    if (route.view === "boards" && boardsHandle) {
      window.scrollTo(0, 0);
      boardsHandle.setSub(route.sub);
      syncNav(route);
      return;
    }
    if (route.view === "settings" && settingsHandle) {
      window.scrollTo(0, 0);
      settingsHandle.setTab(route.tab);
      syncNav(route);
      return;
    }
    teardown?.();
    teardown = null;
    boardsHandle = null;
    settingsHandle = null;
    window.scrollTo(0, 0);
    switch (route.view) {
      case "boards":
        boardsHandle = renderBoardsView(app, route.sub);
        teardown = boardsHandle.destroy;
        break;
      case "board":
        teardown = renderBoardDetail(app, route.id);
        break;
      case "settings":
        settingsHandle = renderSettings(app, route.tab);
        teardown = settingsHandle.destroy;
        break;
    }
    syncNav(route);
    if (cd.searchKeep.traverse()) cd.searchKeep.restore();  // Back to a board or the Feed: where it was left
  }
  function syncNav(route) {
    const activeView = route.view === "board" ? "boards" : route.view;
    const activeSub = route.view === "boards" ? route.sub : route.view === "board" ? "organized" : void 0;
    for (const button of document.querySelectorAll("[data-view]")) {
      const matchesView = button.dataset.view === activeView;
      const matchesSub = !button.dataset.sub || button.dataset.sub === activeSub;
      button.classList.toggle("active", matchesView && matchesSub && !(currentCollection() && route.view === "boards"));
    }
  }
  var NAV_ITEMS = [
    ["boards", "Feed", "home", "unorganized"],
    ["boards", "Boards", "boards", "organized"]
  ];
  // The sidebar's Collections: Everything, then each collection; a right click (or long press) renames, changes the tag or deletes.
  var COLLECTION_ICONS = { art: "palette", pictures: "camera", inspiration: "sparkles" };
  const sprite = (name) => `<span class="micon"><svg viewBox="0 0 24 24" aria-hidden="true"><use href="#icon-${name}"></use></svg></span>`;
  function paintCollections() {
    const nav = document.getElementById("collectionsNav");
    if (!nav) return;
    const inside = currentCollection();
    const button = (key, label, iconName) => {
      const b = el("button", { type: "button", class: inside?.uid === key ? "active" : "", title: label, "aria-current": inside?.uid === key ? "page" : "false" });
      b.innerHTML = `${sprite(iconName)}<span></span>`;
      b.querySelector("span:last-child").textContent = label;
      b.addEventListener("click", () => pickCollection(key));
      return b;
    };
    const rows = [];
    for (const c of collectionsList) {
      const b = button(c.uid, c.name, COLLECTION_ICONS[c.uid] || "tag");
      cd.contextMenu(b, () => [
        { label: window.t("Edit collection…"), icon: "edit", onSelect: () => openCollectionModal(c) },
        ...deleteEntry(() => void guard(async () => {
          if (!await confirmDialog(window.t("Delete the collection %(name)s? Its pictures and the tag %(tag)s stay.", { name: c.name, tag: c.tag }), window.t("Delete collection"))) return;
          await api.deleteCollection(c.uid);
          if (inside?.uid === c.uid) pickCollection("");
          await api.listCollections();
          toast(window.t("Collection deleted"));
        })())
      ]);
      rows.push(b);
    }
    const add = el("button", { type: "button", class: "pa-collection-add", title: window.t("New collection") });
    add.innerHTML = `${sprite("plus")}<span></span>`;
    add.querySelector("span:last-child").textContent = window.t("New collection");
    add.addEventListener("click", () => openCollectionModal(null));
    rows.push(add);
    nav.replaceChildren(...rows);
    document.body.dataset.collection = inside ? inside.uid : "";
    syncNav(current());
  }
  // A collection's window: its name and the tag it shows. A new one shows the tag of its name unless another is typed.
  function openCollectionModal(existing) {
    const modal = openModal({ kind: existing ? "view" : "new", maxWidth: "460px", title: existing ? existing.name : window.t("New collection") });
    const nameInput = el("input", { type: "text", autocomplete: "off", maxlength: "100", "aria-label": window.t("Name") });
    const tagInput = el("input", { type: "text", autocomplete: "off", maxlength: "100", "aria-label": window.t("Tag"), placeholder: window.t("The same as the name") });
    nameInput.value = existing?.name ?? "";
    tagInput.value = existing && existing.tag !== existing.name ? existing.tag : "";
    modal.body.append(cd.rows(window.t("Collection"), cd.openRow("type", window.t("Name"), nameInput), cd.openRow("tag", window.t("Shows the tag"), tagInput)),
      Object.assign(el("p", { class: "hint" }), { textContent: window.t("The feed and the boards show only pictures with this tag, or with a tag of a category that sorts into it. Deleting the collection keeps its pictures.") }));
    const save = guard(async () => {
      const name = nameInput.value.trim();
      if (!name) { nameInput.setAttribute("aria-invalid", "true"); nameInput.setAttribute("aria-label", window.t("A collection needs a name")); nameInput.focus(); return; }
      const made = await api.saveCollection(existing?.uid, { name, tag: tagInput.value.trim() || name });
      modal.close();
      await api.listCollections();
      if (!existing) pickCollection(made.uid);
      else pickCollection(currentCollection()?.uid ?? "");
    });
    const primary = existing ? el("button", { type: "button", class: "btn primary" }, window.t("Done")) : createButton("Create");
    primary.addEventListener("click", save);
    for (const input of [nameInput, tagInput]) input.addEventListener("keydown", (e) => { if (e.key === "Enter") save(); });
    if (existing) appendDone(modal, primary); else appendModalActions(modal, primary);
    setTimeout(() => nameInput.focus(), 0);
  }
  function buildNav() {
    onCollections = paintCollections;
    paintCollections();
    for (const [view, label, iconName, sub] of NAV_ITEMS) {
      const selector = sub ? `#topNav [data-view="${view}"][data-sub="${sub}"]` : `#topNav [data-view="${view}"]`;
      const button = document.querySelector(selector);
      if (button) { button.innerHTML = `${icon(iconName)}<span>${button.dataset.label || label}</span>`; button.title = button.dataset.label || label; }
    }
    const settingsButton = document.querySelector('.sidebar [data-view="settings"]');
    if (settingsButton) { settingsButton.innerHTML = `${icon("settings")}<span>${settingsButton.dataset.label}</span>`; settingsButton.title = settingsButton.dataset.label; }
    // The header's sidebar button folds the sidebar to the icon rail (kept on this browser); on a phone it opens it as a drawer.
    const side = document.querySelector("[data-pa-side]"), scrim = document.querySelector("[data-pa-scrim]");
    const drawer = (open) => { document.body.classList.toggle("pa-drawer-open", open); if (scrim) scrim.hidden = !open; };
    if (side) side.addEventListener("click", () => {
      if (window.matchMedia("(max-width: 720px)").matches) { drawer(!document.body.classList.contains("pa-drawer-open")); return; }
      const fold = document.body.classList.toggle("app-rail");
      try { localStorage.setItem("pineart.sideFolded", fold ? "1" : ""); localStorage.removeItem("pineart.sideHidden"); } catch {}
    });
    if (scrim) scrim.addEventListener("click", () => drawer(false));
    document.querySelector(".sidebar")?.addEventListener("click", (e) => { if (e.target.closest("[data-view]")) drawer(false); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && document.body.classList.contains("pa-drawer-open")) drawer(false); });
    try { if (localStorage.getItem("pineart.sideFolded") === "1" || localStorage.getItem("pineart.sideHidden") === "1") document.body.classList.add("app-rail"); } catch {}
    for (const [view, label, iconName, sub] of NAV_ITEMS) {
      const button = el("button", sub ? { "data-view": view, "data-sub": sub } : { "data-view": view });
      button.innerHTML = `${icon(iconName)}<span>${label}</span>`;
      bottomTabbar.append(button);
    }
    document.querySelectorAll("[data-view]").forEach((button) => {
      button.addEventListener("click", () => {
        const view = button.dataset.view;
        if (view === "settings") navigate({ view: "settings", tab: "general" });
        else {
          const sub = button.dataset.sub ?? "organized";
          const wasInside = Boolean(currentCollection());
          if (wasInside) { try { localStorage.removeItem(COLLECTION_KEY); } catch {} paintCollections(); }
          if (wasInside && current().view === "boards" && current().sub === sub) redraw();
          else if (wasInside) { boardsHandle = null; teardown?.(); teardown = null; navigate({ view: "boards", sub }); }
          else navigate({ view: "boards", sub });
        }
      });
    });
  }
  function setupUploads() {
    const open = (files, skipped) => openUploadWindow(files, skipped, () => {
      void store.loadTags();
      navigate(current());
    });
    document.addEventListener("click", (event) => {
      if (event.target.closest("[data-pineart-import]")) open();
    });
    setupDropTarget(open);
  }
  function setupSwipeNav() {
    const PAGES = [
      { view: "boards", sub: "unorganized" },
      { view: "boards", sub: "organized" },
      { view: "settings", tab: "general" }
    ];
    const pageIndex = (route) => {
      switch (route.view) {
        case "boards":
          return route.sub === "unorganized" ? 0 : 1;
        case "settings":
          return 2;
        default:
          return -1;
      }
    };
    const SWIPE_THRESHOLD = 70;
    const IGNORE_SELECTOR = "input, textarea, select, .custom-select, .filter-dropdown";
    let startX = 0;
    let startY = 0;
    let tracking = false;
    app.addEventListener(
      "touchstart",
      (event) => {
        tracking = false;
        if (!authenticated || event.touches.length !== 1 || window.innerWidth > 640) return;
        if (event.target.closest(IGNORE_SELECTOR)) return;
        startX = event.touches[0].clientX;
        startY = event.touches[0].clientY;
        tracking = true;
      },
      { passive: true }
    );
    app.addEventListener(
      "touchend",
      (event) => {
        if (!tracking) return;
        tracking = false;
        const touch = event.changedTouches[0];
        if (!touch) return;
        const dx = touch.clientX - startX;
        const dy = touch.clientY - startY;
        if (Math.abs(dx) <= Math.abs(dy) || Math.abs(dx) < SWIPE_THRESHOLD) return;
        const current2 = pageIndex(current());
        if (current2 < 0) return;
        const next = current2 + (dx < 0 ? 1 : -1);
        if (next >= 0 && next < PAGES.length) navigate(PAGES[next]);
      },
      { passive: true }
    );
  }
  var chromeBuilt = false;
  // Pictures and folders dropped anywhere are added.
  function setupDropTarget(onFiles) {
    document.body.append(cd("page-drop", { title: window.t("Drop to add to Pineart"), note: window.t("Pictures or folders"), folders: true,
      wanted: isPicture, when: () => authenticated && !cd.window.isOpen(),
      onFiles: (images, skipped) => {
        if (!images.length) { toast(window.t("No pictures found in what you dropped"), "error"); return; }
        onFiles(images, skipped);
      } }));
  }
  var reconnectTimer = null;
  function watchForReconnect() {
    if (reconnectTimer !== null) return;
    reconnectTimer = setInterval(() => {
      void api.health().then(() => {
        if (reconnectTimer !== null) {
          clearInterval(reconnectTimer);
          reconnectTimer = null;
        }
        setConnectivityBannerVisible(false);
        toast("Connection restored");
      }).catch(() => void 0);
    }, 4e3);
  }
  async function boot() {
    if (!chromeBuilt) {
      chromeBuilt = true;
      installPasteTrimming();
      buildNav();
      setupUploads();
      setupSwipeNav();
      onChange(render);
      // A link to one picture (?pin=<uid>) opens its window over the page.
      const pin = new URL(window.location.href).searchParams.get("pin");
      if (pin) api.getItem(id(pin)).then((found) => openItemModal(found, { siblings: [] }))
        .catch(() => { history.replaceState(history.state, "", pinUrl(null)); toast("That picture is no longer here.", "error"); });
      setConnectivityHandler((online) => {
        setConnectivityBannerVisible(!online);
        if (!online) watchForReconnect();
      });
    }
    try {
      await Promise.all([store.loadSettings(), store.loadTags(), store.loadGraph().catch(() => void 0)]);
    } catch {
      renderErrorView(app, {
        title: window.t("Can't reach the server"),
        message: "The collection could not be loaded. Check that Curo is running, then try again.",
        action: { label: window.t("Retry"), onClick: () => void boot() }
      });
      return;
    }
    render(current());
  }
  window.addEventListener("error", (event) => {
    if (!app.children.length) {
      renderErrorView(app, {
        title: window.t("Something went wrong"),
        message: "The app hit an unexpected error. Reloading usually fixes this.",
        action: { label: window.t("Reload"), onClick: () => window.location.reload() }
      });
    }
    console.error(event.error ?? event.message);
  });
  void boot();
})();
