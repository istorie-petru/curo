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

  // Several names to tick from a list (collections, groups, keywords): Curo's dropdown, "None" when nothing is ticked.
  function namesChoice(label, options, values, onChange2) {
    const box = cd("choice", { mode: "names", label, empty: window.t("None"), search: options.length > 7 ? "always" : "never" });
    box.options = options.map((o) => ({ value: o.value, label: o.label, checked: values.includes(o.value) }));
    if (onChange2) box.addEventListener("change", () => onChange2(box.value));
    box.make();
    return { element: box, getValues: () => [].concat(box.value || []), setValues: (on) => { box.value = on; } };
  }
  var collectionOptions = () => collectionsList.map((c) => ({ value: c.uid, label: c.name }));

  // A group of keywords (art_categories, "category" in the data): its look, and the collections all its keywords' pictures show in.
  function openCategoryModal(category2, onSaved) {
    const modal = openModal({
      className: "rows-modal-body",
      kind: category2 ? "view" : "new",
      menu: category2 ? deleteEntry(() => remove()) : null,
      maxWidth: category2 ? "380px" : void 0,
      title: category2 ? window.t("Edit group") : window.t("New group")
    });
    const nameInput = el("input", { type: "text", name: "name", placeholder: window.t("e.g. Characters") });
    nameInput.value = category2?.name ?? "";
    const colorPicker = createColorPicker(category2?.color ?? "#457b9d", void 0, "Color");
    const iconPicker = createIconPicker(DECORATIVE_ICON_KEYS, category2?.icon, void 0, {
      allowNone: true,
      ariaLabel: "Icon"
    });
    const links = toggleSwitch(category2?.links_enabled ?? false, void 0, window.t("Keywords link out"));
    const inside = namesChoice(window.t("Collections"), collectionOptions(), category2?.collections ?? []);
    const save = category2 ? el("button", { class: "btn primary" }, window.t("Done")) : createButton("Create");
    const remove = guard(async () => {
          if (!await confirmDialog(
            window.t("Delete the group %(name)s? Its keywords stay, in no group.", { name: category2.name }),
            "Delete"
          )) {
            return;
          }
          await api.deleteTagCategory(category2.id);
          modal.close();
          onSaved();
        });
    modal.body.append(cd.rows(window.t("Group"), cd.openRow("type", window.t("Name"), nameInput), cd.openRow("folder", window.t("Collections"), inside.element), cd.openRow("link", window.t("Keywords link out"), links.element), cd.openRow("palette", window.t("Color"), colorPicker.element), cd.openRow("sparkles", window.t("Icon"), iconPicker.element)),
      Object.assign(el("p", { class: "hint" }), { textContent: window.t("Pictures with a keyword of this group show in these collections.") }));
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
              collections: inside.getValues()
            });
          } else {
            await api.createTagCategory(name, colorPicker.getValue(), links.input.checked, chosenIcon, inside.getValues());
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
  // The graph's forces are the user's again (István 2026-12-31: "where can we edit the gravity"), set in the Keywords page's
  // right panel while no keyword is picked.
  function graphForcesFromSettings() {
    const settings = store.settings ?? {};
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
    { id: "tags", label: window.t("Keywords"), desc: "" },
    { id: "trash", label: window.t("Bin"), desc: "" }
  ];
  // Settings, General: one row per collection (what puts pictures in it, how many) and one per group (its keywords, its
  // collections), in Curo's one table look (ui/kit/table.css); a row opens its window, the ⋯ its menu.
  function tableOf(heads, rows, onAdd, addLabel) {
    const table = el("table", { class: "cd-table pa-settings-table" });
    const head = el("tr");
    heads.forEach((text, i) => head.append(el("th", { class: i === heads.length - 1 ? "is-num" : "" }, text)));
    head.append(el("th", { class: "col-actions", "aria-label": window.t("Actions") }));
    const body = el("tbody");
    for (const r of rows) {
      const tr = el("tr", { class: "is-link", tabindex: "0" });
      r.cells.forEach((cell, i) => {
        const td = el("td", { class: i === r.cells.length - 1 ? "is-num" : "" });
        if (cell instanceof Node) td.append(cell); else td.textContent = cell;
        tr.append(td);
      });
      const more = el("button", { type: "button", class: "icon-btn cd-table-more", "aria-label": window.t("More") }, icon("kebab", true));
      more.addEventListener("click", (e) => { e.stopPropagation(); cd.menu(more, r.menu(), { align: "right" }); });
      const last = el("td", { class: "col-actions" });
      last.append(more);
      tr.append(last);
      tr.addEventListener("click", () => r.open());
      tr.addEventListener("keydown", (e) => { if (e.key === "Enter") r.open(); });
      cd.contextMenu(tr, () => r.menu());
      body.append(tr);
    }
    // The add button is the table's last row, as Curo's own tables have it (.task-add-row, István 2026-12-30).
    const addRow = el("tr", { class: "task-add-row" });
    const addCell = el("td", { colspan: String(heads.length + 1) });
    const add = el("a", { href: "#", role: "button" }, `${icon("plus", true)} ${addLabel}`);
    add.addEventListener("click", (e) => { e.preventDefault(); onAdd(); });
    addCell.append(add);
    addRow.append(addCell);
    body.append(addRow);
    const thead = el("thead");
    thead.append(head);
    table.append(thead, body);
    const wrap = el("div", { class: "pa-settings-table-wrap" });
    wrap.append(table);
    return wrap;
  }
  function dotName(name, color) {
    const span = el("span", { class: "pa-dot-name" });
    const dot = el("span", { class: "tag-dot" });
    if (color) dot.style.background = color;
    span.append(dot, document.createTextNode(name));
    return span;
  }
  async function collectionsTable(repaint) {
    const counts = await api.collectionCounts();
    const list = await api.listCollections();
    const none = window.t("None");
    return tableOf([window.t("Name"), window.t("Groups"), window.t("Keywords"), window.t("Pictures")], list.map((c) => ({
      cells: [c.name, c.groups.join(", ") || (c.uid === PHOTOS ? window.t("Your photos") : none),
        c.keywords.join(", ") || none, String(counts.get(c.uid) ?? 0)],
      open: () => openCollectionModal(c, repaint),
      menu: () => collectionMenu(c, repaint)
    })), () => openCollectionModal(null, repaint), window.t("New collection"));
  }
  async function groupsTable(repaint) {
    const groups = await api.listTagCategories();
    const words = await api.listTags(true);
    const names = new Map(collectionsList.map((c) => [c.uid, c.name]));
    const none = window.t("None");
    return tableOf([window.t("Name"), window.t("Collections"), window.t("Keywords")], groups.map((g) => ({
      cells: [dotName(g.name, g.color), g.collections.map((k) => names.get(k)).filter(Boolean).join(", ") || none,
        String(words.filter((k) => k.category?.name === g.name).length)],
      open: () => openCategoryModal(g, repaint),
      menu: () => [{ label: window.t("Edit group…"), icon: "edit", onSelect: () => openCategoryModal(g, repaint) },
        ...deleteEntry(() => void guard(async () => {
          if (!await confirmDialog(window.t("Delete the group %(name)s? Its keywords stay, in no group.", { name: g.name }), window.t("Delete group"))) return;
          await api.deleteTagCategory(g.id);
          repaint();
          toast(window.t("Group deleted"));
        })())]
    })), () => openCategoryModal(null, repaint), window.t("New group"));
  }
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
    // Settings' pages are header tabs (István 2026-12-31; canon: views are header tabs, no page has a second left column).
    // A phone, whose header has no room for them, keeps them as a row at the top of the page (the old nav, CSS).
    document.querySelector(".pa-settings-tabs")?.remove();
    const headerTabs = el("nav", { class: "header-views pa-settings-tabs", "aria-label": window.t("Settings") });
    document.querySelector(".pa-hdr [data-pineart-import]")?.before(headerTabs);
    for (const { id: id2, label } of PANELS) {
      const button = el("button", { type: "button", class: "settings-nav-item", "data-tab": id2 });
      button.textContent = label;
      button.addEventListener("click", () => navigate({ view: "settings", tab: id2 }));
      nav.append(button);
      const tab = el("button", { type: "button", class: "header-view", "data-tab": id2 });
      tab.textContent = label;
      tab.addEventListener("click", () => navigate({ view: "settings", tab: id2 }));
      headerTabs.append(tab);
      navButtons.set(id2, [button, tab]);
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
      // The page's name is its lit header tab; no heading repeats it.
      return form;
    }
    let graph = null;
    let trashGrid = null;
    let trashIntro = null;
    function buildGeneralPanel(panel) {
      const form = panelHeader(PANELS.find((p) => p.id === "general"));
      // Collections and groups, each a table of its own (István 2026-12-30). NSFW is a collection: open it to see its pictures.
      const collectionsGroup = el("div", { class: "settings-group" }, `<h4>${window.t("Collections")}</h4>`);
      const groupsGroup = el("div", { class: "settings-group" }, `<h4>${window.t("Groups")}</h4>`);
      const paintTables = () => void guard(async () => {
        collectionsGroup.replaceChildren(collectionsGroup.firstChild, await collectionsTable(paintTables));
        groupsGroup.replaceChildren(groupsGroup.firstChild, await groupsTable(paintTables));
      })();
      paintTables();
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
      feedHint.textContent = window.t("Pictures with any of these keywords. Empty shows every picture. Collections and Boards are not filtered by it.");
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
        unusedLabel.textContent = unused.length ? window.tn("%(num)s keyword is on no picture", "%(num)s keywords are on no picture", unused.length) : window.t("Every keyword is on a picture");
        unusedBtn.hidden = !unused.length;
      }
      unusedBtn.addEventListener(
        "click",
        guard(async () => {
          const ok = await confirmDialog(`${window.t("Delete the keywords on no picture?")} ${unused.map((t) => t.name).join(", ")}`, window.t("Delete unused keywords"));
          if (!ok) return;
          for (const tag2 of unused) await api.deleteTag(tag2.id);
          await store.loadTags();
          await countUnused();
          toast(window.t("Unused keywords deleted"));
        })
      );
      void countUnused();
      cleanup.append(duplicatesRow, unusedRow);
      form.append(collectionsGroup, groupsGroup, feedGroup, cleanup);
      panel.append(form);
    }
    async function buildTagsPanel(panel) {
      const canvas = el("div", { id: "tagGraph" });
      // The right panel holds the graph's settings, or the picked keyword's editor; only the graph's view sits in the header
      // bar (István 2026-12-31: no toggle buttons in the bar).
      // A right sidebar, Curo's one look (kit.css .cd-side): it touches the header bar and runs to the bottom, and its left edge
      // drags wider or narrower (right_sidebar.js; a double click goes back to the normal width), kept on this browser.
      const sidebar = el("div", { class: "tags-sidebar cd-side" });
      const RSB = "pineart-keywords";
      const savedWidth = parseInt((() => { try { return localStorage.getItem("cc-rsb-w-" + RSB); } catch (e) { return null; } })() || "", 10);
      if (savedWidth) document.documentElement.style.setProperty("--rsb-w", Math.max(220, Math.min(640, savedWidth)) + "px");
      sidebar.append(el("div", { class: "rsb-handle", "data-rsb-handle": RSB, role: "separator", "aria-orientation": "vertical", tabindex: "0", title: window.t("Drag to resize"), "aria-label": window.t("Drag to resize") }));
      const editPanel = el("div", { class: "tags-sidebar-panel active" });
      const showGroupsRow = toggleRow(window.t("Show groups in the graph"), showCategoriesFromSettings(), async (on) => {
        await store.saveSettings({ "tagGraph.show_categories": on });
        await refreshGraph();
      });
      const editor = el("div");
      editor.hidden = true;
      const nameRow = el("div", { class: "field-col" });
      const nameLabel = el("label");
      nameLabel.textContent = window.t("Name");
      const nameInput = el("input", { type: "text" });
      nameRow.append(nameLabel, nameInput);
      const categoryRow = el("div", { class: "field-col" });
      const categoryRowLabel = el("label");
      categoryRowLabel.textContent = window.t("Group");
      let handleCategoryChange = () => {
      };
      const categorySelect = createSelect(
        [{ value: "", label: "\u2014 none \u2014" }],
        "",
        (value) => handleCategoryChange(value),
        { ariaLabel: window.t("Group") }
      );
      categoryRow.append(categoryRowLabel, categorySelect.element);
      const linkRow = el("div", { class: "field-col" });
      const linkRowLabel = el("label");
      linkRowLabel.textContent = window.t("Link");
      const linkInput = el("input", { type: "url", placeholder: "https://\u2026" });
      linkRow.append(linkRowLabel, linkInput);
      linkRow.hidden = true;
      // Its own collections; its group's count too (the hint names them). NSFW is one: its pictures show only there.
      const hideRow = el("div", { class: "field-col" });
      const hideRowLabel = el("label");
      hideRowLabel.textContent = window.t("Collections");
      const ownCollections = namesChoice(window.t("Collections"), collectionOptions(), [], (values) => void saveOwnCollections(values));
      hideRow.append(hideRowLabel, ownCollections.element);
      const hideHint = el("p", { class: "hint", style: "margin-top:4px;" });
      const groupCollectionsHint = (node) => {
        const names = (node?.category?.collections ?? []).map((key) => collectionsList.find((c) => c.uid === key)?.name).filter(Boolean);
        hideHint.textContent = names.length ? window.t("Its group adds: %(names)s", { names: names.join(", ") }) : "";
      };
      const linkRowWrap = el("div", { class: "field-col", style: "margin-top:10px;" });
      const linkRowLabel2 = el("label");
      linkRowLabel2.textContent = window.t("Link to (existing or new keyword)");
      const linkToInput = new TagInput({
        chips: false,
        placeholder: "keyword name",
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
      }, `${icon("merge", true)} ${window.t("Merge keyword")}`);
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
          toast(key ? "Keyword icon updated" : "Keyword icon cleared");
        }),
        { allowNone: true, ariaLabel: window.t("Icon") }
      );
      iconCol.append(iconColLabel, tagIconPicker.element);
      appearanceRow.append(colorCol, iconCol);
      const viewImages = el("button", {
        class: "btn tonal btn-block",
        style: "margin-top:14px;"
      }, `${icon("search", true)} ${window.t("View pictures")}`);
      const deleteTagBtn = el("button", {
        class: "btn danger subtle btn-block",
        style: "margin-top:10px;"
      }, `${icon("trash", true)} ${window.t("Delete keyword")}`);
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
      // With no keyword picked the panel holds the graph's own settings; picking one shows its editor, Close brings them back.
      const emptyHint = el("div", { class: "pa-graph-settings" });
      const graphHint = el("p", { class: "view-desc", style: "margin-top:0;" });
      graphHint.textContent = window.t("Click a keyword in the graph to edit it. Until then these shape the graph.");
      const treeRow = toggleRow(window.t("Draw the graph as a tree"), Boolean(store.settings?.["tagGraph.tree"]), async (on) => {
        await store.saveSettings({ "tagGraph.tree": on });
        await refreshGraph();
      });
      const treeHint = el("p", { class: "hint" });
      treeHint.textContent = window.t("Each keyword keeps one line, to the broader keyword it shares most pictures with (a show above its characters). Off, every two keywords on one picture are joined.");
      const FORCES = [
        { key: "tagGraph.charge_strength", force: "chargeStrength", label: window.t("Spread"), min: 50, max: 1500, step: 10, flip: true },
        { key: "tagGraph.link_distance", force: "linkDistance", label: window.t("Line length"), min: 20, max: 400, step: 5 },
        { key: "tagGraph.link_strength", force: "linkStrength", label: window.t("Line pull"), min: 0.01, max: 1, step: 0.01 },
        { key: "tagGraph.center_strength", force: "centerStrength", label: window.t("Gravity"), min: 0, max: 0.5, step: 0.01 }
      ];
      const sliders = FORCES.map((f) => {
        const row = el("div", { class: "field-col pa-force" });
        const label = el("label");
        label.textContent = f.label;
        const value = () => { const v = graphForcesFromSettings()[f.force]; return f.flip ? -v : v; };
        const input = el("input", { type: "range", min: String(f.min), max: String(f.max), step: String(f.step), value: String(value()), "aria-label": f.label });
        input.addEventListener("change", guard(async () => {
          const v = Number(input.value);
          await store.saveSettings({ [f.key]: f.flip ? -v : v });
          await refreshGraph();
        }));
        row.append(label, input);
        return { row, input, value };
      });
      const resetForces = el("button", { type: "button", class: "btn outlined btn-block" }, `${icon("restore", true)} ${window.t("Default forces")}`);
      resetForces.addEventListener("click", guard(async () => {
        await store.saveSettings(Object.fromEntries(FORCES.map((f) => [f.key, DEFAULT_GRAPH_FORCES[f.force]])));
        sliders.forEach((sl) => { sl.input.value = String(sl.value()); });
        await refreshGraph();
      }));
      emptyHint.append(graphHint, treeRow, treeHint, showGroupsRow, el("div", { class: "tags-sidebar-divider" }), ...sliders.map((sl) => sl.row), resetForces);
      // The editor opens with the side panel's head (kit.css .cd-side-head): the keyword's name, X last.
      const editorTitle = el("div", { class: "cd-side-title" }, "<h3></h3>");
      const closeEditor = el("button", { type: "button", class: "icon-btn", title: window.t("Close"), "aria-label": window.t("Close") }, icon("close", true));
      // Back to the graph's settings: Close, Escape, or a click on the graph's empty space (not after a pan).
      const deselect = () => { selectedTag = null; editor.hidden = true; emptyHint.hidden = false; };
      closeEditor.addEventListener("click", deselect);
      let downAt = null;
      canvas.addEventListener("pointerdown", (e) => { downAt = e.target.closest(".graph-node, button") ? null : { x: e.clientX, y: e.clientY }; });
      canvas.addEventListener("pointerup", (e) => {
        if (downAt && Math.hypot(e.clientX - downAt.x, e.clientY - downAt.y) < 4 && !editor.hidden) deselect();
        downAt = null;
      });
      const onEscape = (e) => {
        if (!canvas.isConnected) { document.removeEventListener("keydown", onEscape); return; }
        if (e.key === "Escape" && !editor.hidden && !document.querySelector(".modal-overlay.is-open, dialog[open]") && !document.querySelector(".cd-menu-pop, [popover]:popover-open") && (sidebar.contains(e.target) || !e.target.closest("input, textarea, select, [contenteditable]"))) deselect();
      };
      document.addEventListener("keydown", onEscape);
      const editorHead = el("div", { class: "cd-side-head" });
      editorHead.append(editorTitle, closeEditor);
      editor.prepend(editorHead);
      editPanel.append(emptyHint, editor);
      const clearColorsBtn = el("button", { type: "button", class: "btn outlined btn-block" }, `${icon("palette", true)} ${window.t("Clear keyword colors")}`);
      clearColorsBtn.addEventListener(
        "click",
        guard(async () => {
          const ok = await confirmDialog(
            window.t("Removes every color given to a keyword itself. Group colors stay; those keywords take their group's color, or the default one."),
            window.t("Clear colors")
          );
          if (!ok) return;
          const result = await api.clearTagColors();
          await store.loadTags();
          if (selectedTag) {
            selectedTag.color = null;
            colorPicker.setValue("#457b9d");
          }
          await refreshGraph();
          toast(`Cleared color from ${result.cleared} keyword(s)`);
        })
      );
      emptyHint.append(clearColorsBtn);
      sidebar.append(editPanel);
      // One view of the graph per collection (István 2026-12-30): only that collection's pictures draw it. Kept on this browser.
      const graphCol = el("div", { class: "tags-graph-col" });
      const viewOf = () => collectionsList.some((c) => c.uid === store.settings?.["tagGraph.collection"]) ? store.settings["tagGraph.collection"] : "";
      const viewSelect = createSelect([{ value: "", label: window.t("Everything") }, ...collectionOptions()], viewOf(),
        (value) => void guard(async () => { await store.saveSettings({ "tagGraph.collection": value }); await refreshGraph(); })(),
        { ariaLabel: window.t("Collection") });
      const toolsSlot = document.querySelector("[data-pa-tools]");
      if (toolsSlot) toolsSlot.replaceChildren(viewSelect.element);
      graphCol.append(canvas);
      const layout2 = el("div", { class: "tags-layout" });
      layout2.append(graphCol, sidebar);
      panel.append(layout2);
      let categories = [];
      function refreshCategorySelect(currentId) {
        categorySelect.setOptions(
          [
            { value: "", label: "\u2014 none \u2014" },
            ...categories.map((category2) => ({ value: String(category2.id), label: category2.name }))
          ],
          currentId ? String(currentId) : ""
        );
      }
      async function loadCategories() {
        categories = await api.listTagCategories();
        if (!editor.hidden) refreshCategorySelect(selectedTag?.category?.id ?? null);
      }
      let selectedTag = null;
      let refreshGraph = async () => {
      };
      const data2 = await api.tagGraph(true, viewOf());
      await loadCategories();
      if (!data2.nodes.length) {
        canvas.replaceChildren(
          emptyStateMessage(window.t("No keywords yet"), window.t("Give a few pictures keywords and the graph fills in."), "tag")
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
        const fresh = await api.tagGraph(true, viewOf());
        graph?.destroy();
        graph = renderTagGraph(canvas, fresh, select, graphForcesFromSettings(), tagGraphOptions());
      };
      const select = (node) => {
        selectedTag = node;
        editor.hidden = false;
        emptyHint.hidden = true;
        nameInput.value = node.name;
        editorTitle.firstChild.textContent = node.name;
        colorPicker.setValue(node.color ?? "#457b9d");
        refreshCategorySelect(node.category?.id ?? null);
        linkRow.hidden = !node.category?.links_enabled;
        linkInput.value = node.link_url ?? "";
        ownCollections.setValues(node.collections ?? []);
        groupCollectionsHint(node);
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
          toast("Keyword renamed");
        })
      );
      handleColorChange = guard(async (hex) => {
        if (!selectedTag) return;
        const updated = await api.patchTag(selectedTag.id, { color: hex });
        graph?.updateNode(selectedTag.id, { color: updated.color ?? void 0 });
        selectedTag.color = updated.color;
        await store.loadTags();
        toast("Keyword color updated");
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
        groupCollectionsHint(updated);
        await store.loadTags();
        toast(window.t("Group changed"));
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
      async function saveOwnCollections(values) {
        if (!selectedTag) return;
        await guard(async () => {
          const updated = await api.patchTag(selectedTag.id, { collections: values });
          selectedTag.collections = updated.collections;
          selectedTag.nsfw = updated.nsfw;
          await store.loadTags();
          toast(window.t("Collections changed"));
        })();
      }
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
            toast("Add another keyword first \u2014 there's nothing to merge into yet");
            return;
          }
          const targetName = mergeSelect.getLabel() || "that keyword";
          const ok = await confirmDialog(
            `Merge "${selectedTag.name}" into "${targetName}"? Every item carrying "${selectedTag.name}" will carry "${targetName}" instead, and "${selectedTag.name}" is deleted. This cannot be undone.`,
            "Merge keyword"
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
            `Permanently delete the "${selectedTag.name}" keyword? It is removed from every item that carries it. This cannot be undone.`,
            "Delete keyword"
          );
          if (!ok) return;
          await api.deleteTag(selectedTag.id);
          selectedTag = null;
          editor.hidden = true;
          emptyHint.hidden = false;
          await store.loadTags();
          await refreshGraph();
          toast("Keyword deleted");
        })
      );
    }
    async function buildTrashPanel(panel) {
      const retention = store.settings?.["storage.trash_retention_days"] ?? 30;
      trashIntro = el("p", { class: "view-desc", style: "margin:0;" });
      trashIntro.textContent = window.t("Deleted pictures stay here for %(n)s days.", { n: retention });
      const headRow = el("div", { class: "bin-head" });
      const purgeAll = el("button", { type: "button", class: "icon-btn", "aria-label": window.t("More"), title: window.t("More") }, icon("kebab", true));
      // The page's name is its lit header tab: the row holds the bin's note and its ⋯.
      headRow.append(trashIntro, purgeAll);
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
      panel.append(headRow, trashGrid.element);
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
        for (const b of navButtons.get(id2)) {
          b.classList.toggle("active", id2 === resolved);
          if (b.classList.contains("header-view")) b.setAttribute("aria-current", id2 === resolved ? "page" : "false");
        }
        panelEls.get(id2).classList.toggle("active", id2 === resolved);
      }
      shell.classList.toggle("settings-shell--wide", resolved === "tags" || resolved === "trash");
      void ensureBuilt(resolved);
    }
    setTab(activeTab);
    return {
      destroy: () => {
        headerTabs.remove();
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
    cd.keep.restore();  // Back or a reload: the grid grows back to where it was left; a click starts at the top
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
  var COLLECTION_ICONS = { art: "palette", pictures: "camera", inspiration: "sparkles", wallpaper: "monitor", nsfw: "eye-off" };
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
      cd.contextMenu(b, () => collectionMenu(c));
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
  // A collection's menu, in the sidebar and in Settings, General: edit, and delete for one of the user's own.
  function collectionMenu(c, onChanged) {
    return [
      { label: window.t("Edit collection…"), icon: "edit", onSelect: () => openCollectionModal(c, onChanged) },
      ...(c.built_in ? [] : deleteEntry(() => void guard(async () => {
        if (!await confirmDialog(window.t("Delete the collection %(name)s? Its pictures, groups and keywords stay.", { name: c.name }), window.t("Delete collection"))) return;
        const inside = currentCollection();
        await api.deleteCollection(c.uid);
        if (inside?.uid === c.uid) pickCollection("");
        await api.listCollections();
        onChanged?.();
        toast(window.t("Collection deleted"));
      })()))
    ];
  }
  // A collection's window: its name, the groups whose keywords put pictures in it, and keywords of its own.
  async function openCollectionModal(existing, onChanged) {
    const [groups, words] = await Promise.all([api.listTagCategories(), api.listTags(true)]);
    const modal = openModal({ kind: existing ? "view" : "new", maxWidth: "460px", title: existing ? existing.name : window.t("New collection") });
    const nameInput = el("input", { type: "text", autocomplete: "off", maxlength: "100", "aria-label": window.t("Name") });
    nameInput.value = existing?.name ?? "";
    const groupPick = namesChoice(window.t("Groups"), groups.map((g) => ({ value: g.name, label: g.name })), existing?.groups ?? []);
    const wordPick = namesChoice(window.t("Keywords"), words.map((k) => ({ value: k.name, label: k.name })), existing?.keywords ?? []);
    const extra = existing?.uid === PHOTOS ? " " + window.t("It also holds your photos with camera details.") : existing?.uid === NSFW ? " " + window.t("Its pictures show only here.") : "";
    modal.body.append(cd.rows(window.t("Collection"), cd.openRow("type", window.t("Name"), nameInput), cd.openRow("folder", window.t("Groups"), groupPick.element),
      cd.openRow("tag", window.t("Keywords"), wordPick.element)),
      Object.assign(el("p", { class: "hint" }), { textContent: window.t("Pictures with a keyword of these groups, or one of these keywords, show in it. Deleting it keeps its pictures.") + extra }));
    const save = guard(async () => {
      const name = nameInput.value.trim();
      if (!name) { nameInput.setAttribute("aria-invalid", "true"); nameInput.setAttribute("aria-label", window.t("A collection needs a name")); nameInput.focus(); return; }
      const made = await api.saveCollection(existing?.uid, { name, groups: groupPick.getValues(), keywords: wordPick.getValues() });
      modal.close();
      await api.listCollections();
      onChanged?.();
      if (!existing && !onChanged) pickCollection(made.uid);
      else onCollections?.();
    });
    const primary = existing ? el("button", { type: "button", class: "btn primary" }, window.t("Done")) : createButton("Create");
    primary.addEventListener("click", save);
    nameInput.addEventListener("keydown", (e) => { if (e.key === "Enter") save(); });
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
      // The phone's tab bar takes the words the page wrote in its language (data-label), as the top bar does (SM-7).
      const said = document.querySelector(sub ? `#topNav [data-view="${view}"][data-sub="${sub}"]` : `#topNav [data-view="${view}"]`);
      button.innerHTML = `${icon(iconName)}<span>${(said && said.dataset.label) || window.t(label)}</span>`;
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
    document.body.append(cd("page-drop", { title: window.t("Drop to add to Art"), note: window.t("Pictures or folders"), folders: true,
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
        message: "The collection could not be loaded. Check that Curodesk is running, then try again.",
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
