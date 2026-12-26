"""Sound's Filters button, beside the search in the header bar (István 2026-12-26: "in the header, opened as a menu, like
the webapp"). Its popover holds the groups the web's Filters panel has: the songs every page draws from (Genre, Decade,
Country and Language where the server gave them, Liked) and the page's own Order; on search results also what to Show.
A short list is a row of choices, a long one a drop-down you can type in. The number on the button counts the filters set.
The rules themselves live in music/filters.py."""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk  # noqa: E402

from ..music import filters  # noqa: E402
from .bell import badged  # noqa: E402

if TYPE_CHECKING:
    from .sound import SoundWindow

KIND_OF = {"songs": "songs", "liked": "songs", "search": "songs", "albums": "albums", "artists": "artists", "genres": "genres"}
SHOW = [("", "All"), ("songs", "Songs"), ("albums", "Albums"), ("artists", "Artists"), ("playlists", "Playlists")]
NAMES = {"genre": "Genre", "decade": "Decade", "country": "Country", "language": "Language"}
SHORT = 6


def filterable(place: str) -> bool:
    """Pages with a list to narrow: Home, the queue and lyrics have none."""
    return place in KIND_OF or place.startswith("playlist:")


class FilterButton(Gtk.MenuButton):
    def __init__(self, win: "SoundWindow"):
        super().__init__(tooltip_text="Filters", valign=Gtk.Align.CENTER, has_frame=False)
        self.win = win
        over, self.count, _dot = badged("curo-filter-symbolic")
        self.set_child(over)
        self.pop = Gtk.Popover()
        self.set_popover(self.pop)
        self.pop.connect("show", lambda *_a: self.fill())
        self.paint()

    def paint(self) -> None:
        n = filters.active(self.win.filters)
        self.count.set_label(str(n))
        self.count.set_visible(n > 0)
        self.set_tooltip_text("Filters" + (f": {n} set" if n else ""))

    def kind(self) -> str:
        place = "search" if self.win.query.strip() else self.win.place
        return KIND_OF.get(place, "")

    def fill(self) -> None:
        win = self.win
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, width_request=340, margin_top=10, margin_bottom=8,
                      margin_start=10, margin_end=10, css_classes=["cb-pop"])
        if win.query.strip():
            box.append(self.group("Show", self.toggles(SHOW, win.only, lambda v: win.set_only(v))))
        have = filters.choices(win.lib.tracks())
        for key in ("genre", "decade", "country", "language"):
            options, now = have[key], win.filters.get(key, "")
            if not options and not now:
                continue
            pick = (lambda v, k=key: win.set_filter(k, v))
            if len(options) < SHORT:
                box.append(self.group(NAMES[key], self.toggles([("", "Any")] + options, now, pick)))
            else:
                box.append(self.group(NAMES[key], self.dropdown([("", "Any")] + options, now, pick)))
        box.append(self.group("Liked", self.toggles([("", "All"), ("1", "Liked Only")], win.filters.get("liked", ""),
                                                     lambda v: win.set_filter("liked", v))))
        kind = self.kind()
        if kind:
            box.append(self.group("Order", self.toggles(filters.ORDERS[kind], win.sorts[kind], lambda v, k=kind: win.set_order(k, v))))
        foot = Gtk.Box(spacing=6)
        clear = Gtk.Button(label="Clear All", css_classes=["flat"], sensitive=filters.active(win.filters) > 0)
        clear.connect("clicked", lambda *_a: (win.clear_filters(), self.fill()))
        foot.append(clear)
        foot.append(Gtk.Box(hexpand=True))
        done = Gtk.Button(label="Done", css_classes=["suggested-action"])
        done.connect("clicked", lambda *_a: self.pop.popdown())
        foot.append(done)
        box.append(foot)
        self.pop.set_child(box)

    def group(self, label: str, child: Gtk.Widget) -> Gtk.Widget:
        g = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        g.append(Gtk.Label(label=label, xalign=0, css_classes=["dim-label", "caption-heading"]))
        g.append(child)
        return g

    def toggles(self, options: list[tuple[str, str]], now: str, on_pick: Callable[[str], None]) -> Gtk.Widget:
        """The choices as small round buttons that wrap, one of them pressed (the web's filter options)."""
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=8, min_children_per_line=1,
                           row_spacing=6, column_spacing=6, homogeneous=False, halign=Gtk.Align.START)
        first = None
        for value, label in options:
            b = Gtk.ToggleButton(label=label, active=value == now, css_classes=["cf-opt"], group=first)
            first = first or b
            b.connect("toggled", lambda b, v=value: b.get_active() and v != now and on_pick(v))
            flow.append(b)
            flow.get_last_child().set_focusable(False)
        return flow

    def dropdown(self, options: list[tuple[str, str]], now: str, on_pick: Callable[[str], None]) -> Gtk.Widget:
        labels = Gtk.StringList.new([label for _v, label in options])
        values = [v for v, _l in options]
        dd = Gtk.DropDown(model=labels, enable_search=True,
                          expression=Gtk.PropertyExpression.new(Gtk.StringObject, None, "string"))
        dd.set_selected(values.index(now) if now in values else 0)
        dd.connect("notify::selected", lambda d, _p: on_pick(values[d.get_selected()]))
        return dd
