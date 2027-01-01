// Browse page: the Load more button fetches the next page of rows and
// appends it, so the open selection and scroll position stay put.
(function () {
  async function loadMore(btn) {
    const url = btn.dataset.rowsUrl + "&offset=" + encodeURIComponent(btn.dataset.nextOffset);
    btn.setAttribute("aria-busy", "true");
    try {
      const resp = await fetch(url, { headers: { "X-Requested-With": "fetch" } });
      if (!resp.ok) throw new Error("load failed");
      const data = await resp.json();
      document.getElementById("notebook-rows").insertAdjacentHTML("beforeend", data.html);
      if (data.has_more) {
        btn.dataset.nextOffset = data.next_offset;
        btn.removeAttribute("aria-busy");
      } else {
        btn.closest(".notebook-load-more").remove();
      }
    } catch (err) {
      btn.removeAttribute("aria-busy");
      cd.toast({ message: "Could not load more documents.", variant: "error" });
    }
  }
  document.addEventListener("click", function (e) {
    const btn = e.target.closest("#notebook-load-more");
    if (!btn) return;
    e.preventDefault();
    loadMore(btn);
  });
  // After a reload or Back the list is as long as it was and scrolled where it was (cd.keep, rules K9b).
  if (window.cd && window.cd.keep) window.cd.keep.list("notebook-folder", {
    count: function () { const rows = document.getElementById("notebook-rows"); return rows ? rows.children.length : 0; },
    more: function () { const btn = document.getElementById("notebook-load-more"); return btn ? loadMore(btn) : false; },
  });
})();
