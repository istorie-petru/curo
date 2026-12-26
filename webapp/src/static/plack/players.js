/* The players of Curotrack (Curoread, Curofinn, Curogame; István 2026-12-26): what reads and plays, not what tracks.
   Home goes on with what is in hand; Browse holds only what has a file on the server; Collections are the player's own, with
   Reading (Watching, Playing) built in: it fills itself with what was started and not finished, so nothing is "planned" just
   because it was downloaded. A series, a comic run, a film series and a TV show open like an album in Curosound: a big cover,
   one button that goes on with the next one, then the volumes or episodes numbered, each with how far it got.
   plack.js draws everything else and hands this file what it draws with (`k`); statuses still write to Curotrack. */
(function () {
  "use strict";
  window.ccPlackPlayer = function (k) {
    const { h, icon, t, tn, cd } = k;
    const KEY = k.PART_KEY;
    // What each player calls the things it holds.
    const WORDS = {
      read: { reading: t("Reading"), readingIcon: "book-open", none: t("Nothing to read here yet"), noneNote: t("Add a book, a comic or a manga with its file, or find one in Curotrack."), volume: t("Volume %(n)s"), series: t("Series"), go: t("Read"), next: t("Read next"), going: t("Continue reading") },
      finn: { reading: t("Watching"), readingIcon: "tv", none: t("Nothing to watch here yet"), noneNote: t("Add a film or the episodes of a series with their files, or find one in Curotrack."), volume: t("Part %(n)s"), series: t("Film series"), go: t("Play"), next: t("Play next"), going: t("Continue watching") },
      game: { reading: t("Playing"), readingIcon: "gamepad-2", none: t("No games here yet"), noneNote: t("Add a game you play, or find one in Curotrack."), volume: t("Part %(n)s"), series: t("Series"), go: t("Play"), next: t("Play next"), going: t("Go on with") },
    }[KEY];
    const lib = () => k.lib(), byUid = () => k.byUid();
    const fold = (s) => (s || "").normalize("NFD").replace(/\p{Mn}/gu, "").toLowerCase();
    const enc = encodeURIComponent;

    // ---- what is here ----
    // Downloaded: a book or comic with its file, a film or show with a video on the server. Games have no file, so every game is here.
    const hasFile = (i) => KEY === "game" || (i.files && i.files.length > 0) || !!(i.screen && i.screen.count);
    const done = (i) => i.status === "finished" || (i.readable && i.read_fraction >= 0.995) || (i.screen && i.screen.count && !i.screen.next);
    const started = (i) => (i.readable && i.read_fraction > 0) || !!(i.screen && i.screen.played_at);
    // Reading: what was given In progress, or opened and not finished; never what was only planned or downloaded.
    const inHand = (i) => i.status !== "dropped" && i.status !== "finished" && (i.status === "current" || (started(i) && !done(i)));
    const reading = () => lib().items.filter(inHand);
    const family = (i) => (["manga", "comic"].includes(k.typeOf(i.type)) ? "comic" : k.typeOf(i.type));
    const seriesKey = (i) => family(i) + "|" + fold(i.series);
    const volumeOf = (i) => parseFloat(i.volume) || 0;
    const byVolume = (a, b) => volumeOf(a) - volumeOf(b) || String(a.year).localeCompare(String(b.year)) || a.title.localeCompare(b.title);
    // A series is two or more of the same kind sharing its name; one alone shows as itself.
    function units(items) {
      const groups = new Map();
      items.forEach((i) => { if (i.series && String(i.series).trim()) { const key = seriesKey(i); if (!groups.has(key)) groups.set(key, []); groups.get(key).push(i); } });
      const out = [], seen = new Set();
      items.forEach((i) => {
        const key = i.series && String(i.series).trim() ? seriesKey(i) : "";
        if (key && groups.get(key).length > 1) {
          if (seen.has(key)) return;
          seen.add(key);
          out.push({ series: i.series, items: groups.get(key).slice().sort(byVolume), first: i });
        } else out.push({ item: i });
      });
      return out;
    }
    const seriesLink = (name) => "#/series/" + enc(name);
    // How far a series got: the volumes finished, else how many are started.
    // A series counts volumes; a film series counts films.
    const counted = (items) => (items.length && k.typeOf(items[0].type) === "film" ? tn("%(num)s film", "%(num)s films", items.length) : tn("%(num)s volume", "%(num)s volumes", items.length));
    function seriesProgress(items) {
      const finished = items.filter(done).length;
      return { value: items.length ? finished / items.length : 0, text: finished ? t("%(a)s of %(b)s finished", { a: finished, b: items.length }) : counted(items) };
    }
    function seriesTile(u) {
      const lead = u.items.find((i) => i.cover) || u.items[0], p = seriesProgress(u.items);
      const count = h("span", { class: "plk-pill plr-count", title: counted(u.items) }, icon("layers"), String(u.items.length));
      return h("a", { class: "plk-card plr-series-card", href: seriesLink(u.series), "data-uid": lead.uid },
        h("span", { class: "plk-card-art plr-stack" }, k.cover(lead), count, p.value > 0 ? k.bar(p.value) : null),
        h("span", { class: "plk-card-title" }, u.series), h("span", { class: "plk-card-sub" }, [lead.authors[0], p.text].filter(Boolean).join(" · ")));
    }
    const tile = (u) => (u.series ? seriesTile(u) : k.card(u.item));

    // ---- the sidebar: Reading first among the collections ----
    function side() {
      const n = reading().length;
      return [h("a", { href: "#/reading", "data-nav": "reading", title: WORDS.reading }, icon(WORDS.readingIcon), h("span", {}, WORDS.reading), n ? h("small", { class: "plr-side-count" }, String(n)) : null)];
    }

    // ---- Home: what is in hand, then what came in last ----
    // ---- Home, after István's example (2026-12-26 12:12, 12:20): the figures as cards across the top, then a wide column
    //      (two rows of covers, then Your reading: figures that make one want to go on) and a narrow one (Continue reading,
    //      the authors held most). No other card backgrounds. Only what the server holds; empty blocks hide.
    const panel = (cls, title, more, ...body) => h("section", { class: "plr-panel " + cls },
      title ? h("div", { class: "plr-panel-head" }, h("h2", {}, title), more || null) : null, ...body);
    const seeAll = (href) => h("a", { class: "plr-see", href }, t("See all"));
    const fig = (tone, ic, v, l) => h("div", { class: "plr-fig" }, h("span", { class: "plr-fig-icon is-" + tone }, icon(ic)),
      h("span", { class: "plr-fig-text" }, h("strong", {}, String(v)), h("small", {}, l)));
    // The top figures, each its own card (István 12:20: only these stay cards).
    function figures(here) {
      const fin = here.filter(done), authors = new Set(here.flatMap((i) => i.authors || [])).size;
      const box = h("div", { class: "plr-figs" },
        fig("blue", KEY === "game" ? "gamepad-2" : KEY === "finn" ? "film" : "library", here.length, KEY === "game" ? t("Games") : t("On the server")),
        fig("green", WORDS.readingIcon, reading().length, WORDS.reading),
        fig("purple", "check-check", fin.length, t("Finished")));
      if (KEY === "finn") box.append(fig("orange", "tv", here.reduce((n, i) => n + ((i.screen && i.screen.watched) || 0), 0), t("Episodes watched")));
      else if (KEY === "read") {
        const slot = fig("orange", "users", authors, t("Authors"));  // until the hours come, and when there are none
        box.append(slot);
        k.call("mediaStats", { range: "year" }).then((st) => { const n = Math.round((st.seconds || 0) / 3600); if (n > 0) slot.replaceWith(fig("orange", "clock", n, t("Hours read this year"))); }).catch(() => {});
      } else box.append(fig("orange", "users", authors, t("Authors")));
      return box;
    }
    // The shelf: two rows of covers, no header and no buttons (István 12:20): the rest of what is in hand, then what came in last.
    function shelfRows(here) {
      const seen = new Set(k.order(reading(), "recent").slice(0, 3).map((i) => i.uid)), list = [];  // not again what Continue reading shows
      [...k.order(reading(), "recent"), ...k.order(here, "added")].forEach((i) => { if (!seen.has(i.uid)) { seen.add(i.uid); list.push(i); } });
      if (!list.length) return null;
      return h("div", { class: "plr-shelf-rows" }, units(list).slice(0, 12).map(tile));
    }
    // ---- Your reading: figures that make one want to go on (István 12:20), each only when the server holds it ----
    const MONTHS = Array.from({ length: 12 }, (_, m) => new Date(2026, m, 1).toLocaleDateString(document.documentElement.lang || undefined, { month: "narrow" }));
    const DAYS = Array.from({ length: 7 }, (_, d) => new Date(2026, 0, 5 + d).toLocaleDateString(document.documentElement.lang || undefined, { weekday: "narrow" }));
    const isoDay = (d) => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
    const hm = (sec) => { const m = Math.round(sec / 60); return m >= 60 ? t("%(h)s h %(m)s min", { h: Math.floor(m / 60), m: m % 60 }) : t("%(m)s min", { m }); };
    function bars(values, labels, mark) {
      const top = Math.max(1, ...values);
      return h("div", { class: "plr-bars" }, values.map((v, n) => {
        const col = h("i"); col.style.height = (v ? Math.max(6, (v / top) * 100) : 3) + "%";
        return h("span", { class: "plr-bar" + (n === mark ? " is-now" : "") + (v ? "" : " is-empty"), title: String(v) }, h("span", { class: "plr-bar-fill" }, col), h("small", {}, labels[n]));
      }));
    }
    const statBlock = (title, big, note, ...body) => h("div", { class: "plr-stat-block" }, h("h3", {}, title),
      big != null ? h("strong", { class: "plr-big" }, big) : null, note ? h("p", { class: "plr-note" }, note) : null, ...body);
    function yourReading(here) {
      const now = new Date(), year = now.getFullYear();
      const fin = lib().items.filter((i) => i.status === "finished" && i.finished_on);
      const thisYear = fin.filter((i) => i.finished_on.startsWith(String(year))), lastYear = fin.filter((i) => i.finished_on.startsWith(String(year - 1)));
      const sameTimeLast = lastYear.filter((i) => i.finished_on.slice(5) <= isoDay(now).slice(5)).length;
      const perMonth = Array(12).fill(0); thisYear.forEach((i) => { perMonth[+i.finished_on.slice(5, 7) - 1] += 1; });
      const blocks = [];
      const yearNote = thisYear.length > sameTimeLast && sameTimeLast ? t("%(n)s more than by this time last year", { n: thisYear.length - sameTimeLast })
        : !thisYear.length ? t("Finish one to start the year") : lastYear.length ? t("%(n)s in all of last year", { n: lastYear.length }) : "";
      blocks.push(statBlock(t("Finished in %(y)s", { y: year }), String(thisYear.length), yearNote, bars(perMonth, MONTHS, now.getMonth())));
      // The one closest to its end: a nudge to finish it.
      const near = reading().map((i) => [i, k.progress(i)]).filter(([, p]) => p && p.value < 0.995).sort((x, y) => y[1].value - x[1].value)[0];
      if (near) {
        const [i, p] = near;
        blocks.push(statBlock(t("Almost there"), Math.round((1 - p.value) * 100) + "%", t("left of %(t)s", { t: i.title }),
          h("button", { type: "button", class: "btn btn-sm", onclick: () => k.openItem(i.uid) }, icon(WORDS.readingIcon), WORDS.go)));
      }
      // Three columns: the streak and the nudge stacked, this week, the year.
      const first = h("div", { class: "plr-stat-stack" }, near ? blocks.pop() : null);
      const grid = h("div", { class: "plr-stat-grid" }, first, ...blocks);
      if (!first.children.length) first.remove();
      const wrap = h("section", { class: "plr-reading" }, h("div", { class: "plk-sec" }, h("h2", {}, t("Your reading"))), grid);
      if (KEY === "read") {
        // Days in a row and this week's minutes, from the reader's own clock.
        k.call("mediaStats", { range: "week" }).then((st) => {
          const s = st.streak || { current: 0, longest: 0 };
          const streak = statBlock(t("Days in a row"), String(s.current),
            s.current && s.current >= s.longest ? t("Your longest run yet") : s.current ? t("Longest: %(n)s days", { n: s.longest }) : t("Read a page today to start a run"));
          const monday = new Date(now); monday.setDate(now.getDate() - ((now.getDay() + 6) % 7));
          const secs = Array.from({ length: 7 }, (_, d) => { const day = new Date(monday); day.setDate(monday.getDate() + d); const row = (st.per_day || []).find((r) => r.day === isoDay(day)); return row ? row.seconds : 0; });
          const week = statBlock(t("This week"), hm(secs.reduce((a, b) => a + b, 0)), st.days_read ? tn("%(num)s day read", "%(num)s days read", st.days_read) : t("Nothing read yet this week"),
            bars(secs.map((x) => Math.round(x / 60)), DAYS, (now.getDay() + 6) % 7));
          if (!first.isConnected) grid.prepend(first);
          first.prepend(streak);
          first.after(week);
        }).catch(() => {});
      }
      return wrap;
    }
    function keepReading() {
      const list = k.order(reading(), "recent").slice(0, 3);
      if (!list.length) return null;
      return panel("plr-keep-panel", WORDS.going, reading().length > 3 ? seeAll("#/reading") : null, h("div", { class: "plr-keep" }, list.map((i) => {
        const p = k.progress(i);
        return h("div", { class: "plr-keep-row", tabindex: "0", "data-uid": i.uid, onclick: () => k.openItem(i.uid), onkeydown: (e) => { if (e.key === "Enter") k.openItem(i.uid); } },
          k.cover(i, 160), h("span", { class: "plr-keep-text" }, h("strong", {}, i.title), h("span", { class: "plk-card-sub" }, (i.authors || []).slice(0, 2).join(", ") || k.kindName(i.type)),
            p ? h("span", { class: "plr-keep-prog" }, h("small", {}, p.text), k.bar(p.value)) : null));
      })));
    }
    function authorsPanel(here) {
      const by = new Map();
      here.forEach((i) => (i.authors || []).forEach((a) => { const c = by.get(a) || [0, 0]; c[0] += 1; if (done(i)) c[1] += 1; by.set(a, c); }));
      const top = [...by].sort((x, y) => y[1][0] - x[1][0] || x[0].localeCompare(y[0])).slice(0, 5);
      if (top.length < 2 || KEY === "finn") return null;
      return panel("plr-authors-panel", t("Authors"), null, h("div", { class: "plr-authors", role: "list" }, top.map(([a, [c, f]]) => h("a", { class: "plr-author", role: "listitem", href: "#/author/" + enc(a) },
        h("span", { class: "plr-author-dot" }, a.trim().charAt(0).toUpperCase()), h("span", { class: "plr-author-name" }, a),
        h("small", {}, f ? t("%(a)s of %(b)s finished", { a: f, b: c }) : tn("%(num)s entry", "%(num)s entries", c))))));
    }

    function home() {
      const here = lib().items.filter(hasFile);
      if (!here.length && !reading().length) {
        return [h("section", { class: "plk-welcome" }, h("h1", {}, WORDS.none), h("p", { class: "plk-note" }, WORDS.noneNote),
          h("div", { class: "plk-welcome-actions" }, h("button", { type: "button", class: "btn primary", onclick: () => k.addWindow() }, icon("plus"), t("Add")),
            h("a", { class: "btn", href: "/curotrack#/search" }, icon("search"), t("Find in Curotrack"))))];
      }
      const wide = [shelfRows(here), yourReading(here)].filter(Boolean);
      const narrow = [keepReading(), authorsPanel(here)].filter(Boolean);
      return [figures(here), h("div", { class: "plr-dash" }, h("div", { class: "plr-dash-wide" }, wide), h("div", { class: "plr-dash-narrow" }, narrow))];
    }

    // ---- Browse: only what has a file, a series as one cover ----
    const STEP = 60;
    function browse(r) {
      const f = k.filters(), q = k.query();
      let items = k.ofKind(lib().items.filter(hasFile)).filter((i) => k.matches(i, q));
      items = k.order(items, f.order || "added");
      const head = k.heading(t("Browse"), h("span", { class: "plk-card-sub" }, tn("%(num)s with a file", "%(num)s with a file", items.length)));
      if (!items.length) return [head, k.empty(q || f.kind ? t("Nothing matches.") : WORDS.none)];
      const layout = k.layoutOf("browse");
      if (layout === "table") return [head, k.table(items)];
      if (layout === "list") return [head, h("div", { class: "plk-list", role: "list" }, items.map(k.trackRow))];
      // While searching, every volume shows; otherwise a series is one cover, as an album in Curosound.
      const all = q ? items.map((i) => ({ item: i })) : units(items);
      const want = Math.max(STEP, Number(r.params.show) || STEP);
      const gridBox = k.grid(all.slice(0, want), tile);
      const more = all.length > want ? h("button", { type: "button", class: "btn btn-ghost plr-more", onclick: () => {
        const n = gridBox.children.length;
        all.slice(n, n + STEP).forEach((u) => gridBox.append(tile(u)));
        if (gridBox.children.length >= all.length) more.remove();
      } }, t("Show more")) : null;
      return [head, gridBox, more];
    }

    // ---- Collections: Reading, then the player's own ----
    function readingArt() { return h("span", { class: "plk-coll-art plr-reading-art" }, icon(WORDS.readingIcon)); }
    function collectionTile(c) {
      const many = c.entries ? c.entries.length : 0;
      return h("a", { class: "plr-coll", href: "#/collection/" + enc(c.uid), "data-nav": "collection:" + c.uid }, k.collectionArt(c),
        h("span", { class: "plr-coll-text" }, h("span", { class: "plk-card-title" }, c.name), h("span", { class: "plk-card-sub" }, tn("%(num)s entry", "%(num)s entries", many))));
    }
    function collectionsPage() {
      const q = fold(k.query().trim());
      const mine = k.collections().filter((c) => !q || fold(c.name).includes(q));
      const readingTile = h("a", { class: "plr-coll", href: "#/reading" }, readingArt(),
        h("span", { class: "plr-coll-text" }, h("span", { class: "plk-card-title" }, WORDS.reading), h("span", { class: "plk-card-sub" }, t("Fills itself"))));
      const add = h("button", { type: "button", class: "plr-coll plr-coll-new", onclick: () => k.collectionWindow(null) },
        h("span", { class: "plk-coll-art" }, icon("plus")), h("span", { class: "plr-coll-text" }, h("span", { class: "plk-card-title" }, t("New collection"))));
      return [k.heading(t("Collections"), h("span", { class: "plk-card-sub" }, String(mine.length + 1))), h("div", { class: "plr-colls" }, readingTile, ...mine.map(collectionTile), add)];
    }
    function readingPage() {
      const q = k.query();
      const items = k.order(reading().filter((i) => k.matches(i, q)), "recent");
      const head = h("div", { class: "plk-coll-head" }, readingArt(),
        h("div", { class: "plk-coll-text" }, h("span", { class: "plk-coll-kind" }, t("Built in")),
          h("div", { class: "plk-coll-title" }, h("h1", {}, WORDS.reading)),
          h("span", { class: "plk-card-sub" }, tn("%(num)s entry", "%(num)s entries", items.length)),
          h("p", { class: "plk-coll-about" }, t("What you have started and not finished, and what you set as in progress. It fills itself."))));
      if (!items.length) return [head, k.empty(q ? t("Nothing matches.") : t("Nothing in hand. Open something from Browse and it shows here."))];
      return [head, k.grid(items, (i) => k.card(i))];
    }

    // ---- a series, as an album ----
    // The next one: the one in hand, else the first not finished; all finished, the first again.
    const nextOf = (items) => items.find((i) => started(i) && !done(i)) || items.find((i) => !done(i) && hasFile(i)) || items.find(hasFile) || items[0];
    const stateOf = (i) => {
      if (done(i)) return { text: t("Finished"), cls: "is-done" };
      const p = k.progress(i);
      if (p) return { text: p.text, value: p.value };
      if (!hasFile(i)) return { text: t("No file"), cls: "is-missing" };
      return { text: "" };
    };
    // A compact head (István 2026-12-26: no empty space): a small cover, beside it the kind, the title, the facts and the actions.
    function albumHead(art, kind, title, facts, actions) {
      return h("div", { class: "plr-album-head" }, art, h("div", { class: "plr-album-text" }, h("span", { class: "plk-coll-kind" }, kind), h("h1", {}, title),
        h("span", { class: "plr-album-facts" }, facts), actions || null));
    }
    // Volumes and episodes share one table (István 2026-12-26): #, title, what it is, how far.
    const tableHead = (third) => h("div", { class: "plr-row plr-head", role: "presentation" }, h("span", { class: "plr-num" }, "#"), h("span", {}, t("Title")),
      h("span", { class: "plr-row-what" }, third), h("span", { class: "plr-row-state" }, t("Progress")), h("span", {}));
    function bigButton(label, iconName, run, note) {
      return [h("button", { type: "button", class: "plr-big-play", title: label, "aria-label": label, onclick: run }, icon(iconName)), note ? h("span", { class: "plr-next-note" }, note) : null];
    }
    function volumeRow(i, n, numbered) {
      const a = k.action(i), s = stateOf(i);
      const go = a ? a.run : () => k.openItem(i.uid);
      return h("div", { class: "plr-row" + (s.cls ? " " + s.cls : ""), role: "listitem", "data-uid": i.uid, ondblclick: go },
        h("button", { type: "button", class: "plr-num", title: a ? a.label : t("Details"), "aria-label": (a ? a.label : t("Details")) + ": " + i.title, onclick: go },
          h("span", {}, numbered), icon(a ? a.icon : "info")),
        h("button", { type: "button", class: "plr-row-title", onclick: () => k.openItem(i.uid) }, h("span", { class: "plr-row-art" }, k.cover(i, 120)),
          h("span", { class: "plr-row-name" }, h("strong", {}, i.title), h("span", { class: "plk-card-sub" }, i.volume ? WORDS.volume.replace("%(n)s", i.volume) : ""))),
        h("span", { class: "plr-row-what" }, i.year || ""),
        h("span", { class: "plr-row-state" }, s.value != null ? k.bar(s.value) : null, h("small", {}, s.text)),
        h("button", { type: "button", class: "icon-btn plr-row-more", title: t("More"), "aria-label": t("More"), "aria-haspopup": "menu", onclick: (e) => k.moreMenu(e.currentTarget, i) }, icon("more")));
    }
    function series(r) {
      const name = r.arg, q = k.query();
      const all = lib().items.filter((i) => fold(i.series) === fold(name)).sort(byVolume);
      if (!all.length) return [k.empty(t("This series is not here any more."))];
      const items = all.filter((i) => k.matches(i, q));
      const next = nextOf(all), a = next && k.action(next), p = seriesProgress(all);
      const authors = [...new Set(all.flatMap((i) => i.authors))].slice(0, 3).join(", ");
      const years = all.map((i) => parseInt(i.year, 10)).filter(Boolean);
      const span = years.length ? (Math.min(...years) === Math.max(...years) ? String(years[0]) : Math.min(...years) + "–" + Math.max(...years)) : "";
      const kindWord = family(all[0]) === "comic" ? t("Comic series") : KEY === "finn" ? WORDS.series : t("Book series");
      const lead = all.find((i) => i.cover) || all[0];
      const note = next ? (started(next) && !done(next) ? WORDS.going : WORDS.next) + " · " + (next.volume ? WORDS.volume.replace("%(n)s", next.volume) : next.title) : "";
      return [albumHead(h("span", { class: "plr-album-art" }, k.cover(lead, 400)), kindWord, name, [authors, span, counted(all), p.value ? p.text : ""].filter(Boolean).join(" · "),
        h("div", { class: "plr-actions" }, ...(a ? bigButton(note, a.icon, a.run, note) : [h("span", { class: "plk-note" }, t("No file to open yet."))]))),
        h("div", { class: "plr-rows", role: "list" }, tableHead(t("Year")), ...items.map((i, n) => volumeRow(i, n, i.volume || String(n + 1))))];
    }

    // ---- a show with episodes, as an album (the entry's details stay one click away) ----
    function show(r, item) {
      const box = h("div", { class: "plr-show" });
      const s = item.screen, nxt = s && s.next;
      const watchedNote = s ? t("%(a)s of %(b)s watched", { a: s.watched, b: s.count }) : "";
      const label = nxt ? t("%(go)s · S%(s)s · E%(e)s", { go: nxt.position > 0 ? WORDS.going : WORDS.next, s: nxt.season || 1, e: nxt.episode || "" }) : t("Watch again");
      const status = h("button", { type: "button", class: "plk-status", "aria-haspopup": "menu", title: t("Change the status"), onclick: (e) => k.statusMenu(e.currentTarget, item) },
        item.status ? k.word(item, item.status) : t("No status"), icon("chevron-down"));
      const rows = h("div", { class: "plr-rows", role: "list" }, h("p", { class: "plk-note" }, t("Loading the episodes…")));
      const head = tableHead(t("Length"));
      const about = h("div", { class: "plr-about" });
      box.append(albumHead(h("span", { class: "plr-album-art" }, k.cover(item, 400)), k.kindName(item.type), item.title,
        [item.year, tn("%(num)s episode", "%(num)s episodes", s ? s.count : 0), watchedNote].filter(Boolean).join(" · "),
        h("div", { class: "plr-actions" }, ...bigButton(label, "play", () => (nxt ? k.play(nxt.uid, item) : null), label), status,
          h("a", { class: "icon-btn", href: "#/item/" + enc(item.uid) + "?details=1", title: t("Details"), "aria-label": t("Details") }, icon("info")),
          h("button", { type: "button", class: "icon-btn", title: t("More"), "aria-label": t("More"), "aria-haspopup": "menu", onclick: (e) => k.moreMenu(e.currentTarget, item) }, icon("more")))),
      rows, about);
      k.call("mediaItem", { uid: item.uid }).then((detail) => {
        const videos = (detail.videos || []).slice().sort((a, b) => (a.season || 0) - (b.season || 0) || (a.episode || 0) - (b.episode || 0));
        const seasons = [...new Set(videos.map((v) => v.season || 1))];
        const list = [];
        seasons.forEach((season) => {
          if (seasons.length > 1) list.push(h("div", { class: "plr-season", role: "presentation" }, t("Season %(n)s", { n: season })));
          videos.filter((v) => (v.season || 1) === season).forEach((v, n) => {
            const state = v.watched ? t("Watched") : v.position > 0 ? t("Stopped at %(m)s", { m: k.clockTime(v.position) }) : "";
            const value = !v.watched && v.position > 0 && v.duration ? v.position / v.duration : null;
            const go = () => k.play(v.uid, item);
            list.push(h("div", { class: "plr-row" + (v.watched ? " is-done" : "") + (nxt && nxt.uid === v.uid ? " is-next" : ""), role: "listitem", ondblclick: go },
              h("button", { type: "button", class: "plr-num", title: t("Play"), "aria-label": t("Play") + ": " + (v.title || t("Episode %(n)s", { n: v.episode || n + 1 })), onclick: go }, h("span", {}, String(v.episode || n + 1)), icon("play")),
              h("button", { type: "button", class: "plr-row-title", onclick: go }, h("span", { class: "plr-row-name" }, h("strong", {}, v.title || t("Episode %(n)s", { n: v.episode || n + 1 })),
                h("span", { class: "plk-card-sub" }, t("S%(s)s · E%(e)s", { s: v.season || 1, e: v.episode || n + 1 })))),
              h("span", { class: "plr-row-what" }, v.duration ? k.clockTime(v.duration) : ""),
              h("span", { class: "plr-row-state" }, value != null ? k.bar(value) : null, h("small", {}, state)), h("span", {})));
          });
        });
        rows.replaceChildren(...(list.length ? [head, ...list] : [h("p", { class: "plk-note" }, t("No episodes on the server yet."))]));
        if (detail.summary && String(detail.summary).trim()) about.replaceChildren(h("h2", { class: "plk-sub-head" }, t("About")), h("p", { class: "plk-coll-about" }, String(detail.summary).trim()));
      }).catch(() => rows.replaceChildren(h("p", { class: "plk-note" }, t("That did not work. Please try again."))));
      return [box];
    }
    function item(r) {
      const it = byUid().get(r.arg);
      if (it && !r.params.details && it.screen && it.screen.count > 1) return show(r, it);
      return k.itemPage(r);
    }

    // ---- Settings: what this player has of its own, then where the shared things are set ----
    const NAME = { read: "Curoread", finn: "Curofinn", game: "Curogame" }[KEY];
    function settingsPage() {
      const own = [k.setLink(WORDS.readingIcon, WORDS.reading, t("Fills itself with what you started and did not finish"), "#/reading"),
        k.setLink("layers", t("Collections"), tn("%(num)s collection of its own", "%(num)s collections of its own", k.collections().length), "#/collections")];
      return [k.heading(t("%(name)s settings", { name: NAME })), h("div", { class: "plk-settings settings-stack" },
        ...k.setGroup(NAME, ...own),
        ...k.setGroup(t("Shared with Curotrack"),
          k.setLink("list-checks", t("Curotrack settings"), t("Genres, the rating scale and where details are found"), "/curotrack#/settings"),
          k.setLink("wand-sparkles", t("Library care"), t("Missing details, authors, duplicates, files"), "/curotrack#/care"),
          k.setLink("settings", t("In Curo's settings"), KEY === "read" ? t("The reader, word look-ups, the address") : t("The address and the keys for the sources"), "/settings/web-apps/plack")),
        ...k.setGroup(t("More"), k.setLink("palette", t("Theme and mode"), t("Set once in Curo, the same in every app"), "/settings/appearance")))];
    }

    return {
      side,
      loaded() {},
      // Curotrack's Library and Tracking are not a player's: their addresses land on Browse.
      pages: { home, browse, library: browse, reading: readingPage, collections: collectionsPage, series, item, settings: settingsPage },
    };
  };
})();
