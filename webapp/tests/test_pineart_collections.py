"""Collections (István 2026-12-26): named views of one tag each. Three to start with; renaming, re-tagging and deleting never
touch the pictures or the tag; a photo with camera details lands in the Pictures collection; careless input gets a plain answer."""

from __future__ import annotations

from tests.test_api_access import app_client  # noqa: F401
from tests.test_pineart_photos import ART, auth, client, jpeg, pattern, save, token  # noqa: F401


def library(client, token):
    return client.get(ART, headers=auth(token)).json()


def collections(client, token):
    return library(client, token)["collections"]


def test_pineart_starts_with_art_pictures_and_inspiration(client, token):
    assert [(c["uid"], c["name"], c["tag"]) for c in collections(client, token)] == [
        ("art", "Art", "Art"), ("pictures", "Pictures", "Pictures"), ("inspiration", "Inspiration", "Inspiration")]


def test_add_rename_retag_and_delete_a_collection(client, token):
    made = client.post(f"{ART}/collections", headers=auth(token), json={"name": "  Sketches  "})
    assert made.status_code == 201, made.text
    uid = made.json()["uid"]
    mine = next(c for c in collections(client, token) if c["uid"] == uid)
    assert (mine["name"], mine["tag"]) == ("Sketches", "Sketches")  # the tag follows the name when none is typed
    assert "Sketches" in [k["name"] for k in library(client, token)["keywords"]]  # the tag exists before any picture has it
    assert client.patch(f"{ART}/collections/{uid}", headers=auth(token), json={"name": "Drawings", "tag": "drawing"}).status_code == 200
    mine = next(c for c in collections(client, token) if c["uid"] == uid)
    assert (mine["name"], mine["tag"]) == ("Drawings", "drawing")
    assert client.delete(f"{ART}/collections/{uid}", headers=auth(token)).status_code == 200
    assert uid not in [c["uid"] for c in collections(client, token)]
    assert client.delete(f"{ART}/collections/{uid}", headers=auth(token)).status_code == 404  # twice: gone, not an error page


def test_deleting_a_collection_keeps_its_pictures_and_tag(client, token):
    saved = save(client, token, jpeg(pattern(3), camera=None, gps=None), tags="Art")
    assert saved.status_code == 201, saved.text
    assert client.delete(f"{ART}/collections/art", headers=auth(token)).status_code == 200
    item = next(i for i in library(client, token)["items"] if i["uid"] == saved.json()["uid"])
    assert "Art" in item["tags"]


def test_one_tag_shows_in_one_collection_whatever_its_case(client, token):
    refused = client.post(f"{ART}/collections", headers=auth(token), json={"name": "More art", "tag": "art"})
    assert refused.status_code in (400, 409, 422), refused.text
    assert "Art" in refused.text  # names the collection that already shows it


def test_careless_names_get_a_plain_answer(client, token):
    for body in ({"name": ""}, {"name": "   "}, {"name": "a, b"}, {"name": "Fine", "tag": "x,y"}, {}):
        answer = client.post(f"{ART}/collections", headers=auth(token), json=body)
        assert answer.status_code in (400, 422), (body, answer.text)
    long = client.post(f"{ART}/collections", headers=auth(token), json={"name": "x" * 500})
    assert long.status_code == 201 and len(next(c for c in collections(client, token) if c["uid"] == long.json()["uid"])["name"]) == 100
    assert client.patch(f"{ART}/collections/nope", headers=auth(token), json={"name": "X"}).status_code == 404


def test_at_most_twenty_collections(client, token):
    for n in range(17):
        assert client.post(f"{ART}/collections", headers=auth(token), json={"name": f"C{n}"}).status_code == 201
    assert client.post(f"{ART}/collections", headers=auth(token), json={"name": "One too many"}).status_code in (400, 422)


def test_a_photo_lands_in_pictures_and_follows_its_new_tag(client, token):
    first = save(client, token, jpeg(pattern(5)))
    assert "Pictures" in next(i for i in library(client, token)["items"] if i["uid"] == first.json()["uid"])["tags"]
    client.patch(f"{ART}/collections/pictures", headers=auth(token), json={"tag": "Photos"})
    second = save(client, token, jpeg(pattern(9)))
    assert "Photos" in next(i for i in library(client, token)["items"] if i["uid"] == second.json()["uid"])["tags"]
    client.delete(f"{ART}/collections/pictures", headers=auth(token))
    third = save(client, token, jpeg(pattern(13)))
    assert next(i for i in library(client, token)["items"] if i["uid"] == third.json()["uid"])["tags"] == []  # no Pictures collection, no auto tag


def test_a_downloaded_picture_is_not_tagged_a_photo(client, token):
    saved = save(client, token, jpeg(pattern(7), camera=None, when=None, gps=None))
    assert next(i for i in library(client, token)["items"] if i["uid"] == saved.json()["uid"])["tags"] == []


def test_collections_need_a_sign_in(client):
    assert client.get(ART).status_code == 401
    assert client.post(f"{ART}/collections", json={"name": "X"}).status_code == 401


def test_a_category_sorts_into_one_collection(client, token):
    """Art, Pictures or Inspiration per tag category (István 2026-12-27): none until picked, a collection that is gone refused, and
    a deleted collection's categories sort into none again; the web page shows a picture with such a tag in that collection."""
    def category(name):
        return next(c for c in library(client, token)["categories"] if c["name"] == name)

    assert client.put(f"{ART}/categories/Character", headers=auth(token), json={"color": "#112233"}).status_code == 200
    assert category("Character")["collection"] == ""  # kept data and new categories sort nowhere until one is picked
    assert client.put(f"{ART}/categories/Character", headers=auth(token), json={"collection": "inspiration"}).status_code == 200
    assert category("Character")["collection"] == "inspiration"
    assert client.put(f"{ART}/categories/Character", headers=auth(token), json={"color": "#445566"}).status_code == 200
    assert category("Character")["collection"] == "inspiration"  # a change that does not name it keeps it
    refused = client.put(f"{ART}/categories/Character", headers=auth(token), json={"collection": "nope"})
    assert refused.status_code in (400, 422), refused.text
    assert client.delete(f"{ART}/collections/inspiration", headers=auth(token)).status_code == 200
    assert category("Character")["collection"] == ""
    assert client.put(f"{ART}/categories/Character", headers=auth(token), json={"collection": "art"}).status_code == 200
    assert client.put(f"{ART}/categories/Character", headers=auth(token), json={"collection": ""}).status_code == 200
    assert category("Character")["collection"] == ""
