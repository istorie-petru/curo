# Curo for GNOME

Your Curo inside GNOME: calendar, tasks and contacts in GNOME's own apps, reminders in the notification center, your
Curo folders synced through Curo's own Syncthing, the Curo window (Overview, Upcoming, Manage), GNOME Files marks
and actions, Curosound for your music, Curonote for quick notes and the journal, and Curoread for books, comics and manga. One background service talks to the server; everything else asks it over
the session bus (`org.curo.Service`). How it should look and behave: [DESIGN.md](DESIGN.md).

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
curo window                         # the Curo window
curo sound                          # Curosound
curo curonote                       # Curonote: quick notes and the journal (curo curonote quick: only the quick note)
curo curoread                       # Curoread: books, comics and manga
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
