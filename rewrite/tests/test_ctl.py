from __future__ import annotations

from curo import ctl


def test_run_refuses_other_addresses_until_sign_in_exists(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("CURO_DATA", str(tmp_path))
    monkeypatch.setenv("CURO_HOST", "0.0.0.0")
    assert ctl.main(["run"]) == 2
    assert "no sign-in" in capsys.readouterr().err


def test_plugins_and_doctor(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("CURO_DATA", str(tmp_path))
    assert ctl.main(["plugins"]) == 0
    assert ctl.main(["doctor"]) == 0
    assert "All good." in capsys.readouterr().out
