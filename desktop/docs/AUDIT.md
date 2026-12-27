# Audit

Every workflow and edge case of Curo for GNOME, with how it was checked and the result. Checks run against a throwaway
preview server (port 8101, its Syncthing on its own ports), a throwaway `CURO_HOME` and a hidden display.

How: **T** an automated test (file named), **H** checked by hand on the hidden display or in a terminal, **R** needs real
hardware or a real network and is listed for István at the end.

Result: **pass**, **fixed** (failed, now fixed, with a test), **open**.

## 1. Install and connect

| # | Case | How | Result |
|---|---|---|---|
| 1.1 | Fresh home: the window opens on Not Connected with Connect | T test_window | pass |
| 1.2 | Connect with address, code, password: device key, API connection, Syncthing paired, service started | H preview | pass |
| 1.3 | Wrong password: plain refusal, nothing kept, address put back | H preview, T test_connect | pass; fixed: the window now clears the spent code |
| 1.4 | Expired code (past 10 minutes) | H preview | pass |
| 1.5 | Code used a second time | H preview | pass (any try spends the code, by design) |
| 1.6 | Code from outside home (public address, tunnel header) | H preview (tunnel header), T server | pass |
| 1.7 | Server unreachable while connecting | H, T test_connect | pass |
| 1.8 | Address typed without http(s), with a trailing slash, with a port | T test_connect | pass |
| 1.9 | Connect again while connected: the old computer and its connection go on the server | H preview, T server | fixed: the server kept the old entry and connection |
| 1.10 | Two computers connected at once, each sees only itself | H preview | pass |
| 1.11 | Disconnect with the server up: both sides forget | H preview, T test_connect | pass |
| 1.12 | Disconnect with the server down: forgotten here, the message says to remove it there | H preview, T test_connect | pass |
| 1.13 | Remove on the server while the app runs: sync stops calmly, Connect is offered | H preview, T test_connect | fixed: every sync failed; now this side forgets too and Connect is offered |
| 1.14 | Revoking the computer's connection under Connections does the same as Remove | T server | pass |
| 1.15 | A computer paired before one code (no API connection of its own) still removes cleanly | T server | pass |
| 1.16 | Start with the session: packaged unit enabled, our old unit removed, user's own unit kept | T test_cli | pass |
| 1.17 | Start with the session from a source checkout writes its own unit | T test_cli | pass |
| 1.18 | Throwaway home never touches systemd | T test_cli | pass |
| 1.19 | Terminal: `curo pair ADDRESS` asks code and password; `curodav unpair` | H preview | pass |
| 1.20 | Text interface: the Folders tab connects with the same one code | H preview (scripted) | fixed: still the old folder pairing |
| 1.21 | Reboot: the service starts with the session (packaged install) | R | open, his PC |

## 2. Secretary window

| # | Case | How | Result |
|---|---|---|---|
| 2.1 | Every task level change, and Undo | T test_audit_window | pass |
| 2.2 | Edits while offline wait in the outbox and go when back | T test_audit_sync | pass |
| 2.3 | The same task edited on the web and here | T test_audit_sync | pass: field by field; the same field, the later send wins |
| 2.4 | Event past midnight | T test_audit_window | pass |
| 2.5 | All-day event: end inclusive here, exclusive in iCal | T test_ics, test_audit_window | pass |
| 2.6 | End before start is refused or corrected | T test_window | pass |
| 2.7 | Habits: counted (add, take back) and yes/no | T test_window, test_cache | pass |
| 2.8 | Tags picker with search, new tag | T test_window | pass |
| 2.9 | Toasts only after the save succeeded | T test_audit_window | pass |
| 2.10 | Click outside a window with changes | T test_audit_window | pass |
| 2.11 | Every dialog has its minimum size | T test_audit_window | pass |
| 2.12 | Task renamed on the server keeps later local edits | T test_cache | pass |
| 2.13 | GNOME calendar link on libical 4 (Arch, GNOME 49+) | T scripts/test-eds.sh | fixed: it was off, asking for ICalGLib 3.0 |
| 2.14 | GNOME contacts read back on EDS 3.60+ | T scripts/test-eds.sh | fixed: VCardFormat is gone in EDS 3.60 |
| 2.15 | A throwaway home never writes into the desk's GNOME calendar | T test_cli | fixed: a test home published preview events there |

## 3. Folders

| # | Case | How | Result |
|---|---|---|---|
| 3.1 | New volume | T test_window | pass |
| 3.2 | Rename a volume | T test_window | pass |
| 3.3 | Move a folder | T test_window | pass |
| 3.4 | Pause and resume | T test_window | pass |
| 3.5 | Stop syncing | T test_window | pass |
| 3.6 | Receive-only media into a non-empty folder is refused | T test_window | pass |
| 3.7 | Delete fuse: mass delete | T test_fuse, test_folders | pass |
| 3.8 | Delete fuse: folder emptied | H preview with the service and real Syncthing, T test_fuse | pass: paused, server kept every file, Restore brought them back |
| 3.9 | Delete fuse: disk unplugged | T test_fuse | pass; a real disk is R |
| 3.10 | Fuse lets small tidies, renames and duplicate removal pass | T test_fuse | pass |
| 3.11 | Bin keeps 90 days | T test_window | fixed: a volume's Bin folder was named by its id |
| 3.12 | Away goes through the pipe, capped; media waits for home | T test_pipe | pass; a real tunnel is R |
| 3.13 | Server Only subfolders never delete on the server | T test_folders | pass |
| 3.14 | Own Syncthing never uses the default ports | T test_device | pass |

## 4. Files extension

| # | Case | How | Result |
|---|---|---|---|
| 4.1 | Marks for synced, syncing, paused, problem | H against the test service | pass |
| 4.2 | Right-click actions | H against the test service | pass |
| 4.3 | The service not running: no marks, no errors | H, no service | pass |
| 4.4 | Sidebar bookmarks touch only their own lines | T test_files_integration | pass |

## 5. D-Bus service

| # | Case | How | Result |
|---|---|---|---|
| 5.1 | Every method answers | H gdbus on a private bus | pass |
| 5.2 | Bad arguments answer an error, the service lives | H gdbus | pass |
| 5.3 | The service restarting: clients reconnect | H, read: the extension reloads on owner change | pass |
| 5.4 | GNOME's calendar out of reach: the server sync still runs | H test service | fixed: the whole round failed |

## 6. Sound

| # | Case | How | Result |
|---|---|---|---|
| 6.1 | Large library (thousands of songs): scan and search time | H 3000 songs | pass: scan 1.4 s, rescan 0.02 s, search 2 ms, Songs page 0.09 s |
| 6.2 | Untagged files read from names and folders | T test_sound | pass |
| 6.3 | Missing files (deleted after scan) | H, T test_sound | fixed: playback stopped for good at a deleted song |
| 6.4 | Picked folder vs the synced one; picked folder read-only | T test_sound | pass |
| 6.5 | Offline with Curo data kept | T test_sound | pass |
| 6.6 | Likes and playlists through the outbox, in order | T test_sound | pass |
| 6.7 | Reorder a playlist | T test_sound | pass |
| 6.8 | Bulk select | T test_sound | pass |
| 6.9 | Gapless within an album | H silent check | pass |
| 6.10 | Crossfade between albums | H silent check, T test_sound | pass |
| 6.11 | Repeat and shuffle | T test_sound | pass |
| 6.12 | MPRIS and media keys | H MPRIS; media keys R | pass |
| 6.13 | Volume both ways (app and system) | R | open, real output needed |
| 6.14 | Seek while paused | H silent | pass (lands up to 1 s early on Ogg: key frames) |
| 6.15 | End of the queue | H silent | pass |
| 6.16 | Lyrics view, synced and plain | T test_sound, H | pass |
| 6.17 | Latin readings on and off | T test_sound | pass |
| 6.18 | Right-click menus | H | pass |
| 6.19 | Window drag, lyrics mode keeps the title-bar buttons | H | pass |
| 6.20 | Closing the window keeps playing | H | pass |

## 7. Settings

| # | Case | How | Result |
|---|---|---|---|
| 7.1 | Every switch takes effect | T test_settings_wired | pass |
| 7.2 | Every setting persists across a restart | T test_settings_wired | pass |

## Only on real hardware or network

| # | Case |
|---|---|
| R1 | After a reboot the service starts with the session from the packaged unit (1.21) |
| R2 | Volume both ways between Sound and GNOME's mixer, on a real output (6.13) |
| R3 | Media keys and the top-bar player (MPRIS is checked) |
| R4 | Folder sync over the real LAN between this PC and the server |
| R5 | Away from home: the pipe through the real tunnel, Photos capped, media waiting (3.12) |
| R6 | Connecting from outside home over a phone network is refused (simulated here) |
| R7 | A USB disk unplugged under a synced folder (3.9) |
| R8 | The marks and menus inside the real GNOME Files (checked against the service, not in Files) |
| R9 | Crossfade and gapless by ear; a Bluetooth output switched while playing |

## Small items (all closed)

- Right-click on a folder the fuse paused offers Restore the Files / Keep the Changes (026f30b).
- Make This a Volume is never offered on hidden folders (026f30b).
- Disconnect stops Curo's own Syncthing at once, and the service keeps it stopped while disconnected (2026-12-25, tests/test_connect.py).

## Count

80 cases: 69 pass (one with a small fix to the Connect window), 9 failed and are fixed, each with a test, 2 open because they need his PC. R1 to R9 need his hardware or network.
