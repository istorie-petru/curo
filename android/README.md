# Curo for Android

The phone apps of [Curo](../README.md), each with its own Curo server address; they install beside Curodav's old apps
(ids `org.curo.*`) and pair with a `curo://` code from Curo's Settings, Connections. What changed from curodav-sdk and why:
docs/decisions.md, D15. Each app shows only what its plugin shows: an app whose plugin is off on the server says so.

| App | Plugin | What it is for |
|---|---|---|
| Curodav Mini | Curodav (and Curonotes) | The secretary: tasks, calendar, habits, notes and files, with reminders and home screen widgets |
| Curoread | Curoread | Books and comics: the reader for EPUB, MOBI, AZW3, FB2, PDF and comics |
| Curofinn | Curofinn | Anime, films and series, with the player |
| Curosound | Curosound | Music player with playlists, lyrics, equaliser, sleep timer and a widget |
| Curocast | Curocast | Feeds and saved articles |
| Purse | Purse | Money: add an expense in seconds, even offline, with accounts, insights and widgets |

Curotrack has no phone app: its lists live on the web.

## Requirements

- Android 8.0 or newer.
- A Curo server (6.0.0-dev or newer), reachable over HTTPS; plain HTTP only at home addresses.

## Install

Until Curo 6 is released, install the APK of the app you want from this repository's builds (`apk/`), open it on the phone
and allow the install when Android asks. Updates install over the old version.

All the apps are signed with the same key. Mixing builds signed with different keys stops them from sharing a pairing.

## Connect to your server

1. In Curo, open Settings, then Connections.
2. Next to All phone apps, press Connect all.
3. In any Curo app, choose Scan QR code and point the phone at the code.

The app that reads the code gives every other installed Curo app its own access. The code is shown once. Each app can also be
connected, or removed, on its own.

## Build

You need JDK 17 and the Android SDK (platform 35). Put the SDK path in `local.properties` as `sdk.dir=...`, then:

```bash
./gradlew :apps:mini:assembleDebug
```

Replace `mini` with `plack` (Curoread and Curofinn), `sound` (Curosound), `feeds` (Curocast) or `purse`. Finished APKs are also copied to `apk/`.

Debug builds allow plain HTTP for a test server. Release builds need HTTPS. A release build is signed with `keystore.properties` at the repository root (`tools/make-signing-key.sh` creates it). Without it the release APK is left unsigned and will not install.

Run the tests with:

```bash
./gradlew testDebugUnitTest
```

## Layout

| Folder | Holds |
|---|---|
| `apps/` | One installable app per folder |
| `core/sdk` | The server client and pairing |
| `design-system` | Shared theme and components |
| `brand` | Icons and colour schemes, with the scripts that draw them |

The notes editor in `apps/mini/src/main/assets/editor` is built from `tools/editor-bundle` in the web app repository. Do not edit those files by hand.

## Licence

GNU Affero General Public License v3.0, the same as Curo. See [LICENSE](LICENSE). Bundled and linked third-party software is listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
