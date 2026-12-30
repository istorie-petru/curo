"""Collections (István 2026-12-26, reworked 2026-12-30): five come with Pineart and stay; the user adds more; a collection holds the
keywords of its groups and keywords of its own, never a tag of its own; NSFW holds the sensitive keywords; a photo with camera details
lands in Photos with no keyword added; a new installation has no groups and no keywords; careless input gets a plain answer."""

from __future__ import annotations

from tests.test_api_access import app_client  # noqa: F401
from tests.test_pineart_photos import ART, auth, client, jpeg, pattern, save, token  # noqa: F401


def library(client, token):
    return client.get(ART, headers=auth(token), params={"sensitive": True}).json()


def collections(client, token):
    return {c["uid"]: c for c in library(client, token)["collections"]}


def test_pineart_comes_with_five_collections_and_nothing_else(client, token):
    got = library(client, token)
    assert [(c["uid"], c["name"], c["built_in"]) for c in got["collections"]] == [
        ("art", "Art", True), ("pictures", "Photos", True), ("inspiration", "Inspiration", True), ("wallpaper", "Wallpaper", True), ("nsfw", "NSFW", True)]
    assert got["keywords"] == [] and got["categories"] == []  # the user makes the groups and the keywords
    assert "rules" not in got


def test_the_five_can_be_renamed_not_deleted(client, token):
    refused = client.delete(f"{ART}/collections/art", headers=auth(token))
    assert refused.status_code in (400, 422) and "renamed" in refused.text
    assert client.patch(f"{ART}/collections/art", headers=auth(token), json={"name": "Drawings"}).status_code == 200
    assert collections(client, token)["art"]["name"] == "Drawings"


def test_add_rename_fill_and_delete_a_collection(client, token):
    client.put(f"{ART}/categories/Scenery", headers=auth(token), json={"color": "#2a8a52"})
    client.put(f"{ART}/keywords/Cats", headers=auth(token), json={})
    made = client.post(f"{ART}/collections", headers=auth(token), json={"name": "  Posters  ", "groups": ["scenery"], "keywords": ["cats"]})
    assert made.status_code == 201, made.text
    uid = made.json()["uid"]
    mine = collections(client, token)[uid]
    assert (mine["name"], mine["built_in"], mine["groups"], mine["keywords"]) == ("Posters", False, ["Scenery"], ["Cats"])
    assert next(c for c in library(client, token)["categories"] if c["name"] == "Scenery")["collections"] == [uid]
    assert next(k for k in library(client, token)["keywords"] if k["name"] == "Cats")["collections"] == [uid]
    assert client.patch(f"{ART}/collections/{uid}", headers=auth(token), json={"keywords": []}).status_code == 200
    assert collections(client, token)[uid]["keywords"] == [] and collections(client, token)[uid]["groups"] == ["Scenery"]
    refused = client.patch(f"{ART}/collections/{uid}", headers=auth(token), json={"groups": ["Nope"]})
    assert refused.status_code in (400, 422) and "Nope" in refused.text
    assert client.delete(f"{ART}/collections/{uid}", headers=auth(token)).status_code == 200
    assert uid not in collections(client, token)
    assert next(c for c in library(client, token)["categories"] if c["name"] == "Scenery")["collections"] == []  # the group stays
    assert client.delete(f"{ART}/collections/{uid}", headers=auth(token)).status_code == 404  # twice: gone, not an error page


def test_a_group_and_a_keyword_join_several_collections(client, token):
    def group():
        return next(c for c in library(client, token)["categories"] if c["name"] == "Characters")

    assert client.put(f"{ART}/categories/Characters", headers=auth(token), json={"collections": ["art", "wallpaper", "art"]}).status_code == 200
    assert sorted(group()["collections"]) == ["art", "wallpaper"]
    assert client.put(f"{ART}/categories/Characters", headers=auth(token), json={"color": "#445566"}).status_code == 200
    assert sorted(group()["collections"]) == ["art", "wallpaper"]  # a change that does not name them keeps them
    assert client.put(f"{ART}/categories/Characters", headers=auth(token), json={"collections": ["nope"]}).status_code in (400, 422)
    assert client.put(f"{ART}/categories/Characters", headers=auth(token), json={"name": "People"}).status_code == 200
    assert sorted(next(c for c in library(client, token)["categories"] if c["name"] == "People")["collections"]) == ["art", "wallpaper"]
    assert client.put(f"{ART}/keywords/Akaashi", headers=auth(token), json={"category": "People", "collections": ["inspiration"]}).status_code == 200
    word = next(k for k in library(client, token)["keywords"] if k["name"] == "Akaashi")
    assert (word["category"], word["collections"]) == ("People", ["inspiration"])  # its own; the group's come on top on the page
    assert client.put(f"{ART}/keywords/Akaashi", headers=auth(token), json={"name": "Keiji Akaashi"}).status_code == 200
    assert collections(client, token)["inspiration"]["keywords"] == ["Keiji Akaashi"]  # a renamed keyword keeps its collections
    assert client.delete(f"{ART}/categories/People", headers=auth(token)).status_code == 200
    assert collections(client, token)["art"]["groups"] == []


def test_nsfw_is_a_collection_and_hides_its_pictures(client, token):
    saved = save(client, token, jpeg(pattern(3), camera=None, gps=None), tags="Spicy")
    assert saved.status_code == 201, saved.text
    assert client.put(f"{ART}/keywords/Spicy", headers=auth(token), json={"collections": ["nsfw"]}).status_code == 200
    assert next(k for k in library(client, token)["keywords"] if k["name"] == "Spicy")["sensitive"] is True
    plain = client.get(ART, headers=auth(token)).json()
    assert saved.json()["uid"] not in [i["uid"] for i in plain["items"]]  # left out unless asked for
    assert client.put(f"{ART}/keywords/Spicy", headers=auth(token), json={"sensitive": False}).status_code == 200  # the phone's switch
    assert collections(client, token)["nsfw"]["keywords"] == []
    assert saved.json()["uid"] in [i["uid"] for i in client.get(ART, headers=auth(token)).json()["items"]]
    client.put(f"{ART}/categories/Adult", headers=auth(token), json={"collections": ["nsfw"]})
    client.put(f"{ART}/keywords/Spicy", headers=auth(token), json={"category": "Adult"})
    assert next(k for k in library(client, token)["keywords"] if k["name"] == "Spicy")["sensitive"] is True  # through its group


def test_careless_names_get_a_plain_answer(client, token):
    for body in ({"name": ""}, {"name": "   "}, {}):
        answer = client.post(f"{ART}/collections", headers=auth(token), json=body)
        assert answer.status_code in (400, 422), (body, answer.text)
    long = client.post(f"{ART}/collections", headers=auth(token), json={"name": "x" * 500})
    assert long.status_code == 201 and len(collections(client, token)[long.json()["uid"]]["name"]) == 100
    assert client.patch(f"{ART}/collections/nope", headers=auth(token), json={"name": "X"}).status_code == 404


def test_at_most_twenty_collections(client, token):
    for n in range(15):
        assert client.post(f"{ART}/collections", headers=auth(token), json={"name": f"C{n}"}).status_code == 201
    assert client.post(f"{ART}/collections", headers=auth(token), json={"name": "One too many"}).status_code in (400, 422)


def test_a_photo_gets_no_keyword(client, token):
    """A photo with camera details lands in Photos by its camera details alone (the page reads them), not by a keyword."""
    first = save(client, token, jpeg(pattern(5)))
    item = next(i for i in library(client, token)["items"] if i["uid"] == first.json()["uid"])
    assert item["tags"] == [] and item["camera"]
    assert library(client, token)["keywords"] == []


def test_collections_need_a_sign_in(client):
    assert client.get(ART).status_code == 401
    assert client.post(f"{ART}/collections", json={"name": "X"}).status_code == 401
