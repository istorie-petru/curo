/* "Like this" lists that work both ways (István, 2026-12-27: "'Artists like them' should work both ways").
   Two entries are alike by the features they share (an author, a series, a tag, a genre), each with a weight, so the score of
   A for B is the score of B for A. Each entry keeps its `limit` best; A lists B when B is among A's best OR A is among B's best,
   that is when score(A, B) >= the lower of the two bars, so B always lists A back. Used by Sound, the Library and Pineart.

   const rel = ccRelated.make(items, { key: (i) => i.uid, features: (i) => [["a:" + author, 4], ...], extra: (a, b) => 0 });
   rel.of(item, 12) -> [[otherItem, score], ...] best first. `extra` (optional, symmetric) only orders entries that share a feature. */
(function () {
  "use strict";

  function hash(text) {
    let h = 2166136261;
    for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619);
    return (h >>> 0) / 4294967296;
  }
  const pair = (a, b) => { const [x, y] = String(a) < String(b) ? [a, b] : [b, a]; return hash(x + "\u0001" + y); };

  function make(items, { key, features, extra = null }) {
    const byKey = new Map(), feats = new Map(), index = new Map();
    for (const item of items) {
      const k = key(item);
      if (byKey.has(k)) continue;
      byKey.set(k, item);
      const own = new Map();
      for (const [f, w] of features(item) || []) if (f && w > 0) own.set(f, Math.max(own.get(f) || 0, w));
      feats.set(k, own);
    }
    // A feature nearly every entry has (a "fiction" tag, "Pop" on half the artists) says nothing about likeness and would make
    // each list read the whole library: it counts only for an entry that has nothing else, and then among those alone.
    const held = new Map();
    for (const own of feats.values()) for (const f of own.keys()) held.set(f, (held.get(f) || 0) + 1);
    const hub = Math.max(150, Math.round(byKey.size * 0.08));
    for (const own of feats.values()) {
      const rare = [...own.keys()].filter((f) => held.get(f) <= hub);
      if (rare.length) for (const f of [...own.keys()]) if (held.get(f) > hub) own.delete(f);
    }
    for (const [k, own] of feats) for (const f of own.keys()) { if (!index.has(f)) index.set(f, []); index.get(f).push(k); }
    const scoresCache = new Map(), bars = new Map();
    // Every entry sharing a feature with k, and its score: one pass over k's features (no pass over the whole list).
    function scores(k) {
      if (scoresCache.has(k)) return scoresCache.get(k);
      const acc = new Map(), own = feats.get(k) || new Map();
      for (const [f, w] of own) {
        for (const other of index.get(f)) {
          if (other === k) continue;
          // the weight both hold: the lesser of the two, so the score stays the same from either side
          acc.set(other, (acc.get(other) || 0) + Math.min(w, feats.get(other).get(f)));
        }
      }
      // Equal scores are told apart by a small number that belongs to the pair (the same from either side), so a genre
      // shared by hundreds does not list them all: each still keeps about `limit`, and the lists still agree.
      // Rounded first, so sums added in another order (from the other side) come out the very same number.
      const round = (x) => Math.round(x * 1e6) / 1e6;
      for (const [other, s] of acc) acc.set(other, round(s) + round(extra ? extra(byKey.get(k), byKey.get(other)) : 0) + 1e-9 * pair(k, other));
      if (scoresCache.size > 400) scoresCache.clear();  // a page at a time: a few hundred lists, not the whole library's
      scoresCache.set(k, acc);
      return acc;
    }
    function bar(k, limit) {
      const id = k + "\u0000" + limit;
      if (bars.has(id)) return bars.get(id);
      const all = [...scores(k).values()].sort((a, b) => b - a);
      const b = all.length >= limit ? all[limit - 1] : 0;
      bars.set(id, b);
      return b;
    }
    return {
      of(item, limit = 12) {
        const k = key(item);
        if (!byKey.has(k)) return [];
        const mine = bar(k, limit);
        const out = [];
        for (const [other, s] of scores(k)) {
          if (s > 0 && (s >= mine || s >= bar(other, limit))) out.push([byKey.get(other), s, other]);
        }
        out.sort((a, b) => b[1] - a[1] || String(a[2]).localeCompare(String(b[2])));
        return out.map(([i, s]) => [i, s]);
      },
      score(a, b) { return scores(key(a)).get(key(b)) || 0; },
    };
  }

  // One relation per list: drawn again only when the list itself changes.
  const kept = new WeakMap();
  function cached(items, name, options) {
    let byName = kept.get(items);
    if (!byName) { byName = new Map(); kept.set(items, byName); }
    if (!byName.has(name)) byName.set(name, make(items, options));
    return byName.get(name);
  }

  window.ccRelated = { make, cached };
})();
