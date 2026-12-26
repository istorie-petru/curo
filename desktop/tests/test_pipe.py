from curo_desktop.files import folders, pipe


class FakeSt:
    def __init__(self):
        self.devices, self.paused = {}, {}

    def set_device(self, device_id, **fields):
        self.devices.setdefault(device_id, {}).update(fields)

    def pause(self, folder_id, paused):
        self.paused[folder_id] = paused


def test_away_goes_through_the_pipe_capped_and_media_waits_for_home():
    folders._save_state({"server_device": "SRV", "server_host": "192.168.1.113", "sync_port": 22000,
                         "folders": {"notes": "f-notes", "music": "f-music", "photos": "f-photos"}, "trips": {}})
    st, p = FakeSt(), pipe.Pipe("https://curo.example", None)
    assert folders.route(st, p, home=False) == "away"
    assert st.devices["SRV"] == {"addresses": ["tcp://127.0.0.1:22021"], "maxSendKbps": pipe.AWAY_CAP_KBPS, "maxRecvKbps": pipe.AWAY_CAP_KBPS}
    assert st.paused == {"f-music": True}
    assert p.url == "wss://curo.example/sync/pipe"
    assert folders.route(st, p, home=True) == "home"
    assert st.devices["SRV"]["addresses"] == ["tcp://192.168.1.113:22000"] and st.devices["SRV"]["maxRecvKbps"] == 0
    assert st.paused == {"f-music": False}


def test_mask_round_trip():
    data = bytes(range(256)) * 300
    assert pipe._mask(pipe._mask(data, b"abcd"), b"abcd") == data
