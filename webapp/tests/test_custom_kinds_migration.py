"""Migration 174: custom library kinds become the built-in kind their name says; a kind with no clear match is left alone."""

from __future__ import annotations

import json
from contextlib import closing

from src import db
from tests import legacy_layout


def _kind(conn, uid, name, verb="read"):
    conn.execute("INSERT INTO media_kinds (uid, name, icon, verb, unit, position) VALUES (?, ?, 'folder', ?, 'none', 1)", (uid, name, verb))


