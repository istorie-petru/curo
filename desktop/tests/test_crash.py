"""Crashes are kept and sent to the server's Logs once it takes them; a service that keeps stopping rings once an hour."""

from curo_desktop import crash


def test_kept_then_sent_only_when_the_server_took_them():
    crash.keep("desktop-service", "Traceback: boom")
    calls = []

    class Down:
        def crashes(self, body):
            raise OSError("offline")

    class Up:
        def crashes(self, body):
            calls.append(body)

    assert crash.send(Down()) == 0 and len(crash.pending()) == 1
    assert crash.send(Up()) == 1 and not crash.pending()
    report = calls[0]["reports"][0]
    assert report["app"] == "desktop-service" and "boom" in report["trace"] and report["version"] and report["device"]


def test_only_so_many_reports_are_kept():
    for i in range(crash.KEEP + 5):
        crash.keep("desktop-window", f"crash {i}")
    assert len(crash.pending()) == crash.KEEP


def test_three_unclean_stops_within_an_hour_ring_once():
    t = 1_000_000.0
    assert not crash.started(t)  # first start
    crash.stopped()
    assert not crash.started(t + 10)  # clean before: nothing
    assert not crash.started(t + 20)  # 1 unclean
    assert not crash.started(t + 30)  # 2
    assert crash.started(t + 40), "the third rings"
    assert not crash.started(t + 50), "and not again within the hour"
    crash.stopped()
    assert not crash.started(t + 5000), "old stops are forgotten"
