"""The window on Debian 13 (libadwaita 1.7): the version gate lets it open, and the one newer part it uses, the keyboard
shortcuts window (AdwShortcutsDialog, 1.8), has a plain fallback."""
import pytest

gi = pytest.importorskip("gi")


def test_the_window_opens_on_libadwaita_1_7(monkeypatch):
    from curo_desktop.gui import widgets

    monkeypatch.setattr(widgets.Adw, "MAJOR_VERSION", 1)
    monkeypatch.setattr(widgets.Adw, "MINOR_VERSION", 7)
    assert widgets.new_enough()
    monkeypatch.setattr(widgets.Adw, "MINOR_VERSION", 6)
    assert not widgets.new_enough()


def test_shortcuts_without_adw_shortcuts_dialog(monkeypatch):
    from curo_desktop.gui import widgets

    monkeypatch.setattr(widgets.Adw, "ShortcutsDialog", None, raising=False)  # as on 1.7, where it is missing (gi finds a deleted name again)
    d = widgets.shortcuts_dialog([("General", [("Quit", "<Control>q"), ("Sync now", "<Control>r")])])
    assert isinstance(d, widgets.Adw.Dialog)
    labels = []

    def walk(w):
        while w is not None:
            if isinstance(w, widgets.Gtk.ShortcutLabel):
                labels.append(w.get_accelerator())
            walk(w.get_first_child())
            w = w.get_next_sibling()

    walk(d.get_child().get_content())
    assert labels == ["<Control>q", "<Control>r"]


def test_shortcuts_use_the_real_dialog_where_there_is_one():
    from curo_desktop.gui import widgets

    if not hasattr(widgets.Adw, "ShortcutsDialog"):
        pytest.skip("libadwaita older than 1.8")
    assert isinstance(widgets.shortcuts_dialog([("Sound", [("Quit", "<Control>q")])]), widgets.Adw.ShortcutsDialog)
