"""QA-5 (Q4 Works without the internet): with every outside host unreachable, every page still answers quickly and says what
it could not fetch; Tracker's Search shelves stop asking the web on every open."""

import errno
import socket
import time

import pytest

from src import api_discover, main
from tests.test_alpha import client  # noqa: F401
from tests.web_api import as_web_app

PAGES = ["/", "/tasks", "/habits", "/calendar/week", "/notebook", "/contacts", "/explorer", "/curotrack", "/curocast", "/sound",
         "/finance", "/academic", "/documents", "/search?q=kant", "/settings"]
API = ["/api/v1/media/library", "/api/v1/media/starter", "/api/v1/media/search/kinds?kinds=book,anime&q=dune"]


@pytest.fixture
def offline(monkeypatch):
    tried = []
    for name in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)  # no proxy to lean on: the machine is simply offline
    import urllib.request

    monkeypatch.setattr(urllib.request, "_opener", None)  # an opener built by an earlier test keeps the proxy it read then
    monkeypatch.setenv("CC_MODULES", "notebook,library,pineart,finance,academic,teaching,accounts,texign")  # every part on, as a preview

    def refuse(address, *a, **k):
        host = address[0] if isinstance(address, tuple) else address
        if host in ("127.0.0.1", "localhost", "::1", "testserver"):
            return real(address, *a, **k)
        tried.append(host)
        raise OSError(errno.ENETUNREACH, "Network is unreachable")

    real, real_gai = socket.create_connection, socket.getaddrinfo  # taken before they are replaced
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: (_ for _ in ()).throw(socket.gaierror("offline"))
                        if host not in ("127.0.0.1", "localhost", "::1", "testserver") else real_gai(host, *a, **k))
    api_discover._starter_failed.clear()
    api_discover._kept.clear()  # answers an earlier test fetched (CI has a network) would stand in for the web
    return tried


def test_every_page_answers_quickly_with_the_internet_gone(offline, client):  # noqa: F811
    slow = {}
    web = as_web_app(client, "plack")  # Tracker's page asks with its own token
    client.get("/settings")  # the first request builds the routes (seconds when the machine is busy): that is Q1's, not the web's
    for page in PAGES + API:
        start = time.perf_counter()
        got = (web if page.startswith("/api/") else client).get(page, follow_redirects=True)
        took = time.perf_counter() - start
        assert got.status_code == 200, (page, got.status_code)
        if took > 3:
            slow[page] = round(took, 2)
    assert slow == {}


def test_the_search_shelves_ask_the_web_once_then_wait(offline, client):  # noqa: F811
    client = as_web_app(client, "plack")
    first = client.get("/api/v1/media/starter").json()
    assert first["sections"] == [] and "could not be reached" in first["note"]
    asked = len(offline)
    for _ in range(3):
        client.get("/api/v1/media/starter")
        client.get("/api/v1/media/library")
    assert len(offline) == asked  # no new attempt until STARTER_RETRY has passed
