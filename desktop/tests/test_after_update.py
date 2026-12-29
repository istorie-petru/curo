"""Three follow-ups of 2026-12-29 (István): plays carry a time zone, a big Music copy shows its progress, and the service
starts again by itself after an update."""

from datetime import datetime

from curo_desktop.files import mirror


def test_plays_carry_this_computers_time_zone_also_the_ones_kept_before(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.music import sync

    assert datetime.fromisoformat(sync._aware(datetime.now())).tzinfo is not None
    assert datetime.fromisoformat(sync._aware("2026-12-29T23:23:00")).tzinfo is not None  # kept by an older version
    assert sync._aware("2026-12-29T23:23:00+02:00") == "2026-12-29T23:23:00+02:00"
    monkeypatch.setattr(sync, "local_mode", lambda: False)
    sync.add("play", uid="a", path="x.flac", at="2026-12-29T23:23:00", seconds=60)
    sent = []
    api = type("Api", (), {"plays": lambda self, body: sent.extend(body["plays"])})()
    assert sync.flush(api) == 1 and datetime.fromisoformat(sent[0]["at"]).tzinfo is not None and sync.pending() == 0


def test_the_copy_asks_rsync_for_unbuffered_progress(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CURO_NO_TPM", "1")
    mirror._keep(b"k")
    rs = {"host": "h", "port": 2222, "user": "curo-mirror", "modules": ["music"]}
    monkeypatch.setattr(mirror, "look", lambda *a, **k: mirror.Look(coming=1, total_files=1, coming_bytes=10))
    ran = []
    mirror.pull(rs, "music", tmp_path / "M", stream=lambda cmd, total, progress: ran.append(cmd))
    assert "--outbuf=N" in ran[0] and "--info=progress2" in ran[0]


def test_the_service_starts_again_after_an_update_but_never_mid_copy(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop import service

    marks = iter([(1, 1), (2, 2), (2, 2)])
    monkeypatch.setattr(service, "installed_mark", lambda: next(marks))
    svc = service.Service.__new__(service.Service)
    svc.installed = service.installed_mark()
    busy = type("T", (), {"is_alive": lambda self: True})()
    svc._mirroring = busy
    assert not svc.updated()  # a Music run is going: it finishes first
    svc._mirroring = None
    assert svc.updated() and svc.restart_after_update
