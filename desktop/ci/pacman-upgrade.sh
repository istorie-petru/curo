#!/bin/sh
# Install, upgrade and remove through pacman in a throwaway Arch container:
#   ci/pacman-upgrade.sh OLD.pkg.tar.zst NEW.pkg.tar.zst
# Installs the old package, gives a user a home the old version wrote (tests/upgrade/), upgrades to the new package, checks
# that today's command line reads that home (settings, waiting edits) and that the unit is the packaged one, then removes the
# package and checks nothing of it is left in /usr.
set -eu
cd "$(dirname "$0")/.."
RUN=$(command -v podman || command -v docker || true)
[ -n "$RUN" ] || { echo "needs podman or docker" >&2; exit 2; }
OLD=$(realpath "$1"); NEW=$(realpath "$2")
"$RUN" run --rm -v "$PWD:/src:ro" -v "$OLD:/pkgs/old.pkg.tar.zst:ro" -v "$NEW:/pkgs/new.pkg.tar.zst:ro" archlinux:latest sh -ec '
  pacman -Syu --noconfirm >/dev/null
  pacman -U --noconfirm /pkgs/old.pkg.tar.zst >/dev/null
  useradd -m t
  fixture=$(ls -d /src/tests/upgrade/*/ | tail -1)
  su t -c "python3 - $fixture" <<PY
import shutil, sqlite3, sys
from pathlib import Path
src, home = Path(sys.argv[1]), Path.home() / ".config" / "curodav"
for f in src.rglob("*"):
    if not f.is_file(): continue
    rel = f.relative_to(src)
    base = {"config": Path.home() / ".config/curodav", "data": Path.home() / ".local/share/curodav"}[rel.parts[0]]
    t = base.joinpath(*rel.parts[1:]); t.parent.mkdir(parents=True, exist_ok=True)
    if f.suffix == ".sql":
        c = sqlite3.connect(t.with_suffix(".sqlite")); c.executescript(f.read_text()); c.close()
    else:
        shutil.copy(f, t)
PY
  pacman -U --noconfirm /pkgs/new.pkg.tar.zst >/dev/null
  su t -c "CURO_NO_KEYRING=1 curo status" | tee /tmp/status
  grep -q "Waiting to send: 3" /tmp/status
  test -f /usr/lib/systemd/user/curo-desktop.service
  test ! -e /home/t/.config/systemd/user/curo-desktop.service
  name=$(pacman -Qqp /pkgs/new.pkg.tar.zst)
  files=$(pacman -Qlq "$name" | grep -v /$)
  pacman -R --noconfirm "$name" >/dev/null
  for f in $files; do test ! -e "$f" || { echo "left behind: $f"; exit 1; }; done
  test ! -e /usr/bin/curodav
  echo "install, upgrade, remove: passed"
'
