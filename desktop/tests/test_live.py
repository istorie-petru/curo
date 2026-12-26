"""Against a throwaway preview server only (CURO_TEST_URL, CURO_TEST_TOKEN). Never point these at a real server."""

import pytest

from curo_desktop.cache import Cache
from curo_desktop.secretary import sync

from .conftest import live_api

pytestmark = pytest.mark.live


def test_round_trip_create_change_refuse():
    api = live_api()
    c = Cache()
    sync.sync(api, c)
    c.create("tasks", {"title": "SDK live test", "due_at": "2026-12-30T09:00:00"})
    assert sync.sync(api, c)["pushed"]["sent"] == 1
    uid = next(t["uid"] for t in c.items("tasks") if t["title"] == "SDK live test")
    c.change("tasks", uid, {"status": "done"})
    sync.sync(api, c)
    assert api.get_task(uid)["status"] == "done"
    c.create("events", {"title": "bad", "start_at": "not a date"})
    assert sync.sync(api, c)["pushed"]["dropped"] == 1
