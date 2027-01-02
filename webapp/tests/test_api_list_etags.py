"""The long lists a phone asks for again and again carry an ETag: an unchanged list is a short 304, a changed one the new list (QA-10)."""

from __future__ import annotations

from tests.test_api_access import _bearer, _personal_token, app_client  # noqa: F401


def _h(client, scopes):
    return _bearer(_personal_token(client, scopes)[1])


def _again(client, url, headers):
    first = client.get(url, headers=headers)
    assert first.status_code == 200 and first.headers["etag"]
    again = client.get(url, headers={**headers, "If-None-Match": first.headers["etag"]})
    assert again.status_code == 304 and not again.content
    return first


def test_contacts_answer_304_until_one_changes(app_client):
    w = _h(app_client, "write:contacts")
    app_client.post("/api/v1/contacts", json={"full_name": "Ada Lovelace"}, headers=w)
    first = _again(app_client, "/api/v1/contacts", w)
    app_client.post("/api/v1/contacts", json={"full_name": "Charles Babbage"}, headers=w)
    changed = app_client.get("/api/v1/contacts", headers={**w, "If-None-Match": first.headers["etag"]})
    assert changed.status_code == 200 and len(changed.json()["items"]) == 2


def test_the_notebook_library_and_the_tracker_items_answer_304(app_client):
    _again(app_client, "/api/v1/notebook/library", _h(app_client, "read:notes"))
    _again(app_client, "/api/v1/media/items", _h(app_client, "read:media"))
