"""Photos in Pineart (2026-12-26): details read when a photo is added, My photo, HEIC and RAW shown as JPEG, near-copies offered,
and what a careless upload gets."""

from __future__ import annotations

import io

from PIL import Image


def picture(colour=(200, 30, 30), size=(64, 48), fmt="PNG") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, format=fmt)
    return out.getvalue()


import pytest

from tests.test_api_access import app_client  # noqa: F401
from tests.test_api_art import _h, client  # noqa: F401  Curo's app with Pineart's folder in tmp


@pytest.fixture
def token(client):
    return _h(client, "read:media write:media")


def auth(token):
    return token

ART = "/api/v1/media/art"




def pattern(seed=1, size=(320, 240)):
    """A picture with something to compare (a flat colour has no look)."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", size, (240, 240, 235))
    draw = ImageDraw.Draw(img)
    for i in range(12):
        x = (seed * 37 + i * 53) % size[0]
        y = (seed * 91 + i * 29) % size[1]
        draw.rectangle([x, y, x + 40 + i * 3, y + 25 + i * 2], fill=((seed * 50 + i * 20) % 255, (i * 40) % 255, (seed * 90) % 255))
    return img


def jpeg(img, camera=("Google", "Pixel 7"), when="2025:08:14 18:30:05", gps=(44.4268, 26.1025), quality=92):
    from PIL import Image

    exif = Image.Exif()
    if camera:
        exif[0x010F], exif[0x0110] = camera
    if when:
        exif.get_ifd(0x8769)[0x9003] = when
    if gps:
        lat, lon = gps
        def dms(v):
            v = abs(v); d = int(v); m = int((v - d) * 60); s = round(((v - d) * 60 - m) * 60, 2)
            return (d, m, s)
        exif.get_ifd(0x8825).update({1: "N" if lat >= 0 else "S", 2: dms(lat), 3: "E" if lon >= 0 else "W", 4: dms(lon)})
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=quality, exif=exif)
    return out.getvalue()


def save(client, token, data, name="p.jpg", **form):
    return client.post(f"{ART}/items", headers=auth(token), files={"file": (name, data, "application/octet-stream")}, data=form)


def item(client, token, uid):
    return next(i for i in client.get(ART, headers=auth(token)).json()["items"] if i["uid"] == uid)


def test_a_phone_photo_keeps_when_where_and_what_and_is_my_photo(client, token):
    saved = save(client, token, jpeg(pattern(1)))
    assert saved.status_code == 201, saved.text
    mine = item(client, token, saved.json()["uid"])
    assert mine["taken_at"] == "2025-08-14T18:30:05" and mine["camera"] == "Google Pixel 7"
    assert mine["place"].startswith("Bucharest") or mine["place"].startswith("Bucure"), mine["place"]
    assert mine["tags"] == []  # it lands in Photos by its camera details, with no keyword (collections.py)


def test_a_picture_from_the_web_or_a_screenshot_is_not_my_photo(client, token):
    web = save(client, token, jpeg(pattern(2)), source_url="https://example.org/a").json()["uid"]
    shot = save(client, token, jpeg(pattern(3), camera=None, gps=None, when=None)).json()["uid"]
    assert item(client, token, web)["tags"] == [] and item(client, token, shot)["tags"] == []
    assert item(client, token, shot)["taken_at"] == "" and item(client, token, shot)["place"] == ""


def test_odd_exif_never_refuses_a_photo(client, token):
    for n, (when, gps) in enumerate((("0000:00:00 00:00:00", (0.0, 0.0)), ("2025:13:45 99:00:00", None), ("garbage", (95.0, 200.0)))):
        saved = save(client, token, jpeg(pattern(10 + n), when=when, gps=gps))
        assert saved.status_code == 201, saved.text
        mine = item(client, token, saved.json()["uid"])
        assert mine["taken_at"] == "" and mine["place"] == "", mine


def test_a_heic_photo_shows_as_jpeg_and_downloads_as_it_came(client, token):
    import pillow_heif

    pillow_heif.register_heif_opener()
    out = io.BytesIO()
    pattern(4).save(out, format="HEIF")
    saved = save(client, token, out.getvalue(), name="IMG_0001.HEIC")
    assert saved.status_code == 201, saved.text
    uid = saved.json()["uid"]
    shown = client.get(f"{ART}/items/{uid}/image", headers=auth(token))
    assert shown.headers["content-type"] == "image/jpeg" and shown.content[:3] == b"\xff\xd8\xff"
    own = client.get(f"{ART}/items/{uid}/image?own=true", headers=auth(token))
    assert own.headers["content-type"] == "image/heic" and own.content == out.getvalue()
    assert client.get(f"{ART}/items/{uid}/image?size=480", headers=auth(token)).headers["content-type"] == "image/webp"


def raw_file():
    """A stand-in for a camera RAW: a TIFF-like header, then the camera's embedded JPEG preview, then sensor bytes."""
    return b"II*\x00" + b"\x00" * 200 + jpeg(pattern(5), camera=("Canon", "Canon EOS R6")) + b"\x13" * 5000


def test_a_raw_photo_shows_its_embedded_preview_and_keeps_the_raw(client, token):
    data = raw_file()
    saved = save(client, token, data, name="IMG_9001.CR2")
    assert saved.status_code == 201, saved.text
    uid = saved.json()["uid"]
    mine = item(client, token, uid)
    assert mine["camera"] == "Canon EOS R6" and mine["tags"] == []
    assert client.get(f"{ART}/items/{uid}/image", headers=auth(token)).headers["content-type"] == "image/jpeg"
    own = client.get(f"{ART}/items/{uid}/image?own=true", headers=auth(token))
    assert own.headers["content-type"] == "image/x-canon-cr2" and own.content == data


def test_careless_files_get_a_clear_answer(client, token):
    not_picture = save(client, token, b"just some text, renamed", name="holiday.jpg")
    assert not_picture.status_code == 422 and "not a picture" in not_picture.text
    empty_raw = save(client, token, b"II*\x00" + b"\x00" * 900, name="broken.NEF")
    assert empty_raw.status_code == 422 and "RAW" in empty_raw.text
    assert client.get(ART, headers=auth(token)).json()["items"] == []


def test_a_near_copy_names_the_one_already_kept(client, token):
    first = save(client, token, jpeg(pattern(6), quality=95)).json()
    again = save(client, token, jpeg(pattern(6).resize((300, 225)), quality=60)).json()  # the same shot, saved smaller
    other = save(client, token, jpeg(pattern(7))).json()
    assert first["similar"] == [] and again["new"] and again["similar"] == [first["uid"]]
    assert first["uid"] not in other["similar"]
    pairs = client.get(f"{ART}/near-duplicates", headers=auth(token)).json()["pairs"]
    assert [sorted(p) for p in pairs] == [sorted([first["uid"], again["uid"]])]  # added in the same second: either order
    client.delete(f"{ART}/items/{first['uid']}", headers=auth(token))  # binned: no longer offered
    assert save(client, token, jpeg(pattern(6), quality=80)).json()["similar"] == [again["uid"]]


def test_pictures_kept_before_photos_get_their_details_later(client, token):
    from src.plugins.pineart import art
    from src import db

    uid = save(client, token, jpeg(pattern(8))).json()["uid"]
    with db.connect(client.app.state.settings.db_path, reuse_schema=True) as conn:
        conn.execute("UPDATE art_items SET look = NULL, taken_at = '', camera = '', place = '', lat = NULL, lon = NULL WHERE uid = ?", (uid,))
        conn.commit()
        assert art.read_details(conn) == 0
        row = conn.execute("SELECT look, camera, place FROM art_items WHERE uid = ?", (uid,)).fetchone()
    assert row["look"] and row["camera"] == "Google Pixel 7" and row["place"]


def test_deleting_for_good_takes_the_shown_jpeg_too(client, token):
    from src.plugins.pineart import art

    import pillow_heif

    pillow_heif.register_heif_opener()
    out = io.BytesIO()
    pattern(9).save(out, format="HEIF")
    uid = save(client, token, out.getvalue(), name="a.heic").json()["uid"]
    files = art.folder()
    assert len([p for p in files.rglob("*") if p.is_file() and ".thumbs" not in p.parts]) == 2
    client.delete(f"{ART}/items/{uid}", headers=auth(token))
    client.delete(f"{ART}/items/{uid}?forever=true", headers=auth(token))
    assert [p for p in files.rglob("*") if p.is_file() and ".thumbs" not in p.parts] == []


def test_a_plain_png_is_unchanged(client, token):
    uid = save(client, token, picture(), name="a.png").json()["uid"]
    assert client.get(f"{ART}/items/{uid}/image", headers=auth(token)).headers["content-type"] == "image/png"
