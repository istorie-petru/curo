"""Curo in a terminal. Tabs: Today, Tasks, Calendar, Contacts, Folders, Music, Activity. Everything reads the local copy,
so it opens instantly and works offline; edits go to the outbox and a background sync sends them.

Keys: 1-7 tabs · s sync · a add a task · x / space done · h tick a habit (Today) · / search · enter play · p pause · n next ·
b previous · k keep / o off (Folders) · r rescan music · q quit
"""

from __future__ import annotations

from datetime import date, datetime

from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import DataTable, Footer, Header, Input, Label, Static, TabbedContent, TabPane

from .. import __version__, activity, config, tokens
from ..api import ApiError, AuthError, Unreachable, connect
from ..cache import Cache
from ..secretary import today

CSS = """
Screen { background: $surface; }
TabbedContent { height: 1fr; }
#status { height: 1; padding: 0 1; background: $panel; color: $text-muted; }
.section { margin: 1 0 0 0; color: $text-muted; }
.day { margin: 1 0 0 0; color: $accent; }
DataTable { height: 1fr; }
#today-scroll { padding: 0 2; }
#add-box { width: 70; height: auto; padding: 1 2; border: round $accent; background: $panel; }
#add-box Input { margin: 1 0 0 0; }
#music-search, #contacts-search { margin: 0 0 1 0; }
"""


class AddTask(ModalScreen[dict | None]):
    """One line for the title, one for when (optional)."""

    BINDINGS = [Binding("escape", "dismiss(None)", "Cancel")]

    def compose(self) -> ComposeResult:
        with Vertical(id="add-box"):
            yield Label("Add a task")
            yield Input(placeholder="Title", id="title")
            yield Input(placeholder="When (optional): today 17:00, tomorrow, fri, 2026-12-24 9:30", id="when")

    @on(Input.Submitted)
    def submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "title":
            self.query_one("#when", Input).focus()
            return
        title = self.query_one("#title", Input).value.strip()
        when = self.query_one("#when", Input).value.strip()
        self.dismiss({"title": title, "when": when} if title else None)


class AskLine(ModalScreen[str | None]):
    """One question, one line."""

    BINDINGS = [Binding("escape", "dismiss(None)", "Cancel")]

    def __init__(self, title: str, placeholder: str, password: bool = False):
        super().__init__()
        self.title_text, self.placeholder, self.password = title, placeholder, password

    def compose(self) -> ComposeResult:
        with Vertical(id="add-box"):
            yield Label(self.title_text)
            yield Input(placeholder=self.placeholder, id="line", password=self.password)

    @on(Input.Submitted)
    def submitted(self, event: Input.Submitted) -> None:
        self.dismiss(event.value.strip() or None)


class CurodavApp(App):
    TITLE = "Curodesk"
    SUB_TITLE = f"for GNOME {__version__}"
    CSS = CSS
    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("s", "sync", "Sync"),
        Binding("a", "add_task", "Add task"),
        Binding("x,space", "done", "Done"),
        Binding("h", "habit", "Habit", show=False),
        Binding("p", "pause", "Play/pause"),
        Binding("n", "next", "Next"),
        Binding("b", "previous", "Previous", show=False),
        Binding("k", "keep", "Keep", show=False),
        Binding("o", "off", "Off", show=False),
        Binding("r", "rescan", "Rescan music", show=False),
        Binding("y", "trip('yes')", "Yes, remove", show=False),
        Binding("u", "trip('restore')", "Restore", show=False),
        Binding("v", "server_only", "Server only", show=False),
        Binding("P", "connect", "Connect", show=False),
        *[Binding(str(i + 1), f"tab('{t}')", show=False) for i, t in enumerate(("today", "tasks", "calendar", "contacts", "folders", "music", "activity"))],
    ]

    def __init__(self):
        super().__init__()
        self.cfg = config.load()
        self.cache = Cache()
        self.player = None
        self.bridge = None

    # layout ----------------------------------------------------------------------------------------------------------
    def compose(self) -> ComposeResult:
        yield Header()
        with TabbedContent(initial="today"):
            with TabPane("Today", id="today"):
                yield VerticalScroll(id="today-scroll")
            with TabPane("Tasks", id="tasks"):
                yield DataTable(id="tasks-table", cursor_type="row")
            with TabPane("Calendar", id="calendar"):
                yield DataTable(id="calendar-table", cursor_type="row")
            with TabPane("Contacts", id="contacts"):
                yield Input(placeholder="Search contacts", id="contacts-search")
                yield DataTable(id="contacts-table", cursor_type="row")
            with TabPane("Folders", id="folders"):
                yield Static("P pairs folder sync (at home, with a code from the server's Settings, Connections). k keeps a folder on this computer, o turns it off (files stay). Music, Books, Films and Pineart are copies of "
                             "the server's; v keeps a part of one on the server only. When Curodesk pauses a folder: y sends it as it is, u restores.",
                             classes="section")
                yield DataTable(id="folders-table", cursor_type="row")
                yield Static("", id="storage")
            with TabPane("Music", id="music"):
                yield Input(placeholder="Search music", id="music-search")
                yield DataTable(id="music-table", cursor_type="row")
            with TabPane("Activity", id="activity"):
                yield DataTable(id="activity-table", cursor_type="row")
        yield Static("", id="status")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#tasks-table", DataTable).add_columns("", "Task", "Due", "Tags")
        self.query_one("#calendar-table", DataTable).add_columns("Day", "When", "Event", "Where")
        self.query_one("#contacts-table", DataTable).add_columns("Name", "Organisation", "Phone", "Email")
        self.query_one("#folders-table", DataTable).add_columns("Folder", "Setting", "State", "Where")
        self.query_one("#music-table", DataTable).add_columns("Title", "Artist", "Album", "")
        self.query_one("#activity-table", DataTable).add_columns("When", "", "What")
        self.refresh_all()
        self.set_status()
        if self.cfg.paired:
            self.action_sync()
            self.set_interval(60 * max(1, int(self.cfg.sync_minutes)), self.action_sync)
        else:
            self.set_status("Not connected yet. At home, press P to connect")
        self.set_interval(1, self.tick)

    # filling -----------------------------------------------------------------------------------------------------------
    def refresh_all(self) -> None:
        self.fill_today()
        self.fill_tasks()
        self.fill_calendar()
        self.fill_contacts()
        self.fill_folders()
        self.fill_music()
        self.fill_activity()

    def fill_today(self) -> None:
        box = self.query_one("#today-scroll", VerticalScroll)
        box.remove_children()
        d = date.today()
        parts = [Static(d.strftime("%A, %d %B"), classes="day"), Static("Agenda", classes="section")]
        events = today.events_on(self.cache, d)
        parts += [Static(f"  {today.when(e):<14} {e['title']}") for e in events] or [Static("  Nothing planned")]
        parts.append(Static("Tasks", classes="section"))
        tasks = today.due_today(self.cache)
        parts += [Static(f"  ○ {t['title']}" + ("   overdue" if today.is_overdue(t) else "")) for t in tasks] or [Static("  Nothing due")]
        habits = self.cache.items("habits")
        if habits:
            parts.append(Static("Habits (h ticks the first one not done)", classes="section"))
            parts += [Static(f"  {'●' if h.get('done_today') else '○'} {h['title']}" + (f"   {h['current_streak']} day{'s' if h['current_streak'] != 1 else ''} in a row" if h.get("current_streak") else "")) for h in habits]
        box.mount(*parts)

    def fill_tasks(self) -> None:
        t = self.query_one("#tasks-table", DataTable)
        t.clear()
        for task in today.open_tasks(self.cache):
            due = (task.get("due_at") or "")[:16].replace("T", " ")
            t.add_row("!" if today.is_overdue(task) else "○", task["title"], due, ", ".join(task.get("tags") or []), key=task["uid"])

    def fill_calendar(self) -> None:
        t = self.query_one("#calendar-table", DataTable)
        t.clear()
        last = ""
        for e in today.upcoming(self.cache, 60):
            day = e["start_at"][:10]
            label = datetime.fromisoformat(day).strftime("%a %d %b") if day != last else ""
            last = day
            t.add_row(label, today.when(e), e["title"], e.get("location") or "", key=e["uid"])

    def fill_contacts(self, query: str = "") -> None:
        t = self.query_one("#contacts-table", DataTable)
        t.clear()
        q = query.casefold()
        for c in sorted(self.cache.items("contacts"), key=lambda c: c.get("full_name", "").casefold()):
            if q and q not in (c.get("full_name", "") + " " + c.get("org", "")).casefold():
                continue
            phone = next((p.get("value", "") for p in c.get("phones") or []), "")
            email = next((e.get("value", "") for e in c.get("emails") or []), "")
            t.add_row(c.get("full_name", ""), c.get("org", ""), phone, email, key=c["uid"])

    def fill_folders(self) -> None:
        from ..cli import FOLDER_KINDS
        from ..files import folders
        from ..service import read_status

        t = self.query_one("#folders-table", DataTable)
        t.clear()
        rows = {r["kind"]: r for r in read_status().get("folders") or []}
        for kind in FOLDER_KINDS:
            keep = self.cfg.folders.get(kind) == "keep"
            t.add_row(folders.LABELS[kind], "Keep on this computer" if keep else "Off", rows.get(kind, {}).get("state", "") if keep else "",
                      folders.pretty(folders.local_path(kind)) if keep else "", key=kind)
        self.fill_storage()

    def fill_storage(self) -> None:
        from ..files import folders
        from ..files.fuse import size_words

        try:
            info = folders.storage()
        except OSError:
            return
        lines = []
        for row in info["folders"]:
            parts = ", ".join(f"{n} {size_words(b)}" for n, b in row["parts"][:4])
            lines.append(f"{row['label']}: {size_words(row['bytes'])} in {row['files']} files" + (f" ({parts})" if parts else ""))
        lines.append(f"Curodesk Bin {size_words(info['bin_bytes'])}, kept 90 days. Disk: {size_words(info['disk_free'])} free of "
                     f"{size_words(info['disk_total'])}" + (". Almost full: keep some parts on the server only." if info["warn"] else "."))
        self.query_one("#storage", Static).update("\n".join(lines))

    def fill_music(self, query: str = "") -> None:
        from ..music.library import Library

        t = self.query_one("#music-table", DataTable)
        t.clear()
        self.music_rows = Library().tracks(query)
        for i, tr in enumerate(self.music_rows):
            t.add_row(tr["title"], tr["artist"] or "—", tr["album"] or "—", "" if tr["path"] else "server", key=str(i))

    def fill_activity(self) -> None:
        t = self.query_one("#activity-table", DataTable)
        t.clear()
        for line in activity.recent(200):
            t.add_row(line["at"][5:16].replace("T", " "), {"warning": "!", "error": "✗"}.get(line["level"], ""), line["text"])

    # status --------------------------------------------------------------------------------------------------------------
    def set_status(self, text: str = "") -> None:
        waiting = len(self.cache.outbox())
        last = self.cache.meta("last_sync", "")[11:16]
        base = text or (f"Synced {last}" if last else "Not synced yet") + (f" · {waiting} waiting to send" if waiting else "")
        self._status_text = base
        self.tick()

    def tick(self) -> None:
        line = getattr(self, "_status_text", "")
        if self.player and self.player.current:
            pos, dur = self.player.position()
            cur = self.player.current
            line += f"   {'⏸' if self.player.paused else '▶'} {cur['title']} — {cur['artist'] or '?'}  {int(pos) // 60}:{int(pos) % 60:02d}/{int(dur) // 60}:{int(dur) % 60:02d}"
        self.query_one("#status", Static).update(line)

    # actions -------------------------------------------------------------------------------------------------------------
    def action_tab(self, tab: str) -> None:
        self.query_one(TabbedContent).active = tab

    @work(thread=True, exclusive=True, group="sync")
    def action_sync(self) -> None:
        from ..secretary import sync

        self.call_from_thread(self.set_status, "Syncing…")
        cache = Cache()  # this thread's own connection
        try:
            if self.cfg.features.get("calendar"):
                try:
                    if self.bridge is None:
                        from ..secretary.eds import Bridge

                        self.bridge = Bridge(cache)
                    self.bridge.collect()
                except Exception:  # noqa: BLE001 - no GNOME session: skip quietly
                    self.bridge = None
            sync.sync(connect(self.cfg.server, tokens.load()), cache)
            if self.bridge:
                self.bridge.publish()
            msg = ""
        except Unreachable as exc:
            msg = f"Working from this computer ({exc})"
        except AuthError:
            msg = "The server refused the token: pair again with curo pair"
        except ApiError as exc:
            msg = f"Sync problem: {exc}"
        self.call_from_thread(self.refresh_all)
        self.call_from_thread(self.set_status, msg)

    def action_add_task(self) -> None:
        def done(result: dict | None) -> None:
            if not result:
                return
            from ..cli import parse_when

            fields = {"title": result["title"]}
            if result["when"]:
                try:
                    fields["due_at"] = parse_when(result["when"])
                except ValueError:
                    self.notify("That date wasn't understood; the task has no due date", severity="warning")
            self.cache.create("tasks", fields)
            self.refresh_all()
            self.notify("Added: " + fields["title"])
            self.action_sync()

        self.push_screen(AddTask(), done)

    def _row_key(self, table_id: str) -> str | None:
        t = self.query_one(table_id, DataTable)
        if not t.row_count:
            return None
        return t.coordinate_to_cell_key(t.cursor_coordinate).row_key.value

    def action_done(self) -> None:
        if self.query_one(TabbedContent).active != "tasks":
            if self.query_one(TabbedContent).active == "music":
                self.action_pause()
            return
        uid = self._row_key("#tasks-table")
        if uid:
            task = self.cache.change("tasks", uid, {"status": "done"})
            self.refresh_all()
            self.notify("Done: " + (task or {}).get("title", ""))
            self.action_sync()

    def action_habit(self) -> None:
        h = next((h for h in self.cache.items("habits") if not h.get("done_today")), None)
        if h:
            self.cache.tick_habit(h["uid"], True)
            self.refresh_all()
            self.notify("Habit done today: " + h["title"])
            self.action_sync()

    def _folder(self, mode: str) -> None:
        if self.query_one(TabbedContent).active != "folders":
            return
        kind = self._row_key("#folders-table")
        if kind:
            from ..files import folders

            if mode == "keep" and not folders.has_place(kind):  # a new folder needs a place, picked in the window
                self.notify(f"Choose where {folders.label(kind)} goes: curo folders keep {kind} --path <folder>, or in the window")
                return
            self.cfg.folders[kind] = mode
            config.save(self.cfg)
            self.fill_folders()
            self.apply_folders()

    @work(thread=True, exclusive=True, group="folders")
    def apply_folders(self) -> None:
        from ..files import folders
        from ..files.syncthing import Syncthing

        try:
            for line in folders.apply(None, Syncthing(), self.cfg):
                self.call_from_thread(self.notify, line)
        except Exception as exc:  # noqa: BLE001
            self.call_from_thread(self.notify, f"Folders: {exc}", severity="error")
        self.call_from_thread(self.fill_folders)

    def action_trip(self, answer: str) -> None:
        if self.query_one(TabbedContent).active != "folders":
            return
        kind = self._row_key("#folders-table")
        from ..files import folders

        if kind and kind in (folders.state().get("trips") or {}):
            self.notify("Bringing the files back from the server…" if answer == "restore" else "Sending as it is…")
            self.resolve_trip(kind, answer)
        elif kind:
            self.notify("This folder is not paused")

    @work(thread=True, exclusive=True, group="folders")
    def resolve_trip(self, kind: str, answer: str) -> None:
        from ..files import folders
        from ..files.syncthing import Syncthing

        try:
            self.call_from_thread(self.notify, folders.resolve(Syncthing(), kind, answer, server=folders.sealed_or_none(self.cfg)))
        except Exception as exc:  # noqa: BLE001
            self.call_from_thread(self.notify, f"Folders: {exc}", severity="error")
        self.call_from_thread(self.fill_folders)

    def action_connect(self) -> None:
        """One code connects everything (FS-16): the address, the code from Settings, Connections, Computers, the password."""

        def got_password(server: str, code: str, pw: str | None) -> None:
            if pw:
                self.connect_work(server, code, pw)

        def got_code(server: str, code: str | None) -> None:
            if code:
                self.push_screen(AskLine("Your Curodesk password", "Password", password=True), lambda pw: got_password(server, code, pw))

        def got_server(server: str | None) -> None:
            if server:
                self.push_screen(AskLine("Connect at home", "Code from Settings, Connections, Computers"), lambda c: got_code(server, c))

        if self.cfg.server:
            got_server(self.cfg.server)
        else:
            self.push_screen(AskLine("Connect to Curodesk", "Server address"), got_server)

    @work(thread=True, exclusive=True, group="folders")
    def connect_work(self, server: str, code: str, password: str) -> None:
        from .. import config
        from .. import connect as connecting

        try:
            connecting.connect(server, code, password)
            self.cfg = config.load()
            self.call_from_thread(self.notify, "Connected")
            self.call_from_thread(self.action_sync)
        except Exception as exc:  # noqa: BLE001
            self.call_from_thread(self.notify, str(exc), severity="error")
        self.call_from_thread(self.fill_folders)

    def action_server_only(self) -> None:
        if self.query_one(TabbedContent).active != "folders":
            return
        kind = self._row_key("#folders-table")
        from ..files import folders

        if not kind or kind not in folders.MIRRORS:
            self.notify("Only Music, Books, Films and Pineart can keep parts on the server only", severity="warning")
            return

        def done(sub: str | None) -> None:
            if sub:
                self.server_only_work(kind, sub)

        self.push_screen(AskLine(f"Keep a part of {folders.LABELS[kind]} on the server only", "Sub-folder, e.g. an artist"), done)

    @work(thread=True, exclusive=True, group="folders")
    def server_only_work(self, kind: str, sub: str) -> None:
        from ..files import folders
        from ..files.syncthing import Syncthing

        try:
            self.call_from_thread(self.notify, folders.server_only(Syncthing(), kind, sub))
        except Exception as exc:  # noqa: BLE001
            self.call_from_thread(self.notify, f"Folders: {exc}", severity="error")
        self.call_from_thread(self.fill_folders)

    def action_keep(self) -> None:
        self._folder("keep")

    def action_off(self) -> None:
        self._folder("off")

    @work(thread=True, exclusive=True, group="music")
    def action_rescan(self) -> None:
        from ..cli import music_refresh
        from ..music.library import Library

        self.call_from_thread(self.set_status, "Reading your music…")
        line = music_refresh(self.cfg, Library())
        self.call_from_thread(self.fill_music)
        self.call_from_thread(self.set_status, "Music: " + line)

    @on(DataTable.RowSelected, "#music-table")
    def play_row(self, event: DataTable.RowSelected) -> None:
        from ..music.player import Player, PlayerError

        try:
            if self.player is None:
                self.player = Player(self.cfg.server, tokens.load())
            self.player.play(self.music_rows, int(event.row_key.value))
        except PlayerError as exc:
            self.notify(str(exc), severity="error")

    def action_pause(self) -> None:
        if self.player:
            self.player.toggle()

    def action_next(self) -> None:
        if self.player:
            self.player.next()

    def action_previous(self) -> None:
        if self.player:
            self.player.previous()

    @on(Input.Changed, "#music-search")
    def music_search(self, event: Input.Changed) -> None:
        self.fill_music(event.value)

    @on(Input.Changed, "#contacts-search")
    def contacts_search(self, event: Input.Changed) -> None:
        self.fill_contacts(event.value)

    def on_unmount(self) -> None:
        if self.player:
            self.player.close()


def run() -> None:
    CurodavApp().run()
