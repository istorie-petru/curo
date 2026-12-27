"""A day in the life of the service, on a fake clock: 24 hours of 5-second turns with the computer asleep for two hours, the
network gone for an hour, the server restarting (502 for eight minutes), the connection refused for a while, and edits made
all day. Afterwards every edit is on the server, nothing was said more than once per outage, the offline notification came
once per long outage only, and memory stayed flat. CURO_SOAK_HOURS shortens or lengthens the day."""

import os
import tracemalloc

from curo_desktop import activity, config, notify, service
from curo_desktop.api import ApiError, AuthError, Unreachable
from curo_desktop.cache import iter_pages  # noqa: F401  (the fake pages the same way)

HOURS = float(os.environ.get("CURO_SOAK_HOURS", "24"))
TURN = 5.0  # seconds, as the real loop


class World:
    """The clock and what the network and server are doing at each hour."""

    def __init__(self):
        self.mono = 1000.0
        self.wall = 1_800_000_000.0
        self.events = []

    def hour(self):
        return (self.mono - 1000.0) / 3600

    def state(self):
        h = self.hour()
        if 3 <= h < 4:
            return "offline"
        if 12 <= h < 12 + 8 / 60:
            return "restarting"
        if 18 <= h < 18.5:
            return "refused"
        return "up"


class FakeApi:
    def __init__(self, world):
        self.w = world
        self.tasks = {}
        self.calls = 0
        self.t = self

    def _gate(self):
        self.calls += 1
        s = self.w.state()
        if s == "offline":
            raise Unreachable("Can't reach the server: network is unreachable")
        if s == "restarting":
            raise Unreachable("The server answered 502")
        if s == "refused":
            raise AuthError(401, "unauthorized", "token refused")

    def request(self, method, path, query=None, body=None, **_):
        self._gate()
        return {"items": []}

    def list_tasks(self, **_):
        self._gate()
        return {"items": [dict(t) for t in self.tasks.values()]}

    def list_events(self, **_):
        self._gate()
        return {"items": []}

    def list_contacts(self, **_):
        self._gate()
        return {"items": []}

    def list_habits(self, **_):
        self._gate()
        return {"items": []}

    def create_task(self, body):
        self._gate()
        uid = f"t{len(self.tasks) + 1}"
        self.tasks[uid] = {**body, "uid": uid, "updated_at": "2027-01-01T00:00:00+00:00"}
        return dict(self.tasks[uid])

    def change_task(self, uid, body):
        self._gate()
        body = {k: v for k, v in body.items() if k != "expected_updated"}
        self.tasks[uid].update(body)
        return dict(self.tasks[uid])

    def crashes(self, body):
        self._gate()

    def tracks(self):
        self._gate()
        return {"items": []}

    def playlists(self):
        self._gate()
        return {"items": []}

    def __getattr__(self, name):  # anything else the round asks for: an empty answer
        def call(*a, **k):
            self._gate()
            return {"items": []}

        return call


def test_a_day_of_sleep_drops_restarts_and_refusals(monkeypatch):
    world = World()
    api = FakeApi(world)
    cfg = config.load()
    cfg.server = "https://curo.example"
    cfg.features["calendar"] = False
    config.save(cfg)
    monkeypatch.setattr(config.Config, "paired", property(lambda self: True))
    monkeypatch.setattr(service, "connect", lambda server, token: api)
    notes = []
    monkeypatch.setattr(notify, "send", lambda title, body="", **k: notes.append(title) or True)
    from curo_desktop import connect as connecting

    monkeypatch.setattr(connecting, "removed_on_server", lambda: False)  # refused for a while, not removed
    svc = service.Service()
    svc.clock = lambda: world.mono
    svc.waker.clock = lambda: world.mono
    svc.sleep_clock.wall, svc.sleep_clock.mono = (lambda: world.wall), (lambda: world.mono)
    svc.sleep_clock.at = (world.wall, world.mono)
    svc.folders_round = lambda api: None
    lines = []
    real_log = activity.log
    monkeypatch.setattr(activity, "log", lambda text, level="info": (lines.append(text), real_log(text, level)))
    made = 0
    slept = False
    tracemalloc.start()
    baseline = None
    turns = int(HOURS * 3600 / TURN)
    for i in range(turns):
        h = world.hour()
        if not slept and h >= 8:  # suspended for two hours: the monotonic clock stands still
            world.wall += 2 * 3600
            slept = True
        if i % int(1800 / TURN) == 0:  # an edit every half hour, whatever the network does
            svc.cache.create("tasks", {"title": f"Task {made}"})
            made += 1
        svc.step()
        world.mono += TURN
        world.wall += TURN
        if baseline is None and h >= 1:
            baseline = tracemalloc.get_traced_memory()[0]
    grown = tracemalloc.get_traced_memory()[0] - (baseline or 0)
    tracemalloc.stop()
    for _ in range(3):  # back to normal: the next round sends the rest
        svc.kick.set()
        svc.step()
    assert not svc.cache.outbox(), "everything made during the day reached the server"
    assert len(api.tasks) == made
    assert notes.count("Working offline") == 1, notes  # the hour offline; the eight-minute restart says nothing
    assert lines.count("Woke up; syncing now") == 1
    assert sum("Working from this computer" in x for x in lines) == 2, "said once per outage"
    assert sum("refused this computer" in x for x in lines) == 1, "said once, not every round"
    assert grown < 5 * 1024 * 1024, f"memory grew {grown / 1e6:.1f} MB over the day"
    rounds_per_hour = api.calls / max(HOURS, 1)
    assert rounds_per_hour < 400, f"{rounds_per_hour:.0f} calls an hour: the service is too chatty"
