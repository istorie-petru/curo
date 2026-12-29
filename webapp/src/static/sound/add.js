/* Add songs: they are imported as they arrive (István, 2026-12-29). The window lists the files and sends two at a time; the
   server puts each in its place with the details it carries (music_add.bring) and indexes only that file. Details are changed
   afterwards in Library care, not here. The toast at the end leads to the song's or the album's page, or, for more, to New in
   your library. */
(function () {
  "use strict";
  const S = window.ccSound;
  if (!S) return;
  const { toast } = S;
  const api = S.api;
  let adding = null; // the open Add window
  const AUDIO = /\.(mp3|flac|m4a|ogg|opus|wav)$/i;
  const isSong = (f) => AUDIO.test(f.name) || (f.type || "").startsWith("audio/");
  S.addSong = (files, skipped) => {
    S.closeMenu();
    const got = new Map(); // file -> the song it became
    const w = cd.window.upload({ title: window.t("Add songs"), label: window.t("Drop songs, an album or a folder here, or choose them"), formats: "MP3, FLAC, M4A, OGG, OPUS, WAV",
      accept: ".mp3,.flac,.m4a,.ogg,.opus,.wav,audio/*", folders: true, wanted: isSong, files, skipped, once: true, together: 2, doneWord: window.t("Added"),
      send: async (file, how) => {
        const form = new FormData();
        form.append("file", file);
        const song = await api.musicCareImportSong(form, cd.send.by(how));
        got.set(file, song);
        return song.same ? window.t("Already in your music") : window.t("Added");
      },
      onRound: async (arrived) => { if (arrived.length) await finish(arrived.map((f) => got.get(f)).filter(Boolean)).catch((e) => toast(e.message, { variant: "error" })); } });
    adding = w;
    w.picker.onGone = () => { adding = null; };
  };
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
    else S.addSong();
  });
  // Songs dropped anywhere on the page are listed in the Add window.
  document.body.append(cd("page-drop", { title: window.t("Drop to add to Curosound"), note: window.t("Songs, an album or a folder"), folders: true, wanted: isSong,
    when: () => (adding ? !adding.picker.sending : !cd.window.isOpen()),
    onFiles: (files, skipped) => {
      if (!files.length) { if (skipped) toast(window.t("%(n)s files are not songs and were left out", { n: skipped })); return; }
      if (adding) adding.picker.add(files, skipped); else S.addSong(files, skipped);
    } }));
})();
