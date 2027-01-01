"""curo-ctl: the command tree, the old forms gone, and the helpers that edit deploy.env and the app's .env.

Nothing here needs root or touches /srv: the commands tried only parse, print or report, and the helpers are sourced with the
files pointed at a temporary folder.
"""

import os
import subprocess
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
CTL = SCRIPTS / "curo-ctl"


def _ctl(*args):
    return subprocess.run(["bash", str(CTL), *args], capture_output=True, text=True, timeout=60)


def _helpers(tmp_path, script):
    """Runs a bash snippet with the parts sourced and deploy.env and .env in tmp_path; root ownership is not asked for."""
    prelude = f"""
set -euo pipefail
CTL_PARTS='{SCRIPTS / "ctl"}'
for part in common core network apps extras adopt import mirror takeover; do source "$CTL_PARTS/$part.sh"; done
DEPLOY_ENV_FILE='{tmp_path / "deploy.env"}'
ENV_FILE='{tmp_path / ".env"}'
ADOPT_MARKER='{tmp_path / "ctl_adopted"}'
trusted_file() {{ [ -f "$1" ] && [ ! -L "$1" ]; }}
"""
    done = subprocess.run(["bash", "-c", prelude + script], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_every_part_file_parses():
    for path in [CTL, SCRIPTS / "curo-update", SCRIPTS / "install.sh", *sorted((SCRIPTS / "ctl").glob("*.sh"))]:
        done = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
        assert done.returncode == 0, f"{path.name}: {done.stderr}"


def test_help_names_each_part():
    done = _ctl("help")
    assert done.returncode == 0
    for words in ("network setup", "apps [list]", "voice install", "install all", "restart all", "login token"):
        assert words in done.stdout
    assert "radicale" not in done.stdout.lower()


def test_status_reports_every_part_without_root():
    done = _ctl("status")
    assert done.returncode == 0, done.stderr
    names = [line.split()[0] for line in done.stdout.splitlines() if line.strip()]
    for part in ("core", "firewall", "library", "ocr", "voice", "texign", "curotrack", "sound", "pineart"):
        assert part in names
    assert "radicale" not in names


def test_the_old_forms_are_gone():
    for args in (("install", "--dav"), ("install", "--voice"), ("install", "--library"), ("password-reset",), ("token",)):
        done = _ctl(*args)
        assert done.returncode == 2, args


def test_unknown_parts_and_actions_are_refused():
    assert _ctl("status", "nope").returncode == 2
    assert _ctl("install", "nope").returncode == 2
    assert _ctl("remove").returncode == 2
    assert _ctl("voice", "start").returncode == 2
    assert _ctl("apps", "add", "music", "music.example.com").returncode == 2
    assert _ctl("logs", "library").returncode == 2


def test_debian_13_and_ubuntu_24_04_are_supported_and_older_ones_stop(tmp_path):
    def check(text, allow=""):
        (tmp_path / "os-release").write_text(text)
        return subprocess.run(["bash", "-c", f"source '{SCRIPTS / 'ctl' / 'common.sh'}'; CURO_ALLOW_OLD_OS={allow} check_os '{tmp_path / 'os-release'}'"],
                              capture_output=True, text=True, timeout=30)

    for ok in ('ID=debian\nVERSION_ID="13"\n', 'ID=debian\nVERSION_ID="14"\n', 'ID=ubuntu\nVERSION_ID="24.04"\n', 'ID=ubuntu\nVERSION_ID="26.04"\n'):
        done = check(ok)
        assert done.returncode == 0 and "==>" not in done.stdout + done.stderr, ok
    for old in ('ID=debian\nVERSION_ID="12"\nPRETTY_NAME="Debian 12"\n', 'ID=ubuntu\nVERSION_ID="22.04"\nPRETTY_NAME="Ubuntu 22.04"\n'):
        done = check(old)
        assert done.returncode == 1 and "too old" in done.stderr, old
        assert check(old, "1").returncode == 0
    done = check('ID=fedora\nVERSION_ID="41"\nPRETTY_NAME="Fedora 41"\n')
    assert done.returncode == 0 and "neither Debian nor Ubuntu" in done.stdout


def test_a_question_nobody_answers_takes_its_default():
    out = subprocess.run(["bash", "-c", f"source '{SCRIPTS / 'ctl' / 'common.sh'}'; set -e; a=\"$(prompt_default Q yes)\"; b=\"$(prompt_default Q '')\"; echo \"[$a][$b]\""],
                         capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
    assert out.returncode == 0 and out.stdout.strip().endswith("[yes][]"), out.stderr


def test_install_takes_a_sign_in_only_from_a_variable():
    assert _ctl("install", "--user=anna").returncode == 2  # no password variable
    assert _ctl("install", "--user=anna", "--password-env=NOT_SET_ANYWHERE").returncode == 2
    assert _ctl("install", "--password-env=HOME").returncode == 2  # no user
    assert _ctl("install", "--guided", "--user=anna", "--password-env=HOME").returncode == 2


def test_the_one_line_installer_stops_before_touching_an_unsupported_machine(tmp_path):
    text = (SCRIPTS / "install.sh").read_text()
    assert text.rstrip().endswith('curo_install "$@"')  # a download cut short runs nothing
    assert "/dev/tty" in text and "--password-env=CURO_PASSWORD" in text  # the password never goes on a command line


def test_deploy_set_keeps_the_other_lines(tmp_path):
    (tmp_path / "deploy.env").write_text('DOMAIN_APP=app.example.org\nTUNNEL_NAME=curodav\n# a note\nPROXY_MODE="cloudflare"\n')
    out = _helpers(tmp_path, 'deploy_set TUNNEL_NAME home; deploy_set NEW_ONE yes; '
                             'echo "$(deploy_var DOMAIN_APP)|$(deploy_var TUNNEL_NAME)|$(deploy_var PROXY_MODE)|$(deploy_var NEW_ONE)"')
    assert out.strip() == "app.example.org|home|cloudflare|yes"
    text = (tmp_path / "deploy.env").read_text()
    assert "# a note" in text and text.count("TUNNEL_NAME=") == 1
    assert oct((tmp_path / "deploy.env").stat().st_mode & 0o777) == "0o600"


def test_env_vars_are_set_and_taken_out(tmp_path):
    (tmp_path / ".env").write_text('CC_DB_PATH=/x.sqlite\n# CC_PIPER_URL=\nCC_OCR_LANGS="eng+ron"\n')
    out = _helpers(tmp_path, 'set_env_var CC_PIPER_URL http://127.0.0.1:5150; unset_env_var CC_OCR_LANGS; '
                             'echo "$(env_var CC_PIPER_URL)|$(env_var CC_OCR_LANGS)|$(env_var CC_DB_PATH)"')
    assert out.strip() == "http://127.0.0.1:5150||/x.sqlite"


def test_web_apps_are_only_paths_under_the_main_address(tmp_path):
    """D31: 'apps' lists where each web app opens; there is no 'apps add' or 'apps remove' any more."""
    (tmp_path / "deploy.env").write_text("DOMAIN_APP=app.example.org\n")
    out = _helpers(tmp_path, 'row() { echo "$*"; }; apps_list')
    assert "main on https://app.example.org/" in out
    assert "sound path https://app.example.org/sound" in out and "pineart path https://app.example.org/pineart" in out
    from src import web_apps

    assert [line.split()[0] for line in out.splitlines()[1:]] == [web_apps.path(k).strip("/") for k, *_ in web_apps.APPS if k not in web_apps.PARTS]
    done = subprocess.run(["bash", str(CTL), "apps", "add", "sound", "sound.example.org"], capture_output=True, text=True, timeout=30)
    assert done.returncode != 0
    assert not (SCRIPTS.parent / "webapp" / "scripts" / "web_app_address.py").exists()
    for path in [CTL, *sorted((SCRIPTS / "ctl").glob("*.sh")), SCRIPTS.parent / "deploy" / "cloudflared" / "install-cloudflared.sh"]:
        assert "EXTRA_DOMAINS" not in path.read_text() and "apps_add" not in path.read_text(), path.name


def test_adopt_writes_down_a_host_set_up_by_hand(tmp_path):
    """A 5.4.0 host: deploy.env without PROXY_MODE, a tunnel renamed, a route added by hand and one to another service."""
    (tmp_path / "deploy.env").write_text('DOMAIN_APP=cd.example.org\nTUNNEL_NAME=curodav\n')
    (tmp_path / ".env").write_text("CC_RADICALE_USER=curodav\n")
    (tmp_path / "config.yml").write_text(
        "tunnel: abc-123\ningress:\n  - hostname: cd.example.org\n    service: http://127.0.0.1:8380\n"
        "  - hostname: sound.example.org\n    service: http://127.0.0.1:8380\n"
        "  - hostname: music.example.org   # by hand\n    service: http://127.0.0.1:8380\n"
        "  - hostname: ssh.example.org\n    service: ssh://localhost:22\n  - service: http_status:404\n")
    stubs = (f'require_root() {{ :; }}; CLOUDFLARED_CONFIG={tmp_path / "config.yml"}; ADOPT_MARKER={tmp_path / "adopted"}; '
             'tunnel_name_of() { echo home; }; ')
    out = _helpers(tmp_path, stubs + 'adopt_host 2>&1; for k in PROXY_MODE TUNNEL_NAME EXTRA_DOMAINS APP_SOUND RADICALE_USER; '
                                     'do echo "$k=$(deploy_var $k)"; done')
    assert "PROXY_MODE=cloudflare" in out and "TUNNEL_NAME=home" in out
    assert "EXTRA_DOMAINS=\n" in out and "APP_SOUND=\n" in out  # web apps have no host of their own (D31)
    assert "sound.example.org, music.example.org also lead here" in out
    assert "RADICALE_USER=\n" in out  # Radicale is retired: its user is no longer written down
    assert "ssh.example.org -> ssh://localhost:22" in out
    assert (tmp_path / "adopted").exists()
    # a second run finds nothing new
    again = _helpers(tmp_path, stubs + "adopt_host 2>&1")
    assert "nothing changed" in again


# --------------------------------------------------------------------- #
# Radicale's retirement on update (scripts/ctl/radicale.sh)
# --------------------------------------------------------------------- #

_OLD_SITE = """server {
    listen 127.0.0.1:8380;
    client_max_body_size 4100M;

    location = /radicale {
        return 301 /radicale/;
    }

    location /radicale/ {
        limit_req zone=curodav_radicale burst=40 nodelay;
        proxy_pass http://127.0.0.1:5232;
        proxy_set_header X-Script-Name /radicale;
    }

    location / {
        proxy_pass http://127.0.0.1:8000;
        # added by hand
        proxy_read_timeout 300s;
    }
}
"""


def _retire(tmp_path, runuser_ok=True):
    """A server with Radicale's folder: the import runs for real against a database in tmp_path."""
    from src import db

    with db.connect(tmp_path / "curodav.sqlite"):
        pass
    calendar = tmp_path / "radicale" / "collections" / "collection-root" / "curodav" / "calendar"
    calendar.mkdir(parents=True)
    (calendar / "a.ics").write_text(
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//t//EN\r\nBEGIN:VEVENT\r\nUID:from-phone\r\nDTSTAMP:20261201T100000Z\r\n"
        "LAST-MODIFIED:20261120T080000Z\r\nDTSTART:20261210T090000\r\nDTEND:20261210T100000\r\nSUMMARY:Dentist\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
    (tmp_path / ".env").write_text(f"CC_DB_PATH={tmp_path / 'curodav.sqlite'}\nCC_RADICALE_URL=http://127.0.0.1:5232/curodav/\nCC_AUTH_SECRET=keep\n")
    (tmp_path / "deploy.env").write_text("DOMAIN_APP=cd.example.org\nRADICALE_USER=curodav\n")
    runner = 'shift 3; "$@"' if runuser_ok else "return 1"
    stubs = (f'RADICALE_BASE={tmp_path / "radicale"}; BACKUP_DIR={tmp_path / "backups"}; '
             f'RADICALE_RETIRED_MARKER={tmp_path / "radicale_retired"}; CURRENT_LINK={SCRIPTS.parent}; NGINX_SITE={tmp_path / "none"}; '
             f'require_root() {{ :; }}; chown() {{ :; }}; has_unit() {{ return 1; }}; runuser() {{ {runner}; }}; ')
    return _helpers(tmp_path, stubs + "radicale_retire 2>&1")


def _retire_again(tmp_path):
    stubs = f'RADICALE_RETIRED_MARKER={tmp_path / "radicale_retired"}; '
    return _helpers(tmp_path, stubs + "radicale_retire 2>&1")


def _tls(tmp_path, days, old_versions):
    """network status's TLS row with openssl stubbed: a certificate ending in `days`, and these old versions accepted."""
    stub = (f'openssl() {{ case "$*" in *x509*) echo "notAfter=$(LC_ALL=C date -u -d "+{days} days 12 hours" "+%b %d %H:%M:%S %Y GMT")" ;; '
            f'*-tls1_1*) [ {int("1.1" in old_versions)} = 1 ] ;; *-tls1\\ *) [ {int("1.0" in old_versions)} = 1 ] ;; '
            '*) echo cert ;; esac; }; timeout() { shift; "$@"; }; ')
    return _helpers(tmp_path, stub + "tls_check app.example.org")


def test_tls_check_reports_days_left_and_old_versions(tmp_path):
    assert "good for 60 days; TLS 1.0 and 1.1 refused" in _tls(tmp_path, 60, ())
    assert "TLS 1.0 and TLS 1.1 is still accepted" in _tls(tmp_path, 60, ("1.0", "1.1"))
    assert "ends in 5 days" in _tls(tmp_path, 5, ())


def test_tls_check_survives_s_client_writing_after_x509_stopped_reading(tmp_path):
    """x509 leaves once it has the certificate; s_client writing on into the closed pipe (SIGPIPE) must not end curo-ctl."""
    stub = ('openssl() { case "$*" in *x509*) read -r _; echo "notAfter=$(LC_ALL=C date -u -d "+60 days 12 hours" "+%b %d %H:%M:%S %Y GMT")" ;; '
            '*-tls1*) false ;; *) yes cert | head -c 300000 ;; esac; }; timeout() { shift; "$@"; }; ')
    assert "good for 60 days" in _helpers(tmp_path, stub + "tls_check app.example.org")


BACKUP_STUBS = 'require_root() { :; }; restic_python() { echo "restic_python $*"; }; install() { shift 5; mkdir -p "$1"; }; restic() { :; }; '


def _backup(tmp_path, command):
    """A backup command on a pretend host; its exit code and what it said."""
    (tmp_path / "data").mkdir(exist_ok=True)
    (tmp_path / "current").mkdir(exist_ok=True)
    if not (tmp_path / "link").is_symlink():
        (tmp_path / "link").symlink_to(tmp_path / "current")
    out = _helpers(tmp_path, f"DATA_DIR='{tmp_path / 'data'}'; CURRENT_LINK='{tmp_path / 'link'}'; {BACKUP_STUBS} "
                             f"code=0; ( cmd_backup {command} ) 2>&1 || code=$?; echo \"exit $code\"")
    lines = out.strip().splitlines()
    return int(lines[-1].split()[1]), "\n".join(lines[:-1])


def test_differences_only_backups_are_set_up_listed_and_restored(tmp_path):
    assert _backup(tmp_path, "setup") == (0, "restic_python setup")
    assert _backup(tmp_path, "setup --existing") == (0, "restic_python setup --existing")
    assert _backup(tmp_path, "snapshots") == (0, "restic_python snapshots")
    assert _backup(tmp_path, "password") == (0, "restic_python password")
    assert _backup(tmp_path, "now") == (0, "restic_python now")
    code, said = _backup(tmp_path, "restore abc --live")
    assert code == 0 and said.endswith("restic_python restore abc --live") and "snapshot of now is made first" in said
    assert _backup(tmp_path, "restore latest") == (0, "restic_python restore latest")
    target = tmp_path / "other" / "back"
    assert _backup(tmp_path, f"restore abcd1234 --to '{target}'") == (0, f"restic_python restore abcd1234 --to {target}")
    for wrong in ("setup now", "restore", "restore a b", "restore a --to", "snapshots x", "password x"):
        assert _backup(tmp_path, wrong)[0] == 2, wrong


def test_a_snapshot_is_never_restored_into_the_live_data(tmp_path):
    code, said = _backup(tmp_path, f"restore latest --to '{tmp_path / 'data' / 'files' / 'x'}'")
    assert code == 1 and "live data" in said and "restic_python" not in said
    assert not (tmp_path / "data" / "files").exists()


CURODAV_TUNNEL = """tunnel: 1234-abcd
credentials-file: /etc/cloudflared/1234-abcd.json

ingress:
  - hostname: app.example.org
    service: http://127.0.0.1:8080
    originRequest:
      noTLSVerify: true
  - hostname: sound.example.org
    service: http://127.0.0.1:8080
  - service: http_status:404
"""


def _beside(tmp_path, script, config=CURODAV_TUNNEL):
    """beside_routes with Curodav's tunnel config in tmp_path and cloudflared/systemctl written down, never run."""
    (tmp_path / "config.yml").write_text(config)
    return _helpers(tmp_path, f"""
CLOUDFLARED_CONFIG='{tmp_path / "config.yml"}'
cloudflared() {{ echo "cloudflared $*" >> '{tmp_path / "calls"}'; }}
systemctl() {{ echo "systemctl $*" >> '{tmp_path / "calls"}'; }}
sleep() {{ :; }}
{script}
""")


def test_beside_curodav_curo_adds_its_host_and_keeps_every_curodav_route(tmp_path):
    _beside(tmp_path, "deploy_set DOMAIN_APP curo.example.org; deploy_set PROXY_MODE beside; beside_routes add; beside_routes add")
    config = (tmp_path / "config.yml").read_text()
    assert config.count("hostname: curo.example.org") == 1  # a second run changes nothing
    assert config.index("curo.example.org") < config.index("http_status:404")
    assert config.replace("  # Curo, beside Curodav (curo-ctl network setup)\n  - hostname: curo.example.org\n"
                          "    service: http://127.0.0.1:8380\n", "") == CURODAV_TUNNEL
    calls = (tmp_path / "calls").read_text()
    assert calls.count("systemctl restart cloudflared.service") == 1
    assert "cloudflared tunnel route dns 1234-abcd curo.example.org" in calls
    assert list(tmp_path.glob("config.yml.bak-curo-*"))


def test_beside_curodav_remove_gives_curodav_its_config_back(tmp_path):
    _beside(tmp_path, "deploy_set DOMAIN_APP curo.example.org;"
                      "beside_routes add; beside_routes remove")
    assert (tmp_path / "config.yml").read_text() == CURODAV_TUNNEL


def test_beside_curodav_never_takes_a_curodav_host(tmp_path):
    out = _beside(tmp_path, "deploy_set DOMAIN_APP app.example.org; (beside_routes add) 2>&1 || echo refused")
    assert "refused" in out and "already goes to http://127.0.0.1:8080" in out
    assert (tmp_path / "config.yml").read_text() == CURODAV_TUNNEL


def test_beside_curodav_suggests_curo_next_to_curodavs_address(tmp_path):
    out = _beside(tmp_path, f"CURODAV_DEPLOY_ENV='{tmp_path / 'none'}'; beside_suggest")
    assert out.strip() == "curo.example.org"


def test_every_update_fences_curo_in_so_it_never_freezes_the_server(tmp_path):
    """A heavy first pass after the import on István's server (a 2 GB container beside Curodav) took the whole container:
    Curo now gets a fixed share, smaller on a small machine. No MemoryHigh: it throttled Curo for the files it had read."""
    def limits(mb):
        (tmp_path / "meminfo").write_text(f"MemTotal: {mb * 1024} kB\n")
        return _helpers(tmp_path, f"""UNIT_FILE='{tmp_path / "curo.service"}'; LIMITS_DROPIN="$UNIT_FILE.d/10-limits.conf"
MEMINFO='{tmp_path / "meminfo"}'; systemctl() {{ echo "systemctl $*"; }}; beside_curodav() {{ true; }}
write_limits; write_limits; cat "$LIMITS_DROPIN"; warn_memory 2>&1""")
    out = limits(8192)
    assert out.count("systemctl daemon-reload") == 1, "unchanged limits need no reload"
    assert "MemoryHigh" not in out
    for line in ("MemoryMax=2048M", "MemorySwapMax=512M", "CPUQuota=150%", "IOWeight=30", "Nice=10",
                 "IOSchedulingClass=best-effort"):
        assert line in out
    assert "wants about" not in out
    small = limits(2048)
    assert "MemoryMax=1228M" in small and "2048 MB of memory" in small and "pct set" in small
    assert "write_limits" in (SCRIPTS / "ctl" / "core.sh").read_text().split('log "Restarting ${APP_NAME}.service..."')[0][-200:]


def test_the_unit_names_the_repository_as_a_web_address(tmp_path):
    out = _helpers(tmp_path, "web_url git@github-curo:istorie-petru/curodesk.git; web_url https://github.com/istorie-petru/curodesk.git; web_url ''")
    assert out.split() == ["https://github.com/istorie-petru/curodesk"] * 3


def test_every_update_writes_the_unit_again_with_temporary_files_on_the_disk(tmp_path):
    """The unit was written on install only, so a fix to it (the Documentation= address) never reached a server; and a
    container's /tmp in memory kept the backup's copy of the databases charged to Curo."""
    out = _helpers(tmp_path, f"""UNIT_FILE='{tmp_path / "curo.service"}'; TMP_DIR='{tmp_path / "tmp"}'; APP_USER="$(id -un)"
CURO_REPO_URL=git@github-curo:istorie-petru/curodesk.git; systemctl() {{ echo "systemctl $*"; }}; install() {{ mkdir -p "${{@: -1}}"; }}
write_unit; write_unit; cat "$UNIT_FILE" """)
    assert out.count("systemctl daemon-reload") == 1, "an unchanged unit needs no reload"
    assert "Documentation=https://github.com/istorie-petru/curodesk" in out
    assert f"Environment=TMPDIR={tmp_path / 'tmp'}" in out and f"ExecStartPre=-/usr/bin/find {tmp_path / 'tmp'} -mindepth 1 -delete" in out
    assert (tmp_path / "tmp").is_dir()
    before_restart = (SCRIPTS / "ctl" / "core.sh").read_text().split('log "Restarting ${APP_NAME}.service..."')[0][-200:]
    assert "write_unit" in before_restart and "write_limits" in before_restart


def test_status_says_a_new_public_name_is_not_in_dns_yet(tmp_path):
    (tmp_path / "deploy.env").write_text("DOMAIN_APP=curo.example.test\nPROXY_MODE=beside\n")
    out = _helpers(tmp_path, """unit_state() { echo running; }; http_code() { case "$1" in https://*) echo 000 ;; *) echo 200 ;; esac; }
tls_check() { :; }; row() { echo "$*"; }; resolves() { return 1; }; network_status""")
    assert "public waiting curo.example.test is not in DNS yet" in out
    out = _helpers(tmp_path, """unit_state() { echo running; }; http_code() { case "$1" in https://*) echo 502 ;; *) echo 200 ;; esac; }
tls_check() { :; }; row() { echo "$*"; }; resolves() { return 0; }; network_status""")
    assert "gives HTTP 502" in out


def test_a_question_answers_only_what_comes_after_it(tmp_path):
    """Away from a terminal nothing is dropped: the next line is the answer (or the default at the end of input)."""
    done = subprocess.run(["bash", "-c", f"source '{SCRIPTS / 'ctl' / 'common.sh'}'; prompt_default Host curo.example.test"],
                          input="curo.mine.test\n", capture_output=True, text=True, timeout=30)
    assert done.stdout.strip() == "curo.mine.test"


def test_the_firewall_lets_the_home_network_reach_curo_and_its_folder_sync(tmp_path):
    """István 2026-12-27: Curodav's firewall (ufw, deny incoming) let Curo's page in at home but dropped its folder sync on
    22100, so the desktop never found the server at home and Music waited for ever. Every update opens both, home only."""
    (tmp_path / ".env").write_text("CURO_SYNCTHING_PORT=22100\n")
    script = f"""RULES='{tmp_path / "rules"}'; touch "$RULES"; TARGET_PORT=8300
ufw() {{ if [ "$1" = status ]; then echo "Status: active"; cat "$RULES"; else shift 2; echo "$*" >> '{tmp_path / "added"}';
  echo "$9/$3 ALLOW $5" >> "$RULES"; fi; }}
home_access; home_access"""
    out = _helpers(tmp_path, script)
    added = (tmp_path / "added").read_text().splitlines()
    assert len(added) == 16, "four ports for each of four home ranges, and nothing again the second time"
    for proto, port in (("tcp", "8300"), ("tcp", "22100"), ("udp", "22100"), ("tcp", "2222")):
        assert f"allow proto {proto} from 192.168.0.0/16 to any port {port}" in " ".join(added).replace(" comment", "\n")
    assert not any("0.0.0.0/0" in a or "Anywhere" in a for a in added)
    assert out.count("folder sync on 22100 and its mirrors on 2222") == 1
    (tmp_path / ".env").write_text("")
    assert _helpers(tmp_path, "sync_port").strip() == "22000"


def test_the_pipe_reaches_curo_through_nginx_as_a_websocket(tmp_path):
    """The desktop's away-from-home pipe (/sync/pipe) is a WebSocket; nginx sent it on as a plain request, so Curo answered
    with the sign-in page. Its own location upgrades it, keeps it open, and every update puts a newer site in place."""
    site = (SCRIPTS.parent / "deploy" / "nginx" / "curo.nginx.conf.template").read_text()
    pipe = site[site.index("location = /sync/pipe"):site.index("location / {")]
    assert "proxy_set_header Upgrade $http_upgrade;" in pipe and "proxy_set_header Connection $curo_connection;" in pipe
    assert "proxy_read_timeout 1h;" in pipe and "map $http_upgrade $curo_connection" in site
    deploy = tmp_path / "deploy" / "nginx"
    deploy.mkdir(parents=True)
    (deploy / "curo.nginx.conf.template").write_text("new site\n")
    (deploy / "install-nginx.sh").write_text('echo "install-nginx beside=${NGINX_BESIDE:-0}"\n')
    (tmp_path / "deploy.env").write_text("PROXY_MODE=beside\n")
    sites = tmp_path / "sites"
    sites.mkdir()
    (sites / "curo").write_text("old site\n")
    script = f"""deploy_dir() {{ echo '{tmp_path / "deploy"}'; }}; nginx() {{ :; }}
NGINX_SITE='{sites / "curo"}' refresh_nginx_site"""
    assert "install-nginx beside=1" in _helpers(tmp_path, script)
    (sites / "curo").write_text("new site\n")
    assert "install-nginx" not in _helpers(tmp_path, script), "a site already up to date is left alone"
    core = (SCRIPTS / "ctl" / "core.sh").read_text()
    assert core.count("refresh_nginx_site\n    mirror_setup\n    home_access") == 2  # on every update, a redeploy or not


def test_status_says_whether_home_reaches_the_page_and_the_folder_sync(tmp_path):
    (tmp_path / ".env").write_text("CURO_SYNCTHING_PORT=22100\n")
    base = """TARGET_PORT=8300; id() { echo 0; }; row() { echo "$*"; }
ufw() { printf 'Status: active\\n\\n22/tcp ALLOW Anywhere\\n8300/tcp ALLOW 192.168.0.0/16 # curo at home\\n%b' "$EXTRA"; }
firewall_status 2>&1"""
    closed = _helpers(tmp_path, "EXTRA=''; " + base)
    assert "page 8300 open, folder sync 22100 closed, mirrors 2222 closed at home" in closed and "'curo-ctl update' opens port 22100" in closed
    assert "opens port 2222" in closed
    opened = _helpers(tmp_path, "EXTRA='22100 ALLOW 192.168.0.0/16\\n2222/tcp ALLOW 192.168.0.0/16\\n'; " + base)  # one added by hand, no protocol named
    assert "folder sync 22100 open, mirrors 2222 open at home" in opened and "cannot" not in opened


def test_the_mirrors_door_is_curos_own_and_set_up_on_every_update(tmp_path):
    """D33: Music, Books and Films by rsync over SSH through Curo's own sshd on 2222 (the machine's ssh stays as it is): one
    user whose shell is mirror-serve, keys only, its places filled in from where Curo lives."""
    (tmp_path / ".env").write_text("CURO_FILES_DIR=/data/files\n")
    deploy = SCRIPTS.parent / "deploy" / "mirror"
    out = _helpers(tmp_path, f"""DATA_DIR=/srv/curo/shared/data; install() {{ cp "${{@: -2:1}}" '{tmp_path}/put'; }}
mirror_rrsync() {{ echo /usr/bin/rrsync; }}
mirror_put '{deploy / "mirror-serve"}' '{tmp_path}/none' 0755; grep -E '^(MODULES|ROOTS|RRSYNC) =' '{tmp_path}/put'
mirror_put '{deploy / "sshd_config"}' '{tmp_path}/none' 0644; grep -E '^(Port|AuthorizedKeysCommand|AllowUsers|PasswordAuthentication) ' '{tmp_path}/put'""")
    assert 'MODULES = "/srv/curo/shared/data/mirror/modules.json"' in out and 'ROOTS = [r for r in "/srv/curo/shared/data:/data/files"' in out
    assert 'RRSYNC = "/usr/bin/rrsync"' in out and out.count("changed") == 2
    for line in ("Port 2222", "AuthorizedKeysCommand /usr/local/lib/curo/mirror-keys %u", "AllowUsers curo-mirror", "PasswordAuthentication no"):
        assert line in out
    import re

    assert not re.search(r"@[A-Z_]+@", (tmp_path / "put").read_text())  # every place filled in
    core = (SCRIPTS / "ctl" / "core.sh").read_text()
    assert "  mirror_setup\n  home_access" in core  # at install too


def test_media_streams_through_nginx_without_spooling_or_compression():
    """D33: a film or a song through the public address streams as the app sends it, Range and all; nginx neither spools it
    to its own temp files first (which held a seek back until the file was written) nor compresses it."""
    site = (SCRIPTS.parent / "deploy" / "nginx" / "curo.nginx.conf.template").read_text()
    rest = site[site.index("location / {"):]
    assert "proxy_max_temp_file_size 0;" in rest and "gzip off;" in rest and "proxy_read_timeout 1h;" in rest
    assert "proxy_set_header Range" not in rest  # nginx passes the client's Range and If-Range as they are


def test_an_install_checks_memory_and_disk_before_it_changes_anything(tmp_path):
    """A stranger's small box: under 1 GB of memory or 4 GB of free disk the install stops before anything is written, saying
    how to give it more; a 2 GB machine of Curo's own installs quietly, beside Curodav it warns; under 10 GB free it warns."""
    def run(mb, free_mb, beside):
        (tmp_path / "meminfo").write_text(f"MemTotal: {mb * 1024} kB\n")
        return _helpers(tmp_path, f"""MEMINFO='{tmp_path / "meminfo"}'; BASE_DIR='{tmp_path}/srv/curo'
df() {{ printf 'Filesystem 1024-blocks Used Available Capacity Mounted\\n/dev/x 1 1 {free_mb * 1024} 1%% /\\n'; }}
beside_curodav() {{ {"true" if beside else "false"}; }}
( preflight ) 2>&1 && echo rc=0 || echo "rc=$?" """)
    alone = run(2048, 20000, False)
    assert alone.strip() == "rc=0"
    beside = run(2048, 20000, True)
    assert "beside Curodav wants about 3072 MB" in beside and beside.strip().endswith("rc=0")
    tiny = run(768, 20000, False)
    assert "needs at least 1024 MB" in tiny and "Nothing was installed" in tiny and "pct set" in tiny and tiny.strip().endswith("rc=1")
    full = run(4096, 2000, False)
    assert "an install needs 4096 MB" in full and "pct resize" in full and full.strip().endswith("rc=1")
    tight = run(4096, 6000, False)
    assert "want 10240 MB or more" in tight and tight.strip().endswith("rc=0")
    install = (SCRIPTS / "ctl" / "core.sh").read_text().split("cmd_install() {", 1)[1]
    assert install.index("preflight") < install.index("self_install") < install.index("cmd_update --from-install")
    update = (SCRIPTS / "ctl" / "core.sh").read_text().split("cmd_update() {", 1)[1]
    assert "write_limits" in update  # the memory cap: at install too, through the update it runs


def test_doctor_finds_what_went_wrong_before_and_fixes_it_only_when_asked(tmp_path):
    """curo-ctl doctor: a set-property override that beats curo-ctl's limits, a stray drop-in, a day-old temporary file, an import's
    staging copy with nothing to continue, a firewall missing the mirrors' port and a resolver that still says "not found". It says
    each with its fix; with --fix the settings files go to a dated folder (with how to put them back), the rest is repaired."""
    control, unit, data, tmp, keep = (tmp_path / d for d in ("control", "unit", "data", "tmp", "keep"))
    (control / "curo.service.d").mkdir(parents=True)
    (control / "curo.service.d" / "50-MemoryHigh.conf").write_text("[Service]\nMemoryHigh=1500M\n")
    (tmp_path / "curo.service.d").mkdir()
    (tmp_path / "curo.service.d" / "10-limits.conf").write_text("# curo -- managed by curo-ctl\n[Service]\nMemoryMax=2048M\n")
    (tmp_path / "curo.service.d" / "20-mine.conf").write_text("[Service]\nNice=5\n")
    (tmp_path / "curo.service.d" / "override.conf").write_text("[Service]\nCPUQuota=50%\n")
    tmp.mkdir()
    (tmp / "old").write_text("x")
    os.utime(tmp / "old", (1, 1))
    data.mkdir()
    (data / "curo.sqlite.importing").write_text("x")
    (tmp_path / "resolv.conf").write_text("nameserver 192.168.1.1\n")
    (tmp_path / "deploy.env").write_text("DOMAIN_APP=curo.example.org\n")
    (tmp_path / ".env").write_text("CURO_SYNCTHING_PORT=22100\n")
    script = f"""source '{tmp_path}/doctor.sh'; APP_NAME=curo; UNIT_FILE='{tmp_path}/curo.service'; DOCTOR_CONTROL='{control}'; DOCTOR_KEEP_DIR='{keep}'
TMP_DIR='{tmp}'; DATA_DIR='{data}'; TARGET_PORT=8300; CURO_SYNCTHING_PORT=22100
require_root() {{ :; }}; systemctl() {{ echo "systemctl $*"; }}; home_access() {{ echo "home_access ran"; }}
ufw() {{ printf 'Status: active\\n8300/tcp ALLOW 192.168.0.0/16\\n22100 ALLOW 192.168.0.0/16\\n'; }}
getent() {{ [ "$2" = github.com ]; }}; dns_ask() {{ echo ok; }}; resolvectl() {{ echo "resolvectl $*"; }}
"""
    doctor = (SCRIPTS / "ctl" / "doctor.sh").read_text().replace("/etc/resolv.conf", str(tmp_path / "resolv.conf"))
    (tmp_path / "doctor.sh").write_text(doctor)
    looked = _helpers(tmp_path, script + "cmd_doctor 2>&1")
    assert "50-MemoryHigh.conf changes curo.service: MemoryHigh=1500M" in looked and "override.conf changes curo.service: CPUQuota=50%" in looked
    assert "20-mine.conf" not in looked and "10-limits.conf" not in looked
    assert "1 temporary file(s) older than a day" in looked and "staging copy with no import to continue" in looked
    assert "port(s) 2222 closed" in looked and "still says it is not" in looked and "Found 6 thing(s)" in looked
    assert (control / "curo.service.d" / "50-MemoryHigh.conf").exists() and (tmp / "old").exists() and "home_access ran" not in looked
    fixed = _helpers(tmp_path, script + "cmd_doctor --fix 2>&1")
    assert not (control / "curo.service.d" / "50-MemoryHigh.conf").exists() and not (tmp_path / "curo.service.d" / "override.conf").exists()
    assert len(list(keep.rglob("50-MemoryHigh.conf"))) == 1 and "put it back with: sudo mv" in fixed and "systemctl daemon-reload" in fixed
    assert not (tmp / "old").exists() and not (data / "curo.sqlite.importing").exists() and len(list(keep.rglob("curo.sqlite.importing"))) == 1
    assert "home_access ran" in fixed and "resolvectl flush-caches" in fixed
    (data / ".import-running").write_text("{}")
    (data / "curo.sqlite.importing").write_text("x")
    again = _helpers(tmp_path, script + "cmd_doctor 2>&1")
    assert "run the same 'curo-ctl import' command again" in again


def test_network_setup_says_how_to_check_the_address_from_outside(tmp_path):
    out = _helpers(tmp_path, "HEALTH_PATH=/health; outside_check curo.example.org; outside_check ''")
    assert "nslookup curo.example.org 1.1.1.1" in out
    assert "--resolve curo.example.org:443:ADDRESS https://curo.example.org/health" in out and "%{http_code}\\n" in out
    assert "router" in out and "remembers" in out and out.count("Check from outside") == 1
    network = (SCRIPTS / "ctl" / "network.sh").read_text()
    assert network.count("outside_check \"") == 2  # alone and beside Curodav


def test_update_channel_picks_where_updates_come_from_and_keeps_it(tmp_path):
    """curo-ctl update --channel=main|dev: kept in shared/branch (common.sh reads it back), used for this update at once, and left
    out of the arguments handed to the new release's curo-ctl (an older one does not know it). New hosts default to main."""
    def run(*args, env=""):
        return _helpers(tmp_path, f"""
SHARED_DIR='{tmp_path}'
require_root() {{ :; }}; refuse_during_preview() {{ :; }}; take_lock() {{ :; }}; cleanup_update() {{ :; }}
ensure_base_tools() {{ :; }}; secure_layout() {{ :; }}; chown() {{ :; }}
ensure_uv() {{ echo "branch=$GIT_BRANCH args=${{args[*]:-}}"; exit 0; }}
{env} cmd_update {' '.join(args)}""")
    out = run("--channel=main", "--force")
    assert "branch=main args=--force" in out and "Updates come from main" in out
    assert (tmp_path / "branch").read_text() == "main\n"
    assert "branch=dev args=" in run("--channel=dev")
    assert (tmp_path / "branch").read_text() == "dev\n"
    done = subprocess.run(["bash", "-c", f"source '{SCRIPTS / 'ctl' / 'core.sh'}'; cmd_update --channel=beta"], capture_output=True, text=True)
    assert done.returncode != 0
    assert 'GIT_BRANCH="${GIT_BRANCH:-main}"' in (SCRIPTS / "ctl" / "common.sh").read_text()
    assert 'CURO_BRANCH="${CURO_BRANCH:-main}"' in (SCRIPTS / "install.sh").read_text()


def test_the_import_opens_the_folder_sync_port_it_gives_curo():
    """The import sets CURO_SYNCTHING_PORT (22100 beside Curodav) after the install opened 22000: it lets home addresses reach
    the new port before Curo starts, so a fresh server needs no 'doctor --fix' for it."""
    body = (SCRIPTS / "ctl" / "import.sh").read_text()
    assert body.index("home_access") < body.index('log "Starting Curo..."')


def test_cloudflared_origin_is_read_from_the_inrelease_file_apt_keeps(tmp_path):
    """Cloudflare's repository is signed inline: apt keeps pkg.cloudflare.com_cloudflared_dists_any_InRelease, no _Release.
    Reading only _Release left cloudflared out of the automatic updates on a real server (2026-12-28)."""
    lists = tmp_path / "lists"
    lists.mkdir()
    (lists / "pkg.cloudflare.com_cloudflared_dists_any_InRelease").write_text(
        "-----BEGIN PGP SIGNED MESSAGE-----\nHash: SHA512\n\nOrigin: cloudflared\r\nLabel: cloudflared\nSuite: any\n")
    out = _helpers(tmp_path, f"source '{SCRIPTS / 'ctl' / 'system.sh'}'; APT_LISTS_DIR='{lists}' cloudflared_origin")
    assert out.strip() == "cloudflared"
    empty = tmp_path / "empty"
    empty.mkdir()
    assert _helpers(tmp_path, f"source '{SCRIPTS / 'ctl' / 'system.sh'}'; APT_LISTS_DIR='{empty}' cloudflared_origin || echo none").strip() == "none"


def test_update_and_its_dry_run_show_what_the_media_move_would_do():
    # MG-6: the media folders move at the first start of the new release, so the dry run (and the update, before the restart)
    # runs that release's read-only `media_places check` on the live database; it informs and never stops the update.
    core = (SCRIPTS / "ctl" / "core.sh").read_text()
    update = core.split("cmd_update() {", 1)[1].split("\ncmd_", 1)[0]
    dry, real = update.split("ensure_book_tools", 1)
    for part in (dry, real):
        assert 'check_migrations "$' in part and "media_preview" in part.split('check_migrations "$', 1)[1].split("\n", 2)[1]
    preview = core.split("media_preview() {", 1)[1].split("\n}\n", 1)[0]
    assert "media_places check" in preview and "|| warn" in preview and "exit" not in preview
