"""Migration 99: one library entry is one edition. An entry with several editions keeps the first; each other edition becomes
an entry of its own, and the handle, note links and note text that cited it follow it."""

from __future__ import annotations

from contextlib import closing

import pytest

from tests import legacy_layout


@pytest.fixture()
def conn(tmp_path):
    with closing(legacy_layout.opened(tmp_path / "cache.sqlite")) as c:  # migration 99 ran where the tables were then
        yield c


