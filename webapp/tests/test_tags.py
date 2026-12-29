"""Spaces and tags: every tag sits in one space, every item keeps its own space, and the shelf migration."""

import pytest

from src import db, tags


@pytest.fixture
def conn(tmp_path):
    with db.connect(tmp_path / "t.sqlite") as c:
        for space in ("Personal", "University"):
            db.ensure_group(c, space)
        tags.add_tag(c, "Gym", "Personal", "green")
        tags.add_tag(c, "Home", "Personal")
        tags.add_tag(c, "Exam", "University", "red")
        yield c


def test_tags_give_an_item_its_space_and_the_space_stays_when_the_tag_goes(conn):
    tags.set_object_tags(conn, "task", "t1", ["Gym"])
    assert tags.item_space(conn, "task", "t1") == "Personal"
    db.delete_label_config(conn, "Gym")
    assert tags.tags_for_object(conn, "task", "t1") == []
    assert tags.item_space(conn, "task", "t1") == "Personal"
    item = {"uid": "t1", "tags": []}
    tags.attach_items(conn, "task", [item])
    assert item["tag_items"][0]["name"] == "Personal" and item["tag_items"][0]["is_space"]


def test_tags_of_two_spaces_are_refused(conn):
    with pytest.raises(tags.SpaceConflict):
        tags.set_object_tags(conn, "task", "t1", ["Gym", "Exam"])
    assert tags.tags_for_object(conn, "task", "t1") == []


def test_a_name_that_is_not_a_tag_is_refused_but_record_skips_it(conn):
    with pytest.raises(ValueError):
        tags.set_object_tags(conn, "task", "t1", ["Nope"])
    tags.record(conn, "task", "t1", ["Nope", "Home"])
    assert tags.tags_for_object(conn, "task", "t1") == ["Home"]


def test_moving_a_tag_moves_its_items(conn):
    tags.set_object_tags(conn, "note", "n1", ["Home"])
    tags.move_tag(conn, "Home", "University")
    assert tags.item_space(conn, "note", "n1") == "University"


