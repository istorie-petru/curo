/* A hand-made playlist put in order (István, 2026-12-27): by a column head, by Sort… in its ⋯ with secondary keys, or with
   similar songs together. The order is written into the playlist, as dragging a row is; nothing else remembers it. */
(function () {
  "use strict";
  const fold = (x) => String(x || "").normalize("NFD").replace(/\p{Mn}/gu, "").toLowerCase();
  const name = (t) => t.title || String(t.path || "").split("/").pop();
  const owner = (t) => t.albumartist || t.artist || "";
  const year = (t) => parseInt(String(t.date || "").slice(0, 4), 10) || null;
  const firstGenre = (t) => String(t.genre || "").split(";").map((g) => g.trim()).find(Boolean) || "";
  // What a playlist can be put in order by: [label, value, kind]. The kind names the two ways (A to Z, Oldest first, …).
  const KEYS = {
    title: ["Title", name, "text"],
    artist: ["Artist", owner, "text"],
    album: ["Album", (t) => t.album || "", "text"],
    track: ["Track number", (t) => (t.track ? (t.disc || 1) * 1000 + t.track : null), "number"],
    year: ["Year", year, "date"],
    genre: ["Genre", firstGenre, "text"],
    added: ["Date added", (t) => t.added_at || "", "date"],
    played: ["Last played", (t) => t.last_played || "", "date"],
    plays: ["Plays", (t) => t.plays || 0, "number"],
    duration: ["Length", (t) => t.duration || null, "number"],
  };
  const WAYS = { text: ["A to Z", "Z to A"], number: ["Lowest first", "Highest first"], date: ["Oldest first", "Newest first"] };
  const empty = (v) => v === null || v === undefined || v === "";
  const compareValues = (x, y) => (typeof x === "number" && typeof y === "number" ? x - y
    : fold(x).localeCompare(fold(y), undefined, { numeric: true }));
  // One key's comparison; a song without the value goes last either way.
  function compareBy(key, desc) {
    const get = KEYS[key][1];
    return (a, b) => {
      const x = get(a), y = get(b);
      if (empty(x) || empty(y)) return empty(x) === empty(y) ? 0 : empty(x) ? 1 : -1;
      return (desc ? -1 : 1) * compareValues(x, y);
    };
  }
  // `keys`: [{key, desc}], the first decides and the next ones break its ties; songs still even keep their order.
  function sortBy(tracks, keys) {
    const each = keys.filter((k) => KEYS[k.key]).map((k) => compareBy(k.key, !!k.desc));
    return tracks.slice().sort((a, b) => { for (const c of each) { const d = c(a, b); if (d) return d; } return 0; });
  }
  // A column head sorts by its column, with what makes its order read clearly after it: an album plays as the album does.
  const HEADS = {
    title: [{ key: "artist" }],
    album: [{ key: "artist" }, { key: "track" }, { key: "title" }],
    added: [{ key: "title" }],
    duration: [{ key: "title" }],
  };
  const FIRST_DESC = { added: true };  // the newest first on the first press, as a list of what came in reads
  const headKeys = (key, desc) => [{ key, desc }, ...(HEADS[key] || [])];
  // Which way the songs run by a key now, if they do: "asc", "desc" or "" (not in that order, or all even).
  function runs(tracks, key) {
    const c = compareBy(key, false);
    let up = true, down = true, moved = false;
    for (let i = 1; i < tracks.length && (up || down); i++) {
      const d = c(tracks[i - 1], tracks[i]);
      if (d < 0) { down = false; moved = true; }
      if (d > 0) { up = false; moved = true; }
    }
    if (!moved) return "";
    if (up) return "asc";
    // Empty values sit last in both ways, so they break neither.
    return down || sortBy(tracks, [{ key, desc: true }]).every((t, i) => t === tracks[i]) ? "desc" : "";
  }

  // Similar songs together: a few songs picked at random, each unlike the others, are the seeds, each song joins the seed most like it, the groups
  // follow each other by how alike their seeds are, and inside a group the songs closest to the seed come first, then
  // by artist, year, album and track. The same seeds give the same order; each Apply picks new seeds.
  function similar(tracks, random = Math.random) {
    const alike = window.ccPicks && window.ccPicks.alike;
    if (!alike || tracks.length < 3) return tracks.slice();
    const count = Math.max(2, Math.min(8, Math.round(Math.sqrt(tracks.length / 2))));
    const pool = tracks.slice();
    // Seeds by one artist would split that artist's songs, so a song much like a seed taken is passed over.
    const seeds = [];
    const order = pool.map((t) => [random(), t]).sort((x, y) => x[0] - y[0]).map((x) => x[1]);
    for (const t of order) if (seeds.length < count && seeds.every((s) => alike(s, t) < 3)) seeds.push(t);
    for (const s of seeds) pool.splice(pool.indexOf(s), 1);
    const groups = seeds.map((s) => ({ seed: s, songs: [s] }));
    const loose = [];
    for (const t of pool) {
      let best = null, most = 0;
      for (const g of groups) { const n = alike(g.seed, t); if (n > most) { most = n; best = g; } }
      if (best) best.songs.push(t); else loose.push(t);
    }
    // A song like no seed joins the group with a song most like it; one like nothing at all waits for the end.
    const rest = [];
    for (const t of loose) {
      let best = null, most = 0;
      for (const g of groups) for (const s of g.songs) { const n = alike(s, t); if (n > most) { most = n; best = g; } }
      if (best) best.songs.push(t); else rest.push(t);
    }
    const inGroup = (g) => {
      const near = new Map(g.songs.map((t) => [t, alike(g.seed, t)]));
      return [g.seed, ...sortBy(g.songs.slice(1), [{ key: "artist" }, { key: "year" }, { key: "album" }, { key: "track" }, { key: "title" }])
        .sort((a, b) => near.get(b) - near.get(a))];
    };
    const left = groups.slice().sort((a, b) => b.songs.length - a.songs.length);
    const made = [left.shift()];
    while (left.length) {
      const last = made[made.length - 1].seed;
      let best = 0, most = -1;
      left.forEach((g, i) => { const n = alike(last, g.seed); if (n > most) { most = n; best = i; } });
      made.push(left.splice(best, 1)[0]);
    }
    return [...made.flatMap(inGroup), ...sortBy(rest, [{ key: "artist" }, { key: "album" }, { key: "track" }, { key: "title" }])];
  }

  // The songs of a playlist in a new order, as paths: songs no longer in the music keep their places' order at the end.
  function arrange(p, byPath, order) {
    const known = p.tracks.map((path) => byPath.get(path)).filter(Boolean);
    const gone = p.tracks.filter((path) => !byPath.has(path));
    return [...order(known).map((t) => t.path), ...gone];
  }

  window.ccOrder = { KEYS, WAYS, sortBy, headKeys, FIRST_DESC, runs, similar, arrange };

  const S = window.ccSound;
  if (!S) return;
  const { h, icon, toast } = S;

  const sortedBy = (key, desc) => {
    const [label, , kind] = KEYS[key];
    return window.t("Sorted by %(key)s, %(way)s", { key: window.t(label).toLowerCase(), way: kind === "text" ? window.t(WAYS[kind][desc ? 1 : 0]) : window.t(WAYS[kind][desc ? 1 : 0]).toLowerCase() });  // A to Z keeps its capitals
  };
  // Saves the order and offers to take it back.
  async function apply(p, paths, said) {
    const before = p.tracks.slice();
    if (paths.every((x, i) => x === before[i])) { toast("Already in that order"); return; }
    let saved = false;
    await S.attempt(async () => { await S.api.musicChangePlaylist({ uid: p.uid }, { tracks: paths }); saved = true; }, "The playlist could not be saved");
    if (!saved) return;
    p.tracks = paths;
    S.render();
    toast(said, { actionLabel: "Undo", onAction: () => S.savePlaylist(p, before) });
  }

  // A column head pressed: sorted by it, the other way when it already runs that way.
  S.sortPlaylistBy = (p, key) => {
    const byPath = S.byPath(), now = runs(p.tracks.map((x) => byPath.get(x)).filter(Boolean), key);
    const desc = now ? now === "asc" : !!FIRST_DESC[key];
    return apply(p, arrange(p, byPath, (list) => sortBy(list, headKeys(key, desc))), sortedBy(key, desc));
  };

  // Sort… in the playlist's ⋯: a column and its way, then up to three more to break ties, or similar songs together.
  S.sortPlaylist = (p) => {
    S.closeMenu();
    const SIMILAR = "similar";
    // It opens on the order the songs run by now, when they run by one of the keys.
    const known = p.tracks.map((x) => S.byPath().get(x)).filter(Boolean);
    const now = Object.keys(KEYS).map((key) => [key, runs(known, key)]).find(([, way]) => way);
    const rows = [now ? { key: now[0], desc: now[1] === "desc" } : { key: "title", desc: false }];
    const box = h("div", { class: "snd-sort-fields" });
    const keyLabel = (key) => (key === SIMILAR ? "Similar songs together" : KEYS[key][0]);
    const used = (i) => new Set(rows.filter((_, k) => k !== i).map((r) => r.key));
    function paint() {
      const similarOn = rows[0].key === SIMILAR;
      const lines = rows.map((r, i) => {
        const keyButton = S.look.select(keyLabel(r.key), () => [
          ...(i === 0 ? [["Similar songs together", () => { rows.splice(0, rows.length, { key: SIMILAR }); paint(); }, { checked: r.key === SIMILAR, icon: "sparkles" }], null] : []),
          ...Object.keys(KEYS).filter((k) => !used(i).has(k)).map((k) => [KEYS[k][0], () => {
            r.key = k;
            r.desc = !!r.desc;
            paint();
          }, { checked: r.key === k }])]);
        keyButton.setAttribute("aria-label", i ? "Then by" : "Sort by");
        const parts = [h("span", { class: "snd-sort-label" }, i ? "Then by" : "Sort by"), keyButton];
        if (r.key !== SIMILAR) {
          const ways = WAYS[KEYS[r.key][2]];
          const wayButton = S.look.select(ways[r.desc ? 1 : 0], () => ways.map((w, k) => [w, () => { r.desc = !!k; paint(); }, { checked: !!k === !!r.desc }]));
          wayButton.setAttribute("aria-label", "Direction");
          parts.push(wayButton);
        }
        // The first row keeps the place of the others' Remove, so the pickers line up.
        parts.push(i ? S.iconButton("Remove", "x", () => { rows.splice(i, 1); paint(); }) : h("span", { class: "snd-sort-gap", "aria-hidden": "true" }));
        return h("div", { class: "snd-sort-row" }, ...parts);
      });
      const free = Object.keys(KEYS).filter((k) => !used(-1).has(k));
      const add = !similarOn && rows.length < 4 && free.length
        ? h("button", { type: "button", class: "btn ghost btn-sm snd-sort-add", onclick: () => { rows.push({ key: free[0], desc: false }); paint(); } }, icon("plus"), h("span", {}, "Add a secondary sort"))
        : null;
      const hint = similarOn ? h("p", { class: "snd-sub snd-sort-hint" }, "A few songs picked at random lead; the songs most like each follow it, so the playlist runs in clear groups. Each Apply picks new songs to lead.") : null;
      box.replaceChildren(...[...lines, add, hint].filter(Boolean));
    }
    paint();
    S.win({ title: "Sort playlist", size: "medium", body: [box],
      primary: { label: "Apply", work: async () => {
        const byPath = S.byPath();
        if (rows[0].key === SIMILAR) await apply(p, arrange(p, byPath, (list) => similar(list)), window.t("Similar songs put together"));
        else await apply(p, arrange(p, byPath, (list) => sortBy(list, rows)), sortedBy(rows[0].key, rows[0].desc));
        return true;
      } } });
  };
})();
