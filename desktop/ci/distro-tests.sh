#!/bin/sh
# Runs the desktop tests on Arch and Debian 13 in throwaway containers (podman, or docker), the window tests on
# the hidden display where the distribution's libadwaita is new enough (1.9). CI runs this on every commit; by hand:
#   ci/distro-tests.sh            both
#   ci/distro-tests.sh debian:13  one
set -eu
cd "$(dirname "$0")/.."
RUN=$(command -v podman || command -v docker || true)
[ -n "$RUN" ] || { echo "needs podman or docker" >&2; exit 2; }
IMAGES="${*:-archlinux:latest debian:13}"  # libadwaita 1.7+ (README): Debian 12 has 1.2
ARCH_DEPS="python python-pytest python-gobject python-mutagen python-cryptography python-textual python-pillow gtk4 libadwaita gtksourceview5
  evolution-data-server libnotify syncthing gstreamer gst-plugins-base gst-plugins-good dbus nautilus python-nautilus"
DEB_DEPS="python3 python3-pytest python3-gi python3-mutagen python3-cryptography python3-textual python3-pil gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-gtksource-5
  gir1.2-ecal-2.0 gir1.2-ebook-1.2 gir1.2-edataserver-1.2 evolution-data-server libnotify-bin syncthing gir1.2-gstreamer-1.0
  gstreamer1.0-plugins-base gstreamer1.0-plugins-good libgtk-4-bin dbus-daemon"
# one line each: the list is pasted into the container's shell, where a line break would end the install command
ARCH_DEPS=$(echo $ARCH_DEPS)
DEB_DEPS=$(echo $DEB_DEPS)
# CURO_SPEED: on (default) runs the speed limits with the rest, off leaves them out, only runs just them; the CURO_LIMIT_*
# and CURO_SPEED_PAUSE values go along into the container (.github/workflows/desktop-speed.yml)
SPEED=""
for name in CURO_SPEED CURO_SPEED_PAUSE CURO_LIMIT_WINDOW CURO_LIMIT_PAGE CURO_LIMIT_START CURO_LIMIT_SEARCH CURO_LIMIT_RSS; do
  eval "value=\${$name:-}"
  [ -z "$value" ] || SPEED="$SPEED $name=$value"
done
ONLY=""
[ "${CURO_SPEED:-on}" = only ] && ONLY="tests/test_speed.py"
status=0
for image in $IMAGES; do
  case "$image" in
    arch*) setup="pacman -Syu --noconfirm --needed $ARCH_DEPS >/dev/null" ;;
    *) setup="apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq $DEB_DEPS >/dev/null" ;;
  esac
  echo "== $image"
  if "$RUN" run --rm -v "$PWD:/src:ro" "$image" sh -ec "
      $setup
      cp -r /src /work && cd /work
      useradd -m t && chown -R t /work
      su t -c '$SPEED PYTHON=python3 sh scripts/check.sh -p no:cacheprovider $ONLY'"; then
    echo "== $image: passed"
  else
    echo "== $image: FAILED"; status=1
  fi
done
exit $status
