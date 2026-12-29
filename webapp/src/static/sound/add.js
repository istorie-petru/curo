/* Add songs: they are imported in the background as they arrive (István, 2026-12-29: no window, a toast with a bar). Two go at
   once; the server puts each in its place with the details it carries (music_add.bring) and indexes only that file. Details are
   changed afterwards in Library care. The toast at the end leads to the song's or the album's page, or, for more, to New in
   your library. */
(function () {
  "use strict";
  const S = window.ccSound;
  if (!S) return;
  const { toast } = S;
  const api = S.api;
  const ACCEPT = ".mp3,.flac,.m4a,.ogg,.opus,.wav,audio/*";
  const AUDIO = /\.(mp3|flac|m4a|ogg|opus|wav)$/i;
  const isSong = (f) => AUDIO.test(f.name) || (f.type || "").startsWith("audio/");
  // Without files, + asks for them: songs, or a whole folder.
  S.addSong = (files, skipped, from) => {
    S.closeMenu();
    if (files) { bring(files.filter(isSong), (skipped || 0) + files.filter((f) => !isSong(f)).length); return; }
    const anchor = from || document.querySelector(".snd-top [data-add-song]");
    const pick = async (folder) => { const all = await cd.chooseFiles({ accept: ACCEPT, folder }); if (all.length) S.addSong(all, 0); };
    cd.menu(anchor, [{ label: window.t("Songs"), icon: "music", onSelect: () => pick(false) }, { label: window.t("A folder"), icon: "folder", onSelect: () => pick(true) }], { label: window.t("Add songs") });
  };
  function bring(files, skipped) {
    if (skipped) toast(window.t("%(n)s files are not songs and were left out", { n: skipped }));
    if (!files.length) return;
    cd.sendAll({ files, title: window.t(files.length === 1 ? "Adding a song" : "Adding songs"), word: window.t("Putting them in your music"),
      send: async (file, how) => {
        const form = new FormData();
        form.append("file", file);
        return api.musicCareImportSong(form, cd.send.by(how));
      },
      finish: async (arrived, failed) => {
        if (arrived.length) await finish(arrived.map((x) => x.value)).catch((e) => toast(e.message, { variant: "error" }));
        if (failed.length) toast(failed.length === 1 ? failed[0].file.name + ": " + failed[0].why : window.t("%(n)s songs could not be added", { n: failed.length }) + ". " + failed[0].why, { variant: "error" });
      } });
  }
  // One song or one album: its album's page. More: New in your library.
  async function finish(songs) {
    await api.musicCareImportDone().catch(() => {});
    await S.load();
    S.render();
    const fresh = songs.filter((x) => !x.same), same = songs.length - fresh.length;
    const albums = new Set(fresh.map((x) => (x.albumartist || x.artist) + "\u001f" + x.album));
    const said = fresh.length === 1 ? window.t("Added to your music") : fresh.length ? window.t("Added %(n)s songs", { n: fresh.length }) : "";
    const again = same ? window.t(same === 1 ? "1 song was in your music already" : "%(n)s songs were in your music already", { n: same }) : "";
    if (!fresh.length) { toast(again); return; }
    const first = fresh[0], oneAlbum = albums.size === 1 && first.album;
    const to = fresh.length === 1 || oneAlbum ? ["Open album", S.link("album", first.albumartist || first.artist, first.album || "No album")] : ["New in your library", "#/recent"];
    toast([said, again].filter(Boolean).join(". "), { actionLabel: window.t(to[0]), onAction: () => { location.hash = to[1]; } });
  }

  // The header's one +: on Playlists it makes a playlist or brings one in, everywhere else it adds songs.
  const onPlaylists = () => S.route().name === "playlists";
  const labelAdd = () => {
    const text = window.t(onPlaylists() ? "New playlist" : "Add a song");
    document.querySelectorAll(".snd-top [data-add-song]").forEach((b) => { b.title = text; b.setAttribute("aria-label", text); b.setAttribute("aria-haspopup", String(onPlaylists())); });
  };
  window.addEventListener("hashchange", labelAdd);
  labelAdd();
  document.addEventListener("click", (e) => {
    const button = e.target.closest("[data-add-song]");
    if (!button) return;
    if (button.closest(".snd-top") && onPlaylists()) S.openMenu(button, [["New playlist", () => S.playlistWindow()], ["Import a playlist (M3U)", () => S.importPlaylist()]]);
    else S.addSong(null, 0, button);
  });
  // Songs dropped anywhere on the page are added straight away.
  document.body.append(cd("page-drop", { title: window.t("Drop to add to Curosound"), note: window.t("Songs, an album or a folder"), folders: true, wanted: isSong,
    when: () => !cd.window.isOpen(),
    onFiles: (files, skipped) => {
      if (!files.length) { if (skipped) toast(window.t("%(n)s files are not songs and were left out", { n: skipped })); return; }
      S.addSong(files, skipped);
    } }));
})();
