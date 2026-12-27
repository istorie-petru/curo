import pytest

from curo_desktop.files import syncthing


@pytest.mark.skipif(not syncthing.binary(), reason="syncthing not installed")
def test_own_syncthing_never_uses_the_default_ports(tmp_path):
    st = syncthing.Syncthing(home=tmp_path / "st")
    st.ensure_config()
    text = (tmp_path / "st" / "config.xml").read_text()
    assert "127.0.0.1:8486" in text and "tcp://0.0.0.0:22020" in text
    assert "127.0.0.1:8384" not in text and "<listenAddress>default</listenAddress>" not in text and ":22000<" not in text
    assert "<localAnnounceEnabled>false</localAnnounceEnabled>" in text and "<relaysEnabled>false</relaysEnabled>" in text


def test_a_syncing_volume_says_its_rate_and_time_left(monkeypatch):
    """István, 2026-12-27: the volume screen should show the real rate and progress."""
    import time

    from curo_desktop.gui.window import Window

    class W:
        pass

    w = W()
    clock = iter([100.0, 110.0])
    monkeypatch.setattr(time, "monotonic", lambda: next(clock))
    st = {"files": 10, "bytes": 1_000_000_000, "need": 3_000_000_000}
    first = Window.volume_line(w, "music", "Syncing 25%", st, None, {"link_mbit": 100})
    assert "/s" not in first and "this PC's link runs at 100 Mbit" in first
    line = Window.volume_line(w, "music", "Syncing 50%", {**st, "bytes": 1_500_000_000, "need": 2_500_000_000}, None, {"link_mbit": 1000})
    assert "MB/s" in line  # 500 MB in 10 s
    assert "min left" in line and "Mbit" not in line
