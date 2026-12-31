#!/usr/bin/env bash
# Makes a Curo release on main from dev, as one commit, without touching the working tree or the shared index (other threads
# work in this tree). Nothing is pushed: it prints the push command at the end.
#
#   scripts/release.sh 6.26.1228 "Curo 6"            builds main + tag v6.26.1228 from dev as it is now
#   scripts/release.sh 6.26.1228 "Curo 6" --check    only shows what it would write
#
# Versions (István 2026-12-27): MAJOR.YY.MMDD, the Curo number, the year's last two digits, then month and day without a
# leading zero (6.26.105 for 5 January); a second release the same day adds .1, .2. Decimal, so pip, uv and Android read it. The release notes come from docs/releases/VERSION.md (written beforehand,
# committed on dev); they open CHANGELOG.md in the release commit.
#
# What changes in the release commit only (dev keeps its own): VERSION, release.py's VERSION and TITLE, the version in the
# three pyproject.toml files (the desktop apps carry the Curo release number too), their uv.lock files and the desktop
# PKGBUILD, the update branch (curo-ctl and curo-update follow main), the deploy guide's clone line and
# CHANGELOG.md. Each Android app keeps its own version (android/release.properties, D52) and is released apart with android/tools/release.sh.
set -euo pipefail

version="${1:-}" title="${2:-}" check=0
[ "${3:-}" = --check ] && check=1
if ! [[ "$version" =~ ^[1-9][0-9]*\.[0-9]{2}\.(1[0-2]|[1-9])(0[1-9]|[12][0-9]|3[01])(\.[1-9][0-9]*)?$ ]] || [ -z "$title" ]; then
  echo "Usage: scripts/release.sh MAJOR.YY.MMDD[.N] \"Title\" [--check]   (Curo 6 on 28 December 2026: 6.26.1228)" >&2
  exit 2
fi
cd "$(git rev-parse --show-toplevel)"
notes="docs/releases/${version}.md"
git cat-file -e "dev:${notes}" 2>/dev/null || { echo "dev has no ${notes}: write the release notes there first." >&2; exit 1; }
git rev-parse -q --verify "refs/tags/v${version}" >/dev/null && { echo "Tag v${version} exists already." >&2; exit 1; }

dev="$(git rev-parse dev)"
parent=""
if git rev-parse -q --verify refs/remotes/origin/main >/dev/null; then parent="$(git rev-parse origin/main)"
elif git rev-parse -q --verify refs/heads/main >/dev/null; then parent="$(git rev-parse main)"; fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export GIT_INDEX_FILE="${work}/index"
git read-tree "$dev"

# put FILE (in the tree) with the content of stdin
put() {
  local blob mode
  blob="$(git hash-object -w --stdin)"
  mode="$(git ls-files -s -- "$1" | awk '{print $1}')"
  git update-index --add --cacheinfo "${mode:-100644},${blob},$1"
}
show() { git show "${dev}:$1"; }

printf '%s\n' "$version" | put VERSION
show webapp/src/release.py | sed -E "s/^VERSION = .*/VERSION = \"${version}\"/; s/^TITLE = .*/TITLE = \"${title//\//\\/}\"/" | put webapp/src/release.py
for f in pyproject.toml webapp/pyproject.toml desktop/pyproject.toml; do
  show "$f" | sed -E "0,/^version = /s/^version = .*/version = \"${version}\"/" | put "$f"
done
# the desktop's Arch package takes it from here; its .deb from the wheel's name
show desktop/packaging/arch/PKGBUILD | sed -E "s/^pkgver=.*/pkgver=${version}/; s/^pkgrel=.*/pkgrel=1/" | put desktop/packaging/arch/PKGBUILD
for f in uv.lock webapp/uv.lock desktop/uv.lock; do
  git cat-file -e "${dev}:${f}" 2>/dev/null || continue
  # only the entry of the project itself (source = editable/virtual), not dependencies
  show "$f" | python3 -I -c '
import re, sys
text, version = sys.stdin.read(), sys.argv[1]
def fix(m):
    block = m.group(0)
    if re.search(r"^source = \{ (editable|virtual) = \"\.\" \}", block, re.M):
        block = re.sub(r"^version = \".*\"", f"version = \"{version}\"", block, count=1, flags=re.M)
    return block
sys.stdout.write(re.sub(r"(?ms)^\[\[package\]\]\n.*?(?=^\[\[package\]\]|\Z)", fix, text))' "$version" | put "$f"
done
# the last fallback (no CURO_BRANCH, no branch recorded at install) becomes main
show scripts/ctl/common.sh | sed -E 's/^GIT_BRANCH="\$\{GIT_BRANCH:-dev\}"$/GIT_BRANCH="${GIT_BRANCH:-main}"/; s/^(# The branch updates come from: .*), else dev,$/\1, else main,/; s/^# which Curo is released from until Curo 6; main from then on\.$/# where Curo is released from (CURO_BRANCH=dev follows development)./' | put scripts/ctl/common.sh
show docs/DEPLOY.md | sed -E 's/clone -q -b dev /clone -q -b main /; s/brings new versions from the `dev` branch until Curo 6/brings new releases from `main`/' | put docs/DEPLOY.md
# the entries of earlier releases live on main only (dev's CHANGELOG never gets them), so build on main's when there is one
changelog() { if [ -n "$parent" ]; then git show "${parent}:CHANGELOG.md"; else show CHANGELOG.md; fi; }
{
  show CHANGELOG.md | sed -n '1,/^## \[/p' | sed '$d'
  printf '## [%s] %s\n\n' "$version" "$title"
  show "$notes" | sed '1{/^# /d}' | sed '/./,$!d'
  printf '\n'
  changelog | sed -n '/^## \[/,$p'
} | put CHANGELOG.md

tree="$(git write-tree)"
echo "Release ${version} \"${title}\" from dev $(git rev-parse --short "$dev"), on top of ${parent:-nothing (first commit on main)}."
echo "Files that differ from dev:"
git diff-tree -r --name-only "$dev" "$tree" | sed 's/^/  /'
git show "${tree}:scripts/ctl/common.sh" | grep -qx 'GIT_BRANCH="${GIT_BRANCH:-main}"' || { echo "The update branch was not switched to main; common.sh changed shape." >&2; exit 1; }
if [ "$check" -eq 1 ]; then
  echo "Check only: nothing written."
  exit 0
fi

msg="${version}: ${title}"
commit="$(git commit-tree "$tree" ${parent:+-p "$parent"} -m "$msg")"
git update-ref refs/heads/main "$commit" ${parent:+$(git rev-parse -q --verify refs/heads/main || true)}
git tag -a "v${version}" -m "$msg" "$commit"
echo
echo "main is now $(git rev-parse --short "$commit") \"${msg}\", tagged v${version}. The working tree was not touched."
echo "To check it in a clean copy:  git worktree add /tmp/curo-${version} main && (cd /tmp/curo-${version}/webapp && ./check.sh --full)"
echo "To publish (only with István's go):  git push origin main dev v${version}"
