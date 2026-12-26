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
