"""WI-1 (audit 2, 2026-12-27): a task's due time is kept and shown. The window showed "Today" for a task due at 19:00 and edited the
due date with a day-only field, so picking a day dropped the time. Start and Due are a day with an optional time now."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from cd_tags import tag
from src.routers import tasks as tasks_router
from tests.test_detail_modals import _request, _seed_task, conn  # noqa: F401  (the shared database fixture)

KIT = Path(__file__).resolve().parents[1] / "src" / "static" / "ui" / "kit"


def _window(conn, uid):
    return tasks_router.task_detail(uid, _request("/tasks/" + uid), conn=conn).body.decode()


def test_a_timed_due_is_shown_with_its_time_and_edited_with_it(conn):
    _seed_task(conn, "t1", due_at="2026-09-01T19:00:00")
    html = _window(conn, "t1")
    field = tag(html, "cd-date-time-field", name="due_at")
    assert field["value"] == "2026-09-01T19:00" and "optional-time" in field
    assert "19:00" in tag(html, "cd-row", key="due").inner


def test_a_day_only_due_stays_a_day(conn):
    _seed_task(conn, "t1", due_at="2026-09-01")
    html = _window(conn, "t1")
    assert tag(html, "cd-date-time-field", name="due_at")["value"] == "2026-09-01"
    assert ":" not in tag(html, "cd-row", key="due").inner.split("vi-text", 1)[1].split("</span>", 1)[0]


_NODE = r"""
globalThis.window = globalThis; Object.assign(globalThis, { addEventListener() {} });
global.document = { addEventListener() {}, body: {}, documentElement: { dataset: {} } };
global.HTMLElement = class {};
global.HTMLFormElement = function () {};
global.customElements = { define() {}, get() {} };
global.Event = function () {};
const fs = require("fs");
for (const file of ["core.js", "place.js", "dates.js"]) (0, eval)(fs.readFileSync(process.argv[2] + "/" + file, "utf8").replace(
  'cd.define("date-time-field", class extends Field', 'globalThis.Moment = class extends Field { get kind() { return "moment"; } }; cd.define("date-time-field", class extends Field'));
const f = Object.create(globalThis.Moment.prototype);
f.hasAttribute = (k) => k === "optional-time";
const plain = Object.create(globalThis.Moment.prototype);
plain.hasAttribute = () => false;
console.log(JSON.stringify({ day: f.clean("2026-09-01"), timed: f.clean("2026-09-01T19:00:00"), plain: plain.clean("2026-09-01") }));
"""


def test_the_field_keeps_a_day_alone_only_with_optional_time(tmp_path):
    script = tmp_path / "run.js"
    script.write_text(_NODE)
    out = json.loads(subprocess.run(["node", str(script), str(KIT)], capture_output=True, text=True, check=True).stdout)
    assert out == {"day": "2026-09-01", "timed": "2026-09-01T19:00", "plain": "2026-09-01T00:00"}


def test_a_new_task_starts_with_due_today_and_no_start(conn):
    # SM-1 (audit 2): a new task asks when it is due; Start is left for the person to add.
    from src import clock

    html = tasks_router.new_task_form(_request("/tasks/new"), conn=conn).body.decode()
    assert tag(html, "cd-date-time-field", name="due_at")["value"] == clock.today().isoformat()
    assert tag(html, "cd-date-time-field", name="start_at").get("value", "") == ""
