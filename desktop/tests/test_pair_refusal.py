"""Why connecting failed, in words (2026-12-25: István's server had no pairing yet and the app blamed the network)."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from curo_desktop.api.transport import ApiError, Transport
from curo_desktop.files import folders


def _serve(status, headers=None):
    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            body = json.dumps({"detail": "Not Found" if status == 404 else "Not authenticated"}).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.mark.parametrize("status,headers,said", [
    (404, None, folders.NO_PAIRING),  # a server from before pairing: the address is missing there
    (401, {"CF-RAY": "8f00-AMS", "Server": "cloudflare"}, folders.PUBLIC),  # the public address, through the tunnel
    (401, None, folders.REFUSED),  # straight from the server: code, password or network
])
def test_each_refusal_says_what_to_do(status, headers, said):
    srv = _serve(status, headers)
    try:
        with pytest.raises(ApiError) as caught:
            Transport(f"http://127.0.0.1:{srv.server_port}", "", 5).request("POST", "/api/v1/sync/pair", body={"code": "1"})
        assert folders.refusal(caught.value) == said
    finally:
        srv.shutdown()


def _hello(proof):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps({"proof": proof}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_the_home_address_is_used_only_when_it_proves_it_is_the_same_server():
    good, impostor = _hello("abc"), _hello("not-it")
    try:
        where = {"nonce": "0" * 32, "proof": "abc", "addresses": [f"http://127.0.0.1:{impostor.server_port}",
                                                                  f"http://127.0.0.1:{good.server_port}"]}
        assert folders.find_home(where) == f"http://127.0.0.1:{good.server_port}"
        with pytest.raises(folders.SyncthingError, match="not on the server's home network"):
            folders.find_home({**where, "addresses": [f"http://127.0.0.1:{impostor.server_port}", "http://127.0.0.1:9"]})
    finally:
        good.shutdown()
        impostor.shutdown()


def test_typing_the_domain_pairs_at_the_home_address(monkeypatch):
    from curo_desktop import config
    from curo_desktop.files import device

    asked = []

    def pair(address, *a):
        asked.append(address)
        if address == "https://curo.example":
            err = ApiError(409, "not_home", "home", {"addresses": ["http://192.168.1.113:8000"], "nonce": "n", "proof": "p"})
            raise err
        return {"computer_id": "pc-1", "server_syncthing_id": "SRV", "sync_port": 22000}, "file"

    class St:
        def start(self):
            pass

        def device_id(self):
            return "ME"

        def add_device(self, device_id, name, addresses):
            self.added = addresses

    monkeypatch.setattr(device, "pair", pair)
    monkeypatch.setattr(folders, "find_home", lambda where: where["addresses"][0])
    cfg = config.Config()
    cfg.server = "https://curo.example"
    st = St()
    folders.pair(st, cfg, "12345678", "pw")
    assert asked == ["https://curo.example", "http://192.168.1.113:8000"]
    assert st.added[0] == "tcp://192.168.1.113:22000", "Syncthing goes to the home address"
    assert folders.state()["server_host"] == "192.168.1.113"
    assert cfg.server == "https://curo.example", "the domain stays for everything else, away included"
