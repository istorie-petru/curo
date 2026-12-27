"""The service syncs at once after a sleep or a network change, and a burst of changes is one wake."""

from curo_desktop.events import JUMP, QUIET, SleepClock, Waker


def test_a_burst_of_network_changes_is_one_wake():
    now = [100.0]
    woke = []
    w = Waker(woke.append, clock=lambda: now[0])
    assert w("network") and not w("network")
    now[0] += QUIET - 0.1
    assert not w("woke")
    now[0] += 0.2
    assert w("woke") and woke == ["network", "woke"]


def test_a_sleep_is_seen_from_the_two_clocks():
    wall, mono = [1000.0], [50.0]
    c = SleepClock(wall=lambda: wall[0], mono=lambda: mono[0])
    wall[0] += 5
    mono[0] += 5
    assert not c.slept(), "awake: both clocks move together"
    wall[0] += 3600  # an hour of suspend: the monotonic clock stood still
    mono[0] += 1
    assert c.slept() and not c.slept(), "once"
    wall[0] -= 120  # the clock set back by hand is no sleep
    assert not c.slept()
    wall[0] += JUMP - 1
    assert not c.slept(), "a small step (NTP) is no sleep"
