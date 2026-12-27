# What comes next

Done in 0.1.0: API client (generated), cache with outbox, background service, GNOME calendar/tasks/contacts both ways
(Evolution Data Server), reminders with actions, folder sync through Curo's own Syncthing, local-first music,
CLI and full TUI, packaging files (not published).

1. Server: the folder sync routes (sealed pairing, fuse, Bin, away pipe, expect, tunnel header) are on web dev. Left:
   regenerate `scripts/openapi.json` from the 5.9 typed API, and move `scripts/gen_client.py` into the server's
   `build_api_clients.py` as a Python emitter next to JS and Kotlin.
2. Repeats and reminders: once `calendar.repeats` is on the server, map RRULE and reminder minutes to GNOME both ways
   (today repeating tasks stay out of GNOME and events are sent without RRULE).
3. DONE (gui/): the window on libadwaita 1.9+, tabs in the header bar: Overview (the Secretariat's Today: events, tasks due today/this week, habits ticked and edited in place), Upcoming (same rows, 14 days), Manage (folders keep/open/server-only parts, paused folders, pairing, storage). New dialog: task, event, habit. Settings: General (account), Reminders, Sync, Storage, Advanced. Habits made/changed/paused/archived over /api/v1/habits (web 5.9.0). Older libadwaita: `curo tui`.
4. GNOME Files: DONE 2026-12-24 (packaging/nautilus/curo-files.py: sync marks, Pause/Resume, Open in Curo,
   Stop Syncing…, Make This a Volume, Server Only; volumes in the sidebar; talks to the service over org.curo.Service,
   src/curo_desktop/dbus.py). Still to do: an Activities search provider.
5. Top-bar and Quick Settings extension: built in the Gnome Lab project (István 2026-12-24) against org.curo.Service
   (Today, SetTaskLevel, Open, Changed).
5b. Desktop Sound: DONE 2026-12-24 (gui/sound.py, music/*): MPRIS both ways, gapless, crossfade, even loudness, Latin
   readings, own icons. Left: following the file's sample rate needs a PipeWire setting on the user's side.
6. Publish the signed pacman + apt repo (packaging/repo/README.md), needs István's go.

## Fold in the 6.0.0 desktop sync design (canon 5.1, roadmap FS-5..FS-13 + SD-7, plan-2026-12-23.md)

Done on the desktop side (2026-12-23 evening): the fuse (files/fuse.py: Curo owns scans, inotify watcher, net loss by
inode + quick hash, marker/disk checks, change fuse, server-applied changes told apart through Syncthing's own records,
Yes/Restore), read-only mirrors with put-back, 90-day Bin, "Server only" sub-folders, Storage in the CLI and TUI. Tested
against two real Syncthings (tests/test_sync_real.py). Still to do: the rows marked "server" below.

What 0.1.0 did vs. the settled design:

| Part | 0.1.0 | Settled design |
|------|-------|----------------|
| Delete fuse | pauses at ≥50 files and ≥30% gone | Curo owns scans (Syncthing watcher + rescans off, inotify + own index with inode/dev); trip on net loss ≥2% AND ≥20 files or 1 GB, always on empty/marker gone/disk changed; change fuse at 10% rewritten by an outside program; pause both sides, ask once |
| Bin | Syncthing trashcan, 30 days | server Curo Bin, 90 days, Restore |
| Music, Books, Films | two-way | server → desktop read-only mirror (receiveonly), local changes put back; "Server only" = ignore list |
| Pineart | sendonly from desktop | server is source of truth, desktop mirror, edits through the API |
| α, volumes / Photos | two-way | two-way / many ways (phone delete never deletes on server) |
| Pairing (server) | API token + /api/v1/sync | in person on the home LAN only, code + password, device Ed25519 key (TPM2 via systemd-creds, else keyring-encrypted file), server whitelist of public keys, signed challenges, no bearer token |
| Away (server) | LAN/address only | "Curo pipe": WebSocket through the Cloudflare tunnel carrying Syncthing's TLS; notes always, Photos/Pineart capped, media only at home |
| API-owned items (next) | not yet | local translator: real files, inotify, xattrs user.curodav.*, atomic rename; no FUSE/WebDAV |
| Storage | folder status only | TUI Storage screen: per folder size, Keep / Server only, free disk, 90% warning |

The server patch's /api/v1/sync is a stepping stone; the whitelist pairing and the pipe replace its token-based pairing.

Server side still open: second fuse over incoming changes (10 min window), 90-day Curo Bin with Restore all for synced
folders, LAN-only pairing endpoint with device keys, the /sync/pipe WebSocket.

2026-12-23 late: server half built as server-patch/0002 (against dev 28d3f26f): in-person pairing with device keys and
signed challenges wired into api_sync.sealed, the server fuse, 90-day Bin, Settings rows. Desktop: `curo folders pair`
(TUI key P), device key in TPM2 (systemd-creds) / keyring / 0600 file, all sync calls signed (files/device.py), server
trips shown as notifications with Restore / Yes. Left: the away pipe, TOTP, an "expect" call between the two fuses.

2026-12-23 20:05: away pipe built. Server: server-patch/0004 (routers/sync_pipe.py, WebSocket /sync/pipe, signed handshake,
relays only to the server's Syncthing on 127.0.0.1; main.py needs `app.include_router(sync_pipe.router)`). Desktop:
files/pipe.py (stdlib WebSocket client, local listener 127.0.0.1:22021), folders.route(): home = LAN direct, away = pipe
with a 4 MB/s cap and Music/Books/Films paused. Proven live: away, Syncthing connected via 127.0.0.1:22021 and a note
written on the server arrived through the pipe.
