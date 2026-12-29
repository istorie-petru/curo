/* Sound's picture choices (playlist picture, song and album cover, artist picture): "From this computer" or "From Pineart",
   the kit's cd.picture (István, 2026-12-17). */
(function () {
  "use strict";
  const S = window.ccSound;
  if (!S) return;
  S.choosePicture = (input, anchor) => cd.picture(input, anchor, anchor.closest(".modal-body") ? { after: anchor.closest(".field, .vi-row") || anchor } : {});
  // The same choices as rows of a ⋯ menu (István, 2026-12-29: no picture buttons in the windows): Upload, From Pineart and,
  // when there is one, Remove. `saved(file)` gets the square-cropped picture. One hidden input serves every menu: the last menu
  // opened is the one whose choice arrives.
  let input = null, saved = null;
  S.pictureEntries = (what, save, remove) => {
    if (!input) {
      input = S.h("input", { type: "file", accept: "image/*", hidden: true, "aria-label": window.t(what === "cover" ? "Cover" : "Picture") });
      input.addEventListener("change", async () => {
        const file = input.files[0], done = saved;
        input.value = "";
        if (!file || !done) return;
        const cropped = await cd.crop(file, "square");
        if (cropped) done(cropped);  // Cancel in the crop editor keeps what was there
      });
      document.body.append(input);
    }
    saved = save;
    return cd.pictureEntries(input, { what, remove });
  };
  // As Sound's own [label, work, opts] rows (S.openMenu).
  S.pictureRows = (what, save, remove) => S.pictureEntries(what, save, remove).map((e) => [e.label, e.onSelect, { icon: e.icon }]);
})();
