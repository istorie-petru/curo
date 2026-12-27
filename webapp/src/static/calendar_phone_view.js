(function () {
  // CA-1 (audit 2, L4.7): under 600px the calendar opens on Plan, since 4 weeks shows two letters per event on a phone. A view picked
  // by hand on a phone (a click on the header's 4 weeks, Plan or Week) is remembered, and 4 weeks picked so opens as it is.
  var KEY = "cd-calendar-phone-view";
  var NARROW = 600;
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest('a.header-view[href^="/calendar/"], [slot="views"] a[href^="/calendar/"]');
    if (!a || window.innerWidth >= NARROW) return;
    try { localStorage.setItem(KEY, a.getAttribute("href").split("?")[0].split("/")[2] || ""); } catch (_) {}
  }, true);
  if (window.innerWidth >= NARROW || location.pathname !== "/calendar/fourweek") return;
  var chosen = null;
  try { chosen = localStorage.getItem(KEY); } catch (_) {}
  if (chosen !== "fourweek") location.replace("/calendar/plan" + location.search);
})();
