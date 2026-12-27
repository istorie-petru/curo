#!/usr/bin/env bash
# Builds Curo for GNOME's two signed package repositories into one folder, ready for the packages branch (not published):
#   arch/x86_64/   curo.db (repo-add -s) and curo-desktop, curo-notes, curo-library .pkg.tar.zst, each with its .sig
#   debian/        a signed apt repository (packaging/repo/deb.py: no dpkg or reprepro needed)
#   curo-packages.asc  the public key users import
#
#   packaging/repo/build.sh [OUT]          OUT defaults to ~/.cache/curo-packages/site
#
# Signs with the "Curo packages" key: GNUPGHOME defaults to ~/.curo-signing/gnupg (copies in ~/Documents/Curo signing keys).
# Runs gently (nice 19). Publishing is a separate step with István's go: android/tools/fdroid.sh publish carries the whole
# packages branch, so put arch/ and debian/ beside fdroid/ there.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
desktop="$(cd "$here/../.." && pwd)"
out="$(realpath -m "${1:-$HOME/.cache/curo-packages/site}")"
export GNUPGHOME="${GNUPGHOME:-$HOME/.curo-signing/gnupg}"
key="${CURO_PACKAGES_KEY:-96890AF1846DBC4577904A0CD136362C43302596}"
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(git -C "$desktop" log -1 --format=%ct)}"

gpg --batch --list-secret-keys "$key" >/dev/null 2>&1 || { echo "No secret key $key in $GNUPGHOME" >&2; exit 1; }
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
# a clean copy: makepkg builds from the folder its PKGBUILD sits in (../..), and must not pick up a local .venv or dist/
tar -C "$desktop" --exclude=.venv --exclude=dist --exclude=build --exclude=__pycache__ --exclude='*.egg-info' -cf - . | tar -C "$work" -xf -

echo "==> Arch packages"
(cd "$work/packaging/arch" && PKGDEST="$work/pkg" BUILDDIR="$work/build" nice -n 19 makepkg --clean --cleanbuild --force \
  --sign --key "$key" >"$work/makepkg.log" 2>&1) || { tail -30 "$work/makepkg.log" >&2; exit 1; }
arch="$out/arch/x86_64"
rm -rf "$arch" && mkdir -p "$arch"
cp "$work"/pkg/*.pkg.tar.zst "$work"/pkg/*.pkg.tar.zst.sig "$arch/"
repo-add --quiet --sign --key "$key" "$arch/curo.db.tar.gz" "$arch"/*.pkg.tar.zst
# GitHub Pages serves no symlinks: the names pacman asks for are real copies
for f in curo.db curo.db.sig curo.files curo.files.sig; do
  if [ -L "$arch/$f" ]; then cp --remove-destination "$(readlink -f "$arch/$f")" "$arch/$f"; fi
done

echo "==> Debian packages"
wheel="$(ls "$work"/dist/*.whl)"
rm -rf "$out/debian"
nice -n 19 python3 "$here/deb.py" "$wheel" "$out/debian" --key "$key"

gpg --batch --armor --export "$key" >"$out/curo-packages.asc"
echo "==> Done: $out"
find "$out" -type f \( -name '*.pkg.tar.zst' -o -name '*.deb' -o -name 'curo.db' -o -name InRelease \) -printf '  %P (%s bytes)\n' | sort
