// Search that survives Back (István 2026-12-27): a page that searches as you type (Curoread and the other players, Curotrack,
// Curosound, Curocast) keeps the words in its own address, so Back, Forward and a reload bring the search back with its
// results. Pages whose search is a form already keep ?q= in the address. Where the page was scrolled is cd.keep's (keep.js).
//
//   cd.searchKeep.read()        the words in the address: ?q= in the hash's own query (#/search?q=…), else the page's ?q=
//   cd.searchKeep.write(q)      puts them there without a new history entry (replaceState), or takes them away when empty
(function () {
  "use strict";
  const here = () => location.pathname + location.search + location.hash;
  const hashParts = (hash) => {
    const [path, query = ""] = (hash || "").replace(/^#/, "").split("?");
    return { path, params: new URLSearchParams(query) };
  };
  const inHash = () => location.hash.startsWith("#/");

  function read() {
    if (inHash()) return hashParts(location.hash).params.get("q") || "";
    return new URLSearchParams(location.search).get("q") || "";
  }
  function addressWith(q) {
    if (inHash()) {
      const { path, params } = hashParts(location.hash);
      if (q) params.set("q", q); else params.delete("q");
      const rest = params.toString();
      return location.pathname + location.search + "#" + path + (rest ? "?" + rest : "");
    }
    const params = new URLSearchParams(location.search);
    if (q) params.set("q", q); else params.delete("q");
    const rest = params.toString();
    return location.pathname + (rest ? "?" + rest : "") + location.hash;
  }
  function write(q) {
    const to = addressWith(String(q || "").trim());
    if (to !== here()) history.replaceState(history.state, "", to);
  }

  // A header search that hands its words to the page's own field (data-header-mirror, Pineart) shows the words the page took
  // from the address: on load, and after Back or Forward drew another page.
  function showInHeader() {
    document.querySelectorAll("[data-header-form][data-header-mirror]").forEach((form) => {
      const field = form.querySelector("[data-header-search]");
      const q = read();
      if (!field || field.value === q || document.activeElement === field) return;
      field.value = q;
      const clear = form.querySelector("[data-header-clear]");
      if (clear) clear.hidden = !q;
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", showInHeader, { once: true }); else showInHeader();
  window.addEventListener("hashchange", () => setTimeout(showInHeader, 0));

  window.cd = window.cd || {};
  window.cd.searchKeep = { read, write };
})();
