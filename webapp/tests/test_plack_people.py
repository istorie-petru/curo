"""Curotrack's people with a picture of their own (István 2026-12-27): an author, studio or director gets one picture, kept in
Curotrack's database, named in the library for the web and the apps, served scaled with an ETag, and removed again."""

from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient

from src import main
from src.plugins.curotrack import api as api_plack
from tests.web_api import as_web_app

ORIGIN = {"Origin": "http://testserver"}
API = "/api/v1/media"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("CC_DB_PATH", str(tmp_path / "c.sqlite"))
    monkeypatch.setenv("CC_BACKUP_DIR", str(tmp_path / "bk"))
    monkeypatch.setenv("CC_FILES_DIR", str(tmp_path / "files"))
    monkeypatch.setenv("CC_SKIP_AUTH", "1")
    monkeypatch.setenv("CC_MODULES", "library")
    monkeypatch.setattr(api_plack, "_warm_starter", lambda db_path: None)
    with TestClient(main.create_app()) as c:
        yield as_web_app(c, "plack")


def _png(width=900, height=900):
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (width, height), "teal").save(out, "PNG")
    return out.getvalue()


def _set(client, name, data=None):
    return client.put(f"{API}/people/picture", data={"name": name}, files={"file": ("p.png", data, "image/png")} if data else None, headers=ORIGIN)


def test_a_person_gets_a_picture_shown_everywhere_and_loses_it_again(client):
    from PIL import Image

    assert client.get(f"{API}/library").json()["people_pictures"] == {}
    kept = _set(client, "Hayao  Miyazaki", _png(2400, 2400))
    assert kept.status_code == 200 and kept.json()["name"] == "Hayao Miyazaki" and kept.json()["picture"]
    at = kept.json()["picture"]
    assert client.get(f"{API}/library").json()["people_pictures"] == {"Hayao Miyazaki": at}
    assert client.get(f"{API}/people/pictures").json() == {"pictures": {"Hayao Miyazaki": at}}

    whole = client.get(f"{API}/people/picture", params={"name": "hayao miyazaki"})  # one picture per name, whatever its case
    assert whole.status_code == 200 and whole.headers["content-type"] == "image/jpeg"
    assert max(Image.open(io.BytesIO(whole.content)).size) == 1200  # kept at most 1200 pixels

    small = client.get(f"{API}/people/picture", params={"name": "Hayao Miyazaki", "size": 200, "v": at})
    assert max(Image.open(io.BytesIO(small.content)).size) == 200 and "max-age=604800" in small.headers["cache-control"]
    again = client.get(f"{API}/people/picture", params={"name": "Hayao Miyazaki", "size": 200, "v": at}, headers={"If-None-Match": small.headers["etag"]})
    assert again.status_code == 304

    # Given again in another case, the name kept is the last one and there is still one picture.
    _set(client, "hayao miyazaki", _png(300, 300))
    assert list(client.get(f"{API}/library").json()["people_pictures"]) == ["hayao miyazaki"]

    assert _set(client, "Hayao Miyazaki").json() == {"name": "Hayao Miyazaki", "picture": ""}
    assert client.get(f"{API}/library").json()["people_pictures"] == {}
    assert client.get(f"{API}/people/picture", params={"name": "Hayao Miyazaki"}).status_code == 404


def test_what_is_not_a_picture_or_has_no_name_is_refused(client):
    assert _set(client, "Studio Ghibli", b"<html>not a picture</html>").status_code == 422
    assert _set(client, "   ", _png(10, 10)).status_code == 422
    assert client.get(f"{API}/people/picture", params={"name": ""}).status_code == 422
    assert client.get(f"{API}/people/picture", params={"name": "Nobody"}).status_code == 404


def test_merged_authors_keep_the_picture_one_of_them_had(client):
    from src import db

    with db.connect(client.app.state.settings.db_path, reuse_schema=True) as conn:
        db.upsert_citation(conn, {"type": "book", "title": "Earthsea", "authors": [{"family": "Le Guin", "given": "Ursula"}]})
        db.upsert_citation(conn, {"type": "book", "title": "Lavinia", "authors": [{"family": "LeGuin", "given": "Ursula"}]})
    _set(client, "Ursula LeGuin", _png(100, 100))
    got = client.post(f"{API}/care/merge-authors", json={"names": ["Ursula LeGuin"], "into": "Ursula Le Guin"}, headers=ORIGIN)
    assert got.status_code == 200 and got.json()["changed"] == 1
    assert set(client.get(f"{API}/library").json()["people_pictures"]) == {"Ursula LeGuin", "Ursula Le Guin"}
    assert client.get(f"{API}/people/picture", params={"name": "Ursula Le Guin"}).status_code == 200
