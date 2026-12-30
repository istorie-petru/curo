"""MCP edits to the library and to one note's title, tag and properties, and what the server leaves out."""

from __future__ import annotations


import pytest

from src import access_tokens, api_service, db, mcp_server, tags
from src.plugins.curonotes import versions as note_versions

WRITER = {"uid": "t1", "scopes": "read:notes write:notes write:library"}


@pytest.fixture()
def conn(tmp_path):
    with db.connect(tmp_path / "c.sqlite") as c:
        yield c


def _call(conn, tool, token=WRITER, **arguments):
    reply = mcp_server.handle(conn, {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}, token)
    return reply.get("error") or reply["result"]


def test_a_book_is_added_with_authors_and_found_again(conn):
    result = _call(conn, "plack_save_item", entry={"type": "book", "title": "Groundwork", "authors": ["Immanuel Kant"], "year": "1785"})
    uid = result["structuredContent"]["uid"]
    entry = api_service.get_citation(conn, uid)
    assert entry["authors"] == [{"family": "Kant", "given": "Immanuel"}] and entry["year"] == "1785"
    assert [h["uid"] for h in api_service.search(conn, "groundwork", ["citation"])] == [uid]


def test_a_likely_duplicate_is_refused_unless_allowed(conn):
    _call(conn, "plack_save_item", entry={"type": "book", "title": "Groundwork", "authors": ["Kant, Immanuel"], "year": "1785"})
    again = _call(conn, "plack_save_item", entry={"type": "book", "title": "Groundwork", "authors": ["Kant, Immanuel"], "year": "1785"})
    assert again["isError"] and "already in the library" in again["content"][0]["text"]
    kept = _call(conn, "plack_save_item", allow_duplicate=True,
                 entry={"type": "book", "title": "Groundwork", "authors": ["Kant, Immanuel"], "year": "1785"})
    assert not kept.get("isError")


def test_changing_an_entry_keeps_the_fields_left_out(conn):
    uid = _call(conn, "plack_save_item", entry={"type": "film", "title": "Stalker", "year": "1979", "note": "Tarkovsky"})["structuredContent"]["uid"]
    _call(conn, "plack_save_item", uid=uid, entry={"title": "Stalker (1979)"})
    entry = api_service.get_citation(conn, uid)
    assert entry["title"] == "Stalker (1979)" and entry["year"] == "1979" and entry["note"] == "Tarkovsky" and entry["type"] == "film"


def test_unknown_types_are_refused(conn):
    assert _call(conn, "plack_save_item", entry={"type": "radio", "title": "x"})["isError"]


def test_tracking_through_the_connector_never_invents_dates(conn, frozen_today):
    """2026-12-30: an AniList import set "finished" without dates and got today's; through the connector a date is only what is given."""
    from datetime import date

    frozen_today(date(2026, 11, 2))
    uid = _call(conn, "plack_save_item", entry={"type": "anime", "title": "Frieren"})["structuredContent"]["uid"]
    _call(conn, "plack_set_tracking", uid=uid, status="current", progress=3, progress_total=28, rating=4)
    media = api_service.get_citation(conn, uid)["media"]
    assert media["status"] == "current" and media["started_on"] is None and media["progress"] == 3 and media["rating"] == 4.0
    _call(conn, "plack_set_tracking", uid=uid, status="finished")
    media = api_service.get_citation(conn, uid)["media"]
    assert media["finished_on"] is None and media["started_on"] is None and media["progress"] == 28
    _call(conn, "plack_set_tracking", uid=uid, status="finished", started_on="2024-01-05", finished_on="2024-03-01")
    media = api_service.get_citation(conn, uid)["media"]
    assert (media["started_on"], media["finished_on"]) == ("2024-01-05", "2024-03-01")
    assert _call(conn, "plack_set_tracking", uid=uid, status="watching")["isError"]


def test_the_web_window_still_dates_a_status_picked_today(conn, frozen_today):
    from datetime import date

    from src import api_library

    frozen_today(date(2026, 11, 2))
    uid = _call(conn, "plack_save_item", entry={"type": "anime", "title": "Frieren"})["structuredContent"]["uid"]
    api_library.set_tracking(conn, uid=uid, status="finished")
    media = api_service.get_citation(conn, uid)["media"]
    assert media["finished_on"] == "2026-11-02" and media["started_on"] == "2026-11-02"


def test_rating_criteria_named_by_the_connector_are_added_for_the_items_type(conn):
    """2026-12-30: criteria (Story, Characters) failed with "unknown rating criteria" when Settings had none."""
    from src.plugins.curotrack import media_db

    manga = _call(conn, "plack_save_item", entry={"type": "manga", "title": "orange"})["structuredContent"]["uid"]
    anime = _call(conn, "plack_save_item", entry={"type": "anime", "title": "Frieren"})["structuredContent"]["uid"]
    assert not _call(conn, "plack_set_tracking", uid=manga, criteria={"Story": 5, "Characters": 3}).get("isError")
    assert api_service.get_citation(conn, manga)["media"]["criteria"] == {"Story": 5.0, "Characters": 3.0}
    assert {c["name"]: c["kinds"] for c in media_db.list_rating_criteria(conn)} == {"Story": ["manga"], "Characters": ["manga"]}
    assert not _call(conn, "plack_set_tracking", uid=anime, criteria={"story": 4}).get("isError")  # the same criterion, any case, now for anime too
    assert {c["name"]: c["kinds"] for c in media_db.list_rating_criteria(conn)}["Story"] == ["anime", "manga"]
    assert api_service.get_citation(conn, anime)["media"]["criteria"] == {"Story": 4.0}


def test_library_edits_need_their_own_permission(conn):
    names = {t.name for t in mcp_server.visible_tools({"uid": "t", "scopes": "read:notes write:notes"})}
    assert "plack_item_types" in names and "plack_save_item" not in names


def _note(conn, uid="n1"):
    db.upsert_notebook_document(conn, {"uid": uid, "title": "Kant", "blocks": [], "document_type": "full",
                                       "note_type": "", "created_at": "2026-10-01T10:00:00+00:00", "updated_at": "2026-10-01T10:00:00+00:00"})
    return "2026-10-01T10:00:00+00:00"


def test_a_note_is_created_from_markdown_with_a_tag(conn):
    conn.execute("INSERT INTO label_config (name) VALUES ('Philosophy')")
    tags.add_tag(conn, "Philosophy")
    result = _call(conn, "create_note", title="Duty", tag="Philosophy", markdown="# Duty\n\nActs from duty.")["structuredContent"]
    note = api_service.get_note(conn, result["uid"])
    assert note["title"] == "Duty" and note["tags"] == ["Philosophy"] and "Acts from duty." in note["markdown"]
    assert _call(conn, "create_note", title="X", tag="No such tag")["isError"]


def test_rename_tag_and_properties_need_the_current_revision_and_keep_a_version(conn):
    rev = _note(conn)
    renamed = _call(conn, "rename_note", uid="n1", revision=rev, title="Kant on duty")["structuredContent"]
    assert _call(conn, "rename_note", uid="n1", revision=rev, title="Stale")["isError"]
    props = _call(conn, "set_note_properties", uid="n1", revision=renamed["revision"], properties={"Course": "Ethics"})["structuredContent"]
    note = api_service.get_note(conn, "n1")
    assert note["title"] == "Kant on duty" and note["properties"] == {"Course": "Ethics"}
    _call(conn, "set_note_properties", uid="n1", revision=props["revision"], properties={"Course": ""})
    assert api_service.get_note(conn, "n1")["properties"] == {}
    assert [v["summary"] for v in note_versions.list_versions(conn, "n1")][-1] == "Renamed from Kant"


def test_contacts_are_searchable_only_with_the_contacts_scope(conn):
    db.upsert_contact(conn, {"uid": "c1", "full_name": "Kant Immanuel"})
    assert "contact" not in api_service.kinds_for({"scopes": "read:notes read:calendar"})
    allowed = api_service.kinds_for({"scopes": "read:contacts"})
    assert allowed == ["contact"] and [h["uid"] for h in api_service.search(conn, "kant", allowed)] == ["c1"]


def test_an_older_token_gets_no_money_contacts_or_calendar_edits_and_nothing_deletes(conn):
    older = {"uid": "t", "scopes": "read write:notes write:library write:university"}
    names = " ".join(t.name for t in mcp_server.visible_tools(older))
    for word in ("finance", "transaction", "contact", "save_task", "save_event", "log_habit", "delete"):
        assert word not in names
    every = " ".join(access_tokens.SCOPES)
    assert "delete" not in " ".join(t.name for t in mcp_server.visible_tools({"uid": "t", "scopes": every}))
