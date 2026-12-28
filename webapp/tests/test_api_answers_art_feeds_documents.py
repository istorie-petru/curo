"""Every answer of the Pineart, pictures, feeds and documents routes fits its model (tests/conftest.py checks strictly), full and empty."""

from __future__ import annotations

import io
import json

import pytest
from PIL import Image

from src import access_tokens, clock, files_tree, link_preview, module_workers, modules
from src.plugins.curonotes import export as notebook_export
from src.plugins.curocast import feeds
from src.plugins.documents.texign import jobs
from tests.test_api_access import _bearer, _conn, _personal_token, app_client  # noqa: F401
from tests.api_helpers import _h, _png, client  # noqa: F401
from tests.test_feeds import ATOM, RSS, fake
from tests.test_notebook_export import client as notes_client  # noqa: F401

DOCS = "/api/v1/documents"


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    monkeypatch.setattr(link_preview, "fetch", lambda url: None)
    monkeypatch.setattr(feeds, "http_get", fake({}))


def _caller(client, headers):
    def call(method, path, status=200, **kwargs):
        answer = client.request(method, path, headers=headers, **kwargs)
        assert answer.status_code == status, f"{method} {path}: {answer.text}"
        return answer.json()
    return call


def _file(data):
    return {"file": ("a.png", data, "image/png")}


def _pattern(corner):
    """A gradient, so near duplicates have something to compare; `corner` makes the file another one."""
    img = Image.radial_gradient("L").resize((300, 200)).convert("RGB")
    img.putpixel((0, 0), (corner, 0, 0))
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


# ---------------------------------------------------------------- feeds and links

BARE = b'<rss version="2.0"><channel><item><title>No date</title><guid>g1</guid></item><item><link>https://bare.example/2</link></item></channel></rss>'
OPML = b"""<opml version="2.0"><body><outline text="News"><outline type="rss" text="Blog" xmlUrl="https://blog.example/feed"/></outline>
<outline type="rss" text="Gone" xmlUrl="https://gone.example/feed"/></body></opml>"""


def test_feeds_full_bare_and_empty(app_client, monkeypatch):
    call = _caller(app_client, _bearer(_personal_token(app_client, "write:feeds")[1]))
    assert call("GET", "/api/v1/feeds/items") == {"items": [], "next": ""}
    assert call("POST", "/api/v1/feeds/items/read", json={}) == {"marked": 0}
    assert call("POST", "/api/v1/feeds/opml", content=b"<opml><body/></opml>") == {"added": 0, "skipped": []}

    monkeypatch.setattr(feeds, "http_get", fake({"https://tech.example/f": RSS, "https://blog.example/feed": ATOM, "https://bare.example/f": BARE}))
    tech = call("POST", "/api/v1/feeds", 201, json={"url": "https://tech.example/f", "keyword": "Tech", "importance": "high"})
    bare = call("POST", "/api/v1/feeds", 201, json={"url": "https://bare.example/f"})
    assert (bare["title"], bare["last_fetch"]) == ("bare.example", "")
    imported = call("POST", "/api/v1/feeds/opml", content=OPML)
    assert imported["added"] == 1 and imported["skipped"][0].startswith("Gone: ")
    assert call("POST", f"/api/v1/feeds/{tech['uid']}/refresh")["added"] == 0
    monkeypatch.setattr(feeds, "http_get", fake({}))
    failed = call("POST", f"/api/v1/feeds/{bare['uid']}/refresh")
    assert failed["failures"] == 1 and failed["last_error"]
    assert len(call("GET", "/api/v1/feeds")["items"]) == 3
    page = call("GET", "/api/v1/feeds/items", params={"limit": 1})
    assert page["next"] and call("GET", "/api/v1/feeds/items", params={"before": page["next"]})["items"]
    item = call("GET", "/api/v1/feeds/items", params={"source": bare["uid"]})["items"][0]
    assert item["author"] == "" and call("PATCH", f"/api/v1/feeds/items/{item['uid']}", json={"read": True, "starred": True})["starred"]
    assert call("PATCH", f"/api/v1/feeds/{tech['uid']}", json={"keep_limit": 10, "title": ""})["keep_limit"] == 10
    assert call("POST", "/api/v1/feeds/items/read", json={"source": tech["uid"]})["marked"] == 2
    assert call("DELETE", f"/api/v1/feeds/{tech['uid']}") == {"deleted": tech["uid"]}


def test_links_with_and_without_everything(client, monkeypatch):
    call = _caller(client, _h(client, "write:feeds"))
    assert call("GET", "/api/v1/links") == {"items": []}
    bare = call("POST", "/api/v1/links", 201, json={"url": "https://a.example/"})
    assert (bare["title"], bare["cover"], bare["keywords"]) == ("", "", [])
    full = call("POST", "/api/v1/links", 201, json={"url": "https://b.example/", "title": "B", "note": "n", "keywords": ["x", "y"]})
    assert full["cover"] == ""  # covers were Pineart pictures; Curo keeps links without one
    assert call("PATCH", f"/api/v1/links/{bare['uid']}", json={"url": "https://c.example/", "title": "C"})["title"] == "C"
    assert len(call("GET", "/api/v1/links")["items"]) == 2
    assert call("DELETE", f"/api/v1/links/{full['uid']}") == {"deleted": full["uid"]}


# ---------------------------------------------------------------- documents

@pytest.fixture
def docs(notes_client, tmp_path, monkeypatch):
    root = tmp_path / "files"
    (root / "Collections" / "Notes" / "Documents").mkdir(parents=True)
    monkeypatch.setattr(files_tree, "root_for", lambda conn: root)
    monkeypatch.setattr(modules, "is_enabled", lambda key: True)
    monkeypatch.setattr(module_workers, "start", lambda key: False)
    monkeypatch.setattr(notebook_export, "export", lambda *a, **k: (b"%PDF-1", "Cave.pdf", "application/pdf"))
    with _conn(notes_client) as conn:
        secret = access_tokens.create_personal_token(conn, "t", "read:notes write:files")[1]
        yield conn, _caller(notes_client, _bearer(secret)), root


def test_builds_and_checks(docs):
    conn, call, _ = docs
    assert call("GET", f"{DOCS}/jobs") == {"builds": []}
    assert call("POST", f"{DOCS}/check", json={"sources": ["nobody"]})["problems"][0]["kind"] == "source"
    assert call("POST", f"{DOCS}/check", json={"sources": ["n1"]})["words"]
    done = call("POST", DOCS, 202, json={"text": "--article Cave --cover", "title": "Essay"})
    jobs.run_next(conn)
    assert call("GET", f"{DOCS}/jobs/{done['id']}")["state"] == "done"
    for more in ({"variant": "answers"}, {"exam": "1"}):  # the designer's
        jobs.add(conn, {"document": "Collections/Notes/Documents/a.json", "title": "", "doc_class": "article", **more})
    conn.execute("INSERT INTO texign_jobs (id, spec, state, error, created_at) VALUES ('old', ?, 'failed', 'x', '2026-01-01')",
                 (json.dumps({"sources": ["note:n1"], "title": "", "doc_class": "book", "theme": "texign"}),))
    conn.commit()
    builds = call("GET", f"{DOCS}/jobs")["builds"]
    assert len(builds) == 4 and builds[-1]["checks"] is None


def test_front_settings_themes_and_recipes(docs):
    _, call, root = docs
    assert not any(call("GET", f"{DOCS}/front")["front"].values())
    assert call("PATCH", f"{DOCS}/front", json={"author": "Ana", "address": "A\nB"})["front"]["address"] == "A\nB"
    assert call("PUT", f"{DOCS}/themes/mine", json={"colors": {"accent": "#123456"}})["colors"]["accent"] == "#123456"
    assert call("PATCH", f"{DOCS}/settings", json={"theme": "mine", "colophon": True, "lang": "fr"})["defaults"]["colophon"] == "1"
    assert [t["built_in"] for t in call("GET", f"{DOCS}/options")["themes"]] == [True, False]
    assert call("DELETE", f"{DOCS}/themes/mine") == {"deleted": "mine"}
    assert call("GET", f"{DOCS}/options")["defaults"]["theme"] == "texign", "the chosen theme is gone, so the built-in one is used again"
    assert call("GET", f"{DOCS}/recipes") == {"recipes": []}
    saved = call("PUT", f"{DOCS}/recipes/Mine", json={"sources": ["n1"]})
    (root / "Collections" / "Notes" / "byhand.texign.json").write_text('{"sources": [{"tag": "uni"}], "together": true}')
    assert {r["name"] for r in call("GET", f"{DOCS}/recipes")["recipes"]} == {"Mine", "byhand"}
    assert call("DELETE", f"{DOCS}/recipes/Mine") == {"deleted": saved["path"]}
