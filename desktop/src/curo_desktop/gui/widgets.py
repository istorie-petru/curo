"""Small helpers the window and the Settings dialog share: work off the main loop, rows, opening files and pages."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

NEEDS = (1, 7)  # AdwToggleGroup, AdwWrapBox; Debian 13 has 1.7. Newer parts have a fallback here (shortcuts_dialog)


def new_enough() -> bool:
    return (Adw.MAJOR_VERSION, Adw.MINOR_VERSION) >= NEEDS


def shortcuts_dialog(sections: list[tuple[str, list[tuple[str, str]]]]) -> Adw.Dialog:
    """Keyboard shortcuts: AdwShortcutsDialog where libadwaita has it (1.8+), else the same list as plain rows with GTK's
    shortcut labels in a dialog, so Debian 13 (libadwaita 1.7) shows them too."""
    if getattr(Adw, "ShortcutsDialog", None) is not None:
        d = Adw.ShortcutsDialog()
        for title, items in sections:
            s = Adw.ShortcutsSection(title=title)
            for label, accel in items:
                s.add(Adw.ShortcutsItem(title=label, accelerator=accel))
            d.add(s)
        return d
    d = Adw.Dialog(title="Keyboard Shortcuts", content_width=420)
    page = Adw.PreferencesPage()
    for title, items in sections:
        g = Adw.PreferencesGroup(title=title)
        for label, accel in items:
            r = Adw.ActionRow(title=label)
            r.add_suffix(Gtk.ShortcutLabel(accelerator=accel, valign=Gtk.Align.CENTER))
            g.add(r)
        page.add(g)
    tv = Adw.ToolbarView(content=page)
    tv.add_top_bar(Adw.HeaderBar())
    d.set_child(tv)
    return d


def background(work: Callable[[], Any], done: Callable[[Any, Exception | None], None] | None = None) -> None:
    """Runs `work` off the main loop and hands its answer (or its error) back on it."""

    def run() -> None:
        try:
            out, err = work(), None
        except Exception as exc:  # noqa: BLE001  shown to the person in plain words
            out, err = None, exc
        if done:
            GLib.idle_add(lambda: (done(out, err), False)[1])

    threading.Thread(target=run, daemon=True).start()


def esc(text: Any) -> str:
    return GLib.markup_escape_text(str(text or ""))


def row(title: str, subtitle: str = "", icon: str = "", activatable: bool = False) -> Adw.ActionRow:
    r = Adw.ActionRow(title=esc(title), subtitle=esc(subtitle), activatable=activatable)
    if icon:
        r.add_prefix(Gtk.Image(icon_name=icon))
    return r


def flat_button(icon: str, tip: str, on_click: Callable[[], None]) -> Gtk.Button:
    b = Gtk.Button(icon_name=icon, tooltip_text=tip, valign=Gtk.Align.CENTER, css_classes=["flat"])
    b.connect("clicked", lambda _b: on_click())
    return b


def button_row(title: str, on_activate: Callable[[], None], style: str = "", icon: str = "") -> Adw.ButtonRow:
    b = Adw.ButtonRow(title=title)
    if icon:
        b.set_start_icon_name(icon)
    if style:
        b.add_css_class(style)
    b.connect("activated", lambda _r: on_activate())
    return b


class Group:
    """A preferences group whose rows are filled again and again (the fixed rows stay)."""

    def __init__(self, group: Adw.PreferencesGroup):
        self.group, self.rows = group, []

    def clear(self) -> None:
        for r in self.rows:
            self.group.remove(r)
        self.rows.clear()

    def add(self, widget: Gtk.Widget) -> Gtk.Widget:
        self.group.add(widget)
        self.rows.append(widget)
        return widget


def open_path(parent: Gtk.Window, path: str | Path) -> None:
    Path(path).mkdir(parents=True, exist_ok=True)
    Gtk.FileLauncher(file=Gio.File.new_for_path(str(path))).launch(parent, None, None, None)


def open_uri(parent: Gtk.Window, uri: str) -> None:
    Gtk.UriLauncher(uri=uri).launch(parent, None, None, None)


def confirm(parent: Gtk.Widget, heading: str, body: str, action: str, on_yes: Callable[[], None]) -> None:
    """One plain question with a red answer; Cancel is the default."""
    d = Adw.AlertDialog(heading=heading, body=body)
    d.add_response("cancel", "Cancel")
    d.add_response("yes", action)
    d.set_response_appearance("yes", Adw.ResponseAppearance.DESTRUCTIVE)
    d.set_default_response("cancel")
    d.set_close_response("cancel")
    d.connect("response", lambda _d, answer: answer == "yes" and on_yes())
    d.present(parent)


def status_page(icon: str, title: str, text: str, button: str = "", on_click: Callable[[], None] | None = None) -> Adw.StatusPage:
    page = Adw.StatusPage(icon_name=icon, title=title, description=text, vexpand=True)
    if button and on_click:
        b = Gtk.Button(label=button, halign=Gtk.Align.CENTER, css_classes=["pill", "suggested-action"])
        b.connect("clicked", lambda _b: on_click())
        page.set_child(b)
    return page


def empty_state(icon: str, title: str, button: str = "", on_click: Callable[[], None] | None = None) -> Gtk.Box:
    """A status page's look for inside a page that already scrolls (an Adw.StatusPage there gets squeezed): the icon, the
    title, and at most one pill."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, halign=Gtk.Align.CENTER, margin_top=36, margin_bottom=36)
    box.append(Gtk.Image(icon_name=icon, pixel_size=96, css_classes=["dim-label"]))
    box.append(Gtk.Label(label=title, css_classes=["title-1"]))
    if button and on_click:
        b = Gtk.Button(label=button, halign=Gtk.Align.CENTER, css_classes=["pill", "suggested-action"])
        b.connect("clicked", lambda _b: on_click())
        box.append(b)
    return box


def combo(title: str, choices: list[tuple[Any, str]], current: Any, on_pick: Callable[[Any], None], subtitle: str = "") -> Adw.ComboRow:
    """A drop-down row over (value, label) pairs."""
    values = [v for v, _ in choices]
    r = Adw.ComboRow(title=title, subtitle=esc(subtitle), model=Gtk.StringList.new([label for _, label in choices]))
    r.set_selected(values.index(current) if current in values else 0)
    r.connect("notify::selected", lambda c, _p: on_pick(values[c.get_selected()]))
    return r


def switch(title: str, active: bool, on_change: Callable[[bool], None], subtitle: str = "") -> Adw.SwitchRow:
    r = Adw.SwitchRow(title=esc(title), subtitle=esc(subtitle), active=active)
    r.connect("notify::active", lambda s, _p: on_change(s.get_active()))
    return r


def spin(title: str, low: int, high: int, value: int, on_change: Callable[[int], None], subtitle: str = "") -> Adw.SpinRow:
    r = Adw.SpinRow.new_with_range(low, high, 1)
    r.set_title(title)
    if subtitle:
        r.set_subtitle(esc(subtitle))
    r.set_value(value)
    r.connect("notify::value", lambda s, _p: on_change(int(s.get_value())))
    return r


def app_icon(app_id: str) -> None:
    """The window's own icon. Installed, it comes from hicolor; run from the source tree, from packaging/icons."""
    from gi.repository import Gdk
    here = Path(__file__).resolve().parents[3] / "packaging" / "icons"
    display = Gdk.Display.get_default()
    if here.is_dir() and display is not None:
        Gtk.IconTheme.get_for_display(display).add_search_path(str(here))
    Gtk.Window.set_default_icon_name(app_id)
