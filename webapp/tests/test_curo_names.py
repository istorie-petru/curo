"""Curo reads CURO_ settings (copied onto the CC_ names the code asks for) and never an old Curodav's data folder or CURODAV_ names."""

from pathlib import Path

from src import config


def test_curo_variable_wins_over_the_internal_name(monkeypatch):
    monkeypatch.setenv("CC_DB_PATH", "/tmp/old.sqlite")
    monkeypatch.setenv("CURO_DB_PATH", "/tmp/new.sqlite")
    assert str(config.load_settings().db_path) == "/tmp/new.sqlite"


def test_curo_data_names_the_folder(monkeypatch, tmp_path):
    monkeypatch.delenv("CURO_DB_PATH", raising=False)
    monkeypatch.setenv("CURO_DATA", str(tmp_path))
    assert config.load_settings().db_path == tmp_path / "curo.sqlite"


def test_old_curodav_names_are_not_read(monkeypatch):
    monkeypatch.delenv("CC_DB_PATH", raising=False)
    monkeypatch.delenv("CURO_DB_PATH", raising=False)
    monkeypatch.delenv("CURO_DATA", raising=False)
    monkeypatch.setenv("CURODAV_DB_PATH", "/tmp/curodav.sqlite")
    assert config.load_settings().db_path == Path.home() / ".curo" / "curo.sqlite"


def test_the_default_folder_is_never_the_old_one():
    assert config.default_db_path() == Path.home() / ".curo" / "curo.sqlite"
