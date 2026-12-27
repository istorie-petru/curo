# Curo for GNOME

Your Curo inside GNOME, as four apps over one background service:

- **Secretary** (`org.curo.Secretary`): Overview, Upcoming, and Manage with your volumes and syncing; calendar, tasks and
  contacts in GNOME's own apps, reminders in the notification center, GNOME Files marks and actions.
- **Notes** (`org.curo.Notes`): notes, the journal, quick notes, sources, citations and highlights over your synced Notes
  folder, Insert Citation (Ctrl+Shift+C) from sources.bib or the Library, a book beside a note to quote it, Export PDF built
  by your Curo, and a text window for other Markdown, LaTeX and BibTeX files.
- **Library** (`org.curo.Library`): books, articles, comics and manga, read here and kept for offline.
- **Music** (`org.curo.Music`): your music, played from the synced Music folder.

The background service talks to the server; the apps ask it over the session bus (`org.curo.Service`). How it should look
and behave: [DESIGN.md](DESIGN.md). Before Curo 6 these were Curodav for Desktop, Curodemic with Curonote, Curoread and
Curosound; the old commands still open the new apps for one release, and every setting carries over.

## Install

From this folder, with GTK 4, libadwaita 1.7+ (Debian 13), PyGObject, GStreamer and Syncthing from the system:

```
uv venv --system-site-packages && uv pip install -e .
```

Packages: `packaging/arch/PKGBUILD` (`makepkg -s` from that folder) and `packaging/debian/`.

## Run

```
curo pair https://curo.example   # a token from Settings > Connections
curo service install                # the background service (systemd user unit)
curo secretary                      # Secretary
curo notes                          # Notes (curo notes quick: only the quick note; curo notes text: the text window)
curo library                        # Library
curo music                          # Music
curo tui                            # everything in the terminal
```

`CURO_HOME=<folder>` keeps config, cache and Syncthing in one throwaway folder.

## Test

```
.venv/bin/python -m pytest -q                                   # unit tests
./scripts/test-eds.sh                                           # GNOME's calendar store, in a throwaway session
CURO_TEST_URL=... CURO_TEST_TOKEN=... .venv/bin/python -m pytest -q -m live   # against a preview server
```

Audio in tests goes to `CURO_AUDIO_SINK=fakesink` (set by the tests), never to the speakers.
