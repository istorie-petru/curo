"""CA-1 (audit 2, L4.7): under 600px the calendar opens on Plan instead of 4 weeks; 4 weeks picked by hand on a phone is remembered."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "src" / "static" / "calendar_phone_view.js"


def _run(width: int, path: str, stored: str | None) -> str | None:
    js = """
    let went = null; const store = %s;
    globalThis.window = { innerWidth: %d };
    globalThis.document = { addEventListener() {} };
    globalThis.localStorage = { getItem: (k) => store, setItem() {} };
    globalThis.location = { pathname: %s, search: "?open=%%2Fevents%%2Fe1", replace: (u) => { went = u; } };
    eval(require("fs").readFileSync(%s, "utf8"));
    console.log(JSON.stringify(went));
    """ % (json.dumps(stored), width, json.dumps(path), json.dumps(str(SCRIPT)))
    return json.loads(subprocess.run(["node", "-e", js], check=True, capture_output=True, text=True).stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_phone_opens_on_plan_unless_four_weeks_was_picked():
    assert _run(390, "/calendar/fourweek", None) == "/calendar/plan?open=%2Fevents%2Fe1"
    assert _run(390, "/calendar/fourweek", "fourweek") is None
    assert _run(1280, "/calendar/fourweek", None) is None
    assert _run(390, "/calendar/week", None) is None


def test_every_calendar_page_loads_it(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("CC_DB_PATH", str(tmp_path / "c.sqlite"))
    monkeypatch.setenv("CC_SKIP_AUTH", "1")
    from src.main import create_app

    with TestClient(create_app()) as client:
        for path in ("/calendar/fourweek", "/calendar/plan", "/calendar/week"):
            assert "calendar_phone_view.js" in client.get(path, headers={"accept": "text/html"}).text, path
