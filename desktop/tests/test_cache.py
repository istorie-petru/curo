from curo_desktop.cache import LOCAL_PREFIX, Cache


def test_local_edits_survive_a_pull_until_sent():
    c = Cache()
    c.replace_all("tasks", [{"uid": "a", "title": "Old"}, {"uid": "b", "title": "Gone soon"}])
    c.change("tasks", "a", {"title": "Edited here"})
    made = c.create("tasks", {"title": "Made here"})
    got = c.replace_all("tasks", [{"uid": "a", "title": "Server title"}])
    assert c.get("tasks", "a")["title"] == "Edited here"  # waiting edit wins until it is sent
    assert c.get("tasks", "b") is None and got["removed"] == 1
    assert c.get("tasks", made["uid"])["title"] == "Made here" and made["uid"].startswith(LOCAL_PREFIX)


def test_rename_moves_later_edits_to_the_server_uid():
    c = Cache()
    made = c.create("tasks", {"title": "x"})
    c.change("tasks", made["uid"], {"status": "done"})
    c.rename("tasks", made["uid"], {"uid": "srv-1", "title": "x"})
    ops = [(e["op"], e["uid"]) for e in c.outbox()]
    assert ops == [("create", "srv-1"), ("change", "srv-1")]


def test_habit_tick_queues_one_day():
    c = Cache()
    c.put("habits", {"uid": "h", "title": "Read", "today": "2026-12-23", "target": 1, "done_today": False})
    c.tick_habit("h", True, "2026-12-23")
    assert c.get("habits", "h")["done_today"] is True
    assert c.outbox()[-1]["body"] == {"day": "2026-12-23", "value": 1}
