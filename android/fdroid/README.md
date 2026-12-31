# F-Droid repo

The Curo phone apps (Curodav Mini, Curoread, Curofinn, Curosound, Curocast, Purse) as an F-Droid repo, so Droid-ify, F-Droid
or Neo Store install and update them: https://istorie-petru.github.io/curodesk/fdroid/ (the page has an "Add to Droid-ify"
button, the address and the fingerprint). It lives in `fdroid/` of the `packages` branch, which the Site workflow puts into
Curo's GitHub Pages next to the website (and, later, the desktop's `arch/` and `debian/` repositories).

- `metadata/<package>.yml` holds each app's name, summary, description and links; `metadata/<package>/en-US/icon.png` its
  512 px icon (cut from `brand/out/app-icons.svg`).
- `repo-icon.png` is the repo's own icon, `index.html` the landing page (`@REPO_URL@`, `@FINGERPRINT@` and `@HOST_PATH@` are
  filled in).
- The repo key is `~/.curodav-signing/fdroid-repo.jks` with `fdroid-repo.properties` (never in git; back them up: a new key
  means re-adding the repo on every phone). It signs only the index; the APKs keep their own key
  (`~/.curodav-signing/curodav-release.jks`, named in `android/keystore.properties`), the same one as Curodav's apps.
- `tools/release.sh build [app...]` builds the release APKs of the apps in development into `apk/<version>-<date>/`
  (`curo-<app>-<version>.apk`; each app has its own version, D52).
- `tools/fdroid.sh build` puts each app's APKs of its two newest releases (its tags `android-<app>-v*` and the shared
  `android-v*` from before, plus its version in `release.properties`) into `build/fdroid/pages/fdroid` and runs `fdroid update` (fdroidserver is installed once in
  `~/.cache/curodav-fdroid/venv`; apksigner comes from the SDK's build-tools).
- `tools/fdroid.sh publish` builds, replaces `fdroid/` in the `packages` branch (one commit, so APKs never pile up in
  history) and starts the Site workflow. `tools/release.sh publish --yes` runs it after the apps' GitHub releases. Both push:
  only with István's go.
