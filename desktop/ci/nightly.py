"""The nightly run: a throwaway Curo server and two desktops on one machine, connected with real codes, syncing a task
through the API and a note through Syncthing both ways. Everything is private: its own ports, homes, databases and session
buses; nothing of the person's own Curo, Syncthing or GNOME is touched. Stops everything it started, also on failure.

    python ci/nightly.py <path to the server's webapp folder> [port]
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
PY = str(HERE / ".venv" / "bin" / "python") if (HERE / ".venv").exists() else sys.executable
PASSWORD = "nightly-pass"
started: list[subprocess.Popen] = []


def say(text: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {text}", flush=True)


def wait(what: str, check, limit: float = 120) -> None:
    end = time.monotonic() + limit
    while time.monotonic() < end:
        try:
            if check():
                return
        except Exception:  # noqa: BLE001  not up yet
            pass
        time.sleep(1)
    raise SystemExit(f"FAILED: {what} within {limit:.0f} s")


def server_up(port: int) -> bool:
    """Any answer will do, a 401 too: it means the server is listening."""
    import urllib.error

    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/server", timeout=3):
            return True
    except urllib.error.HTTPError:
        return True


def server_py(webapp: Path, db: str, code: str) -> str:
    out = subprocess.run([str(webapp.parent / ".venv" / "bin" / "python"), "-c", code], cwd=webapp, capture_output=True,
                         text=True, check=True, env=dict(os.environ, PYTHONPATH="src", CC_DB_PATH=db))
    return out.stdout.strip()


def desktop(home: Path, n: int) -> dict[str, str]:
    return dict(os.environ, CURO_HOME=str(home), CURO_NO_KEYRING="1", CURO_AUDIO_SINK="fakesink",
                CURO_SYNCTHING_GUI_PORT=str(8600 + n), CURO_SYNCTHING_PORT=str(22600 + n), PYTHONPATH=str(HERE / "src"))


def on_desktop(env: dict[str, str], code: str) -> str:
    out = subprocess.run(["dbus-run-session", "--", PY, "-c", code], env=env, capture_output=True, text=True, timeout=180)
    if out.returncode:
        raise SystemExit(f"FAILED on a desktop:\n{out.stdout}\n{out.stderr}")
    return out.stdout.strip()


def main(webapp: Path, port: int) -> Path:
    root = Path(tempfile.mkdtemp(prefix="curodav-nightly-"))
    db = f"/tmp/curodav-preview-{port}/curodav.sqlite"
    say(f"server on {port}")
    env = dict(os.environ, CC_SYNCTHING_PORT="22590", CC_SYNCTHING_GUI_PORT="8590")
    started.append(subprocess.Popen(["nice", "./run.sh", "preview", str(port)], cwd=webapp, env=env, start_new_session=True,
                                    stdout=open(root / "server.log", "w"), stderr=subprocess.STDOUT))
    wait("the server answers", lambda: server_up(port), 300)
    server_py(webapp, db, f"import sqlite3; from src import auth; c=sqlite3.connect('{db}'); c.row_factory=sqlite3.Row; "
                          f"auth.set_persisted_credentials(c, 'nightly', '{PASSWORD}'); c.commit()")
    envs = []
    for n, name in ((1, "Desk A"), (2, "Desk B")):
        code = server_py(webapp, db, f"import sqlite3; from src import sync_computers as s; c=sqlite3.connect('{db}'); "
                                     f"c.row_factory=sqlite3.Row; print(s.new_code(c)); c.commit()")
        e = desktop(root / f"desk{n}", n)
        envs.append(e)
        say(f"{name} connects")
        on_desktop(e, "from curo_desktop import config, connect\n"
                      f"connect.connect('127.0.0.1:{port}', '{code}', '{PASSWORD}', '{name}')\n"
                      "cfg = config.load(); cfg.folders = {'notes': 'keep'}; config.save(cfg)")
    say("a task made on A reaches B")
    on_desktop(envs[0], "from curo_desktop import config, tokens\nfrom curo_desktop.api import connect\n"
                        "from curo_desktop.cache import Cache\nfrom curo_desktop.secretary import sync\n"
                        "c = Cache(); c.create('tasks', {'title': 'Nightly task'}); cfg = config.load()\n"
                        "sync.sync(connect(cfg.server, tokens.load()), c)")
    got = on_desktop(envs[1], "import json\nfrom curo_desktop import config, tokens\nfrom curo_desktop.api import connect\n"
                              "from curo_desktop.cache import Cache\nfrom curo_desktop.secretary import sync\n"
                              "c = Cache(); cfg = config.load(); sync.sync(connect(cfg.server, tokens.load()), c)\n"
                              "print(json.dumps([t['title'] for t in c.items('tasks')]))")
    if "Nightly task" not in json.loads(got.splitlines()[-1]):
        raise SystemExit("FAILED: B doesn't have A's task")
    say("both services run; a note written on A reaches B, and B's edit comes back")
    for e in envs:
        started.append(subprocess.Popen(["dbus-run-session", "--", PY, "-m", "curo_desktop", "service", "run"], env=e,
                                        start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    a_note = root / "desk1" / "Curo" / "Notes" / "nightly.md"
    b_note = root / "desk2" / "Curo" / "Notes" / "nightly.md"
    wait("A's Notes folder", lambda: a_note.parent.is_dir(), 180)
    a_note.write_text("from A\n")
    wait("the note on B", lambda: b_note.exists() and b_note.read_text() == "from A\n", 300)
    time.sleep(3)
    b_note.write_text("from A\nand B\n")
    wait("B's edit on A", lambda: a_note.read_text() == "from A\nand B\n", 300)
    say("PASSED: two desktops and a server in step")
    return root


def stop_all() -> None:
    for p in started:
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    for p in started:
        try:
            p.wait(20)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)


if __name__ == "__main__":
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 8131
    try:
        kept = main(Path(sys.argv[1]).resolve(), port)
    finally:
        stop_all()
    import shutil  # passed: its throwaway homes and database go (on a failure they stay, for reading)

    shutil.rmtree(kept, ignore_errors=True)
    shutil.rmtree(f"/tmp/curodav-preview-{port}", ignore_errors=True)
