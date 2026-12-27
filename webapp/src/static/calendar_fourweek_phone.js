// 4-Week view on a phone (max-width 600px): the grid shows dots only, and the picked day's rows show in
// the card under it (.fw-day in _calendar_fourweek_grid.html). The first tap on a day picks it; a tap on
// the number of the day already picked follows its link to that day in Plan. Today is picked at first.
// Wider screens keep the grid with titles and never see the card.
(function () {
  const phone = window.matchMedia("(max-width: 600px)");
  let picked = null; // ISO date, kept across region refreshes and the arrows

  function grid() {
    return document.getElementById("fourweek-grid");
  }

  function show(cell) {
    const root = grid();
    if (!root || !cell) return;
    root.querySelectorAll(".month-day-cell.is-picked").forEach((c) => c.classList.remove("is-picked"));
    cell.classList.add("is-picked");
    picked = cell.dataset.date;
    const data = cell.querySelector("template.fw-day-data");
    const card = root.querySelector(".fw-day");
    if (!data || !card) return;
    card.querySelector(".fw-day-title").textContent = data.dataset.title || "";
    const rows = card.querySelector(".fw-day-rows");
    rows.replaceChildren(data.content.cloneNode(true));
    const empty = !rows.querySelector(".fw-row");
    card.querySelector(".fw-day-count").textContent = empty ? "" : data.dataset.count || "";
    card.querySelector(".fw-day-empty").hidden = !empty;
    card.hidden = false;
  }

  function init() {
    const root = grid();
    if (!root) return;
    const cells = Array.from(root.querySelectorAll(".month-day-cell"));
    const cell = cells.find((c) => c.dataset.date === picked) || root.querySelector(".month-day-cell.is-today") || cells[0];
    show(cell);
  }

  document.addEventListener("click", (e) => {
    if (!phone.matches) return;
    const cell = e.target.closest("#fourweek-grid .month-day-cell");
    if (!cell) return;
    if (cell.classList.contains("is-picked") && e.target.closest(".month-day-num")) return; // second tap: open the day
    e.preventDefault();
    show(cell);
  });

  init();
  window.CCFourWeekPhone = { init };
})();
