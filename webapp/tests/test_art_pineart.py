"""Art as Pineart has it: edits from the phone, versions and crops, the library around the pictures, and an import that
keeps what was changed or removed in Curodav while bringing over what changed in Pineart."""

from __future__ import annotations

import io
import shutil
import sqlite3

from PIL import Image

from src import api_contract, db
from src.plugins.pineart import art
from tests.test_api_art import _h, _png, client  # noqa: F401
from tests.test_api_access import app_client  # noqa: F401

API = "/api/v1/media/art"


def _all(client, h):
    return client.get(API, params={"sensitive": True}, headers=h).json()


def _save(client, h, colour, tags="Sky"):
    return client.post(f"{API}/items", files={"file": ("a.png", _png(colour), "image/png")}, data={"title": colour, "tags": tags}, headers=h).json()["uid"]


def test_pictures_keywords_boards_and_profile_change_from_the_phone(client, monkeypatch):
    monkeypatch.delenv(api_contract.STRICT, raising=False)  # sends a field the server passes over
    h = _h(client)
    red, blue = _save(client, h, "red"), _save(client, h, "blue")
    assert client.patch(f"{API}/items/{red}", json={"title": "Dawn", "tags": ["Sky", "Warm"]}, headers=h).status_code == 200
    assert client.put(f"{API}/categories/Show", json={"color": "#e63946"}, headers=h).status_code == 200
    assert client.put(f"{API}/keywords/Warm", json={"category": "Show", "sensitive": True, "name": "Heat"}, headers=h).json() == {"name": "Heat"}
    got = _all(client, h)
    assert next(i for i in got["items"] if i["uid"] == red)["tags"] == ["Heat", "Sky"]
    assert [i["uid"] for i in client.get(API, headers=h).json()["items"]] == [blue]
    board = client.post(f"{API}/boards", json={"name": "Hot", "dynamic": True, "query": ["Heat"], "sub_tags": ["Sky"]}, headers=h).json()["uid"]
    hand = client.post(f"{API}/boards", json={"name": "Hand"}, headers=h).json()["uid"]
    client.put(f"{API}/boards/{hand}/items", json={"add": [red, blue]}, headers=h)
    client.put(f"{API}/boards/{hand}/items", json={"order": [blue, red]}, headers=h)
    assert client.put(f"{API}/boards/{board}/items", json={"add": [red]}, headers=h).status_code == 422
    assert client.post(f"{API}/links", json={"url": "https://example.org/shop"}, headers=h).status_code in (404, 405)  # links are Curocast's (D25)
    client.put(f"{API}/profile", json={"display_name": "Me", "description": "Hi", "other": "x"}, headers=h)
    client.post(f"{API}/keywords/Heat/merge", json={"into": "Sky"}, headers=h)
    got = _all(client, h)
    boards = {b["name"]: b for b in got["boards"] if not b["automatic"]}
    assert boards["Hand"]["items"] == [blue, red] and boards["Hot"]["query"] == ["Sky"] and boards["Hot"]["sub_tags"] == ["Sky"]
    assert [k["name"] for k in got["keywords"]] == ["Sky"] and (got["profile"]["display_name"], got["profile"]["description"]) == ("Me", "Hi") and set(got["profile"]) == {"display_name", "description", "avatar", "banner"}
    assert "profile_links" not in got
    assert got["links"] == [] and len(got["items"]) == 2
    assert client.put(f"{API}/keywords/Sky", json={}, headers=_h(client, "read:media")).status_code == 403


def test_the_bin_versions_and_crops(client):
    h = _h(client)
    red = _save(client, h, "red")
    version = client.post(f"{API}/items/{red}/versions", files={"file": ("b.png", _png("maroon"), "image/png")}, data={"label": "Dark"}, headers=h).json()["uid"]
    client.put(f"{API}/items/{red}/shown", json={"version": version}, headers=h)
    (item,) = _all(client, h)["items"]
    assert item["shown"] == version and [v["label"] for v in item["versions"]] == ["", "Dark"]
    assert client.get(f"{API}/items/{red}/image", headers=h).content == _png("maroon")
    cut = client.post(f"{API}/items/{red}/crop", json={"box": [0, 0, 0.5, 0.5]}, headers=h).json()["uid"]
    avatar = client.post(f"{API}/items/{red}/crop", json={"box": [0.2, 0.2, 0.6, 0.8], "target": "avatar"}, headers=h).json()["uid"]
    got = _all(client, h)
    assert {i["uid"] for i in got["items"]} == {red, cut} and got["profile"]["avatar"] == avatar
    assert next(i for i in got["items"] if i["uid"] == cut)["width"] == 450
    assert client.get(f"{API}/items/{avatar}/image", headers=h).status_code == 200
    assert client.post(f"{API}/items/{red}/crop", json={"box": [0.5, 0, 0.2, 1]}, headers=h).status_code == 422
    assert client.delete(f"{API}/items/{red}", params={"forever": True}, headers=h).status_code == 404  # only from the bin
    client.delete(f"{API}/items/{red}", headers=h)
    assert [t["uid"] for t in _all(client, h)["trash"]] == [red]
    assert client.get(f"{API}/items/{red}/image", params={"size": 480}, headers=h).status_code == 200  # the bin shows it
    client.post(f"{API}/items/{red}/restore", headers=h)
    assert next(i for i in _all(client, h)["items"] if i["uid"] == red)["versions"]
    client.delete(f"{API}/items/{red}", headers=h)
    path = art.folder()
    files = len([p for p in path.rglob("*.png")])
    assert client.delete(f"{API}/items/{red}", params={"forever": True}, headers=h).status_code == 200
    assert len([p for p in path.rglob("*.png")]) == files - 2 and not _all(client, h)["trash"]


def _theirs(root, sql, *args):
    src = sqlite3.connect(root / "db.sqlite3")
    src.execute(sql, args)
    src.commit()
    src.close()


def test_look_alikes_are_paired(client):
    h = _h(client)
    out = []
    for quality in (95, 60):
        img = Image.linear_gradient("L").rotate(90).convert("RGB")
        img.paste((255, 255, 255), (20, 20, 120, 100))
        img.paste((0, 0, 0), (150, 140, 230, 240))
        data = io.BytesIO()
        img.save(data, format="JPEG", quality=quality)
        out.append(client.post(f"{API}/items", files={"file": ("g.jpg", data.getvalue(), "image/jpeg")}, headers=h).json()["uid"])
    _save(client, h, "red")
    assert [sorted(p) for p in client.get(f"{API}/near-duplicates", headers=h).json()["pairs"]] == [sorted(out)]