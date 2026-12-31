/* Pineart's screens (MIT, LICENSE.pineart beside this file), written by hand since the move to the component kit. */
"use strict";
(() => {
  // src/search.ts
  var TOKEN = /(-)?(tag|color|orientation|is):(!)?("[^"]+"|\S+)/gi;
  var HUES = {
    red: [345, 10],
    orange: [10, 45],
    gold: [45, 68],
    yellow: [45, 68],
    green: [68, 165],
    teal: [165, 200],
    blue: [200, 260],
    purple: [260, 300],
    pink: [300, 345]
  };
  var GREYS = { black: [0, 0.25], grey: [0.25, 0.75], gray: [0.25, 0.75], white: [0.75, 1.01] };
  var OPPOSITE = { untagged: "tagged", tagged: "untagged", titled: "untitled", untitled: "titled" };
  function parse(query) {
    const q = { tags: [], colors: [], orientations: [], noTags: [], noColors: [], noOrientations: [], flags: /* @__PURE__ */ new Set(), words: [] };
    const rest = query.replace(TOKEN, (_all, minus, key, bang, raw) => {
      const value = raw.replace(/^"|"$/g, "").toLowerCase();
      const no = Boolean(minus || bang);
      if (key.toLowerCase() === "tag") (no ? q.noTags : q.tags).push(value);
      else if (key.toLowerCase() === "color") (no ? q.noColors : q.colors).push(value);
      else if (key.toLowerCase() === "orientation") (no ? q.noOrientations : q.orientations).push(value);
      else if (value in OPPOSITE) q.flags.add(no ? OPPOSITE[value] : value);
      return " ";
    });
    q.words = rest.toLowerCase().split(/\s+/).filter(Boolean);
    return q;
  }
  function hsv(hex) {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
    const max = Math.max(r, g, b);
    const d = max - Math.min(r, g, b);
    let hue = 0;
    if (d) hue = max === r ? ((g - b) / d + 6) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
    return [hue * 60, max ? d / max : 0, max];
  }
  function sameColor(have, want) {
    if (!/^#[0-9a-f]{6}$/i.test(have)) return false;
    const [hue, sat, val] = hsv(have);
    const name = want.replace(/^#/, "");
    if (name in GREYS) return sat < 0.18 && val >= GREYS[name][0] && val < GREYS[name][1];
    if (name in HUES) {
      const [from, to] = HUES[name];
      return sat >= 0.18 && (from < to ? hue >= from && hue < to : hue >= from || hue < to);
    }
    const hex = name.length === 3 ? name.replace(/./g, "$&$&") : name;
    if (!/^[0-9a-f]{6}$/.test(hex)) return false;
    const [h, s, v] = hsv(`#${hex}`);
    if (s < 0.18 || sat < 0.18) return s < 0.18 && sat < 0.18 && Math.abs(v - val) <= 0.28;
    const delta = Math.abs(hue - h) % 360;
    return Math.min(delta, 360 - delta) <= 30;
  }
  // Wide (20:9 or wider) and Skyscraper (9:16 or taller) are the far ends of Landscape and Portrait, which still take them in
  // (István 2026-12-13).
  function hasShape(item2, shape) {
    const w = Number(item2.width) || 0, h = Number(item2.height) || 0;
    if (shape === "wide") return h > 0 && w * 9 >= h * 20;
    if (shape === "skyscraper") return w > 0 && h * 9 >= w * 16;
    return item2.orientation === shape;
  }
  function matches(item2, q) {
    const tags = item2.tags.map((t) => t.toLowerCase());
    const has = (wanted) => tags.some((t) => t === wanted || t.replace(/[^\p{L}\p{N}]+/gu, "-") === wanted);
    if (!q.tags.every(has) || q.noTags.some(has)) return false;
    if (q.colors.length && !q.colors.some((c) => sameColor(item2.color, c))) return false;
    if (q.noColors.some((c) => sameColor(item2.color, c))) return false;
    if (q.orientations.length && !q.orientations.some((o) => hasShape(item2, o))) return false;
    if (q.noOrientations.some((o) => hasShape(item2, o))) return false;
    if (q.flags.has("untagged") && tags.length || q.flags.has("tagged") && !tags.length) return false;
    if (q.flags.has("titled") && !item2.title || q.flags.has("untitled") && item2.title) return false;
    const words = `${item2.title} ${item2.description} ${tags.join(" ")} ${item2.place || ""} ${item2.camera || ""}`.toLowerCase().split(/[^\p{L}\p{N}]+/u);
    return q.words.every((w) => words.some((have) => have.startsWith(w)));
  }

  // src/api.ts
  var ApiError = class extends Error {
    constructor(message, status, fieldErrors = []) {
      super(message);
      this.message = message;
      this.status = status;
      this.fieldErrors = fieldErrors;
      this.name = "ApiError";
    }
  };
  var onConnectivityChange = null;
  function setConnectivityHandler(handler) {
    onConnectivityChange = handler;
  }
  // The generated client of Curo's API (static/api), with a token of its own; calls are named as there.
  var client = CurodavApi.open("pineart", { media: true });
  async function request(operation, params, body, options) {
    try {
      const answer = await client.call(operation, params, body, options);
      onConnectivityChange?.(true);
      return answer;
    } catch (error) {
      onConnectivityChange?.(error.kind !== "network" && error.kind !== "timeout");
      if (error.signedOut) window.location.reload();
      throw new ApiError(error.message, error.status ?? 0);
    }
  }
  var uids = /* @__PURE__ */ new Map();
  function id(key) {
    let hash = 2166136261;
    for (let i = 0; i < key.length; i++) hash = Math.imul(hash ^ key.charCodeAt(i), 16777619);
    const n = hash >>> 0 || 1;
    uids.set(n, key);
    return n;
  }
  function uid(n) {
    const found = uids.get(n);
    if (!found) throw new ApiError("That is no longer here.", 404);
    return found.replace(/^(tag|cat|board|link):/, "");
  }
  var tagId = (name) => id(`tag:${name.toLowerCase()}`);
  var catId = (name) => id(`cat:${name.toLowerCase()}`);
  var cache = null;
  var nsfwTags = /* @__PURE__ */ new Set();
  // Each keyword's collections (collections.py, István 2026-12-30): its own and its group's; a picture with such a keyword shows in them.
  var memberOf = /* @__PURE__ */ new Map();
  // Collections: the feed, the boards and the graph seen through one. The one picked is kept on this browser; none, or one deleted
  // since, means Feed or Boards (István 10:52: "Everything already exists, it's named Feed"), and the sidebar highlights one place
  // only. NSFW is picked in this tab only (NSFW_KEY in sessionStorage), as NSFW mode was: closing the tab leaves it.
  var COLLECTION_KEY = "pineart.collection";
  var NSFW = "nsfw";
  var PHOTOS = "pictures";
  var collectionsList = [];
  var onCollections = null;
  function currentCollection() {
    let key = "";
    try { key = localStorage.getItem(COLLECTION_KEY) || ""; } catch {}
    if (nsfwOn()) key = NSFW;
    return collectionsList.find((c) => c.uid === key && (key !== NSFW || nsfwOn())) || null;
  }
  function pickCollection(key) {
    try {
      if (key === NSFW) sessionStorage.setItem(NSFW_KEY, "1");
      else {
        sessionStorage.removeItem(NSFW_KEY);
        if (key) localStorage.setItem(COLLECTION_KEY, key); else localStorage.removeItem(COLLECTION_KEY);
      }
    } catch {}
    onCollections?.();
    // On a phone the sidebar is a drawer: picked, it closes (the list was just redrawn, so the sidebar's own click check misses it).
    document.body.classList.remove("pa-drawer-open");
    const scrim = document.querySelector("[data-pa-scrim]");
    if (scrim) scrim.hidden = true;
    // A collection is a page of its own (its boards, then its feed) on the Feed route; Feed and Boards themselves clear it.
    if (key && location.hash !== "#/boards/unorganized") location.hash = "#/boards/unorganized";
    else redraw();
  }
  // The last whole collection: asked again after a change, the server sends only the pictures new or changed since its cursor
  // (feature changes.since), merged here in the server's order, newest first.
  var kept = null;
  function merged(old, raw) {
    const gone = new Set([...raw.removed, ...raw.items.map((i) => i.uid)]);
    const items = old.items.filter((i) => !gone.has(i.uid)).concat(raw.items);
    items.sort((a, b) => a.added_at < b.added_at ? 1 : a.added_at > b.added_at ? -1 : a.uid < b.uid ? -1 : a.uid > b.uid ? 1 : 0);
    return { ...raw, items, partial: false, removed: [] };
  }
  function data() {
    if (!cache) {
      const since = kept && kept.cursor;
      cache = request("artCollection", since ? { sensitive: true, since } : { sensitive: true }).then((raw) => {
        if (raw.partial) {
          if (!kept) throw new ApiError("The collection is out of step; open Art again.", 0);
          raw = merged(kept, raw);
        }
        kept = raw;
        nsfwTags = new Set(raw.keywords.filter((k) => k.sensitive).map((k) => k.name.toLowerCase()));
        const kinds = new Map(raw.categories.map((c) => [c.name.toLowerCase(), c.collections || []]));
        memberOf = new Map(raw.keywords.map((k) => [k.name.toLowerCase(), new Set([...(k.collections || []), ...(kinds.get((k.category || "").toLowerCase()) || [])])]));
        collectionsList = raw.collections || [];
        onCollections?.();
        raw.items.forEach((i) => {
          id(i.uid);
          i.versions.forEach((v) => id(v.uid));
        });
        raw.boards.forEach((b) => id(`board:${b.uid}`));
        raw.keywords.forEach((k) => tagId(k.name));
        raw.categories.forEach((c) => catId(c.name));
        return raw;
      });
      cache.catch(() => {
        cache = null;
      });
    }
    return cache;
  }
  function forget() {
    cache = null;
  }
  async function send(operation, params, body, options) {
    try {
      return await request(operation, params, body, options);
    } finally {
      forget();
    }
  }
  // A change without the fields nobody set.
  var given = (fields) => Object.fromEntries(Object.entries(fields).filter(([, v]) => v !== void 0 && v !== null));
  var at = (value) => encodeURIComponent(value);
  var LOCAL = "pineart.settings";
  var DEFAULTS = {
    "appearance.theme": "system",
    "appearance.palette": "",
    "appearance.accent_color": "",
    "collection.page_size": 40,
    "collection.default_sort": "added_at",
    "collection.infinite_scroll": true,
    "collection.nsfw_mode": false,
    "tagGraph.charge_strength": -420,
    "tagGraph.link_distance": 110,
    "tagGraph.link_strength": 0.2,
    "tagGraph.center_strength": 0.1,
    "tagGraph.show_categories": false,
    "tagGraph.collection": "",
    "tagGraph.tree": false
  };
  // NSFW mode lives in this tab only (sessionStorage): closing the tab turns it off, and other tabs never inherit it (István 2026-12-16).
  var NSFW_KEY = "pineart.nsfw";
  function nsfwOn() {
    try {
      return sessionStorage.getItem(NSFW_KEY) === "1";
    } catch {
      return false;
    }
  }
  function local() {
    let kept = {};
    try {
      kept = JSON.parse(localStorage.getItem(LOCAL) ?? "{}");
    } catch {
    }
    return { ...DEFAULTS, ...kept, "collection.nsfw_mode": nsfwOn() };
  }
  var imageUrl = (key, version = "", size = 0) => `/api/v1/media/art/items/${at(key)}/image?size=${size}&v=${version}`;
  function category(raw, name) {
    const i = raw.categories.findIndex((c2) => c2.name.toLowerCase() === name.toLowerCase());
    if (i < 0) return null;
    const c = raw.categories[i];
    return { id: catId(c.name), name: c.name, slug: c.name, color: c.color || "#8d8d8d", position: i, links_enabled: c.links_enabled, icon: c.icon || null, collections: c.collections || [] };
  }
  function tag(raw, name) {
    const k = raw.keywords.find((x) => x.name.toLowerCase() === name.toLowerCase());
    return {
      id: tagId(k?.name ?? name),
      name: k?.name ?? name,
      slug: (k?.name ?? name).toLowerCase(),
      color: k?.color || null,
      category: k?.category ? category(raw, k.category) : null,
      link_url: k?.link_url || null,
      nsfw: Boolean(k?.sensitive),
      collections: k?.collections || [],
      icon: k?.icon || null
    };
  }
  var PAGE_SIZE = 40;
  var orientation = (w, h) => w === h ? "square" : w > h ? "landscape" : "portrait";
  function item(raw, r) {
    return {
      id: id(r.uid),
      hash: r.version,
      phash: null,
      title: r.title || null,
      description: r.description || null,
      width: r.width,
      height: r.height,
      filesize: r.filesize,
      mime_type: "image/*",
      source_url: r.source_url || null,
      taken_at: r.taken_at || null,
      camera: r.camera || null,
      place: r.place || null,
      dominant_color: r.color || null,
      orientation: orientation(r.width, r.height),
      parent_item_id: null,
      derivative_target: null,
      variant_label: null,
      version_of_id: null,
      canonical_version_id: r.shown !== r.uid ? id(r.shown) : null,
      displayed_item_id: id(r.shown),
      is_deleted: false,
      deleted_at: null,
      added_at: r.added_at,
      updated_at: r.added_at,
      tags: r.tags.map((t) => tag(raw, t)),
      urls: { thumb: imageUrl(r.uid, r.version, 480), display: imageUrl(r.uid, r.version, 1600), download: imageUrl(r.uid, r.version) }
    };
  }
  function binned(r) {
    return {
      id: id(r.uid),
      hash: r.version,
      phash: null,
      title: r.title || null,
      description: null,
      width: r.width,
      height: r.height,
      filesize: 0,
      mime_type: "image/*",
      source_url: null,
      dominant_color: r.color || null,
      orientation: orientation(r.width, r.height),
      parent_item_id: null,
      derivative_target: null,
      variant_label: null,
      version_of_id: null,
      canonical_version_id: null,
      displayed_item_id: null,
      is_deleted: true,
      deleted_at: r.deleted_at,
      added_at: r.deleted_at,
      updated_at: r.deleted_at,
      tags: [],
      urls: { thumb: imageUrl(r.uid, r.version, 480), display: imageUrl(r.uid, r.version, 1600), download: imageUrl(r.uid, r.version) }
    };
  }
  // With NSFW mode off, tags marked NSFW stay out of sight everywhere but Settings, Tags (István 2026-12-13): no tag lists,
  // suggestions (unless typed in full), board tabs, graph nodes or boards searching only for them. Pictures follow the mode
  // strictly: naming a sensitive tag in a search no longer shows its pictures with the mode off (István 2026-12-16).
  function shownTag(name) {
    return Boolean(local()["collection.nsfw_mode"]) || !nsfwTags.has(String(name).toLowerCase());
  }
  // In a collection: the picture has a keyword in it (on its own or through its group). Photos also holds the photos with camera
  // details not saved from the web; NSFW every sensitive picture (allowed() keeps only those while it is open).
  function inCollection(r, c) {
    if (c.uid === NSFW) return true;
    if (c.uid === PHOTOS && r.camera && !r.source_url) return true;
    return r.tags.some((t) => memberOf.get(t.toLowerCase())?.has(c.uid));
  }
  // `inside` null: whatever collection is open.
  function allowed(r, inside = currentCollection()) {
    if (inside && !inCollection(r, inside)) return false;
    const sensitive = r.tags.map((t) => t.toLowerCase()).filter((t) => nsfwTags.has(t));
    return local()["collection.nsfw_mode"] ? sensitive.length > 0 : sensitive.length === 0;
  }
  function find(raw, n) {
    const key = uid(n);
    const found = raw.items.find((i) => i.uid === key) ?? raw.items.find((i) => i.versions.some((v) => v.uid === key));
    if (!found) throw new ApiError("That picture is no longer here.", 404);
    return found;
  }
  function rawBoard(raw, n) {
    const key = uid(n);
    const found = raw.boards.find((b) => b.uid === key && !b.automatic);
    if (!found) throw new ApiError("That board is no longer here.", 404);
    return found;
  }
  function boardItems(raw, b) {
    const byUid = new Map(raw.items.map((i) => [i.uid, i]));
    return b.items.map((u) => byUid.get(u)).filter((i) => Boolean(i) && allowed(i));
  }
  function board(raw, b) {
    const shown = boardItems(raw, b);
    const cover = shown.find((i) => i.uid === b.cover) ?? (b.cover && !raw.items.some((i) => i.uid === b.cover) ? null : shown[0]);
    return {
      id: id(`board:${b.uid}`),
      name: b.name,
      slug: b.name.toLowerCase(),
      description: b.description || null,
      cover_item_id: b.cover ? id(b.cover) : null,
      cover_url: cover ? imageUrl(cover.uid, cover.version, 480) : cover === null ? imageUrl(b.cover, "", 480) : null,
      is_dynamic: !b.by_hand,
      created_at: "",
      position: raw.boards.indexOf(b),
      item_count: shown.length,
      query_tags: b.query.map((t) => tag(raw, t)),
      match_mode: b.match_mode,
      subboard_tags: b.sub_tags.map((t) => tag(raw, t))
    };
  }
  function link(raw, l) {
    return {
      id: id(`link:${l.uid}`),
      title: l.title,
      url: l.url,
      description: l.description || null,
      group_name: l.group_name || null,
      icon: l.icon || null,
      position: raw.links.indexOf(l),
      cover_item_id: l.cover ? id(l.cover) : null,
      cover_url: l.cover ? imageUrl(l.cover, "", 480) : null
    };
  }
  var seed = 1;
  function ordered(list, sort) {
    const out = list.slice();
    if (sort === "random") {
      const rank = (i) => Math.imul(id(i.uid) ^ seed, 2654435761) >>> 0;
      return out.sort((a, b) => rank(a) - rank(b));
    }
    if (sort === "dimensions") return out.sort((a, b) => b.width * b.height - a.width * a.height);
    if (sort === "filesize") return out.sort((a, b) => b.filesize - a.filesize);
    if (sort === "title") return out.sort((a, b) => a.title.localeCompare(b.title));
    return out.sort((a, b) => b.added_at.localeCompare(a.added_at));
  }
  function page(items, cursor, limit) {
    const from = Number(cursor ?? 0);
    return { items: items.slice(from, from + limit), next_cursor: from + limit < items.length ? String(from + limit) : null, total: items.length };
  }
  async function itemById(n) {
    const raw = await data();
    const key = uid(n);
    const owner = find(raw, n);
    if (owner.uid === key) return item(raw, owner);
    return versionItem(raw, owner, owner.versions.find((v) => v.uid === key));
  }
  function versionItem(raw, owner, v) {
    return {
      ...item(raw, owner),
      id: id(v.uid),
      width: v.width,
      height: v.height,
      filesize: v.filesize,
      variant_label: v.label || null,
      version_of_id: v.uid === owner.uid ? null : id(owner.uid),
      orientation: orientation(v.width, v.height),
      // `shown` follows the chosen version; the original's own file is asked for by version so each keeps its own picture.
      urls: { thumb: `${imageUrl(v.uid, v.version)}&own=true`, display: `${imageUrl(v.uid, v.version)}&own=true`, download: `${imageUrl(v.uid, v.version)}&own=true` }
    };
  }
  async function versions(n) {
    const raw = await data();
    const owner = find(raw, n);
    const list = owner.versions.length ? owner.versions : [{ uid: owner.uid, width: owner.width, height: owner.height, filesize: owner.filesize, label: "", version: owner.version }];
    return { artwork_id: id(owner.uid), canonical_id: id(owner.shown), versions: list.map((v) => versionItem(raw, owner, v)) };
  }
  var api = {
    health: async () => {
      const response = await fetch("/pineart/health", { credentials: "same-origin", cache: "no-store" }).catch(() => null);
      onConnectivityChange?.(Boolean(response));
      if (!response?.ok) throw new ApiError("Could not reach the server. Check your connection.", 0);
      return await response.json();
    },
    // ---------------------------------------------------------------- pictures
    async listItems(params = {}) {
      const raw = await data();
      const sort = params.random ? "random" : params.sort ?? local()["collection.default_sort"];
      if (sort === "random" && !params.cursor) seed = Math.random() * 4294967295 >>> 0;
      const query = parse(params.q ?? "");
      let list;
      let handOrder = false;
      if (params.board !== void 0) {
        const b = rawBoard(raw, params.board);
        list = boardItems(raw, b);
        handOrder = b.by_hand && sort === "added_at";
        const subs = (params.subboard_tag ?? []).map((n) => uid(n));
        list = list.filter((i) => subs.every((s) => i.tags.some((t) => t.toLowerCase() === s)));
      } else {
        list = raw.items.filter((i) => allowed(i));
        // Settings > Feed shows only: the Feed (not a collection, not Boards) keeps pictures with any of those tags.
        const only = (local()["feed.only"] || []).map((t) => String(t).toLowerCase());
        if (params.feed && only.length && !currentCollection()) list = list.filter((i) => i.tags.some((t) => only.includes(t.toLowerCase())));
      }
      list = list.filter((i) => matches({ ...i, orientation: orientation(i.width, i.height) }, query));
      if (!handOrder) list = ordered(list, sort);
      return page(list.map((i) => item(raw, i)), params.cursor, params.limit ?? PAGE_SIZE);
    },
    getItem: itemById,
    // The hand-made boards a picture is on (its picture window shows them as chips).
    async boardsOf(n) {
      const raw = await data();
      const key = find(raw, n).uid;
      return raw.boards.filter((b) => !b.automatic && b.items.includes(key)).map((b) => ({ id: id(`board:${b.uid}`), name: b.name }));
    },
    async untagged(cursor) {
      const raw = await data();
      return page(raw.items.filter((i) => !i.tags.length && allowed(i)).map((i) => item(raw, i)), cursor, PAGE_SIZE);
    },
    async onThisDay() {
      const raw = await data();
      const today = (/* @__PURE__ */ new Date()).toISOString().slice(0, 10);
      const years = /* @__PURE__ */ new Map();
      for (const i of raw.items.filter((x) => x.added_at.slice(5, 10) === today.slice(5) && x.added_at.slice(0, 4) !== today.slice(0, 4) && allowed(x))) {
        const year = Number(i.added_at.slice(0, 4));
        years.set(year, [...years.get(year) ?? [], item(raw, i)]);
      }
      return [...years].sort((a, b) => b[0] - a[0]).map(([year, items]) => ({ year, items }));
    },
    async recommendations(n) {
      const raw = await data();
      const me = find(raw, n);
      const channel = (c, i) => parseInt(c.slice(i, i + 2), 16) || 0;
      // Both ways (István, 2026-12-27): by the tags they share, then the nearer colour; when this picture lists another, that
      // one lists this one back (ui/related.js). One relation per collection and sensitive mode, as allowed() reads them.
      const apart = (x, y) => [1, 3, 5].reduce((sum, i) => sum + (channel(x || "", i) - channel(y || "", i)) ** 2, 0);
      const view = JSON.stringify([(currentCollection() || {}).uid || "", !!local()["collection.nsfw_mode"]]);
      const related = window.ccRelated.cached(raw.items, "like:" + view, { key: (i) => i.uid,
        features: (i) => (allowed(i) ? [...new Set(i.tags.map((x) => x.toLowerCase()))].map((x) => [x, 1]) : []),
        extra: (x, y) => 0.5 * (1 - apart(x.color, y.color) / 195075) });
      return related.of(me, 12).map(([i]) => item(raw, i));
    },
    async upload(file, extra = {}) {
      const made = await send("artSave", void 0, { file, title: extra.title, tags: extra.tags });
      return { item: await itemById(id(made.uid)), created: made.new, near_duplicate_ids: [] };
    },
    /** Keeps one picture; answers whether it is new (one already kept gains the tags and the board). */
    /** Keeps one picture; answers { new, similar }: `similar` is how many kept pictures look like it (a burst, a copy saved again). */
    async addPicture(file, { tags, boardId }, options) {
      const board = boardId !== void 0 ? uid(boardId) : void 0;
      const made = await send("artSave", void 0, { file, title: file.name.replace(/\.[^.]+$/, ""), tags, board }, options);
      return { new: made.new, similar: (made.similar || []).length };
    },
    async patchItem(n, body) {
      const clean = Object.fromEntries(Object.entries(body).map(([k, v]) => [k, v ?? ""]));
      await send("artChangeItem", { uid: uid(n) }, clean);
      return itemById(n);
    },
    async bulk(body) {
      const list = body.item_ids.map(uid);
      const boardUid = body.board_id !== void 0 ? uid(body.board_id) : "";
      if (body.action === "restore") for (const u of list) await send("artRestoreItem", { uid: u });
      else if (body.action === "remove_from_board") await send("artBoardItems", { uid: boardUid }, { remove: list });
      else {
        await send("artBulk", void 0, {
          uids: list,
          add: body.action === "tag" ? body.tags : [],
          remove: body.action === "untag" ? body.tags : [],
          board: body.action === "add_to_board" ? boardUid : "",
          delete: body.action === "delete"
        });
      }
      return { affected: list.length };
    },
    // ---------------------------------------------------------------- versions and crops
    listVersions: versions,
    async addVersion(n, file, makeCanonical = false) {
      const owner = find(await data(), n).uid;
      const made = await send("artAddVersion", { uid: owner }, { file });
      if (makeCanonical) await send("artShowVersion", { uid: owner }, { version: made.uid });
      return versions(id(owner));
    },
    async setCanonical(n, versionId) {
      const owner = find(await data(), n).uid;
      await send("artShowVersion", { uid: owner }, { version: uid(versionId) });
      return versions(id(owner));
    },
    async detachVersion(n) {
      const owner = find(await data(), n).uid;
      const version = uid(n);
      await send("artDetachVersion", { uid: owner, version });
      return itemById(id(version));
    },
    async deleteItem(n) {
      const before = await itemById(n);
      await send("artDeleteItem", { uid: uid(n) });
      return { ...before, is_deleted: true };
    },
    async restoreItem(n) {
      await send("artRestoreItem", { uid: uid(n) });
      return itemById(n);
    },
    async crop(n, body) {
      const raw = await data();
      const owner = find(raw, n);
      const shown = owner.versions.find((v) => v.uid === owner.shown) ?? owner;
      const box = [body.x / shown.width, body.y / shown.height, (body.x + body.w) / shown.width, (body.y + body.h) / shown.height].map((v) => Math.min(1, Math.max(0, v)));
      const made = await send("artCrop", { uid: owner.uid }, {
        box,
        target: body.target ?? "version",
        board: body.board_id !== void 0 ? uid(body.board_id) : "",
        width: body.output_width ?? 0,
        show: Boolean(body.make_canonical)
      });
      id(made.uid);
      return itemById(id(body.target ? owner.uid : made.uid));
    },
    // ---------------------------------------------------------------- the bin
    async trash(cursor) {
      const raw = await data();
      return page(raw.trash.map(binned), cursor, 60);
    },
    async purge(_force = false) {
      const raw = await data();
      for (const t of raw.trash) await send("artDeleteItem", { uid: t.uid, forever: true });
      return { purged: raw.trash.length };
    },
    async purgeItem(n) {
      await send("artDeleteItem", { uid: uid(n), forever: true });
    },
    // ---------------------------------------------------------------- boards
    async listCollections() {
      return (await data()).collections || [];
    },
    // How many pictures each collection shows (NSFW: the sensitive ones; the others leave those out).
    async collectionCounts() {
      const raw = await data();
      const sensitive = (i) => i.tags.some((t) => nsfwTags.has(t.toLowerCase()));
      return new Map(collectionsList.map((c) => [c.uid, raw.items.filter((i) => inCollection(i, c) && (c.uid === NSFW) === sensitive(i)).length]));
    },
    async saveCollection(key, body) {
      return key ? send("artChangeCollection", { uid: key }, body) : send("artAddCollection", void 0, body);
    },
    async deleteCollection(key) {
      await send("artDeleteCollection", { uid: key });
    },
    async listBoards() {
      const raw = await data();
      const inside = currentCollection();
      return raw.boards.filter((b) => !b.automatic && (!b.query.length || b.query.some(shownTag)) && (!inside || !b.items.length || boardItems(raw, b).length))
        .map((b) => board(raw, b));
    },
    async getBoard(n) {
      const raw = await data();
      return board(raw, rawBoard(raw, n));
    },
    async createBoard(body) {
      const made = await send("artAddBoard", void 0, {
        name: body.name,
        description: body.description ?? "",
        dynamic: Boolean(body.is_dynamic),
        query: (body.query_tags ?? []).map((q) => uid(q.tag_id)),
        match_mode: body.query_tags?.[0]?.match_mode ?? "any"
      });
      return api.getBoard(id(`board:${made.uid}`));
    },
    async patchBoard(n, body) {
      const raw = await data();
      const change = {};
      if (body.name !== void 0) change.name = body.name;
      if (body.description !== void 0) change.description = body.description ?? "";
      if (body.cover_item_id !== void 0) change.cover = uid(body.cover_item_id);
      if (body.query_tags) {
        change.query = body.query_tags.map((q) => tag(raw, uid(q.tag_id)).name);
        change.match_mode = body.query_tags[0]?.match_mode ?? "any";
      }
      await send("artChangeBoard", { uid: rawBoard(raw, n).uid }, change);
      return api.getBoard(n);
    },
    async deleteBoard(n) {
      await send("artDeleteBoard", { uid: uid(n) });
    },
    async setBoardItems(n, itemIds) {
      await send("artBoardItems", { uid: uid(n) }, { order: itemIds.map(uid) });
      return api.getBoard(n);
    },
    async setSubboardTag(boardId, tag_, isActive) {
      const raw = await data();
      const b = rawBoard(raw, boardId);
      const name = tag(raw, uid(tag_)).name;
      const others = b.sub_tags.filter((t) => t.toLowerCase() !== name.toLowerCase());
      await send("artChangeBoard", { uid: b.uid }, { sub_tags: isActive ? [...others, name] : others });
      return api.getBoard(boardId);
    },
    async boardTags(n) {
      const raw = await data();
      const names = new Set(boardItems(raw, rawBoard(raw, n)).flatMap((i) => i.tags).filter(shownTag));
      return [...names].sort((a, b) => a.localeCompare(b)).map((t) => tag(raw, t));
    },
    async boardCitation(n) {
      const raw = await data();
      const entries = boardItems(raw, rawBoard(raw, n)).map((i) => ({ item_id: id(i.uid), title: i.title || null, artist: null, creation_date: i.added_at.slice(0, 10), source: i.source_url || null }));
      return { entries, text: "" };
    },
    // ---------------------------------------------------------------- tags
    // `all`: the sensitive keywords too, for the Settings windows that put keywords in collections.
    async listTags(all = false) {
      const raw = await data();
      return raw.keywords.filter((k) => all || shownTag(k.name)).map((k) => tag(raw, k.name));
    },
    async suggestTags(q, limit = 12) {
      const raw = await data();
      const count = usage(raw);
      const wanted = q.trim().toLowerCase();
      return raw.keywords.filter((k) => k.name.toLowerCase().includes(wanted) && (shownTag(k.name) || k.name.toLowerCase() === wanted)).map((k) => ({ ...tag(raw, k.name), usage_count: count.get(k.name.toLowerCase()) ?? 0 })).sort((a, b) => Number(b.name.toLowerCase().startsWith(wanted)) - Number(a.name.toLowerCase().startsWith(wanted)) || b.usage_count - a.usage_count).slice(0, limit);
    },
    async createTag(name, color, categoryId, linkUrl) {
      const raw = await data();
      await send("artSaveKeyword", { name }, given({ color, category: categoryId ? category(raw, uid(categoryId))?.name : void 0, link_url: linkUrl }));
      return tag(await data(), name);
    },
    async patchTag(n, body) {
      const raw = await data();
      const name = tag(raw, uid(n)).name;
      const change = {};
      if (body.name !== void 0) change.name = body.name;
      if (body.color !== void 0) change.color = body.color;
      if (body.clear_category) change.category = "";
      else if (body.category_id !== void 0) change.category = category(raw, uid(body.category_id))?.name ?? "";
      if (body.link_url !== void 0) change.link_url = body.link_url;
      if (body.nsfw !== void 0) change.sensitive = body.nsfw;
      if (body.collections !== void 0) change.collections = body.collections;
      if (body.icon !== void 0) change.icon = body.icon ?? "";
      await send("artSaveKeyword", { name }, given(change));
      return tag(await data(), body.name ?? name);
    },
    async deleteTag(n) {
      await send("artDeleteKeyword", { name: tag(await data(), uid(n)).name });
    },
    // The keyword graph: every picture (`all`, Settings, whatever the NSFW mode), or only one collection's (`collectionKey`, the
    // switch above the graph in Settings), or what the open collection and the mode allow. Keywords on no picture of a collection
    // stay out of its view.
    async tagGraph(all = false, collectionKey = "") {
      const raw = await data();
      const count = usage(raw);
      const only = collectionKey ? collectionsList.find((c) => c.uid === collectionKey) : null;
      const pictures = raw.items.filter((x) => only ? inCollection(x, only) && (only.uid === NSFW) === x.tags.some((t) => nsfwTags.has(t.toLowerCase())) : all || allowed(x, null));
      const used = new Set(pictures.flatMap((i) => i.tags.map((t) => t.toLowerCase())));
      const nodes = raw.keywords.filter((k) => only ? used.has(k.name.toLowerCase()) : all || shownTag(k.name)).map((k) => ({ ...tag(raw, k.name), usage_count: count.get(k.name.toLowerCase()) ?? 0 }));
      const weights = /* @__PURE__ */ new Map();
      for (const i of pictures) {
        const ids = i.tags.map(tagId).sort((a, b) => a - b);
        if (!all && !only && i.tags.some((t) => !shownTag(t))) continue;
        for (let a = 0; a < ids.length; a++) for (let b = a + 1; b < ids.length; b++) weights.set(`${ids[a]} ${ids[b]}`, (weights.get(`${ids[a]} ${ids[b]}`) ?? 0) + 1);
      }
      let edges = [...weights].map(([key, weight]) => {
        const [source, target] = key.split(" ").map(Number);
        return { source, target, weight };
      });
      if (store.settings?.["tagGraph.tree"]) edges = treeEdges(nodes, edges);
      return { nodes, edges };
    },
    async unusedTags() {
      const raw = await data();
      const count = usage(raw);
      return raw.keywords.filter((k) => !count.get(k.name.toLowerCase())).map((k) => tag(raw, k.name));
    },
    async mergeTag(n, intoTagId) {
      const raw = await data();
      const from = tag(raw, uid(n)).name;
      const moved = usage(raw).get(from.toLowerCase()) ?? 0;
      await send("artMergeKeyword", { name: from }, { into: tag(raw, uid(intoTagId)).name });
      return { merged_tag_id: n, into_tag_id: intoTagId, items_reassigned: moved };
    },
    async linkTag(n, tagName) {
      const raw = await data();
      const from = tag(raw, uid(n)).name.toLowerCase();
      const list = raw.items.filter((i) => i.tags.some((t) => t.toLowerCase() === from)).map((i) => i.uid);
      if (list.length) await send("artBulk", void 0, { uids: list, add: [tagName] });
      const linked = tag(await data(), tagName);
      return { tag_id: n, linked_tag_id: linked.id, linked_tag: linked, items_tagged: list.length };
    },
    async clearTagColors() {
      const raw = await data();
      const coloured = raw.keywords.filter((k) => k.color);
      for (const k of coloured) await send("artSaveKeyword", { name: k.name }, { color: "" });
      return { cleared: coloured.length };
    },
    // ---------------------------------------------------------------- groups (art_categories)
    async listTagCategories() {
      const raw = await data();
      return raw.categories.map((c) => category(raw, c.name));
    },
    async createTagCategory(name, color, linksEnabled = false, icon2, collections = []) {
      await send("artSaveCategory", { name }, given({ color, links_enabled: linksEnabled, icon: icon2 ?? "", collections }));
      return category(await data(), name);
    },
    async patchTagCategory(n, body) {
      const name = category(await data(), uid(n)).name;
      await send("artSaveCategory", { name }, given({ ...body, ...body.icon === null ? { icon: "" } : {} }));
      return category(await data(), body.name ?? name);
    },
    async deleteTagCategory(n) {
      await send("artDeleteCategory", { name: category(await data(), uid(n)).name });
    },
    // ---------------------------------------------------------------- links
    async listLinks() {
      const raw = await data();
      return raw.links.map((l) => {
        id(`link:${l.uid}`);
        return link(raw, l);
      }).filter((l) => local()["collection.nsfw_mode"] === /nsfw/i.test(l.group_name ?? ""));
    },
    async createLink(body) {
      const made = await send("artAddLink", void 0, { ...body, icon: body.icon ?? "", group_name: body.group_name ?? "" });
      const raw = await data();
      return link(raw, raw.links.find((l) => l.uid === made.uid));
    },
    async patchLink(n, body) {
      const key = uid(n);
      await send("artChangeLink", { uid: key }, Object.fromEntries(Object.entries(body).map(([k, v]) => [k, v ?? ""])));
      const raw = await data();
      return link(raw, raw.links.find((l) => l.uid === key));
    },
    async deleteLink(n) {
      await send("artDeleteLink", { uid: uid(n) });
    },
    async setLinkCover(n, file) {
      const key = uid(n);
      await send("artLinkCover", { uid: key }, { file });
      const raw = await data();
      return link(raw, raw.links.find((l) => l.uid === key));
    },
    // ---------------------------------------------------------------- settings: the profile is Curodav's, the rest is this browser's
    async getSettings() {
      const raw = await data();
      const p = raw.profile;
      const picture = (key) => key ? imageUrl(key, "", 1600) : null;
      return {
        ...local(),
        "profile.display_name": p.display_name || "",
        "profile.description": p.description || "",
        "profile.avatar_item_id": p.avatar ? id(p.avatar) : null,
        "profile.banner_item_id": p.banner ? id(p.banner) : null,
        "profile.avatar_url": picture(p.avatar),
        "profile.banner_url": picture(p.banner)
      };
    },
    async putSettings(values) {
      const profile = {};
      const mine = { ...local() };
      delete mine["collection.nsfw_mode"];
      for (const [key, value] of Object.entries(values)) {
        if (key === "collection.nsfw_mode") {
          try {
            if (value) sessionStorage.setItem(NSFW_KEY, "1");
            else sessionStorage.removeItem(NSFW_KEY);
          } catch {
          }
        } else if (key === "profile.display_name") profile.display_name = value;
        else if (key === "profile.description") profile.description = value ?? "";
        else mine[key] = value;
      }
      localStorage.setItem(LOCAL, JSON.stringify(mine));
      if (Object.keys(profile).length) await send("artProfile", void 0, profile);
      return api.getSettings();
    },
    async nearDuplicates() {
      const found = await request("artNearDuplicates");
      const raw = await data();
      const by = new Map(raw.items.map((i) => [i.uid, i]));
      return found.pairs.filter(([a, b]) => by.has(a) && by.has(b)).map(([a, b]) => ({ a: item(raw, by.get(a)), b: item(raw, by.get(b)), distance: 0 }));
    }
  };
  // The graph as a tree (Settings, General, István 2026-12-31), the phone's rule (Logic.tree): a keyword keeps one line, to the
  // keyword on more pictures than itself that it shares most pictures with; on a tie the one closest to it in number. So Anime,
  // Haikyuu and Tōru Oikawa on one picture give Anime > Haikyuu > Tōru Oikawa, not a line from Anime to every character.
  function treeEdges(nodes, edges) {
    const uses = new Map(nodes.map((n) => [n.id, n.usage_count]));
    const broader = (a, b) => uses.get(a) > uses.get(b) || uses.get(a) === uses.get(b) && a < b;
    const best = new Map();
    for (const e of edges) {
      const [up, down] = broader(e.source, e.target) ? [e.source, e.target] : [e.target, e.source];
      const had = best.get(down);
      if (!had || e.weight > had.weight || e.weight === had.weight && uses.get(up) < uses.get(had.up)) best.set(down, { up, weight: e.weight, edge: e });
    }
    return [...best.values()].map((b) => b.edge);
  }
  function usage(raw) {
    const count = /* @__PURE__ */ new Map();
    for (const i of raw.items) for (const t of i.tags) count.set(t.toLowerCase(), (count.get(t.toLowerCase()) ?? 0) + 1);
    return count;
  }

  // src/icons.ts
  var SPRITE_ID = {
    search: "search",
    rss: "rss",
    home: "home",
    compass: "compass",
    settings: "settings",
    boards: "layout-dashboard",
    calendar: "calendar",
    shuffle: "shuffle",
    download: "download",
    upload: "upload",
    crop: "crop",
    addBoard: "square-plus",
    chevronLeft: "chevron-left",
    chevronRight: "chevron-right",
    more: "ellipsis",
    trash: "trash-2",
    restore: "rotate-ccw",
    close: "x",
    plus: "plus",
    sliders: "sliders",
    drag: "grip-vertical",
    globe: "globe",
    image: "image",
    palette: "palette",
    star: "star",
    bookmark: "bookmark",
    extlink: "external-link",
    link: "link",
    folder: "folder",
    heart: "heart",
    layers: "layers",
    camera: "camera",
    kebab: "ellipsis-vertical",
    edit: "pencil",
    tag: "tag",
    focus: "crosshair",
    merge: "merge",
    quote: "quote",
    wrench: "wrench",
    refresh: "refresh-cw",
    scan: "scan"
  };
  var DECORATIVE_ICON_KEYS = [
    "globe",
    "image",
    "palette",
    "star",
    "bookmark",
    "extlink",
    "folder",
    "heart",
    "layers",
    "camera",
    "tag"
  ];
  function icon(name, small = false) {
    const id2 = SPRITE_ID[name] ?? SPRITE_ID.globe;
    return `<span class="micon${small ? " small" : ""}"><svg viewBox="0 0 24 24" aria-hidden="true"><use href="#icon-${id2}"></use></svg></span>`;
  }

  // src/palette.ts
  var TAG_PALETTE = [
    "#6e6e73",
    // gray
    "#c2760f",
    // orange
    "#2a8a52",
    // green
    "#0071e3",
    // blue
    "#d44c47",
    // red
    "#8a5cb0",
    // purple
    "#a98600",
    // yellow
    "#976d57",
    // brown
    "#c14c8a",
    // pink
    "#6b8f00",
    // lime
    "#059c8f",
    // mint
    "#1a94a8",
    // teal
    "#0e93c4",
    // cyan
    "#4b49c8",
    // indigo
    "#c01f8f",
    // magenta
    "#475569"
    // slate
  ];

  // src/ui.ts
  function el(tag2, attrs = {}, html) {
    const node = document.createElement(tag2);
    for (const [key, value] of Object.entries(attrs)) {
      if (key === "class") node.className = value;
      else if (key === "style") node.style.cssText = value;
      else node.setAttribute(key, value);
    }
    if (html !== void 0) node.innerHTML = html;
    return node;
  }
  function qs(selector, root = document) {
    const found = root.querySelector(selector);
    if (!found) throw new Error(`Missing element: ${selector}`);
    return found;
  }
  // An empty list says what it is in a title, and what to do about it below, like every app.
  function emptyStateMessage(title, text, icon2 = "image") {
    return cd("empty", { title, text, icon: icon2 });
  }
  // Curodav's switch: checked, value and change like a checkbox.
  function toggleSwitch(checked, onChange2, ariaLabel) {
    const box = cd("switch", { label: ariaLabel, checked });
    if (onChange2) box.addEventListener("change", () => onChange2(box.checked));
    return { element: box, input: box };
  }
  function isTypingTarget(event) {
    const isField = (node) => {
      if (!node) return false;
      const tag2 = node.tagName;
      return tag2 === "INPUT" || tag2 === "TEXTAREA" || tag2 === "SELECT" || node.isContentEditable === true;
    };
    return isField(event.target) || isField(document.activeElement);
  }
  function installPasteTrimming() {
    document.addEventListener("paste", (event) => {
      const target = event.target;
      if (!target) return;
      const isField = target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable;
      if (!isField) return;
      const raw = event.clipboardData?.getData("text/plain");
      if (raw === void 0) return;
      const trimmed = raw.trim();
      if (trimmed === raw) return;
      event.preventDefault();
      if (!document.execCommand("insertText", false, trimmed)) {
        const field = target;
        const start = field.selectionStart ?? field.value.length;
        const end = field.selectionEnd ?? start;
        field.value = field.value.slice(0, start) + trimmed + field.value.slice(end);
        const caret = start + trimmed.length;
        field.setSelectionRange(caret, caret);
        field.dispatchEvent(new Event("input", { bubbles: true }));
      }
    });
  }
  function toast(message, kind = "info", action) {
    cd.toast(message, {
      variant: kind === "error" ? "error" : "default",
      duration: kind === "error" || action ? 6e3 : 3e3,
      ...action ? { actionLabel: action.label, onAction: action.onClick } : {}
    });
  }
  var connectivityBanner = null;
  function setConnectivityBannerVisible(visible) {
    if (!connectivityBanner) {
      connectivityBanner = el("div", { class: "connectivity-banner", role: "status" });
      connectivityBanner.textContent = "Can't reach the server \u2014 checking your connection\u2026";
      document.body.append(connectivityBanner);
    }
    connectivityBanner.classList.toggle("visible", visible);
  }
  function renderErrorView(root, options) {
    const view = el("section", { class: "error-view" });
    view.innerHTML = icon("focus");
    const heading = el("h2");
    heading.textContent = options.title;
    const message = el("p");
    message.textContent = options.message;
    view.append(heading, message);
    if (options.action) {
      const button = el("button", { class: "btn primary" });
      button.textContent = options.action.label;
      button.addEventListener("click", options.action.onClick);
      view.append(button);
    }
    root.replaceChildren(view);
  }
  function guard(fn) {
    return (...args) => {
      fn(...args).catch((error) => {
        toast(error instanceof Error ? error.message : String(error), "error");
      });
    };
  }
  function clearFieldErrors(container) {
    container.querySelectorAll(".has-error").forEach((node) => node.classList.remove("has-error"));
    container.querySelectorAll(".field-error").forEach((node) => node.remove());
  }
  function applyFieldErrors(container, error) {
    clearFieldErrors(container);
    const unmatched = [];
    let firstInvalid = null;
    for (const d of error.fieldErrors) {
      const fieldName = d.loc.length ? String(d.loc[d.loc.length - 1]) : null;
      const input = fieldName ? container.querySelector(`[name="${CSS.escape(fieldName)}"]`) : null;
      if (!input) {
        unmatched.push(fieldName ? `${fieldName}: ${d.msg}` : d.msg);
        continue;
      }
      input.classList.add("has-error");
      const hint = el("span", { class: "field-error" });
      hint.textContent = d.msg;
      input.insertAdjacentElement("afterend", hint);
      if (!firstInvalid) firstInvalid = input;
    }
    firstInvalid?.focus();
    return unmatched;
  }
  function guardForm(container, fn) {
    return () => {
      fn().catch((error) => {
        if (error instanceof ApiError && error.fieldErrors.length) {
          const unmatched = applyFieldErrors(container, error);
          if (unmatched.length) toast(unmatched.join("; "), "error");
          return;
        }
        toast(error instanceof Error ? error.message : String(error), "error");
      });
    };
  }
  function serialize() {
    let chain = Promise.resolve();
    return (fn) => {
      const run = chain.then(fn, fn);
      chain = run.then(
        () => void 0,
        () => void 0
      );
      return run;
    };
  }
  function openModal(options) {
    // A New window's Cancel asks before it throws away what was typed; made, it closes with close().
    const held = () => JSON.stringify([...opened.body.querySelectorAll("input:not([type=search]), textarea")].map((x) => x.type === "checkbox" || x.type === "radio" ? x.checked : x.value));
    let empty = "";
    if (options.kind === "new") setTimeout(() => { empty = held(); }, 0);
    const opened = cd.window({
      title: options.title,
      header: options.customHeader,
      bodyClass: options.className ?? "simple-modal-body",
      maxWidth: options.maxWidth,
      bare: options.bare,
      kind: options.kind,
      size: options.size,
      menu: options.menu,
      canClose: options.kind === "new" ? () => held() === empty || confirmDialog(window.t("Discard your changes?"), window.t("Discard")) : void 0,
      onClose: options.onClose
    });
    return {
      backdrop: opened.overlay,
      dialog: opened.dialog,
      header: opened.header ?? void 0,
      body: opened.body ?? el("div"),
      footer: opened.footer ?? el("div"),
      close: () => opened.close(true),
      leave: () => opened.close()
    };
  }
  function appendModalActions(modal, primary, secondary) {
    const cancel = el("button", { class: "btn ghost", type: "button" });
    cancel.textContent = window.t("Cancel");
    cancel.addEventListener("click", () => modal.leave());
    modal.footer.append(cancel, el("div", { class: "spacer" }));
    if (secondary) modal.footer.append(secondary);
    modal.footer.append(primary);
    return cancel;
  }
  // Edits something that exists: Done alone saves it, at the right. A new thing keeps Cancel and Create.
  function appendDone(modal, done) {
    done.classList.add("modal-done");
    modal.footer.append(el("div", { class: "spacer" }), done);
  }
  const createButton = (label) => cd.h("button", { type: "button", class: "btn primary" }, cd.icon("plus"), " ", window.t(label));
  const deleteEntry = (onSelect) => [{ label: window.t("Delete"), icon: "trash", danger: true, onSelect }];
  function confirmDialog(message, confirmLabel = "Confirm") {
    return cd.confirm(message, { confirmLabel });
  }
  function formatBytes(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }
  function formatDate(iso) {
    return window.cd.dates.fmtShort(iso, true); // the hub's dates, in the window's language
  }
  function hexToRgb(hex) {
    const clean = hex.replace("#", "");
    const full = clean.length === 3 ? clean.split("").map((c) => c + c).join("") : clean.padEnd(6, "0").slice(0, 6);
    const num = parseInt(full, 16);
    return [num >> 16 & 255, num >> 8 & 255, num & 255];
  }
  function srgbToLinear(channel) {
    const c = channel / 255;
    return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  }
  function readableTextColor(hex) {
    let clean = hex.trim();
    if (!/^#?[0-9a-f]{3}([0-9a-f]{3})?$/i.test(clean)) return "#fff";
    if (!clean.startsWith("#")) clean = `#${clean}`;
    const [r, g, b] = hexToRgb(clean);
    const linR = srgbToLinear(r);
    const linG = srgbToLinear(g);
    const linB = srgbToLinear(b);
    const luminance = 0.2126 * linR + 0.7152 * linG + 0.0722 * linB;
    const contrastWithWhite = 1.05 / (luminance + 0.05);
    const contrastWithBlack = (luminance + 0.05) / 0.05;
    return contrastWithWhite >= contrastWithBlack ? "#fff" : "#1a1a1a";
  }
  function tagColor(tag2) {
    return tag2.color || tag2.category?.color || TAG_PALETTE[tag2.id % TAG_PALETTE.length];
  }
  function tagIconKey(tag2) {
    return tag2?.icon || tag2?.category?.icon || null;
  }
  function appendTagLabel(container, tag2) {
    const key = tagIconKey(tag2);
    if (key) container.insertAdjacentHTML("beforeend", icon(key, true));
    container.append(document.createTextNode(tag2.name));
  }

  // src/components/actionMenu.ts
  function closeActionMenu() {
    cd.menu.close();
  }
  function menuEntries(options) {
    const entries = [];
    (options.sections ?? []).forEach((section, index) => {
      if (index > 0) entries.push(null);
      section.items.forEach((item2) => {
        if (item2.dividerBefore) entries.push(null);
        entries.push({
          label: item2.label,
          icon: item2.icon,
          danger: item2.danger,
          href: item2.href,
          checked: item2.selected ? true : void 0,
          onSelect: () => options.onAction?.(item2.action)
        });
      });
    });
    return entries;
  }
  function openActionMenu(options) {
    cd.menu.close();
    cd.menu(options.trigger, menuEntries(options), {
      render: options.renderContent,
      align: options.align,
      matchWidth: options.matchTriggerWidth,
      label: options.ariaLabel,
      onClose: options.onClose
    });
  }
  function toggleActionMenu(options) {
    if (cd.menu.isOpenFor(options.trigger)) cd.menu.close();
    else openActionMenu(options);
  }
  function isActionMenuOpenFor(trigger) {
    return cd.menu.isOpenFor(trigger);
  }

  // src/components/select.ts
  function createSelect(initialOptions, current2, onChange2, opts = {}) {
    let options = [...initialOptions];
    const trigger = el("button", { type: "button", class: "custom-select" });
    trigger.setAttribute("aria-haspopup", "true");
    trigger.setAttribute("aria-expanded", "false");
    if (opts.ariaLabel) trigger.setAttribute("aria-label", opts.ariaLabel);
    if (opts.name) trigger.setAttribute("name", opts.name);
    const labelSpan = el("span", { class: "custom-select-label" });
    const chevron = el("span", { class: "custom-select-chevron" });
    chevron.setAttribute("aria-hidden", "true");
    trigger.append(labelSpan, chevron);
    let value = current2;
    const setLabel = () => {
      labelSpan.textContent = options.find((option) => option.value === value)?.label ?? value;
    };
    setLabel();
    trigger.addEventListener("click", (event) => {
      event.stopPropagation();
      if (isActionMenuOpenFor(trigger)) {
        closeActionMenu();
        return;
      }
      openActionMenu({
        trigger,
        align: "left",
        matchTriggerWidth: true,
        ariaLabel: opts.ariaLabel,
        sections: [
          {
            items: options.map(
              (option) => ({
                action: option.value,
                label: option.label,
                selected: option.value === value
              })
            )
          }
        ],
        onAction: (action) => {
          value = action;
          setLabel();
          onChange2?.(value);
        }
      });
    });
    return {
      element: trigger,
      getValue: () => value,
      getLabel: () => options.find((option) => option.value === value)?.label ?? value,
      setValue: (newValue) => {
        value = newValue;
        setLabel();
      },
      addOptions: (moreOptions) => {
        options.push(...moreOptions);
        setLabel();
      },
      setOptions: (newOptions, newValue) => {
        options = [...newOptions];
        if (newValue !== void 0) value = newValue;
        setLabel();
      }
    };
  }

  // src/components/tagInput.ts
  var TagInput = class {
    constructor(options = {}) {
      this.options = options;
      this.element = el("div", { class: "tag-input" });
      this.chipRow = el("div", { class: "tag-input-chips" });
      this.input = el("input", {
        type: "text",
        placeholder: options.placeholder ?? "Add a keyword\u2026",
        autocomplete: "off",
        role: "combobox",
        "aria-expanded": "false"
      });
      this.menu = el("div", { class: "tag-suggestions", role: "listbox" });
      const field = el("div", { class: "tag-input-field" });
      field.append(this.input);
      this.element.append(this.chipRow, field);
      this.input.addEventListener("input", () => this.scheduleFetch());
      this.input.addEventListener("focus", () => this.scheduleFetch(0));
      this.input.addEventListener("keydown", (event) => this.onKeyDown(event));
      this.input.addEventListener("blur", () => {
        window.setTimeout(() => this.closeMenu(), 150);
      });
      this.repositionHandler = () => this.positionMenu();
    }
    element;
    input;
    chipRow;
    menu;
    suggestions = [];
    highlighted = -1;
    // Not just names: a committed chip needs the matching suggestion's color
    // and category (when it was picked from one — a brand-new tag typed for
    // the first time has neither yet) so `renderChips` can show it in its
    // real color instead of one flat accent for every tag, the way the
    // read-only chips elsewhere (item modal, tags editor) already do.
    chosen = [];
    requestId = 0;
    debounce;
    repositionHandler;
    get values() {
      return this.chosen.map((entry) => entry.name);
    }
    /** Anything typed but not yet committed, so a half-finished tag is not lost. */
    get pending() {
      return this.input.value.trim();
    }
    focus() {
      this.input.focus();
    }
    scheduleFetch(delay = 140) {
      window.clearTimeout(this.debounce);
      this.debounce = window.setTimeout(() => void this.fetchSuggestions(), delay);
    }
    async fetchSuggestions() {
      const query = this.input.value.trim();
      const id2 = ++this.requestId;
      try {
        const results = await api.suggestTags(query);
        if (id2 !== this.requestId) return;
        let filtered = results.filter(
          (tag2) => !this.chosen.some((entry) => entry.name === tag2.name)
        );
        const exact = filtered.some((tag2) => tag2.name.toLowerCase() === query.toLowerCase());
        if (query && !exact) filtered = filtered.slice(0, 1);
        this.suggestions = filtered;
        this.renderMenu(query);
      } catch {
        this.closeMenu();
      }
    }
    renderMenu(query) {
      this.menu.replaceChildren();
      this.highlighted = -1;
      const exact = this.suggestions.some((tag2) => tag2.name.toLowerCase() === query.toLowerCase());
      const rows = [];
      for (const [index, tag2] of this.suggestions.entries()) {
        const row = el("div", { class: "tag-suggestion", role: "option" });
        const dot = el("span", { class: "tag-dot" });
        dot.style.background = tagColor(tag2);
        const name = el("span", { class: "tag-suggestion-name" });
        name.textContent = tag2.name;
        const count = el("span", { class: "tag-suggestion-count" });
        count.textContent = tag2.usage_count ? String(tag2.usage_count) : "";
        row.append(dot, name, count);
        row.addEventListener("mousedown", (event) => {
          event.preventDefault();
          this.commit(tag2.name);
        });
        row.addEventListener("mouseenter", () => this.highlight(index));
        rows.push(row);
        this.menu.append(row);
      }
      if (this.options.allowCreate !== false && query && !exact) {
        const row = el("div", { class: "tag-suggestion create", role: "option" });
        row.textContent = `Create \u201C${query}\u201D`;
        row.addEventListener("mousedown", (event) => {
          event.preventDefault();
          this.commit(query);
        });
        this.menu.append(row);
        rows.push(row);
      }
      if (!rows.length) {
        this.closeMenu();
        return;
      }
      if (!this.menu.isConnected) document.body.append(this.menu);
      this.menu.classList.add("open");
      this.input.setAttribute("aria-expanded", "true");
      this.positionMenu();
      window.addEventListener("scroll", this.repositionHandler, true);
      window.addEventListener("resize", this.repositionHandler);
    }
    /** Pins the portaled menu directly under the input using live screen
     * coordinates, so it tracks the input no matter which clipped/scrolled
     * ancestor it's actually sitting in. */
    positionMenu() {
      // Below the field, or above it when there is more room (rule F15).
      this.menu.style.width = `${this.input.getBoundingClientRect().width}px`;
      cd.place(this.menu, { anchor: this.input });
      if (!this.release) this.release = cd.floating.open(() => this.closeMenu(), { panel: this.menu, anchor: this.input });
    }
    highlight(index) {
      const rows = [...this.menu.children];
      rows.forEach((row, i) => row.classList.toggle("active", i === index));
      this.highlighted = index;
    }
    onKeyDown(event) {
      const rows = [...this.menu.children];
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        if (!rows.length) return;
        event.preventDefault();
        const next = event.key === "ArrowDown" ? Math.min(this.highlighted + 1, rows.length - 1) : Math.max(this.highlighted - 1, 0);
        this.highlight(next);
        return;
      }
      if (event.key === "Enter") {
        event.preventDefault();
        const picked = this.highlighted >= 0 ? rows[this.highlighted] : null;
        if (picked?.classList.contains("create") || !picked) {
          if (this.pending) this.commit(this.pending);
        } else {
          this.commit(this.suggestions[this.highlighted].name);
        }
        return;
      }
      if (event.key === "Escape" && this.menu.classList.contains("open")) {
        event.stopPropagation();
        this.closeMenu();
        return;
      }
      if (event.key === "," && this.pending) {
        event.preventDefault();
        this.commit(this.pending);
      }
      if (event.key === "Backspace" && !this.input.value && this.chosen.length) {
        this.remove(this.chosen[this.chosen.length - 1].name);
      }
    }
    commit(name) {
      const clean = name.trim();
      if (!clean) return;
      const matched = this.suggestions.find((tag2) => tag2.name.toLowerCase() === clean.toLowerCase());
      this.input.value = "";
      this.closeMenu();
      if (this.options.chips === false) {
        this.options.onPick?.(clean);
        return;
      }
      if (!this.chosen.some((existing) => existing.name.toLowerCase() === clean.toLowerCase())) {
        this.chosen.push({ name: clean, tag: matched });
        this.renderChips();
        this.options.onChange?.(this.values);
      }
      this.input.focus();
    }
    remove(name) {
      this.chosen = this.chosen.filter((existing) => existing.name !== name);
      this.renderChips();
      this.options.onChange?.(this.values);
    }
    renderChips() {
      this.chipRow.replaceChildren();
      for (const entry of this.chosen) {
        const chip = el("span", { class: "chip active" });
        if (entry.tag) {
          const color = tagColor(entry.tag);
          chip.style.background = color;
          chip.style.borderColor = "transparent";
          chip.style.color = readableTextColor(color);
        }
        chip.append(entry.name);
        const remove = el("button", { type: "button", "aria-label": `Remove ${entry.name}` }, "\xD7");
        remove.addEventListener("click", () => this.remove(entry.name));
        chip.append(remove);
        this.chipRow.append(chip);
      }
    }
    closeMenu() {
      if (this.release) { const release = this.release; this.release = null; release(); }
      this.menu.classList.remove("open");
      this.menu.replaceChildren();
      this.highlighted = -1;
      this.input.setAttribute("aria-expanded", "false");
      window.removeEventListener("scroll", this.repositionHandler, true);
      window.removeEventListener("resize", this.repositionHandler);
      this.menu.remove();
    }
  };

  // src/components/uploadDialog.ts
  // The Upload window, with the tags and the board every picture on the list gets.
  function openUploadWindow(files, skipped, onDone) {
    let lookAlike = 0;  // pictures of this upload that look like ones already kept
    const tagInput = new TagInput({ placeholder: window.t("Add keywords") });
    const inside = currentCollection();
    if (inside?.keywords?.length) tagInput.commit(inside.keywords[0]);  // uploaded inside a collection, a picture lands in it (the chip can be taken off)
    const boardSelect = createSelect([{ value: "", label: window.t("None") }], "", void 0, { ariaLabel: window.t("Board") });
    void api.listBoards().then((boards) => {
      boardSelect.addOptions(boards.filter((b) => !b.is_dynamic).map((board2) => ({ value: String(board2.id), label: board2.name })));
    }).catch(() => void 0);
    cd.window.upload({
      title: window.t("Upload to Art"),
      label: window.t("Drop pictures or folders here, or click to choose"),
      formats: window.t("JPEG, PNG, WebP, GIF, HEIC, camera RAW"),
      accept: "image/*," + RAW_EXTENSIONS.map((e) => "." + e).join(","),
      folders: true,
      folderButton: true,
      wanted: isPicture,
      files,
      skipped,
      fields: cd.rows(window.t("For every picture"), cd.openRow("tag", window.t("Keywords"), tagInput.element), cd.openRow("layout-dashboard", window.t("Board"), boardSelect.element)),
      send: async (file, how) => {
        const tags = [...tagInput.values, tagInput.pending].filter(Boolean).join(",");
        const boardId = boardSelect.getValue() ? Number(boardSelect.getValue()) : void 0;
        const made = await api.addPicture(file, { tags, boardId }, cd.send.by(how));
        if (!made.new) return window.t("Already in the collection");
        if (made.similar) lookAlike++;
        return "";
      },
      onDone: (arrived) => {
        if (arrived.length) onDone();
        // A near-copy is kept, never refused: the Duplicates window keeps the best and bins the rest (the bin keeps them).
        if (lookAlike) toast(lookAlike === 1 ? window.t("1 picture looks like one you kept") : window.t("%(n)s pictures look like ones you kept", { n: lookAlike }),
          "info", { label: window.t("Review"), onClick: openDuplicatesModal });
      }
    });
  }
  // Phones' HEIC and cameras' RAW files often come with no type, or one that does not start with image/ (photos.py on the server).
  var RAW_EXTENSIONS = ["dng", "cr2", "cr3", "nef", "arw", "orf", "rw2", "raf"];
  var isPicture = (file) => file.type.startsWith("image/") || /\.(heic|heif|dng|cr2|cr3|nef|arw|orf|rw2|raf)$/i.test(file.name);

