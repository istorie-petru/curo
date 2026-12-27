"""GNOME's calendar store, for real. Runs only inside an isolated session: scripts/test-eds.sh (own HOME, own D-Bus, own
Evolution Data Server) so it can never touch a real calendar or address book."""

import os

import pytest

from curo_desktop.cache import Cache
from curo_desktop.secretary import ics

pytestmark = pytest.mark.eds


@pytest.fixture
def bridge():
    if os.environ.get("CURO_TEST_EDS") != "1":
        pytest.skip("run scripts/test-eds.sh")
    from curo_desktop.secretary.eds import Bridge

    c = Cache()
    c.replace_all("events", [{"uid": "e1", "title": "Seminar", "start_at": "2026-12-28T10:00:00", "end_at": "2026-12-28T11:00:00", "all_day": False}])
    c.replace_all("tasks", [{"uid": "t1", "title": "Grade", "status": "active", "due_at": "2026-12-28T17:00:00"},
                            {"uid": "h1", "title": "Meditate", "status": "active", "recurring": True}])
    c.replace_all("contacts", [{"uid": "c1", "full_name": "Ana Popescu", "org": "Acme", "phones": [], "emails": []}])
    return Bridge(c), c


def test_publish_then_edits_made_in_gnome_come_back(bridge):
    b, c = bridge
    assert b.publish()["written"] == 3  # the repeating chore stays out of GNOME
    events = b.store("events")
    uid = "e1" + ics.UID_SUFFIX
    events.put(uid, events.all()[uid].replace("SUMMARY:Seminar", "SUMMARY:Seminar moved"), True)
    events.put("gnome-1", "BEGIN:VEVENT\r\nUID:gnome-1\r\nDTSTAMP:20261223T000000Z\r\nDTSTART:20261229T100000\r\nDTEND:20261229T110000\r\nSUMMARY:New in GNOME\r\nEND:VEVENT", False)
    b.store("contacts").remove("c1" + ics.UID_SUFFIX)
    assert b.collect() == {"new": 1, "changed": 1, "deleted": 1}
    ops = sorted((e["kind"], e["op"]) for e in c.outbox())
    assert ops == [("contacts", "delete"), ("events", "change"), ("events", "create")]
    assert b.collect() == {"new": 0, "changed": 0, "deleted": 0}
    # the server takes the new event: GNOME's original gives way to the Curo copy
    new = next(e for e in c.outbox() if e["op"] == "create")
    c.rename("events", new["uid"], {"uid": "srv-9", "title": "New in GNOME", "start_at": "2026-12-29T10:00:00", "end_at": "2026-12-29T11:00:00"})
    c.done(next(e for e in c.outbox() if e["op"] == "create")["id"])
    b.publish()
    present = b.store("events").all()
    assert "gnome-1" not in present and "srv-9" + ics.UID_SUFFIX in present


def test_a_contact_edited_in_gnome_comes_back(bridge):
    """The 2026-12-25 audit: EDS 3.60 dropped VCardFormat, so reading contacts failed on Arch."""
    b, c = bridge
    b.publish()
    contacts = b.store("contacts")
    uid = "c1" + ics.UID_SUFFIX
    card = contacts.all()[uid]
    assert "VERSION:3.0" in card and "Ana Popescu" in card
    contacts.put(uid, card.replace("Ana Popescu", "Ana Popescu-Ionescu"), True)
    assert b.collect()["changed"] == 1
    assert [e["body"].get("full_name") for e in c.outbox() if e["kind"] == "contacts"] == ["Ana Popescu-Ionescu"]
