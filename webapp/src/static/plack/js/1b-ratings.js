
  // ---- Ratings (audit 2026-12-31): one rating, shown in the scale picked in Settings, given in a Rate window ----
  // The server keeps one 0 to 100 value per entry and works it out from the criteria graded (or a show's seasons) unless it was
  // given by hand; the scale only changes how it is shown and picked. The window opens from the rating on an entry's page
  // (István picked it 10:13): the overall on top, then each criterion of the entry's kind. Any rating can be typed as people
  // write it ("8/10", "85%", "4½★"); the server reads it.
  const FACES = { 1: ["face-slightly-frowning", "Sad"], 2: ["face-neutral", "So-so"], 3: ["face-slightly-smiling", "Happy"] };
  const moodOf = (v) => FACES[Math.max(1, Math.min(3, Math.round(v)))];
  // A rating as an element: stars, a face, or a number with its top.
  function ratingMark(v, scale) {
    const { top } = scale || lib.scale;
    if (v == null || v === "" || !Number(v)) return h("span", { class: "plk-rating-mark is-empty" }, t("Not rated"));
    if (top === 3) { const [name, word] = moodOf(v); return h("span", { class: "plk-rating-mark is-face", title: t(word) }, icon(name, ""), h("span", { class: "sr-only" }, t(word))); }
    if (top === 5) return h("span", { class: "plk-rating-mark is-stars", title: t("%(n)s of 5", { n: number(v) }) }, "★".repeat(Math.floor(v)) + (v % 1 ? "½" : ""));
    return h("span", { class: "plk-rating-mark" }, number(v), h("small", {}, " / " + top));
  }
  // What a rating is picked with, in a scale: five stars (halves on the left half of a star), three faces, ten numbers, or a box
  // for 10.0 and 100 points. A click on what is already picked takes it away (0).
  function scalePicker(scale, value, pick, label, hint) {
    const { top, step } = scale;
    const v = Number(value) || 0;
    const box = h("span", { class: "plk-pick", role: "group", "aria-label": label || t("Rating") });
    const choose = (n) => pick(n === v ? 0 : n);
    if (top === 5) {
      [1, 2, 3, 4, 5].forEach((n) => box.append(h("button", { type: "button", class: "plk-pick-star" + (n <= v ? " is-on" : n - 0.5 === v ? " is-half" : ""), "aria-label": t("%(n)s of 5", { n }),
        "aria-pressed": String(n <= v), onclick: (e) => {
          const half = step < 1 && e.offsetX < e.currentTarget.clientWidth / 2;
          choose(half ? n - 0.5 : n);
        } }, "★")));
    } else if (top === 3) {
      [1, 2, 3].forEach((n) => box.append(h("button", { type: "button", class: "plk-pick-face" + (Math.round(v) === n ? " is-on" : ""), "aria-label": t(FACES[n][1]), title: t(FACES[n][1]),
        "aria-pressed": String(Math.round(v) === n), onclick: () => choose(n) }, icon(FACES[n][0], ""))));
    } else if (top === 10 && step >= 1) {
      for (let n = 1; n <= 10; n++) box.append(h("button", { type: "button", class: "plk-pick-num" + (n === v ? " is-on" : ""), "aria-pressed": String(n === v), onclick: () => choose(n) }, String(n)));
    } else {
      box.append(typedRating(v ? number(v) : "", (typed) => pick(typed), label, hint || "—"));
    }
    return box;
  }
  // A box a rating is typed in, as people write one; Enter or leaving it saves, empty takes it away.
  function typedRating(now, save, label, hint) {
    const input = h("input", { type: "text", class: "plk-typed", inputmode: "decimal", autocomplete: "off", "data-no-autofocus": "", value: now, placeholder: hint || t("8/10, 85%, 4½★"), "aria-label": label || t("Rating") });
    let sent = now;
    const send = () => { const text = input.value.trim(); if (text === sent) return; sent = text; save(text === "" ? 0 : text); };
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); send(); } });
    input.addEventListener("change", send);
    return input;
  }
  // The Rate window: the overall and where it comes from, the criteria of the entry's kind, a criterion added in place.
  function rateWindow(item, rating, after) {
    const body = h("div", { class: "plk-rate" });
    const save = async (change) => {
      try {
        const got = await track(item, change);
        if (got && got.rating) Object.assign(rating, got.rating);
        paint();
        after(rating);
      } catch (e) { cd.toast(t("That did not work: %(why)s", { why: (e && e.message) || t("please try again") }), { variant: "error" }); paint(); }
    };
    const from = () => {
      const n = rating.criteria.filter((c) => c.value != null).length;
      if (rating.by_hand) return [t("Given by hand"), rating.automatic != null ? h("button", { type: "button", class: "plk-quiet-link", onclick: () => save({ automatic: true }) },
        t("Back to automatic (%(v)s)", { v: rating.scale.top === 3 ? t(moodOf(rating.automatic)[1]) : number(rating.automatic) })) : null];
      if (rating.source === "criteria") return [tn("Worked out from %(num)s criterion", "Worked out from %(num)s criteria", n)];
      if (rating.source === "seasons") return [t("Worked out from its seasons")];
      return [];
    };
    const addRow = () => {
      const name = h("input", { type: "text", class: "plk-typed plk-rate-new", placeholder: t("Story, Art, Characters…"), "aria-label": t("New criterion"), autocomplete: "off" });
      const make = async () => {
        const text = name.value.trim();
        if (!text) return;
        try {
          await call("mediaAddCriterion", undefined, { name: text, kinds: [item.type] });
          const got = await call("mediaItem", { uid: item.uid });
          Object.assign(rating, got.rating);
          paint();
          const rows = body.querySelectorAll(".plk-rate-row.is-criterion");
          const last = rows[rows.length - 1];
          if (last) last.querySelector("button, input")?.focus();
        } catch (e) { cd.toast((e && e.message) || t("That did not work. Please try again."), { variant: "error" }); }
      };
      name.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); make(); } if (e.key === "Escape") { e.stopPropagation(); paint(); } });
      name.addEventListener("blur", () => { if (name.value.trim()) make(); });
      return h("div", { class: "plk-rate-row is-adding" }, name);
    };
    const paint = () => {
      const s = rating.scale;
      const head = h("div", { class: "plk-rate-head" },
        h("div", { class: "plk-rate-big" }, ratingMark(rating.overall, s)),
        h("div", { class: "plk-rate-from" }, ...from().filter(Boolean).map((x) => (typeof x === "string" ? h("span", {}, x) : x))));
      const overall = h("div", { class: "plk-rate-row is-overall" },
        h("span", { class: "plk-rate-name" }, t("Overall")),
        scalePicker(s, rating.overall, (v) => save({ rating: v }), t("Overall"), t("8.5, 8/10, 85%")),
        s.top <= 10 && !(s.top === 10 && s.step < 1) ? typedRating("", (v) => save({ rating: v }), t("Type a rating"), t("8/10, 85%")) : null);
      const named = rating.criteria.map((c) => h("div", { class: "plk-rate-row is-criterion" },
        h("span", { class: "plk-rate-name" }, c.name, c.weight !== 1 ? h("small", { title: t("How heavy it is against the others") }, "×" + number(c.weight)) : null),
        scalePicker(s, c.value, (v) => save({ criteria: { [c.name]: v } }), c.name)));
      const kindWords = kindName(typeOf(item.type));
      const foot = h("div", { class: "plk-rate-foot" },
        h("button", { type: "button", class: "plk-quiet-link", onclick: (e) => { e.currentTarget.parentElement.replaceWith(addRow()); body.querySelector(".plk-rate-new").focus(); } },
          icon("plus"), rating.criteria.length ? t("Add a criterion") : t("Grade by criteria, such as Story or Art")),
        h("a", { class: "plk-quiet-link", href: "#/settings", onclick: () => w && w.close && w.close() }, t("Criteria for %(k)s in Settings", { k: kindWords })));
      body.replaceChildren(head, overall, ...(named.length ? [h("h3", { class: "plk-rate-sub" }, t("By criteria"))] : []), ...named, foot);
    };
    paint();
    const w = cd.window({ title: item.title, kind: "view", className: "plk-rate-window", cancel: false, body: [body] });
    return w;
  }

  // ---- Rating criteria in Tracker's Settings: each for the kinds it is graded for, with how heavy it is ----
  const WEIGHTS = [[0.5, "Half as heavy"], [1, "Even"], [2, "Twice as heavy"], [3, "Three times as heavy"]];
  const weightWord = (w) => t((WEIGHTS.find(([x]) => x === w) || [w, "×" + number(w)])[1]);
  function criteriaWindow(done) {
    const list = h("div", { class: "plk-criteria" });
    let held = null;
    const kindsText = (c) => (c.kinds.length ? c.kinds.map((k) => t((held.kinds.find((x) => x.key === k) || { name: k }).name)).join(", ") : t("Every kind"));
    const paint = () => {
      list.replaceChildren(...(held.criteria.length ? held.criteria.map((c) => h("button", { type: "button", class: "plk-criterion-row", onclick: () => criterionWindow(c, held, reload) },
        h("span", { class: "plk-criterion-name" }, c.name),
        h("span", { class: "plk-card-sub" }, [kindsText(c), c.weight !== 1 ? weightWord(c.weight) : "", c.graded ? tn("%(num)s graded", "%(num)s graded", c.graded) : ""].filter(Boolean).join(" · ")),
        icon("chevron-right"))) : [h("p", { class: "plk-note" }, t("No criteria yet. A criterion, such as Story or Art, is graded on its own; the rating is worked out from the grades."))]),
        h("button", { type: "button", class: "btn plk-criterion-add", onclick: () => criterionWindow(null, held, reload) }, icon("plus"), t("Add a criterion")));
    };
    const reload = async (got) => { held = got || await call("mediaCriteria"); paint(); if (done) done(held); };
    reload().catch(() => list.replaceChildren(h("p", { class: "plk-note" }, t("That did not work. Please try again."))));
    cd.window({ title: t("Rating criteria"), kind: "view", className: "plk-criteria-window", cancel: false, body: [h("p", { class: "plk-note" }, t("Graded in an entry's Rate window, from its rating. The rating is their weighted mean, unless you give it by hand.")), list] });
  }
  function criterionWindow(c, held, after) {
    let uid = c ? c.uid : "";
    const now = c ? { ...c } : { name: "", weight: 1, kinds: [] };
    const save = async (field, value) => {
      const body = { [field]: value };
      if (!uid && field !== "name") throw new Error(t("Give it a name first"));
      const got = uid ? await call("mediaChangeCriterion", { uid }, body) : await call("mediaAddCriterion", undefined, { ...body, kinds: now.kinds, weight: now.weight });
      if (!uid) uid = (got.criteria.find((x) => x.name.toLowerCase() === String(value).toLowerCase()) || {}).uid || "";
      Object.assign(now, got.criteria.find((x) => x.uid === uid) || {});
      after(got);
      return now[field];
    };
    const rows = cd("inspector").make();
    rows.add({ key: "name", label: t("Name"), value: now.name, empty: t("Story, Art, Characters…"), edit: "text", save: (v) => save("name", v) });
    rows.add({ key: "weight", label: t("Weight"), value: now.weight, edit: "choice", choices: WEIGHTS.map(([x, word]) => [x, t(word)]), show: (v) => weightWord(Number(v)),
      save: (v) => save("weight", Number(v)) });
    rows.add({ key: "kinds", label: t("Graded for"), value: now.kinds, empty: t("Every kind"), edit: "choices", max: held.kinds.length,
      choices: held.kinds.map((k) => [k.key, t(k.name)]), show: (v) => (v && v.length ? v.map((k) => t((held.kinds.find((x) => x.key === k) || { name: k }).name)).join(", ") : t("Every kind")),
      save: (v) => save("kinds", v || []) });
    const w = cd.window({ title: c ? c.name : t("New criterion"), kind: "view", className: "plk-criterion-window", cancel: false, body: [rows],
      menu: [{ label: t("Remove this criterion"), icon: "trash-2", danger: true, onSelect: async () => {
        if (!uid) { if (w && w.close) w.close(); return; }
        const graded = now.graded ? tn("Its grades on %(num)s entry go too.", "Its grades on %(num)s entries go too.", now.graded) : "";
        if (!(await cd.confirm([t("Remove %(s)s?", { s: now.name }), graded].filter(Boolean).join(" "), { confirmLabel: t("Remove"), danger: true }))) return;
        try { after(await call("mediaRemoveCriterion", { uid })); if (w && w.close) w.close(); } catch (e) { failed(); }
      } }] });
    if (!c) setTimeout(() => { const v = w && w.querySelector && w.querySelector('[data-key="name"] .vf-v, cd-row'); if (v && v.click) v.click(); }, 50);
  }
