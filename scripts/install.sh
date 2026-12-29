#!/usr/bin/env bash
# Curo's one-line installer, for a computer that will run Curo all the time (a mini PC, an old laptop, a Raspberry Pi 4/5,
# a virtual machine or a rented server) with Debian 13 or Ubuntu 24.04 or newer on it:
#
#   curl -fsSL https://raw.githubusercontent.com/istorie-petru/curodesk/HEAD/scripts/install.sh | sudo bash
#
# It checks the machine, fetches Curo, asks three questions (your sign-in, reaching it from outside, the big extras) and
# installs it as a service that starts with the machine, updates itself safely and keeps its own backups. It ends by
# printing the address to open. Running it again on a machine that has Curo changes nothing.
#
# Settings for unusual cases, given before 'bash':  curl ... | sudo CURO_BRANCH=dev bash
#   CURO_REPO_URL     where Curo comes from (a fork or a private copy; default the public repository)
#   CURO_BRANCH       which branch is installed and later updated from (default main, the releases; dev follows development)
#   CURO_USERNAME, CURO_PASSWORD   the sign-in, for an install with nobody at the keyboard (no questions are asked then)
#   CURO_AUTOUPDATE=off            leave the system's automatic security updates as they are (they are turned on otherwise)
#   CURO_ALLOW_ANY_OS=1            try on a system other than Debian 13+/Ubuntu 24.04+ (unsupported)
#
# Everything is in a function that runs on the last line, so a download cut short runs nothing at all.
set -euo pipefail

curo_install() {
  local repo="${CURO_REPO_URL:-https://github.com/istorie-petru/curodesk.git}"
  local green='\033[0;32m' yellow='\033[1;33m' red='\033[0;31m' bold='\033[1m' nc='\033[0m'
  [ -t 1 ] || { green=''; yellow=''; red=''; bold=''; nc=''; }
  say()  { echo -e "${green}==>${nc} $*"; }
  note() { echo -e "${yellow}==>${nc} $*"; }
  stop() { echo -e "${red}==>${nc} $*" >&2; exit 1; }

  echo
  echo -e "  ${bold}Curo${nc}: your own secretary, on your own machine."
  echo

  # 1. The machine
  if [ "$(id -u)" -ne 0 ]; then
    stop "Curo installs as a system service, so this needs sudo:\n\n    curl -fsSL https://raw.githubusercontent.com/istorie-petru/curodesk/HEAD/scripts/install.sh | sudo bash\n"
  fi
  local id="" version="" name="this system"
  if [ -r /etc/os-release ]; then
    # shellcheck disable=SC1091
    id="$(. /etc/os-release; echo "${ID:-}")"; version="$(. /etc/os-release; echo "${VERSION_ID:-}")"
    # shellcheck disable=SC1091
    name="$(. /etc/os-release; echo "${PRETTY_NAME:-this system}")"
  fi
  local major="${version%%.*}" ok=0
  case "$id" in
    debian) [ "${major:-0}" -ge 13 ] 2>/dev/null && ok=1 ;;
    ubuntu) [ "${major:-0}" -ge 24 ] 2>/dev/null && ok=1 ;;
  esac
  if [ "$ok" -ne 1 ]; then
    if [ "${CURO_ALLOW_ANY_OS:-}" = "1" ]; then
      note "${name} is not one Curo is tested on (Debian 13 or newer, Ubuntu 24.04 or newer); going on because CURO_ALLOW_ANY_OS=1."
      export CURO_ALLOW_OLD_OS=1
    else
      stop "Curo needs Debian 13 or newer, or Ubuntu 24.04 or newer, and this is ${name}.\n    On Windows, macOS, a NAS or anything else, use Docker instead: see docs/INSTALL.md, \"With Docker\"."
    fi
  fi
  command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ] \
    || stop "This system does not run systemd (a container, or WSL without systemd). Use Docker instead: docs/INSTALL.md, \"With Docker\"."
  case "$(uname -m)" in
    x86_64 | amd64 | aarch64 | arm64) ;;
    *) stop "Curo runs on 64-bit PCs and 64-bit ARM (Raspberry Pi 4 and 5 with a 64-bit system); this is $(uname -m)." ;;
  esac
  local mem_mb free_mb
  mem_mb="$(awk '/^MemTotal:/ {print int($2 / 1024)}' /proc/meminfo 2>/dev/null || echo 0)"
  [ "${mem_mb:-0}" -ge 900 ] || note "This machine has ${mem_mb} MB of memory; Curo wants 1 GB or more and may be slow."
  mkdir -p /srv
  free_mb="$(df -Pm /srv | awk 'NR == 2 {print $4}')"
  [ "${free_mb:-0}" -ge 3000 ] || stop "Curo needs about 3 GB free for itself and its updates, and /srv has ${free_mb} MB. Free some space first."

  # 2. Already here?
  if [ -e /srv/curo/current ]; then
    say "Curo is already installed here, so nothing was changed."
    echo "    Update it:        sudo curo-update"
    echo "    See how it is:    sudo curo-ctl status"
    echo "    Forgot the password: sudo curo-ctl login reset"
    exit 0
  fi

  # 3. Curo itself
  say "Getting what the installer needs (git, curl)..."
  if ! command -v git >/dev/null 2>&1 || ! command -v curl >/dev/null 2>&1; then
    apt-get update -qq
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends git curl ca-certificates >/dev/null
  fi
  local tmp
  tmp="$(mktemp -d /tmp/curo-install.XXXXXX)"
  export CURO_BRANCH="${CURO_BRANCH:-main}"  # the branch curo-ctl installs and updates from: main, the releases
  say "Fetching Curo..."
  local try
  for try in 1 2 3; do
    git clone -q --depth 1 --branch "${CURO_BRANCH}" "$repo" "$tmp/curo" 2>/dev/null && break
    rm -rf "$tmp/curo"
    [ "$try" -lt 3 ] && { note "GitHub did not answer, trying again in $((try * 5)) seconds..."; sleep $((try * 5)); }
  done
  [ -x "$tmp/curo/scripts/curo-ctl" ] || stop "Could not fetch Curo from ${repo}. Check the machine's internet connection and run the same line again."
  export CURO_REPO_URL="$repo"

  # 4. The install: three questions first, then it runs on its own (a few minutes; longer with the extras)
  trap 'echo; echo -e "${red}==>${nc} The install stopped at the step above. Fix what it says and run the same line again: it carries on where it"; echo "    stopped. Help: https://github.com/istorie-petru/curodesk/blob/HEAD/docs/INSTALL.md#if-something-goes-wrong"' ERR
  if [ -n "${CURO_USERNAME:-}" ] && [ -n "${CURO_PASSWORD:-}" ]; then
    say "Installing Curo with the sign-in given (${CURO_USERNAME}); no questions."
    "$tmp/curo/scripts/curo-ctl" install --user="$CURO_USERNAME" --password-env=CURO_PASSWORD </dev/null
  elif [ -r /dev/tty ] && { : </dev/tty; } 2>/dev/null; then
    # The script itself came down a pipe, so the questions are read from the keyboard.
    "$tmp/curo/scripts/curo-ctl" install --guided </dev/tty
  else
    note "Nobody is at the keyboard, so no sign-in was made. Until you make one, the first person to open Curo's address makes it."
    note "On a machine others can reach, give CURO_USERNAME and CURO_PASSWORD instead, or make it now on the setup page."
    "$tmp/curo/scripts/curo-ctl" install </dev/null
  fi
  trap - ERR
  rm -rf "$tmp"
  # A machine left alone for a year must stay safe: the system's security updates install themselves (never a reboot).
  if [ "${CURO_AUTOUPDATE:-on}" = on ]; then
    # apt may still be busy with its own daily run right after a big install: one more try a little later
    if curo-ctl system autoupdate on >/tmp/curo-autoupdate.log 2>&1 || { sleep 20; curo-ctl system autoupdate on >/tmp/curo-autoupdate.log 2>&1; }; then
      say "The system's security updates now install themselves every day, never with a reboot ('sudo curo-ctl system autoupdate off' stops that)."
    else
      note "Automatic security updates could not be turned on (/tmp/curo-autoupdate.log says why); 'sudo curo-ctl system autoupdate on' tries again."
    fi
  fi

  # 5. What now
  local ip
  ip="$(hostname -I 2>/dev/null | awk '{print $1}')"
  echo
  echo -e "  ${bold}Curo is running.${nc} Open it from any device on this network:"
  echo
  echo -e "      ${bold}http://${ip:-this-machine}:8300/${nc}"
  echo
  echo "  Next, all in the browser: sign in, choose what Curo shows in Settings, Plugins,"
  echo "  and pair your phone in Settings, Connections."
  echo
  echo "  Away from home it needs a web address (your own domain, through Cloudflare, free):"
  echo "      sudo curo-ctl network setup --domain=curo.example.com"
  echo "  Backups are made by themselves three times a day; a second disk keeps copies with:"
  echo "      sudo curo-ctl backup disk /mnt/your-disk"
  echo "  Updates:        sudo curo-update            How it is:    sudo curo-ctl status"
  echo "  The whole guide: https://github.com/istorie-petru/curodesk/blob/HEAD/docs/INSTALL.md"
  echo
}

curo_install "$@"
