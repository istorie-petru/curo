from datetime import date, timedelta

from curo_desktop.cli import parse_when


def test_parse_when():
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    assert parse_when("tomorrow 8:30") == f"{tomorrow}T08:30:00"
    assert parse_when("2026-12-24 17") == "2026-12-24T17:00:00"
    assert parse_when("today").endswith("T09:00:00")


def test_the_service_unit_installed_is_the_packaged_one_unless_run_from_source(tmp_path, monkeypatch):
    """FS-16: installed, only the packaged unit is enabled and a unit of ours in ~/.config (which would hide it) goes; a source
    checkout writes its own; a throwaway home leaves systemd alone."""
    from curo_desktop import cli

    calls = []
    monkeypatch.setattr(cli.subprocess, "run", lambda args, **k: calls.append(args))
    monkeypatch.setattr(cli.Path, "home", lambda: tmp_path)
    mine = tmp_path / ".config/systemd/user/curo-desktop.service"
    monkeypatch.setenv("CURO_HOME", str(tmp_path / "x"))
    assert cli.install_unit() == "skipped" and not calls
    monkeypatch.delenv("CURO_HOME")

    packaged = tmp_path / "packaged.service"
    packaged.write_text("[Service]\n")
    monkeypatch.setattr(cli, "PACKAGED_UNIT", packaged)
    monkeypatch.setattr(cli, "from_source", lambda: True)
    assert cli.install_unit() == "enabled" and cli.UNIT_MARK in mine.read_text()
    assert ["systemctl", "--user", "enable", "--now", "curo-desktop.service"] in calls

    monkeypatch.setattr(cli, "from_source", lambda: False)
    cli.install_unit()
    assert not mine.exists(), "ours would hide the packaged unit"
    mine.write_text("[Service]\nExecStart=/usr/local/bin/my-own\n")
    cli.install_unit()
    assert mine.exists(), "a unit the user made stays"


def test_a_throwaway_home_never_writes_into_the_real_gnome_calendar(monkeypatch):
    """The 2026-12-25 audit: a test home (CURO_HOME) published preview events into the desk's real GNOME calendar."""
    import pytest

    from curo_desktop.secretary import eds

    monkeypatch.delenv("CURO_TEST_EDS", raising=False)
    with pytest.raises(eds.Unavailable):
        eds._gi()


def test_curo_restart_names_the_service_unit(monkeypatch, capsys):
    """`curo restart` restarted nothing: its unit name was shadowed by the unit file's text."""
    import subprocess

    from curo_desktop import cli

    calls = []
    monkeypatch.setattr(subprocess, "run", lambda args, **k: (calls.append(args), subprocess.CompletedProcess(args, 0, "active\n", ""))[1])
    cli.cmd_restart(None)
    assert ["systemctl", "--user", "restart", "curo-desktop"] in calls
    assert "restarted (active)" in capsys.readouterr().out
