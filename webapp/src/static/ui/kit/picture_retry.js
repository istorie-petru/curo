// Pictures that come, on every page and in every app (István 2026-12-30: "the image loading fix is for everyone"). A cover,
// thumbnail or picture of this server that did not load (the server busy making copies, restarting or being updated, the
// connection dropped) is asked for again, a little later each time, for about three minutes, instead of the page giving up on
// it at once. Meanwhile the picture is see-through, so the box behind it shows, never a broken picture. A picture the server
// really does not have (404, 403, 410) is given up at once, and the page's own error handler (a title in place of a cover)
// runs as before. When the browser is back on line, every picture still waiting is asked for at once.
// Opt out with data-no-retry on the <img> (a page that retries on its own).
(function () {
  "use strict";
  const waiting = new Set();
  const MOST = 7;
  const ours = (img) => {
    if (!(img instanceof HTMLImageElement) || img.hasAttribute("data-no-retry")) return false;
    const src = img.currentSrc || img.src || "";
    if (!src || src.startsWith("data:") || src.startsWith("blob:")) return false;
    try { return new URL(src, location.href).origin === location.origin; } catch (e) { return false; }
  };
  // The address asked again: the one the browser picked (srcset or src), with a mark so no cache hands back the failure.
  const again = (src, n) => src.replace(/([?&])again=\d+/, "$1").replace(/[?&]$/, "") + (src.includes("?") ? "&" : "?") + "again=" + n;
  function giveUp(img) {
    waiting.delete(img);
    img.removeAttribute("data-pic-wait");
    img.__picGiveUp = true;
    img.dispatchEvent(new Event("error"));  // the page's own handler now
  }
  function retry(img) {
    const tries = (img.__picTries || 0) + 1;
    img.__picTries = tries;
    const src = img.__picSrc;
    if (!img.isConnected || tries > MOST) { giveUp(img); return; }
    img.removeAttribute("srcset");  // the copy the browser chose is asked for by src from now on
    img.src = again(src, tries);
  }
  document.addEventListener("error", (e) => {
    const img = e.target;
    if (!ours(img)) return;
    if (img.__picGiveUp) { img.__picGiveUp = false; return; }
    e.stopImmediatePropagation();  // the page's handler waits until the picture is given up
    if (!img.__picSrc) img.__picSrc = img.currentSrc || img.src;
    img.setAttribute("data-pic-wait", "");
    waiting.add(img);
    const tries = img.__picTries || 0;
    const later = () => { clearTimeout(img.__picTimer); img.__picTimer = setTimeout(() => retry(img), Math.min(1500 * 2 ** tries, 60000)); };
    if (tries) { later(); return; }
    // The first time: is it missing, or was the server only away? A missing one is given up now.
    fetch(img.__picSrc, { credentials: "same-origin", cache: "no-store" }).then((r) => {
      if (r.ok) { retry(img); return; }
      if ([400, 401, 403, 404, 410, 422].includes(r.status) && !/^text\/html/.test(r.headers.get("Content-Type") || "")) giveUp(img);
      else later();
    }, later);
  }, true);
  document.addEventListener("load", (e) => {
    const img = e.target;
    if (img instanceof HTMLImageElement && waiting.has(img)) { waiting.delete(img); img.removeAttribute("data-pic-wait"); }
  }, true);
  window.addEventListener("online", () => { for (const img of [...waiting]) { clearTimeout(img.__picTimer); retry(img); } });
})();
