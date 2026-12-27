// Highlights on Notebook > Sources (templates/notebook_sources_page.html, Show "With highlights"): the send button puts one highlight
// at the end of its book's highlights note (Curodemic's "send to note") and becomes the "In its note" mark.
(function () {
  document.addEventListener("click", function (e) {
    var btn = e.target.closest && e.target.closest("[data-hl-send]");
    if (!btn || btn.disabled) return;
    btn.disabled = true;
    fetch("/notebook/highlights/" + encodeURIComponent(btn.getAttribute("data-hl-send")) + "/send", { method: "POST", headers: { "X-Requested-With": "fetch" } })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function () {
        var tag = document.createElement("span");
        tag.className = "cell-tag cal-gray";
        tag.textContent = window.t ? window.t("In its note") : "In its note";
        btn.replaceWith(tag);
      })
      .catch(function () { btn.disabled = false; if (window.cd && cd.toast) cd.toast({ message: "Could not send it to its note", variant: "error" }); });
  });
})();
