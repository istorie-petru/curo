#!/usr/bin/env bash
# The Curo F-Droid repo, so Droid-ify (or F-Droid, Neo Store) installs and updates every Curo app.
# It lives in fdroid/ of the `packages` branch of istorie-petru/curodesk, which the site workflow adds to Curo's GitHub Pages:
# https://istorie-petru.github.io/curodesk/fdroid/repo
#   tools/fdroid.sh key       makes the repo key once (István runs it) and prints the address and fingerprint
#   tools/fdroid.sh build     builds the repo in build/fdroid/pages/fdroid from the APKs of the newest releases
#   tools/fdroid.sh publish   build, then replace fdroid/ in the packages branch with it (pushes: needs István's go)
#   tools/fdroid.sh info      the address, the fingerprint and the link that adds the repo to Droid-ify
# The repo key signs only the index; the APKs keep their own key. Both stay in ~/.curodav-signing, never in git.
# tools/release.sh publish runs `tools/fdroid.sh publish` after the apps' GitHub releases. Each app keeps its own versions.
set -euo pipefail
cd "$(dirname "$0")/.."
OWNER=istorie-petru; REPO=curodesk; BRANCH=packages; DIR=fdroid
REPO_URL="https://$OWNER.github.io/$REPO/$DIR/repo"
KEEP=2   # releases offered per app: the newest, and the one before for a downgrade
KEYDIR=${CURODAV_SIGNING:-$HOME/.curodav-signing}
KEYSTORE=$KEYDIR/fdroid-repo.jks; KEYPROPS=$KEYDIR/fdroid-repo.properties; ALIAS=curodav-repo
WORK=build/fdroid
VENV=${XDG_CACHE_HOME:-$HOME/.cache}/curodav-fdroid/venv
java=${JAVA_HOME:-$HOME/Android/jdk-17.0.21.1+2}
[ -x "$java/bin/keytool" ] && export PATH="$java/bin:$PATH" && export JAVA_HOME="$java"
sdk=$(grep -E '^sdk.dir=' local.properties 2>/dev/null | cut -d= -f2- || true); sdk=${sdk:-${ANDROID_HOME:-$HOME/Android/Sdk}}

die() { echo "$*" >&2; exit 1; }
password() { grep -E '^password=' "$KEYPROPS" | cut -d= -f2-; }
fingerprint() {
  keytool -exportcert -keystore "$KEYSTORE" -alias "$ALIAS" -storepass "$(password)" 2>/dev/null \
    | sha256sum | cut -d' ' -f1 | tr a-f A-F
}
apksigner() {
  local a; a=$(ls -1d "$sdk"/build-tools/*/apksigner 2>/dev/null | sort -V | tail -1 || true)
  [ -n "$a" ] || a=$(command -v apksigner || true)
  [ -n "$a" ] || die "apksigner not found: install Android build-tools in $sdk"
  echo "$a"
}
fdroid() {
  if [ ! -x "$VENV/bin/fdroid" ]; then
    echo "Installing fdroidserver in $VENV (once)"
    python3 -m venv "$VENV" && "$VENV/bin/pip" -q install 'fdroidserver>=2.3,<3'
  fi
  "$VENV/bin/fdroid" "$@"
}
need_key() { [ -f "$KEYSTORE" ] && [ -f "$KEYPROPS" ] || die "No repo key: run tools/fdroid.sh key first."; }

info() {
  need_key
  local fp; fp=$(fingerprint)
  echo "Repo address: $REPO_URL"
  echo "Fingerprint:  $fp"
  echo "Add in Droid-ify: $REPO_URL?fingerprint=$fp"
  echo "  (or open fdroidrepos://$OWNER.github.io/$REPO/$DIR/repo?fingerprint=$fp on the phone)"
}

# Per app (D52), the APKs of its KEEP newest releases: the published ones (its own tags android-<app>-vX, and the shared
# android-vX tags from before, which held every app; plain vX tags are the server's) and the version in release.properties,
# built but maybe not tagged yet. Newest build folder of each.
APPS=(mini plack finn sound feeds purse pineart)
pick_apks() {
  local app current versions v d
  for app in "${APPS[@]}"; do
    current="$(grep -E "^$app.release=" release.properties | cut -d= -f2- | tr -d '[:space:]').$(grep -E '^web=' release.properties | cut -d= -f2- | tr -d '[:space:]')"
    versions=$({ git tag -l "android-$app-v[0-9]*" | sed "s/^android-$app-v//"; git tag -l 'android-v[0-9]*' | sed 's/^android-v//'; echo "$current"; } \
      | sort -uV | while read -r v; do ls -1d apk/"$v"-*/curo-"$app"-"$v".apk >/dev/null 2>&1 && echo "$v"; done | tail -"$KEEP")
    [ -n "$versions" ] || { echo "No APK of $app under apk/ (skipped)" >&2; continue; }
    for v in $versions; do
      d=$(ls -1 apk/"$v"-*/curo-"$app"-"$v".apk 2>/dev/null | sort | tail -1)
      echo "$d"
    done
  done
}

build() {
  need_key
  local signer pages; signer=$(apksigner); pages="$WORK/pages"
  rm -rf "$WORK"; mkdir -p "$WORK/repo/icons" "$pages"
  cp -r fdroid/metadata "$WORK/metadata"
  cp fdroid/repo-icon.png "$WORK/icon.png"   # fdroid copies it into repo/icons/
  local n=0; while IFS= read -r f; do [ -n "$f" ] && cp "$f" "$WORK/repo/" && n=$((n + 1)); done < <(pick_apks)
  [ "$n" -gt 0 ] || die "No release APKs found: run tools/release.sh build first."
  local pw; pw=$(password)
  umask 077
  cat > "$WORK/config.yml" <<EOF
repo_url: $REPO_URL
repo_name: Curo
repo_icon: icon.png
repo_description: >-
  Every Curodesk Android app: Mini, Library, Movies, Music, Feeds, Money and Art. They need your own Curodesk server, version 6 or newer.
archive_older: 0
apksigner: $signer
repo_keyalias: $ALIAS
keystore: $KEYSTORE
keystorepass: '$pw'
keypass: '$pw'
keydname: CN=Curodav F-Droid repo
EOF
  umask 022
  (cd "$WORK" && fdroid update --pretty)
  mkdir -p "$pages/$DIR"; mv "$WORK/repo" "$pages/$DIR/repo"
  local fp; fp=$(fingerprint)
  sed -e "s|@REPO_URL@|$REPO_URL|g" -e "s|@FINGERPRINT@|$fp|g" -e "s|@HOST_PATH@|$OWNER.github.io/$REPO/$DIR/repo|g" \
    fdroid/index.html > "$pages/$DIR/index.html"
  echo "Built $n APKs into $pages"
}

publish() {
  build
  local version origin pages="$WORK/pages" branch="$WORK/branch"
  version="$(date +%F)"
  origin="$(git remote get-url origin)"
  # The packages branch holds only the newest repos (fdroid/, and the desktop's arch/ and debian/): one commit, replaced
  # every release, so packages never pile up in history. The other folders are kept as they are.
  rm -rf "$branch"; mkdir -p "$branch"
  if git ls-remote --exit-code "$origin" "refs/heads/$BRANCH" >/dev/null 2>&1; then
    git -C "$branch" init -q && git -C "$branch" fetch -q --depth 1 "$origin" "$BRANCH" && git -C "$branch" checkout -q FETCH_HEAD
    rm -rf "$branch/.git"
  fi
  rm -rf "${branch:?}/$DIR"; cp -r "$pages/$DIR" "$branch/$DIR"
  git -C "$branch" init -q -b "$BRANCH"
  git -C "$branch" add -A
  git -C "$branch" -c user.name="$(git config user.name)" -c user.email="$(git config user.email)" \
    commit -q -m "Curo package repositories (F-Droid $version)"
  git -C "$branch" push -f "$origin" "$BRANCH"
  gh workflow run site.yml --repo "$OWNER/$REPO" --ref dev >/dev/null 2>&1 \
    && echo "The site is being rebuilt with the new repo (Actions > Site)." \
    || echo "Run the Site workflow on GitHub (Actions > Site > Run workflow) to serve the new repo; the daily run does it too."
  info
}

key() {
  [ -f "$KEYSTORE" ] && { echo "The repo key already exists: $KEYSTORE"; info; return; }
  mkdir -p "$KEYDIR"; chmod 700 "$KEYDIR"
  local pw; pw=$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')
  keytool -genkeypair -keystore "$KEYSTORE" -storetype PKCS12 -alias "$ALIAS" -keyalg RSA -keysize 4096 \
    -validity 36500 -storepass "$pw" -keypass "$pw" -dname "CN=Curodav F-Droid repo" >/dev/null
  printf 'password=%s\n' "$pw" > "$KEYPROPS"
  chmod 600 "$KEYSTORE" "$KEYPROPS"
  echo "Made $KEYSTORE. Back up both files in $KEYDIR: a new key means re-adding the repo on every phone."
  info
}

case "${1:-}" in
key) key ;; build) build ;; publish) publish ;; info) info ;;
*) sed -n 2,9p "$0"; exit 1 ;;
esac
