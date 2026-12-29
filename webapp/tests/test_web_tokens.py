"""The bridge from a signed-in browser to /api/v1 (routers/web_tokens.py): who gets a token, what it opens, when it ends, and that
nothing about the sign-in changes. Also what is written down when a call fails, and that the API is described to nobody outside."""

from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest

from src import access_tokens, api_log, auth, clock
from tests.test_api_access import _bearer, _conn, _login, app_client  # noqa: F401

ORIGIN = {"Origin": "http://testserver"}
SRC = Path(__file__).resolve().parents[1] / "src"


@pytest.fixture(autouse=True)
def _fresh_log():
    api_log.forget()


def _token(client, app="sound"):
    return client.post(f"/web-token/{app}", headers=ORIGIN)


def test_only_a_signed_in_browser_on_this_address_gets_a_token(app_client):
    assert _token(app_client).status_code in (302, 303, 401)
    _login(app_client)
    assert app_client.post("/web-token/sound", headers={"Origin": "https://elsewhere.example"}).status_code == 403
    assert _token(app_client, "nothing").status_code == 404
    got = _token(app_client)
    assert got.status_code == 200 and got.headers["cache-control"] == "no-store" and got.json()["expires_in"] == 1800


def test_asking_for_tokens_leaves_the_sign_in_as_it_was(app_client):
    _login(app_client)
    before = app_client.cookies.get(auth.SESSION_COOKIE)
    for _ in range(3):
        assert [c.split("=")[0] for c in _token(app_client).headers.get_list("set-cookie")] == ["curo_media_sound"], "only the cookie for its files"
    assert app_client.cookies.get(auth.SESSION_COOKIE) == before and app_client.get("/tasks").status_code == 200


def test_a_token_opens_its_own_app_only(app_client):
    _login(app_client)
    sound, plack = _token(app_client).json()["token"], _token(app_client, "plack").json()["token"]
    get = lambda path, secret: app_client.get("/api/v1" + path, headers=_bearer(secret)).status_code
    assert get("/notes", sound) == 403 and get("/media/library", sound) == 403
    assert get("/media/library", plack) == 200 and get("/media/music/library", plack) == 403
    with _conn(app_client) as conn:  # never among the user's own tokens, never in the activity list
        assert access_tokens.list_tokens(conn) == []
        assert conn.execute("SELECT COUNT(*) FROM api_activity").fetchone()[0] == 0


def test_no_web_token_reads_feeds_links_or_notes(app_client):
    """Curocast's page reads its own routes with the sign-in; neither browser token reaches feeds, links or notes."""
    _login(app_client)
    sound, plack = (_token(app_client, app).json()["token"] for app in ("sound", "plack"))
    get = lambda path, secret: app_client.get("/api/v1" + path, headers=_bearer(secret)).status_code
    assert get("/feeds", sound) == 403 and get("/links", plack) == 403 and get("/notes", plack) == 403
    assert get("/media/art", sound) == 403 and get("/media/art", plack) == 403
    pineart = _token(app_client, "pineart").json()["token"]  # Pineart is a plugin again (D25): its pictures, nothing else
    assert get("/media/art", pineart) == 200 and get("/feeds", pineart) == 403 and get("/links", pineart) == 403 and get("/notes", pineart) == 403
    assert get("/media/music/library", pineart) == 403 and get("/media/library", pineart) == 403


def test_a_token_that_ran_out_is_told_apart_and_does_not_count_as_guessing(app_client):
    _login(app_client)
    old = _token(app_client, "plack").json()["token"]
    clock.set_override(clock.now() + timedelta(minutes=31))
    for _ in range(40):  # far more than wrong tokens are allowed
        refused = app_client.get("/api/v1/media/library", headers=_bearer(old))
    assert refused.status_code == 401 and refused.json()["detail"]["error"] == "expired_token"
    assert app_client.get("/api/v1/media/library", headers=_bearer(_token(app_client, "plack").json()["token"])).status_code == 200


def test_signing_out_ends_the_tokens(app_client):
    _login(app_client)
    secret = _token(app_client, "plack").json()["token"]
    app_client.post("/logout", headers=ORIGIN)
    assert app_client.get("/api/v1/media/library", headers=_bearer(secret)).status_code == 401


def test_a_failed_call_is_written_with_its_route_and_reason_once(app_client, caplog):
    _login(app_client)
    secret = _token(app_client, "plack").json()["token"]
    with caplog.at_level(logging.WARNING, logger="curo.api_log"):
        for _ in range(3):
            app_client.get("/api/v1/media/items/nope", headers=_bearer(secret))
        app_client.get("/api/v1/notes")
    lines = [r.getMessage() for r in caplog.records if r.name.endswith("api_log")]
    assert len(lines) == 2 and lines[0].startswith("GET /api/v1/media/items/nope answered 404 (") and "Curotrack in the browser" in lines[0]
    assert "answered 401" in lines[1] and not any(secret in line for line in lines)


def test_what_a_page_could_not_reach_is_written_too(app_client, caplog):
    _login(app_client)
    secret = _token(app_client).json()["token"]
    problem = {"method": "GET", "path": "/api/v1/media/music/library?x=1", "kind": "network", "reason": "Failed\nto fetch", "times": 2}
    with caplog.at_level(logging.WARNING):
        got = app_client.post("/api/v1/problems", json={"problems": [problem]}, headers=_bearer(secret))
    assert got.json() == {"written": 1}
    assert "GET /api/v1/media/music/library: no answer (Failed to fetch), 2 times" in [r.getMessage() for r in caplog.records]
    assert app_client.post("/api/v1/problems", json={"problems": "x"}, headers=_bearer(secret)).status_code == 422


def test_the_api_is_described_only_to_someone_signed_in(app_client):
    paths = ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect", "/api/v1/openapi.json")
    assert all(app_client.get(p).status_code in (302, 303, 401, 404) for p in paths)
    _login(app_client)
    assert all(app_client.get(p).status_code == 404 for p in paths[:-1]) and app_client.get(paths[-1]).status_code == 401
    found = app_client.get(paths[-1], headers=_bearer(_token(app_client).json()["token"])).json()
    assert "/api/v1/media/music/library" in found["paths"]


GONE = re.compile(r"/(sound|plack)/(data|care)\b|/sound/video\b|/pineart/(data|items|boards|keywords|categories|rules|links|profile|bulk|near-duplicates)\b"
                  r"|(?<!/api/v1)/captures/((data|items?|albums|people|faces|similar|uploads?)\b|(image|file|play|face)/)"
                  r"|/plack/(cover|found-cover|video|collection)/|/music/artist/picture")


def test_no_page_calls_the_data_routes_that_are_gone():
    left = [f"{path.relative_to(SRC)}: {m.group(0)}" for folder in ("static", "templates") for path in (SRC / folder).rglob("*")
            if path.suffix in (".js", ".html") and path.name != "curo-api.js" for m in GONE.finditer(path.read_text(encoding="utf-8"))]
    assert not left, f"Call the API through static/api instead: {left}"


# ---------------------------------------------------------------- the media cookie: files for <img>, <audio> and <video>

@pytest.fixture
def song(app_client, tmp_path, monkeypatch):
    """A signed-in browser and the address of one song."""
    from src.plugins.curosound import music

    (tmp_path / "a.mp3").write_bytes(b"0123456789")
    monkeypatch.setattr(music, "folder", lambda: tmp_path)
    monkeypatch.setattr(music, "inside", lambda root, path: tmp_path / "a.mp3")
    _login(app_client)
    with _conn(app_client) as conn:
        conn.execute("INSERT INTO music_tracks (path, title, added_at) VALUES ('a.mp3', 'A', '2026-12-01')")
        conn.commit()
        uid = conn.execute("SELECT uid FROM music_tracks").fetchone()[0]
    return f"/api/v1/media/music/tracks/{uid}/stream"


def test_a_page_plays_and_seeks_a_song_with_its_media_cookie_and_not_with_the_sign_in(app_client, song):
    assert app_client.get(song).status_code == 401, "the session alone opens nothing"
    given = _token(app_client).headers["set-cookie"].lower()
    assert "httponly" in given and "samesite=strict" in given and "path=/api/v1/media/music" in given and "curo_media_sound" in given
    part = app_client.get(song, headers={"Range": "bytes=2-4"})
    assert part.status_code == 206 and part.content == b"234"


def test_the_media_cookie_reads_files_only_and_only_its_own_app(app_client, song):
    _token(app_client)
    assert app_client.get("/api/v1/media/music/library").status_code == 401
    assert app_client.put("/api/v1/media/music/favourites", json={}, headers=ORIGIN).status_code == 401
    assert app_client.get("/api/v1/media/library").status_code == 401  # Sound's cookie opens none of Curotrack's
    assert app_client.get(song, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 401
    assert app_client.get(song, headers=_bearer("cdv_wrong")).status_code == 401, "a request with a token is judged by it"
    secret = next(c.value for c in app_client.cookies.jar if c.name == "curo_media_sound")
    assert app_client.get("/api/v1/media/music/library", headers=_bearer(secret)).status_code == 401, "it is no bearer token"


def test_the_media_cookie_ends_with_the_sign_in_and_after_two_hours(app_client, song):
    _token(app_client)
    kept = next(c.value for c in app_client.cookies.jar if c.name == "curo_media_sound")
    now = clock.now()
    clock.set_override(now + timedelta(hours=2, minutes=1))
    assert app_client.get(song, headers={"Cookie": f"curo_media_sound={kept}"}).status_code == 401
    clock.set_override(now)
    assert app_client.get(song).status_code == 200
    app_client.post("/logout", headers=ORIGIN)
    for _ in range(40):  # a page still open: its pictures are refused, and nobody is shut out for it
        assert app_client.get(song, headers={"Cookie": f"curo_media_sound={kept}"}).status_code == 401



def test_the_pages_send_their_cookies_with_api_calls_which_the_api_itself_never_reads(app_client, tmp_path):
    """Behind Cloudflare Access every request needs Access's own cookie, else it is sent to Access's sign-in page and the page
    says Curo did not answer (songs that could not be added, 2026-12-28). So the browser client sends the page's cookies with
    every call; the API still opens only with the bearer token, the sign-in cookie alone opens nothing."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    script = tmp_path / "calls.mjs"
    script.write_text("""
const seen = [];
globalThis.fetch = async (url, init) => {
  seen.push(init.credentials);
  const answer = url.startsWith("/web-token/") ? { token: "t", expires_in: 1800 } : { ok: true };
  return new Response(JSON.stringify(answer), { status: 200, headers: { "Content-Type": "application/json" } });
};
const { CurodavApi } = await import(process.argv[2]);
const api = new CurodavApi({ app: "sound" });
await api.response("musicCareDropSong", { waiting: "x" });
console.log(JSON.stringify(seen));
""", encoding="utf-8")
    done = subprocess.run([node, str(script), (SRC / "static" / "api" / "curodav-api.js").as_uri()], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == ["same-origin", "same-origin"], "the token and the call both carry the page's cookies"
    _login(app_client)
    app_client.cookies.set("CF_Authorization", "from-the-gate")
    assert app_client.get("/api/v1/media/music/library").status_code == 401, "the sign-in cookie is no key to the API"
    sound = _token(app_client).json()["token"]
    assert app_client.get("/api/v1/media/music/library", headers=_bearer(sound)).status_code == 200
