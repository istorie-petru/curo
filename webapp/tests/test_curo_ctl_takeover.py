"""curo-ctl takeover (István 2026-12-27: Curo 6 replaces Curodav on his server for good, with a way back): Curodav's addresses on
its own tunnel lead to Curo's nginx, its old app hosts redirect to their path, its nginx site and services stop, the files the two
shared become Curo's; --undo puts every piece back from the record; a second run changes nothing; --check only reads.

A fake host in tmp_path: Curodav's tunnel config with a catch-all, its deploy.env, nginx sites, unit files as stubs, and systemctl,
cloudflared, nginx, curl and chown written down instead of run."""

import os
import subprocess
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"

TUNNEL = """tunnel: 1234-abcd
credentials-file: /etc/cloudflared/1234-abcd.json

ingress:
  - hostname: app.example.org
    service: http://127.0.0.1:8080
    originRequest:
      noTLSVerify: true
  - hostname: pineart.example.org
    service: http://localhost:8080
  - hostname: plack.example.org
    service: http://127.0.0.1:8000
  - hostname: git.example.org
    service: http://127.0.0.1:3000
  # Curo, beside Curodav (curo-ctl network setup)
  - hostname: curo.example.org
    service: http://127.0.0.1:8380
  - service: http_status:404
"""
UNITS = ("curodav.service", "curodav-watchdog.timer", "curodav-watchdog.service", "curodav-piper.service")


def _host(tmp_path):
    (tmp_path / "srv/curodav" / "shared").mkdir(parents=True)
    (tmp_path / "srv/curodav" / "shared" / "deploy.env").write_text("DOMAIN_APP=app.example.org\nAPP_PINEART=pineart.example.org\n")
    (tmp_path / "config.yml").write_text(TUNNEL)
    for d in ("systemd", "available", "enabled", "shared", "data/files"):
        (tmp_path / d).mkdir(parents=True, exist_ok=True)
    for u in UNITS:
        (tmp_path / "systemd" / u).write_text("[Unit]\n")
    (tmp_path / "available" / "curodav").write_text("server { listen 127.0.0.1:8080; }\n")
    (tmp_path / "enabled" / "curodav").symlink_to(tmp_path / "available" / "curodav")
    (tmp_path / "deploy.env").write_text("DOMAIN_APP=curo.example.org\nPROXY_MODE=beside\n")
    (tmp_path / "data" / "files" / "song.flac").write_bytes(b"fLaC")
    (tmp_path / "units-state").write_text("".join(f"{u} enabled active\n" for u in UNITS if u != "curodav-watchdog.service")
                                          + "curodav-watchdog.service disabled inactive\n")


def _run(tmp_path, script, check=True):
    """takeover's functions with every path in tmp_path and the outside tools written down to tmp_path/calls."""
    calls, state = tmp_path / "calls", tmp_path / "units-state"
    prelude = f"""
set -euo pipefail
CTL_PARTS='{SCRIPTS / "ctl"}'
for part in common core network apps extras adopt import mirror takeover; do source "$CTL_PARTS/$part.sh"; done
DEPLOY_ENV_FILE='{tmp_path / "deploy.env"}'
ENV_FILE='{tmp_path / ".env"}'
DATA_DIR='{tmp_path / "data"}'
CLOUDFLARED_CONFIG='{tmp_path / "config.yml"}'
CURODAV_BASE='{tmp_path / "srv/curodav"}'
CURODAV_DEPLOY_ENV='{tmp_path / "srv/curodav" / "shared" / "deploy.env"}'
SYSTEMD_DIR='{tmp_path / "systemd"}'
NGINX_AVAILABLE='{tmp_path / "available"}'
NGINX_ENABLED='{tmp_path / "enabled"}'
TAKEOVER_DIR='{tmp_path / "shared" / "takeover"}'
TAKEOVER_STATE="$TAKEOVER_DIR/state"
trusted_file() {{ [ -f "$1" ] && [ ! -L "$1" ]; }}
require_root() {{ :; }}
curodav_uid() {{ cat '{tmp_path / "curodav-uid"}' 2>/dev/null || id -u; }}  # the test's files stand for Curodav's until chown ran
BASE_DIR='{tmp_path / "srv" / "curo"}'
CURODAV_BIN_DIR='{tmp_path / "bin-local"}'; CURODAV_LIB_DIR='{tmp_path / "lib-local"}'; CURODAV_VAR_LIB='{tmp_path / "var-lib"}'; CURODAV_ETC='{tmp_path / "etc"}'
id() {{ if [ "${{1:-}}" = curodav ]; then return 0; fi; command id "$@"; }}
getent() {{ [ "$2" = curodav ]; }}
userdel() {{ echo "userdel $*" >> '{calls}'; }}
groupdel() {{ echo "groupdel $*" >> '{calls}'; }}
APP_USER=curo
log() {{ echo "==> $*"; }}
sleep() {{ :; }}
curl() {{ return 0; }}
nginx() {{ echo "nginx $*" >> '{calls}'; }}
cloudflared() {{ echo "cloudflared $*" >> '{calls}'; }}
chown() {{ echo "chown $*" >> '{calls}'; }}
mkdir -p '{tmp_path / "bin"}'; printf '#!/bin/sh\necho "chown $*" >> "%s"; echo 99999 > "%s"\n' '{calls}' '{tmp_path / "curodav-uid"}' > '{tmp_path / "bin" / "chown"}'; chmod +x '{tmp_path / "bin" / "chown"}'
PATH='{tmp_path / "bin"}':"$PATH"  # xargs runs chown as a program
say() {{ [ "$2" = --quiet ] || echo "$1"; }}
systemctl() {{
  echo "systemctl $*" >> '{calls}'
  local unit="${{@: -1}}"
  case "$1" in
    is-enabled) if grep -q "^$unit enabled" '{state}'; then say enabled "$2"; else say disabled "$2"; return 1; fi ;;
    is-active) if [ "$unit" = cloudflared.service ] || grep -q "^$unit [a-z]* active" '{state}'; then say active "$2"; else say inactive "$2"; return 1; fi ;;
    disable) sed -i "s/^$unit enabled active/$unit disabled inactive/; s/^$unit enabled/$unit disabled/" '{state}' ;;
    stop) sed -i "s/^$unit \\([a-z]*\\) active/$unit \\1 inactive/" '{state}' ;;
    enable) sed -i "s/^$unit disabled/$unit enabled/" '{state}' ;;
    start) sed -i "s/^$unit \\([a-z]*\\) inactive/$unit \\1 active/" '{state}' ;;
  esac
}}
"""
    done = subprocess.run(["bash", "-c", prelude + script], capture_output=True, text=True, timeout=60)
    if check:
        assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout + done.stderr


def test_check_lists_what_would_change_and_changes_nothing(tmp_path):
    _host(tmp_path)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file() and p.name not in ("calls", "chown")}
    out = _run(tmp_path, "takeover_check")
    for unit in UNITS:
        assert unit in out
    assert "https://app.example.org/  ->  Curo (the main address from now on)" in out
    assert "https://pineart.example.org/  ->  redirect to https://app.example.org/pineart" in out
    assert "https://plack.example.org/  ->  redirect to https://app.example.org/curofinn" in out
    assert "git.example.org" not in out  # not Curodav's
    assert "https://curo.example.org/  ->  Curo, as now" in out
    assert "8000 (Curodav), 8080 (its nginx)" in out and "is not changed or deleted" in out and "Nothing was changed" in out
    assert "files and folders" in out
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file() and p.name not in ("calls", "chown")} == before
    assert "systemctl disable" not in (tmp_path / "calls").read_text()


def test_takeover_leads_curodavs_addresses_to_curo_and_undo_gives_everything_back(tmp_path):
    _host(tmp_path)
    out = _run(tmp_path, "takeover_run 1")
    assert "Curo took over from Curodav" in out
    config = (tmp_path / "config.yml").read_text()
    assert config.count("service: http://127.0.0.1:8380") == 4 and "8080" not in config and ":8000" not in config
    assert "service: http://127.0.0.1:3000" in config and "noTLSVerify: true" in config and "http_status:404" in config
    site = (tmp_path / "available" / "curo-takeover").read_text()
    assert "server_name pineart.example.org;\n    return 301 https://app.example.org/pineart$request_uri;" in site
    assert "server_name app.example.org" not in site and (tmp_path / "enabled" / "curo-takeover").is_symlink()
    assert not os.path.lexists(tmp_path / "enabled" / "curodav") and (tmp_path / "available" / "curodav").is_file()
    assert (tmp_path / "deploy.env").read_text() == 'DOMAIN_APP="app.example.org"\nPROXY_MODE="takeover"\n'
    calls = (tmp_path / "calls").read_text()
    for unit in UNITS:
        assert f"systemctl disable --now {unit}" in calls
    assert "cloudflared tunnel --config" in calls and "systemctl restart cloudflared.service" in calls
    handed = next(line for line in calls.splitlines() if line.startswith("chown -h curo:curo "))
    assert str(tmp_path / "data" / "files" / "song.flac") in handed
    assert "curo.service" not in calls  # Curo is never restarted: nobody is signed out
    assert "took over from Curodav on" in _run(tmp_path, "takeover_status")

    again = _run(tmp_path, "takeover_run 1")  # a second run changes nothing
    assert "already took over" in again and (tmp_path / "config.yml").read_text() == config

    uid, gid = os.getuid(), os.getgid()
    (tmp_path / "calls").write_text("")
    out = _run(tmp_path, "takeover_undo 1")
    assert (tmp_path / "config.yml").read_text() == TUNNEL
    assert os.readlink(tmp_path / "enabled" / "curodav") == str(tmp_path / "available" / "curodav")
    assert not (tmp_path / "available" / "curo-takeover").exists() and not os.path.lexists(tmp_path / "enabled" / "curo-takeover")
    assert (tmp_path / "deploy.env").read_text() == 'DOMAIN_APP="curo.example.org"\nPROXY_MODE="beside"\n'
    calls = (tmp_path / "calls").read_text()
    assert f"chown -h {uid}:{gid} {tmp_path / 'data' / 'files' / 'song.flac'}" in calls
    for unit in ("curodav.service", "curodav-watchdog.timer", "curodav-piper.service"):
        assert f"systemctl enable {unit}" in calls and f"systemctl start {unit}" in calls
    assert "systemctl enable curodav-watchdog.service" not in calls  # it was not enabled before
    assert (tmp_path / "units-state").read_text().count("enabled active") == 3
    assert not (tmp_path / "shared" / "takeover").exists() and list((tmp_path / "shared").glob("takeover.undone-*"))
    assert "nothing to undo" in _run(tmp_path, "takeover_undo 1")
    assert "beside" in _run(tmp_path, "takeover_status")

    _run(tmp_path, "takeover_run 1")  # and over again, after the undo
    assert (tmp_path / "config.yml").read_text() == config


def test_a_tunnel_that_does_not_come_back_leaves_everything_as_it_was(tmp_path):
    _host(tmp_path)
    calls = tmp_path / "calls"
    out = _run(tmp_path, f"systemctl() {{ echo \"systemctl $*\" >> '{calls}'; [ \"$1\" != is-active ]; }}; (takeover_run 1) || echo refused", check=False)
    assert "refused" in out and "Nothing was changed" in out
    assert (tmp_path / "config.yml").read_text() == TUNNEL
    assert os.path.lexists(tmp_path / "enabled" / "curodav") and not (tmp_path / "available" / "curo-takeover").exists()
    assert not (tmp_path / "shared" / "takeover").exists()


def test_curo_must_answer_before_it_takes_curodavs_place(tmp_path):
    _host(tmp_path)
    out = _run(tmp_path, "curl() { return 7; }; (takeover_run 1) || echo refused", check=False)
    assert "refused" in out and "does not answer" in out and (tmp_path / "config.yml").read_text() == TUNNEL


def test_the_old_flag_points_at_takeover_and_network_keeps_the_routes_after_it():
    network = (SCRIPTS / "ctl" / "network.sh").read_text()
    assert "--take-over) err \"Curo replaces Curodav with 'sudo curo-ctl takeover'" in network
    assert 'curo-ctl takeover --undo\' gives Curodav its addresses back first' in network
    assert "takeover)" in (SCRIPTS / "curo-ctl").read_text()


def _old_curodav(tmp_path):
    """What István's server holds besides: the app's data with a song Curo shares by hard link, leftovers beside it, its commands."""
    _host(tmp_path)
    srv = tmp_path / "srv"
    (srv / "curo").mkdir()
    (srv / "curodav" / "shared" / "data").mkdir(parents=True)
    os.link(tmp_path / "data" / "files" / "song.flac", srv / "curodav" / "shared" / "data" / "song.flac")
    (srv / "curodav" / "shared" / "data" / "only-curodav.bin").write_bytes(b"x" * 4096)
    (srv / "curodav-books-rescue").mkdir()
    (srv / "curodav-books-rescue" / "a.epub").write_bytes(b"epub")
    (srv / "radicale").mkdir()
    (srv / "radicale.tar").write_bytes(b"tar")
    for d, name in (("bin-local", "curodav-ctl"), ("bin-local", "curodav-update"), ("etc/cron.d", "curodav-backup"), ("var-lib/curodav-watchdog", "misses")):
        (tmp_path / d).mkdir(parents=True, exist_ok=True)
        (tmp_path / d / name).write_text("x")
    return srv


def _final(tmp_path, answer="remove", extra=""):
    return _run(tmp_path, f"{extra}\n(takeover_final <<< '{answer}') || echo refused", check=False)


def test_final_check_lists_everything_that_would_go_and_changes_nothing(tmp_path):
    srv = _old_curodav(tmp_path)
    out = _run(tmp_path, "takeover_check; takeover_final_check")
    for d in ("srv/curodav ", "srv/curodav-books-rescue", "srv/radicale ", "srv/radicale.tar", "curodav-ctl", "cron.d/curodav-backup",
              "curodav.service", "the user and group curodav", "pct snapshot"):
        assert d in out, d
    assert "srv/curo " not in out and "of disk is freed" in out and "Only the container's snapshot" in out
    assert (srv / "curodav").is_dir() and (srv / "radicale.tar").exists() and (tmp_path / "config.yml").read_text() == TUNNEL


def test_final_check_speaks_on_a_server_with_no_radicale_and_no_unit_drop_ins(tmp_path):
    """The server's case (2026-12-28): no /srv/radicale*, so the last name the list tries does not exist. A trailing [ ] && echo
    failed the pipeline under pipefail and curo-ctl stopped without a word after the plain takeover list."""
    import shutil
    srv = _old_curodav(tmp_path)
    shutil.rmtree(srv / "radicale")
    (srv / "radicale.tar").unlink()
    out = _run(tmp_path, "takeover_check; takeover_final_check")
    assert "With --final, Curodav then goes for good" in out and "srv/curodav-books-rescue" in out and "of disk is freed" in out
    assert "radicale" not in out
    refused = _final(tmp_path, "no")
    assert "Type 'remove'" in refused or "Aborted" in refused, refused


def test_final_takes_over_then_removes_curodav_for_good_and_a_second_run_does_nothing(tmp_path):
    srv = _old_curodav(tmp_path)
    out = _final(tmp_path)
    assert "refused" not in out, out
    assert "Curo took over from Curodav" in out and "Curodav is gone" in out
    for gone in ("curodav", "curodav-books-rescue", "radicale", "radicale.tar"):
        assert not os.path.lexists(srv / gone), gone
    assert (srv / "curo").is_dir() and (tmp_path / "data" / "files" / "song.flac").read_bytes() == b"fLaC"  # Curo's link stays
    for u in UNITS:
        assert not (tmp_path / "systemd" / u).exists()
    assert not (tmp_path / "available" / "curodav").exists() and not (tmp_path / "bin-local" / "curodav-ctl").exists()
    assert not (tmp_path / "etc" / "cron.d" / "curodav-backup").exists() and not (tmp_path / "var-lib" / "curodav-watchdog").exists()
    calls = (tmp_path / "calls").read_text()
    assert "userdel curodav" in calls and "groupdel curodav" in calls
    assert "Curodav removed on" in _run(tmp_path, "takeover_status")
    assert "nothing to do" in _final(tmp_path)
    undo = _run(tmp_path, "(takeover_undo 1) || echo refused", check=False)
    assert "refused" in undo and "only the container's snapshot brings it back" in undo


def test_final_refuses_before_changing_anything(tmp_path):
    srv = _old_curodav(tmp_path)
    (srv / "curodav" / "shared" / "library").mkdir()
    cases = {
        "library": (f"echo 'CURO_LIBRARY_PATH={srv / 'curodav' / 'shared' / 'library'}' > '{tmp_path / '.env'}'", "--library=share"),
        "link": (f"ln -s '{srv / 'curodav-books-rescue' / 'a.epub'}' '{tmp_path / 'data' / 'files' / 'a.epub'}'", "Links in Curo lead into"),
        "curo down": ("curl() { return 7; }", "does not answer"),
        "word": ("", "Aborted"),
    }
    for name, (extra, reason) in cases.items():
        out = _final(tmp_path, "yes" if name == "word" else "remove", extra)
        assert "refused" in out and reason in out, (name, out)
        assert (srv / "curodav").is_dir() and (srv / "radicale.tar").exists() and (tmp_path / "config.yml").read_text() == TUNNEL, name
        assert not (tmp_path / "shared" / "takeover").exists(), name
        (tmp_path / ".env").unlink(missing_ok=True)
        (tmp_path / "data" / "files" / "a.epub").unlink(missing_ok=True)
