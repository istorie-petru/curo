"""Art: saving a picture once, boards by hand and by tags, hidden tags, and the Pineart importer on a made-up collection."""

from __future__ import annotations

import hashlib
import io
import sqlite3
from datetime import date

import pytest
from PIL import Image

from src.plugins.pineart import art
from src import db
from tests.test_api_access import _bearer, _personal_token, app_client  # noqa: F401


@pytest.fixture
def client(app_client, tmp_path, monkeypatch):
    monkeypatch.setattr(art, "folder", lambda: (tmp_path / "Art").resolve() if (tmp_path / "Art").mkdir(exist_ok=True) is None else None)
    return app_client


def _png(colour):
    out = io.BytesIO()
    Image.new("RGB", (900, 600), colour).save(out, format="PNG")
    return out.getvalue()


def _h(client, scopes="write:media"):
    return _bearer(_personal_token(client, scopes)[1])


def test_a_picture_is_saved_once_with_tags_and_served_small(client):
    h = _h(client)
    send = lambda tags: client.post("/api/v1/media/art/items", files={"file": ("a.png", _png("red"), "image/png")}, data={"title": "Red", "tags": tags}, headers=h)
    first = send("Sky, sky ,warm").json()
    assert first["new"] and not send("dusk").json()["new"]
    got = client.get("/api/v1/media/art", headers=h).json()
    assert [(i["title"], i["tags"], i["width"]) for i in got["items"]] == [("Red", ["dusk", "Sky", "warm"], 900)]
    small = client.get(f"/api/v1/media/art/items/{first['uid']}/image", params={"size": 480}, headers=h)
    assert Image.open(io.BytesIO(small.content)).size == (480, 320)
    assert client.get(f"/api/v1/media/art/items/{first['uid']}/image", headers=h).content == _png("red")
    assert client.post("/api/v1/media/art/items", files={"file": ("a.txt", b"words", "text/plain")}, headers=h).status_code == 422
    assert client.post("/api/v1/media/art/items", files={"file": ("a.png", _png("blue"), "image/png")}, headers=_h(client, "read:media")).status_code == 403
    assert client.get("/api/v1/media/art/items/nope/image", headers=h).status_code == 404