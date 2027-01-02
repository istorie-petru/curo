"""`curo`: everything from a terminal. With no arguments it opens the text interface (tui/); every feature also has a
plain command, for scripts and SSH.

    curo pair https://curodav.home   connect this computer, at home: the code from Settings, Connections, Computers + password
    curo status | sync | activity | doctor
    curo today | tasks [add TITLE [--due WHEN] | done N] | events [--days N] | contacts [SEARCH]
    curo folders [keep KIND | off KIND | yes KIND | restore KIND | server-only KIND SUB | keep-here KIND SUB]
    curo storage
    curo music [scan | list [SEARCH] | play SEARCH]   (no word: the Music app)
    curo secretary | notes [quick | text | FILES] | library | music    the four apps
    curo service run | install
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from . import __version__, activity, config, paths, tokens
from .api import ApiError, AuthError, Unreachable, connect

FOLDER_KINDS = ("music", "calibre", "notes", "videos", "pineart", "photos", "home")


def _cache():
    from .cache import Cache

    return Cache()


def _need_pair(cfg) -> None:
    if not cfg.paired:
        raise SystemExit("This computer is not connected yet. At home, run: curo pair <server address>")


def _wake() -> None:
    from . import service

    service.wake()


def parse_when(text: str) -> str:
    """today, tomorrow, mon..sun, 2026-12-24, optionally followed by HH:MM -> ISO local time."""
    words = text.lower().split()
    day, clock = date.today(), "09:00"
    for w in words:
        if w == "today":
            day = date.today()
        elif w == "tomorrow":
            day = date.today() + timedelta(days=1)
        elif w[:3] in ("mon", "tue", "wed", "thu", "fri", "sat", "sun"):
            target = ("mon", "tue", "wed", "thu", "fri", "sat", "sun").index(w[:3])
            day = date.today() + timedelta(days=(target - date.today().weekday()) % 7 or 7)
        elif ":" in w:
            h, m = w.split(":", 1)
            clock = f"{int(h):02d}:{int(m):02d}"
        elif w.isdigit() and len(w) <= 2:
            clock = f"{int(w):02d}:00"
        else:
            day = date.fromisoformat(w)
    return f"{day.isoformat()}T{clock}:00"


# commands -----------------------------------------------------------------------------------------------------------
def cmd_pair(a) -> None:
    """One code connects everything (FS-16): at home, the code from Settings, Connections, Computers and the password."""
    import getpass

    from . import connect as connecting
    from .files.syncthing import SyncthingError

    server = connecting.server_address(a.server or config.load().server or input("Server address: "))
    print("Connecting works only at home, on the same network as your server.")
    print("On the server: Settings, Connections, Computers, Show a code.")
    code = a.code or input("Code: ").strip()
    password = getpass.getpass("Your Curodesk password: ")
    try:
        got = connecting.connect(server, code, password, a.name)
    except Unreachable as exc:
        raise SystemExit(f"Can't reach {server}: {exc}") from None
    except (SyncthingError, ApiError) as exc:
        raise SystemExit(str(exc)) from None
    kept = {"tpm2": "sealed to this computer's TPM", "keyring": "in your login keyring", "file": "in a private file"}[got["key"]]
    print(f"Connected to {got['server']}. This computer's key is {kept}; the server keeps only its public half. {got['service']}.")
    print("Fetching tasks, events and contacts…")
    cmd_sync(a)


def cmd_unpair(a) -> None:
    from . import connect as connecting

    print(connecting.disconnect() + ". The local copy stays until you delete", paths.data_dir())


def cmd_urgency(a) -> None:
    from . import urgency

    stop = urgency.active()
    if not a.choice:
        print(f"Sync stopped: {stop['reason']}\nAnswer with: curo urgency restore | keep | disconnect" if stop else "Nothing is stopped")
        return
    st = None
    if stop and stop.get("scope") in ("files", "all"):
        from .files.syncthing import Syncthing

        st = Syncthing()
        if not st.running():
            st.start()
    print(urgency.resolve(a.choice, st))


def cmd_reseal(a) -> None:
    """Moves the device key into the user's own seal, so sync never asks for a password again (asks it this once)."""
    from .files import device

    print(device.reseal())


def cmd_doctor(a) -> None:
    from . import doctor

    results = doctor.run()
    print(doctor.as_json(results) if a.json else doctor.text(results))
    raise SystemExit({"ok": 0, "warn": 0, "fail": 1}[doctor.worst(results)])


SERVICE = "curo-desktop"  # the background service's user unit; `curo restart` and `curo status` so no one needs its name


def _unit_state() -> str:
    import subprocess

    try:
        return subprocess.run(["systemctl", "--user", "is-active", SERVICE], capture_output=True, text=True, timeout=10).stdout.strip() or "unknown"
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"


def cmd_restart(a) -> None:
    """Restarts Curo's background service (sync, reminders, folders): `systemctl --user restart curo-desktop`, never sudo."""
    import subprocess

    done = subprocess.run(["systemctl", "--user", "restart", SERVICE], capture_output=True, text=True, timeout=60)
    if done.returncode != 0:
        print(done.stderr.strip() or f"Could not restart {SERVICE}")
        raise SystemExit(1)
    print(f"Curodesk's service restarted ({_unit_state()})")


def cmd_status(a) -> None:
    from . import service

    cfg = config.load()
    st = service.read_status()
    cache = _cache()
    print(f"Curodesk for GNOME {__version__}")
    print(f"Server:   {cfg.server or 'not paired'}")
    print(f"Service:  {_unit_state()}, {st.get('message', 'not running')}" + (f" (updated {st['updated'][11:16]})" if st.get("updated") else "")
          + "   (curo restart restarts it)")
    if st.get("link_mbit"):
        print(f"Network:  this PC's link runs at {st['link_mbit']} Mbit")
    print(f"Last sync: {cache.meta('last_sync', 'never')[:16].replace('T', ' ')}   Waiting to send: {len(cache.outbox())}")
    for f in st.get("folders") or []:
        print(f"  {f['label']:<8} {f['state']:<22} {f['path']}")


def cmd_sync(a) -> None:
    cfg = config.load()
    _need_pair(cfg)
    from .secretary import sync

    cache = _cache()
    bridge = None
    if cfg.features.get("calendar") and not getattr(a, "no_gnome", False):
        try:
            from .secretary.eds import Bridge

            bridge = Bridge(cache)
            got = bridge.collect()
            if any(got.values()):
                print(f"From GNOME: {got['new']} new, {got['changed']} changed, {got['deleted']} deleted")
        except Exception as exc:  # noqa: BLE001
            print(f"(GNOME calendar and contacts skipped: {exc})")
            bridge = None
    try:
        out = sync.sync(connect(), cache)
    except Unreachable as exc:
        print(f"Working from this computer: {exc}. {len(cache.outbox())} edit(s) wait.")
        return
    except AuthError as exc:
        from . import connect as connecting

        if connecting.removed_on_server():
            raise SystemExit("This computer was removed in Curodesk. At home, connect again: curo pair") from None
        raise SystemExit(f"The server refused this computer's connection: {exc}") from None
    p = out["pushed"]
    pulled = out["pulled"]
    print(f"Sent {p['sent']}" + (f", refused {p['dropped']} (see curo activity)" if p["dropped"] else "")
          + (f", {p['held']} waiting for a part that is off on the server" if p.get("held") else "") + ". "
          + ", ".join(f"{len(cache.items(k))} {k}" for k in pulled))
    if bridge:
        w = bridge.publish()
        if w["written"] or w["removed"]:
            print(f"GNOME calendar and contacts: {w['written']} written, {w['removed']} removed")


def cmd_today(a) -> None:
    from .secretary import today

    cache = _cache()
    d = date.today()
    print(d.strftime("%A, %d %B"))
    print("\nAgenda")
    for e in today.events_on(cache, d) or [{"title": "Nothing planned", "all_day": True}]:
        print(f"  {today.when(e):<14} {e['title']}")
    print("\nTasks")
    for i, t in enumerate(today.due_today(cache), 1):
        print(f"  {i:>2}. [ ] {t['title']}" + ("   overdue" if today.is_overdue(t) else ""))
    habits = cache.items("habits")
    if habits:
        print("\nHabits")
        for h in habits:
            print(f"  {'●' if h.get('done_today') else '○'} {h.get('title') or h.get('name')}")


def _numbered_tasks(cache):
    from .secretary import today

    return today.open_tasks(cache)


def cmd_tasks(a) -> None:
    from .secretary import today

    cache = _cache()
    if a.action == "add":
        fields = {"title": " ".join(a.words)}
        if a.due:
            fields["due_at"] = parse_when(a.due)
        cache.create("tasks", fields)
        _wake()
        print("Added: " + fields["title"] + (f" (due {fields['due_at'][:16].replace('T', ' ')})" if a.due else ""))
        return
    tasks = _numbered_tasks(cache)
    if a.action == "done":
        for n in a.words:
            t = tasks[int(n) - 1]
            cache.change("tasks", t["uid"], {"status": "done"})
            print("Done: " + t["title"])
        _wake()
        return
    for i, t in enumerate(tasks, 1):
        due = (t.get("due_at") or "")[:16].replace("T", " ")
        print(f"{i:>3}. {t['title']:<50} {due}" + ("  overdue" if today.is_overdue(t) else ""))


def cmd_events(a) -> None:
    from .secretary import today

    last = ""
    for e in today.upcoming(_cache(), a.days):
        day = e["start_at"][:10]
        if day != last:
            print("\n" + datetime.fromisoformat(day).strftime("%A, %d %B"))
            last = day
        print(f"  {today.when(e):<14} {e['title']}" + (f"  · {e['location']}" if e.get("location") else ""))


def cmd_contacts(a) -> None:
    from .secretary import today

    q = " ".join(a.words).casefold()
    for c in sorted(_cache().items("contacts"), key=lambda c: c.get("full_name", "").casefold()):
        if not q or q in (c.get("full_name", "") + c.get("org", "")).casefold():
            print(f"{c.get('full_name', ''):<32} {today.contact_line(c)}")


def cmd_folders(a) -> None:
    from .files import folders
    from .files.syncthing import Syncthing

    cfg = config.load()
    if a.action == "pair":  # the same one code as `curo pair`
        a.server, a.code, a.name = cfg.server, "", ""
        cmd_pair(a)
        return
    if a.action in ("keep", "off"):
        if a.kind not in FOLDER_KINDS:
            raise SystemExit("Folders: " + ", ".join(FOLDER_KINDS))
        if a.action == "keep" and not folders.has_place(a.kind):
            if not a.path:
                raise SystemExit(f"Where should it go? curo folders keep {a.kind} --path <empty folder>")
            try:
                folders.set_place(a.kind, Path(a.path).expanduser())
            except folders.SyncthingError as exc:
                raise SystemExit(str(exc)) from None
        cfg.folders[a.kind] = a.action
        config.save(cfg)
        _need_pair(cfg)
        for line in folders.apply(None, Syncthing(), cfg):
            print(line)
        return
    if a.action in ("resume", "yes", "restore"):
        print(folders.resolve(Syncthing(), a.kind, "restore" if a.action == "restore" else "yes", server=folders.sealed_or_none(cfg)))
        return
    if a.action in ("server-only", "keep-here"):
        if not a.sub:
            raise SystemExit(f"Which sub-folder? curo folders {a.action} {a.kind or 'music'} 'Artist name'")
        print(folders.server_only(Syncthing(), a.kind, a.sub, on=a.action == "server-only"))
        return
    rows = {r["kind"]: r for r in folders.status(Syncthing())}
    for kind in FOLDER_KINDS:
        mode = cfg.folders.get(kind, "off")
        row = rows.get(kind)
        print(f"{folders.LABELS[kind]:<8} {'Keep on this computer' if mode == 'keep' else 'Off':<22} {row['state'] if row else '':<22} {folders.pretty(folders.local_path(kind)) if mode == 'keep' else ''}")


def cmd_storage(a) -> None:
    from .files import folders
    from .files.fuse import size_words
    from .files.syncthing import Syncthing

    st = Syncthing()
    info = folders.storage(st if st.running() else None)
    for row in info["folders"]:
        kind = "copy of the server" if row["mirror"] else "both ways"
        print(f"{row['label']:<8} {size_words(row['bytes']):>9}  {row['files']} files, {kind}")
        for name, size in row["parts"][:6]:
            print(f"    {size_words(size):>9}  {name}")
        for name in row["server_only"]:
            print(f"    on the server only: {name}")
    print(f"Curodesk Bin {size_words(info['bin_bytes'])} (kept 90 days)")
    used = round(100 * info["disk_used_share"])
    print(f"Disk: {size_words(info['disk_free'])} free of {size_words(info['disk_total'])} ({used}% used)"
          + ("  Almost full: keep some parts on the server only." if info["warn"] else ""))


def _library():
    from .music.library import Library

    return Library()


def _music_dirs(cfg) -> list[Path]:
    from .files import folders

    return [folders.local_path("music")] if cfg.folders.get("music") == "keep" else []  # only the synced Music volume


def music_refresh(cfg, lib, progress=None) -> str:
    from .files import folders

    got = lib.scan(_music_dirs(cfg), progress)
    line = f"{got['added']} new, {got['changed']} changed, {got['removed']} gone on this computer"
    if cfg.paired:
        try:
            merged = lib.merge_server(connect().tracks().get("items", []), folders.local_path("music") if cfg.folders.get("music") == "keep" else None)
            line += f"; server: {merged['here_and_server']} also here, {merged['server_only']} stream"
        except (Unreachable, ApiError) as exc:
            line += f" (server skipped: {exc})"
    return line


def cmd_music(a) -> None:
    if a.action is None:  # plain `curo music` opens the app
        cmd_music_app(a)
    cfg = config.load()
    lib = _library()
    if a.action == "scan":
        print(music_refresh(cfg, lib))
        return
    tracks = lib.tracks(" ".join(a.words))
    if a.action == "play":
        if not tracks:
            raise SystemExit("Nothing matches")
        from .music.player import Player

        player = Player(cfg.server, tokens.load())
        player.play(tracks)
        print(f"Playing {len(tracks)} track(s) with {player.backend}. Ctrl+C stops.")
        try:
            last = None
            while player.current:
                if player.current is not last:
                    last = player.current
                    print(f"  ▶ {last['title']} — {last['artist'] or 'unknown artist'}" + ("" if last.get("path") else "  (from the server)"))
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
        player.close()
        return
    for t in tracks:
        where = "here" if t["path"] else "server"
        print(f"{t['artist'] or '—':<28} {t['album'] or '—':<28} {t['title']:<40} {where}")
    c = lib.counts()
    print(f"\n{c['tracks']} tracks: {c['here']} on this computer, {c['on_server']} known to the server")


def cmd_activity(a) -> None:
    for line in reversed(activity.recent(a.lines)):
        mark = {"warning": "!", "error": "✗"}.get(line["level"], " ")
        print(f"{line['at'][5:16].replace('T', ' ')} {mark} {line['text']}")


PACKAGED_UNIT = Path("/usr/lib/systemd/user/curo-desktop.service")
UNIT_MARK = "# Written by curo for a source checkout; the packages bring their own unit."
UNIT = UNIT_MARK + """
[Unit]
Description=Curodesk for GNOME (sync, calendar and contacts, folders, reminders)
After=graphical-session.target network-online.target
PartOf=graphical-session.target
StartLimitIntervalSec=0

[Service]
ExecStart={exe} service run
Restart=on-failure
# back off: 5 s, then longer each time up to 10 minutes, and never give up (systemd 254+; older ones keep 5 s)
RestartSec=5
RestartSteps=6
RestartMaxDelaySec=600

[Install]
WantedBy=graphical-session.target
"""


def cmd_service(a) -> None:
    if a.action == "run":
        from .service import Service

        Service().run()
        return
    if a.action == "install":
        install_unit()
        print("The service starts with your session (systemctl --user status curo-desktop).")


def from_source() -> bool:
    """Run from a source checkout (src/curo_desktop beside pyproject.toml), not from an installed package."""
    here = Path(__file__).resolve()
    return here.parents[1].name == "src" and (here.parents[2] / "pyproject.toml").is_file()


def install_unit() -> str:
    """Starts the service now and with every session. Installed, that is the packaged unit (/usr/lib/systemd/user), only
    enabled; a unit of ours left in ~/.config would hide it, so it goes. Only a source checkout (or an install without the
    packaged unit) writes its own. With CURO_HOME (a throwaway home for tests and previews) systemd is left alone."""
    import os

    if os.environ.get("CURO_HOME"):
        return "skipped"
    mine = paths.user_units() / "curo-desktop.service"
    if from_source() or not PACKAGED_UNIT.exists():
        mine.parent.mkdir(parents=True, exist_ok=True)
        exe = shutil.which("curo") if not from_source() else None
        mine.write_text(UNIT.format(exe=exe or f"{sys.executable} -m curo_desktop"))
    elif mine.exists() and _ours(mine):
        mine.unlink()
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=False, capture_output=True)
    subprocess.run(["systemctl", "--user", "enable", "--now", "curo-desktop.service"], check=False, capture_output=True)
    return "enabled"


def _ours(unit: Path) -> bool:
    """A unit this program wrote (marked, or the older unmarked one), never one the user made."""
    try:
        text = unit.read_text()
    except OSError:
        return False
    return UNIT_MARK in text or ("Description=Curodesk for GNOME" in text and "service run" in text)


def _gui(name: str, module: str, args: list[str] | None = None) -> None:
    """Opens one of the four apps; GTK is imported only here, so the rest of `curo` runs without it."""
    import importlib

    try:
        app_main = importlib.import_module(f".gui.{module}", __package__).main
    except (ImportError, ValueError) as exc:
        raise SystemExit(f"{name} needs GTK 4 and libadwaita (python-gobject, gtk4, libadwaita): {exc}") from None
    raise SystemExit(app_main() if args is None else app_main(args))


def cmd_secretary(a) -> None:
    _gui("Secretary", "window")


def cmd_music_app(a) -> None:
    _gui("Music", "sound")


def cmd_notes(a) -> None:
    _gui("Notes", "curodemic", list(a.files))


def cmd_library(a) -> None:
    _gui("Library", "curoread", list(a.open))


def cmd_tui(a) -> None:
    from .tui.app import run

    run()


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="curo", description="Curodesk for GNOME. With no command, opens the text interface.")
    p.add_argument("--version", action="version", version=f"curo {__version__}")
    sub = p.add_subparsers(dest="cmd")
    s = sub.add_parser("pair", help="connect this computer to your Curodesk, at home, with one code")
    s.add_argument("server", nargs="?", default="")
    s.add_argument("--code", default="", help="the code from Settings, Connections, Computers (asked when left out)")
    s.add_argument("--name", default="")
    s.set_defaults(fn=cmd_pair)
    sub.add_parser("unpair", help="disconnect this computer, here and on the server").set_defaults(fn=cmd_unpair)
    sub.add_parser("status", help="the service, the server, each volume").set_defaults(fn=cmd_status)
    sub.add_parser("restart", help="restart Curodesk's background service").set_defaults(fn=cmd_restart)
    sub.add_parser("reseal", help="move the device key into your own seal, so sync never asks your password").set_defaults(fn=cmd_reseal)
    s = sub.add_parser("urgency", help="what stopped sync after a change far beyond the usual, and the answer")
    s.add_argument("choice", nargs="?", choices=("restore", "keep", "disconnect", "later"))
    s.set_defaults(fn=cmd_urgency)
    s = sub.add_parser("doctor", help="check every part this computer needs, in plain words")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_doctor)
    s = sub.add_parser("sync", help="sync now")
    s.add_argument("--no-gnome", action="store_true", help="skip GNOME's calendar and contacts")
    s.set_defaults(fn=cmd_sync)
    sub.add_parser("today").set_defaults(fn=cmd_today)
    s = sub.add_parser("tasks")
    s.add_argument("action", nargs="?", choices=("list", "add", "done"), default="list")
    s.add_argument("words", nargs="*")
    s.add_argument("--due", default="")
    s.set_defaults(fn=cmd_tasks)
    s = sub.add_parser("events")
    s.add_argument("--days", type=int, default=14)
    s.set_defaults(fn=cmd_events)
    s = sub.add_parser("contacts")
    s.add_argument("words", nargs="*")
    s.set_defaults(fn=cmd_contacts)
    s = sub.add_parser("folders")
    s.add_argument("action", nargs="?", choices=("list", "pair", "keep", "off", "yes", "restore", "resume", "server-only", "keep-here"), default="list")
    s.add_argument("kind", nargs="?", default="")
    s.add_argument("sub", nargs="?", default="")
    s.add_argument("--path", default="", help="where a folder goes when it is first kept")
    s.set_defaults(fn=cmd_folders)
    sub.add_parser("storage", help="sizes, free disk, server-only parts").set_defaults(fn=cmd_storage)
    s = sub.add_parser("music", help="Music, the app; or list, scan or play from the terminal")
    s.add_argument("action", nargs="?", choices=("list", "scan", "play"), default=None)
    s.add_argument("words", nargs="*")
    s.set_defaults(fn=cmd_music)
    s = sub.add_parser("activity")
    s.add_argument("--lines", type=int, default=40)
    s.set_defaults(fn=cmd_activity)
    s = sub.add_parser("service")
    s.add_argument("action", choices=("run", "install"))
    s.set_defaults(fn=cmd_service)
    sub.add_parser("tui", help="the text interface").set_defaults(fn=cmd_tui)
    sub.add_parser("secretary", help="Secretary: today, upcoming, volumes and syncing").set_defaults(fn=cmd_secretary)
    s = sub.add_parser("notes", help="Notes: notes, the journal, sources and citations (quick: a quick note; text: the text window; or files)")
    s.add_argument("files", nargs="*")
    s.set_defaults(fn=cmd_notes)
    s = sub.add_parser("library", help="Library: books, articles, comics and manga")
    s.add_argument("open", nargs="*", help="an entry's uid to open")
    s.set_defaults(fn=cmd_library)
    # The names before Curo 6, kept for one release so launchers, shortcuts and scripts keep working (help hidden)
    for old, fn in (("window", cmd_secretary), ("sound", cmd_music_app)):
        sub.add_parser(old).set_defaults(fn=fn)
    for old in ("curodemic", "curonote"):
        s = sub.add_parser(old)
        s.add_argument("files", nargs="*")
        s.set_defaults(fn=cmd_notes)
    s = sub.add_parser("curoread")
    s.add_argument("open", nargs="*")
    s.set_defaults(fn=cmd_library)
    a = p.parse_args(argv)
    try:
        (getattr(a, "fn", None) or cmd_tui)(a)
    except BrokenPipeError:
        pass


if __name__ == "__main__":
    main()
