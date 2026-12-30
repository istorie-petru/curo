"""Curo for GNOME: the desktop SDK. A background service, a `curo` command line and text interface, and (later) a
GNOME window, all on one core: the Curo API client, a local cache with an outbox, the GNOME calendar/contacts bridge,
Curo's own Syncthing for folders, and a local-first music library."""

try:  # the package's own number (6.26.1229...), as the release stamps it
    from importlib.metadata import version as _version

    __version__ = _version("curo-desktop")
except Exception:  # noqa: BLE001  run from a checkout without installing
    __version__ = "0.1.0"
