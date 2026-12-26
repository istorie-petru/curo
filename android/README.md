# Curo for Android

The phone apps of [Curo](../README.md), each with its own Curo server address; they install beside Curodav's apps
(ids `org.curo.*`) and pair with a `curo://` code from Curo's Settings, Connections. What changed from curodav-sdk and why:
docs/decisions.md, D15.

| App | What it is for |
|---|---|
| Curodav Mini | The secretary: tasks, calendar, habits, notes and files, with reminders and home screen widgets |
| Curoread | Books and comics: the reader for EPUB, MOBI, AZW3, FB2, PDF and comics (was Plack) |
| Curosound | Music player with playlists, lyrics, equaliser, sleep timer and a widget (was Sound) |
| Curocast | Feeds and saved articles (was Feeds) |
| Purse | Money: add an expense in seconds, even offline, with accounts, insights and widgets |

Build: `./gradlew assembleDebug` with Java 17 and the Android SDK (`local.properties`: `sdk.dir=...`).
The rest of this file is from curodav-sdk and still names the old apps in places.

## Requirements

- Android 8.0 or newer.
- Curodav server 5.1.6 or newer, reachable over HTTPS. Purse and the dictionary in Plack need 5.3.0.

## Install

The easiest way is Droid-ify (or F-Droid, Neo Store): open https://istorie-petru.github.io/curodav-sdk/ on the phone and press "Add to Droid-ify", or add the repository by hand with the address and fingerprint shown there. Droid-ify then installs every Curodav app and keeps it up to date.

You can also download the APK of the app you want from the releases page of this repository, open it on the phone and allow the install when Android asks. Updates install over the old version, from either place.

All the apps are signed with the same key. Mixing builds signed with different keys stops them from sharing a pairing.

## Connect to your server

1. In the web app, open Settings, then Connections.
2. Next to All phone apps, press Connect all.
3. In any Curodav app, choose Scan QR code and point the phone at the code.

The app that reads the code gives every other installed Curodav app its own access. The code is shown once. Each app can also be connected, or removed, on its own.

The [wiki](https://github.com/istorie-petru/curodav/wiki/Android-Apps) has more about each app.

## Build

You need JDK 17 and the Android SDK (platform 35). Put the SDK path in `local.properties` as `sdk.dir=...`, then:

```bash
./gradlew :apps:mini:assembleDebug
```

Replace `mini` with `plack`, `sound`, `pineart` or `purse`. Finished APKs are also copied to `apk/`.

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

GNU Affero General Public License v3.0, the same as the web app. See [LICENSE](LICENSE). Bundled and linked third-party software is listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
