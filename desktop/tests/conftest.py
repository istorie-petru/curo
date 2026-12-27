import os

import pytest


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """Every test gets its own CURO_HOME: nothing touches the real config, cache, keyring or Syncthing."""
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    monkeypatch.setenv("CURO_NO_KEYRING", "1")
    return tmp_path


def live_api():
    url, token = os.environ.get("CURO_TEST_URL"), os.environ.get("CURO_TEST_TOKEN")
    if not url or not token:
        pytest.skip("set CURO_TEST_URL and CURO_TEST_TOKEN to a throwaway preview server")
    from curo_desktop.api import connect

    return connect(url, token)
