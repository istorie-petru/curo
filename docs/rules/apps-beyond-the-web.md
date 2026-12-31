---
title: Phone and desktop apps
status: v1 (2026-12-25), drawn from canon 5.1, 5.2 and 19, curodav-android/AGENTS.md and curodav-gnome/DESIGN.md
---

Rules shared by the Android apps (`curodav-android/`, `android/` in the one repository) and Curodav on the desktop (`curodav-gnome/`, `gnome/`). The details of each code base stay beside it: `AGENTS.md` for Android, `DESIGN.md` and `README.md` for the desktop. Where those and this file disagree, this file wins and the other one is fixed.

## N1 The server is the truth

- Every app needs a Curodav server. The app keeps a copy for reading and a queue for changes, never a second truth. Records (tasks, events, notes' data, Plack state) go through `/api/v1`. Files go through Syncthing or the file routes. A SQLite file is never synced.
- An app talks to the server only through its client: the generated one (`org.curodav.sdk.api` on Android, built by `scripts/build_api_clients.py`, rule A1), plus the hand-written SDK parts for pairing, caching and files. No app writes its own HTTP calls for a route the client already has.
- An app asks for a feature in `/api/v1/server` before it shows the control that needs it (A2). Older servers simply don't show that control.
- No new sync engine. Phones use the API, the kept answers and the outbox; the desktop uses Curodav's own Syncthing.

## N2 Offline is a normal state

- No network, a timeout, a tunnel error (502 to 530) or a web page where JSON belongs are one state: "Server can't be reached", said calmly in one line with Retry. Never an HTTP code, a raw error or a Cloudflare page.
- Everything seen once stays readable offline. Changes made offline wait in order and are sent when the server answers. A change the server refuses with 409 keeps the server's version and says so (A3).
- New adds carry a uid made on the device, so a retry never makes a copy.

## N3 Pairing and tokens

- A phone pairs from one QR code (Settings › Connections › All phone apps). The app that reads it hands each other installed Curodav app its own token. Each app has its own scopes.
- A computer pairs once with a code from Settings › Connections › Computers plus the password, at home (FS-16). That pairing registers its device key for folder sync and gives it its own API connection. Folder sync never takes a bearer token (canon 5.1, A5).
- Tokens and keys live in the system keystore (Android Keystore, GNOME's secret service), never in a plain file, a log or a crash report.

## N4 One look per platform

- Android: one design system (`design-system/`). `CurodavTheme(app = …)`, one search bar, one page frame (`CurodavPage`), sheets with More options, one Settings hub, the status strip for offline and syncing. A screen that builds its own copy of one of these is wrong.
- Desktop: GNOME's own widgets drawn by the user's theme, and the rules in `DESIGN.md`: one window per item, only filled rows, the 32 px circle at the start of each row, a toast only after the server saved.
- Both follow the web's words (canon 22) and the web's tag colours and icons. A thing has the same name on the web, the phone and the computer.

## N5 Versions and releases

- Android: each app has its own version, out of step with the others and with the server (D52, G3): RELEASE.WEB plus a city per app in `android/release.properties`, released by `android/tools/release.sh` only for the apps that changed, each with its minimum server. About offers an update only when that app's own APK is newer. The desktop reads the server's version from `gnome/pyproject.toml`, which the release script writes.
- Phones install from Curodav's F-Droid repository or the APKs on the release. The desktop installs from Curodav's Arch and Debian repositories as two packages, `curodav` and `curodav-sound` (SV-18, FS-17). An app never installs itself; it only says a new version exists.
- Signing keys live outside the repository (`keystore.properties`, `~/.curodav-signing`) and are never committed.

## N6 Building on István's PC

- One heavy job at a time: one Gradle build, no emulator during it, nothing heavy in `/tmp` (it is RAM). Check `pgrep -x cs2` first and run `./gradlew --stop` after.
- The emulator runs without a window (`tools/emulator.sh`).
- The desktop runs from a source checkout with `CURODAV_HOME=<folder>`, so it never touches István's own connection.

## N7 Tests

- Android: pure rules (money, queues, paths) are JVM unit tests; `./gradlew testDebugUnitTest` runs them all and CI runs it for every change under `android/`.
- Desktop: `pytest -m "not live and not eds and not syncthing"` runs without a server, Evolution or Syncthing. CI runs it for every change under `gnome/`.
- A change to a route a phone or the desktop uses runs their client tests too.
