#!/usr/bin/env bash
# Each Curodesk Android app is released on its own, only when it changed (D52): Music can go to 5.6.0.0 Ephesus while Mini
# stays at 4.6.0.0 Delphi. Versions live in release.properties (<app>.release, .minServer, .released); an app whose
# released= is empty has a release in development.
#   tools/release.sh plan              every app's version, whether it has a release in development, and what changed in
#                                      its own folder and in the shared code since its last published release (changes nothing)
#   tools/release.sh start APP...      begins APP's next release: its number + 1, released= emptied (a local edit, commit it)
#   tools/release.sh build [APP...]    sets today's date for the apps in development (or the ones named) and builds their
#                                      release APKs, one at a time
#   tools/release.sh publish --yes [APP...]   for each built app that has no tag yet: tags android-<app>-vX, pushes the tag,
#                                      makes that app's GitHub release with its APK, then refreshes the F-Droid repo once
# APP is the key in the APK's name: mini plack finn sound feeds purse pineart (plack = Library, finn = Movies, one module).
# Publishing needs István's go. Build BEFORE publishing: every release carries its APK.
set -euo pipefail
cd "$(dirname "$0")/.."
APPS=(mini plack finn sound feeds purse pineart)
declare -A NAME=([mini]=Mini [plack]=Library [finn]=Movies [sound]=Music [feeds]=Feeds [purse]=Money [pineart]=Art)
declare -A TASK=([mini]=:apps:mini:assembleRelease [plack]=:apps:plack:assembleReadRelease [finn]=:apps:plack:assembleFinnRelease
  [sound]=:apps:sound:assembleRelease [feeds]=:apps:feeds:assembleRelease [purse]=:apps:purse:assembleRelease
  [pineart]=:apps:pineart:assembleRelease)
declare -A DIR=([mini]=apps/mini [plack]=apps/plack [finn]=apps/plack [sound]=apps/sound [feeds]=apps/feeds [purse]=apps/purse
  [pineart]=apps/pineart)
SHARED=(core design-system build.gradle.kts gradle settings.gradle.kts)
REPO=istorie-petru/curodesk
java=${JAVA_HOME:-$HOME/Android/jdk-17.0.21.1+2}

prop() { grep -E "^$1=" release.properties | head -1 | cut -d= -f2- | tr -d '[:space:]'; }
setprop() { sed -i "s/^$1=.*/$1=$2/" release.properties; }
web=$(prop web)
names=(); while IFS= read -r line; do line="${line%%#*}"; line="$(echo "$line" | xargs)"; [ -n "$line" ] && names+=("$line"); done < release-names.txt
known() { [ -n "${NAME[$1]:-}" ] || { echo "Unknown app '$1': one of ${APPS[*]}" >&2; exit 2; }; }
release() { prop "$1.release"; }
version() { echo "$(release "$1").$web"; }
city() { echo "${names[$(( ($(release "$1") - 1) % ${#names[@]} ))]}"; }
# The phone apps' tags are android-<app>-v...; android-v... are the releases before D52 that held every app; plain v... tags
# are the server's (v6.26.1228) in the same repository.
tag() { echo "android-$1-v$(version "$1")"; }
title() { echo "${NAME[$1]} $(version "$1") $(city "$1")"; }
# The newest published release that carried APP: its own tag, or a shared one from before D52.
last_tag() {
  { git tag -l "android-$1-v[0-9]*" | sed "s/^android-$1-v//"; git tag -l 'android-v[0-9]*' | sed 's/^android-v//'; } \
    | sort -V | tail -1 | while read -r v; do
      git rev-parse -q --verify "refs/tags/android-$1-v$v" >/dev/null && echo "android-$1-v$v" || echo "android-v$v"; done
}
# The apps to act on: those named, else those with a release in development (released= empty).
pick() {
  if [ $# -gt 0 ]; then for a in "$@"; do known "$a"; echo "$a"; done; return; fi
  for a in "${APPS[@]}"; do [ -z "$(prop "$a.released")" ] && echo "$a"; done
}

case "${1:-plan}" in
plan)
  for a in "${APPS[@]}"; do
    released=$(prop "$a.released"); last=$(last_tag "$a")
    if [ -z "$released" ]; then state="in development"; else state="released $released"; fi
    echo "== $(title "$a") ($a): $state, oldest server $(prop "$a.minServer")"
    if [ -n "$last" ]; then
      own=$(git rev-list --count "$last"..HEAD -- "${DIR[$a]}"); shared=$(git rev-list --count "$last"..HEAD -- "${SHARED[@]}")
      echo "   since $last: $own commits in ${DIR[$a]}, $shared in the shared code"
      [ "$own" -gt 0 ] && [ -n "$released" ] && echo "   it changed: tools/release.sh start $a"
    fi
    if [ -z "$released" ]; then
      grep -q "^## \[${NAME[$a]} $(version "$a")\]" CHANGELOG.md && echo "   CHANGELOG: [${NAME[$a]} $(version "$a")] found" \
        || echo "   CHANGELOG: no '## [${NAME[$a]} $(version "$a")] $(city "$a")' heading yet"
    fi
  done
  echo "Shared code reaches every app; start only the apps whose users get something from it."
  ;;
start)
  shift; [ $# -gt 0 ] || { echo "Name the apps: tools/release.sh start sound plack" >&2; exit 2; }
  for a in "$@"; do
    known "$a"
    if [ -z "$(prop "$a.released")" ]; then echo "$(title "$a") is already in development"; continue; fi
    setprop "$a.release" $(( $(release "$a") + 1 )); setprop "$a.released" ""
    echo "Started $(title "$a"): add '## [${NAME[$a]} $(version "$a")] $(city "$a")' to CHANGELOG.md and commit release.properties."
  done
  ;;
build)
  shift; apps=($(pick "$@"))
  [ ${#apps[@]} -gt 0 ] || { echo "No app is in development: tools/release.sh start APP first."; exit 1; }
  for a in "${apps[@]}"; do
    if [ -z "$(prop "$a.released")" ]; then setprop "$a.released" "$(date +%F)"; echo "$a.released=$(date +%F) set (commit it with the release)"; fi
    echo "== $(title "$a")"
    JAVA_HOME="$java" ./gradlew --max-workers="${GRADLE_WORKERS:-2}" "${TASK[$a]}"
  done
  JAVA_HOME="$java" ./gradlew --stop
  for a in "${apps[@]}"; do ls -1t apk/"$(version "$a")"-*/"curo-$a-$(version "$a").apk" 2>/dev/null | head -1 || true; done
  ;;
publish)
  [ "${2:-}" = "--yes" ] || { echo "Publishing pushes to GitHub: run with --yes after István's go."; exit 1; }
  shift 2
  git diff --quiet && git diff --cached --quiet || { echo "The tree has changes: commit the release first."; exit 1; }
  if [ $# -gt 0 ]; then apps=($(pick "$@")); else
    apps=(); for a in "${APPS[@]}"; do git rev-parse -q --verify "refs/tags/$(tag "$a")" >/dev/null || apps+=("$a"); done
  fi
  [ ${#apps[@]} -gt 0 ] || { echo "Every app's version is published already."; exit 1; }
  done_any=0
  for a in "${apps[@]}"; do
    v=$(version "$a"); t=$(tag "$a")
    [ -n "$(prop "$a.released")" ] || { echo "$(title "$a"): run tools/release.sh build $a first."; continue; }
    git rev-parse -q --verify "refs/tags/$t" >/dev/null && { echo "$t is published already"; continue; }
    f=$(ls -t apk/"$v"-*/"curo-$a-$v.apk" 2>/dev/null | head -1 || true)
    [ -n "$f" ] || { echo "No APK for $(title "$a"): run tools/release.sh build $a"; continue; }
    notes=$(mktemp); awk -v h="## [${NAME[$a]} $v]" 'index($0,h)==1{on=1;next} on&&/^## \[/{exit} on' CHANGELOG.md > "$notes"
    [ -s "$notes" ] || echo "Only $(title "$a") in its notes: CHANGELOG.md has no [${NAME[$a]} $v] section" >&2
    git tag -a "$t" -m "$(title "$a")"
    git push origin "$t"
    gh release create "$t" --repo "$REPO" --title "$(title "$a")" --notes-file "$notes" "$f"
    rm -f "$notes"; done_any=1
  done
  [ "$done_any" = 1 ] && { tools/fdroid.sh publish || echo "The F-Droid repo was not refreshed: run tools/fdroid.sh publish"; }
  ;;
*) sed -n 2,15p "$0"; exit 1 ;;
esac
