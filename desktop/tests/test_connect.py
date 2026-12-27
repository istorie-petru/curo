"""One code connects a computer (FS-16): the address forms, and what happens when the server removed this computer."""

from curo_desktop import config, connect, tokens
from curo_desktop.api.transport import ApiError, Unreachable
from curo_desktop.files import folders


def test_addresses_typed_any_way_become_one_form():
    assert connect.server_address("192.168.1.5:8000/") == "http://192.168.1.5:8000"
    assert connect.server_address("curodav.local") == "http://curodav.local"
    assert connect.server_address("localhost:8101") == "http://localhost:8101"
    assert connect.server_address("cloud.example.org") == "https://cloud.example.org"
    assert connect.server_address(" https://x.example/ ") == "https://x.example"


def _connected():
    cfg = config.load()
    cfg.server = "http://127.0.0.1:8101"
    config.save(cfg)
    tokens.store("cdv_secret", cfg.server)
    folders._save_state({**folders.state(), "computer_id": "pc-1", "server_device": "X"})


class _Sealed:
    def __init__(self, answer):
        self.answer = answer

    def status(self):
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def test_removed_on_the_server_forgets_this_side_but_a_hiccup_does_not(monkeypatch):
    for answer, gone in ((ApiError(404, "not_found", "Not Found"), True), (ApiError(500, "error", "boom"), False),
                         (Unreachable("down"), False), ({"computer_id": "pc-1"}, False)):
        _connected()
        monkeypatch.setattr(folders, "sealed_or_none", lambda cfg, a=answer: _Sealed(a))
        assert connect.removed_on_server() is gone, answer
        assert (config.load().server == "") is gone and (not tokens.load()) is gone
        assert ("computer_id" not in folders.state()) is gone


def test_disconnect_tells_the_server_and_offline_says_so(monkeypatch):
    calls = []

    class Told(_Sealed):
        def call(self, method, path, body=None):
            calls.append((method, path))
            return {"left": True}

    _connected()
    monkeypatch.setattr(folders, "sealed_or_none", lambda cfg: Told({}))
    assert connect.disconnect() == "Disconnected" and calls == [("POST", "/leave")]
    assert config.load().server == "" and not tokens.load()

    class Down(_Sealed):
        def call(self, *a, **k):
            raise Unreachable("down")

    _connected()
    monkeypatch.setattr(folders, "sealed_or_none", lambda cfg: Down({}))
    assert "remove it on the server" in connect.disconnect() and config.load().server == ""


def test_a_refused_connect_puts_the_old_address_back(monkeypatch):
    from curo_desktop.files.syncthing import SyncthingError

    _connected()
    monkeypatch.setattr(folders, "pair", lambda *a, **k: (_ for _ in ()).throw(SyncthingError("The server said no.")))
    try:
        connect.connect("other.local", "1234 5678", "pw")
    except SyncthingError:
        pass
    assert config.load().server == "http://127.0.0.1:8101"


def test_an_older_server_without_one_code_is_undone_and_said_plainly(monkeypatch):
    from curo_desktop.files.syncthing import SyncthingError

    left = []

    class Sealed:
        def call(self, method, path, body=None):
            left.append(path)
            raise ApiError(404, "not_found", "Not Found")

    monkeypatch.setattr(folders, "pair", lambda *a, **k: (folders._save_state({"computer_id": "pc-9"}),
                                                          {"key": "file", "api": False, "mine": "", "server": ""})[1])
    monkeypatch.setattr(folders, "sealed_or_none", lambda cfg: Sealed())
    try:
        connect.connect("old.local", "1234 5678", "pw")
        raise AssertionError("an old server must be refused")
    except SyncthingError as exc:
        assert "older than this app" in str(exc)
    assert left == ["/leave"] and config.load().server == "" and "computer_id" not in folders.state()


def test_disconnect_stops_curodavs_own_syncthing_and_the_service_keeps_it_stopped(monkeypatch):
    from curo_desktop.files.syncthing import Syncthing

    stopped = []
    monkeypatch.setattr(Syncthing, "stop", lambda self: stopped.append(self.gui_port))
    _connected()
    monkeypatch.setattr(folders, "sealed_or_none", lambda cfg: None)
    connect.disconnect()
    assert stopped == [Syncthing().gui_port], "only Curo's own instance, by its own port"

    from curo_desktop import service

    class Running:
        def __init__(self):
            self.stops = 0

        def stop(self):
            self.stops += 1

        def running(self):
            raise AssertionError("never started again while disconnected")

    cfg = config.load()
    cfg.folders = {"notes": "keep"}
    config.save(cfg)
    svc = service.Service.__new__(service.Service)
    svc.cfg, svc.syncthing = config.load(), Running()
    st = svc.syncthing
    svc.folders_round(None)
    assert st.stops == 1 and svc.syncthing is None
