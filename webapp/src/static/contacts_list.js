// Contacts page listener (async-CRUD design, features/async-crud.md) --
// every contact mutation surface (modal create/edit, detail delete)
// dispatches cc-entity-changed; this refreshes the #contacts-body region
// from the server instead of a full page reload. Claims the event only
// when the region is actually on this page -- otherwise the mutation's
// dispatcher falls back to a reload (the claim protocol in ccApi).
(function () {
  if (!document.getElementById("contacts-body")) return;
  // A long list comes a part at a time: its last row is an empty marker that fetches the next part when it nears the screen.
  var more = null;
  function loadMore(marker) {
    if (more) more.unobserve(marker);
    return fetch(marker.dataset.contactsMore, { headers: { "X-Requested-With": "fetch" }, credentials: "same-origin" })
      .then(function (resp) {
        if (!resp.ok || resp.redirected) throw new Error("not the list");
        return resp.text();
      })
      .then(function (html) {
        if (!marker.isConnected) return;
        var holder = document.createElement("template");
        holder.innerHTML = html;
        marker.replaceWith(holder.content);
        watchMore();
      })
      .catch(function () { if (marker.isConnected) marker.remove(); });
  }
  function watchMore() {
    var marker = document.querySelector("#contacts-list .contact-next");
    if (!marker) return;
    if (!("IntersectionObserver" in window)) { loadMore(marker); return; }
    if (!more) more = new IntersectionObserver(function (seen) {
      seen.forEach(function (e) { if (e.isIntersecting) loadMore(e.target); });
    }, { rootMargin: "1200px 0px" });
    more.observe(marker);
  }
  watchMore();
  // After Done, a reload or Back the list is as long as it was and scrolled where it was (rules K9b).
  if (window.cd && window.cd.keep) window.cd.keep.list("contacts", {
    count: function () { return document.querySelectorAll("#contacts-list .contact-row-wrap").length; },
    more: function () {
      var marker = document.querySelector("#contacts-list .contact-next");
      return marker ? loadMore(marker) : false;
    },
  });
  document.addEventListener("cc-region-swapped", watchMore);
  document.addEventListener("cd-page-swapped", watchMore);
  function listUrl() {
    // An open window's ?open= is the page's, not the list's.
    var q = new URLSearchParams(window.location.search);
    q.delete("open");
    q.set("region", "list");
    return "/contacts/regions?" + q.toString();
  }
  window.ccPageRefresh = function () {
    return window.ccApi.refreshRegion(listUrl(), "contacts-body");
  };
  document.addEventListener("cc-entity-changed", function (e) {
    var detail = e.detail || {};
    if (detail.type !== "contact") return;
    detail.claimed = true;
    var url = listUrl();
    window.ccApi.refreshRegion(url, "contacts-body").catch(function () {
      window.location.reload();
    });
  });
})();