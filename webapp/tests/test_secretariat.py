"""What the Secretariat page lists, and under which heading."""

from datetime import date

import pytest

from src import secretariat

TODAY = date(2026, 10, 7)  # a Wednesday


def _task(uid, due=None, status="active"):
    return {"uid": uid, "title": uid, "due_at": due, "status": status}


def _event(uid, start, end=None, **more):
    return {"uid": uid, "title": uid, "start_at": start, "end_at": end, **more}


def _rows(page, key):
    found = next((s for s in page["sections"] if s["key"] == key), None)
    return None if found is None else [(x.get("uid") or x.get("title") or (x.get("item") or {}).get("uid")) for x in found["all"]]


def test_events_today_are_in_time_order_and_tomorrow_is_in_next_days():
    page = secretariat.build(TODAY, [], [_event("late", "2026-10-07T15:00"), _event("early", "2026-10-07T08:00"),
                                          _event("tomorrow", "2026-10-08T09:00")], [])
    assert _rows(page, "events_today") == ["early", "late"]
    assert _rows(page, "next_days") == ["tomorrow"]


def test_events_already_over_fold_and_the_running_one_says_until_when():
    events = [_event("breakfast", "2026-10-07T08:00", "2026-10-07T09:00"), _event("class", "2026-10-07T10:00", "2026-10-07T12:00"),
              _event("dinner", "2026-10-07T19:00", "2026-10-07T20:00")]
    page = secretariat.build(TODAY, [], events, [], now_hm="11:15")
    section = page["sections"][0]
    assert [e["uid"] for e in section["earlier"]] == ["breakfast"]
    assert [(e["uid"], e["now"], e["until"]) for e in section["rows"]] == [("class", True, "12:00"), ("dinner", False, "")]


def test_overdue_has_its_own_section_before_today():
    tasks = [_task("today", "2026-10-07"), _task("old", "2026-10-02"), _task("gone", "2026-10-07", "archived")]
    page = secretariat.build(TODAY, tasks, [], [])
    assert [s["key"] for s in page["sections"]] == ["overdue", "tasks_today"]
    assert _rows(page, "overdue") == ["old"] and _rows(page, "tasks_today") == ["today"]


def test_week_list_runs_to_sunday():
    tasks = [_task("fri", "2026-10-09"), _task("sun", "2026-10-11"), _task("next-mon", "2026-10-12")]
    page = secretariat.build(TODAY, tasks, [], [])
    assert _rows(page, "tasks_week") == ["fri", "sun"]


def test_habits_in_progress_and_someday_have_sections_of_their_own():
    tasks = [_task("working", status="in_progress"), _task("working-due", "2026-10-08", "in_progress"),
             {**_task("undated-old"), "created_at": "2026-09-01"}, {**_task("undated-new"), "created_at": "2026-10-01"},
             _task("done", status="done")]
    habits = [{"uid": f"h{n}", "title": f"h{n}"} for n in range(3)]
    page = secretariat.build(TODAY, tasks, [], habits)
    assert _rows(page, "habits") == ["h0", "h1", "h2"]
    assert _rows(page, "in_progress") == ["working"]
    assert _rows(page, "someday") == ["undated-new", "undated-old"]


def test_a_long_section_folds_into_n_more_and_shows_one_row_over_rather_than_folding_it():
    many = [_task(f"t{n:02}", "2026-10-07") for n in range(20)]
    page = secretariat.build(TODAY, many, [], [])
    (section,) = page["sections"]
    assert len(section["rows"]) == secretariat.CAP_MAX and section["more"] == 20 - secretariat.CAP_MAX
    exact = secretariat.build(TODAY, many[:secretariat.CAP_MAX + 1], [], [])["sections"][0]
    assert exact["more"] == 0 and len(exact["rows"]) == secretariat.CAP_MAX + 1


def test_caps_shrink_as_more_sections_share_the_page():
    assert secretariat.cap_for(1) == secretariat.CAP_MAX
    assert secretariat.cap_for(11) == secretariat.CAP_MIN


def test_coming_up_reaches_past_a_quiet_stretch_to_what_matters():
    ahead = [{"kind": "event", "what": "days_off", "title": "Holidays", "day": "2026-10-20"},
             {"kind": "event", "what": "exam", "title": "History exam", "day": "2027-01-15"},
             {"kind": "deadline", "title": "Thesis", "day": "2027-01-30"},
             {"kind": "event", "what": "exam", "title": "Too far", "day": "2027-03-30"}]
    page = secretariat.build(TODAY, [_task("essay", "2026-11-02")], [], [], ahead=ahead)
    assert _rows(page, "coming") == ["Holidays", "essay", "History exam"]
    rel = {x["title"]: x["rel"] for x in next(s for s in page["sections"] if s["key"] == "coming")["all"]}
    assert rel["Holidays"] == "In 13 days" and rel["History exam"] == "In 3 months"


def test_coming_up_keeps_to_two_weeks_past_sunday_when_it_is_full():
    ahead = [{"kind": "deadline", "title": f"d{n}", "day": f"2026-10-{12 + n}"} for n in range(5)]
    ahead.append({"kind": "deadline", "title": "later", "day": "2026-12-01"})
    page = secretariat.build(TODAY, [], [], [], ahead=ahead)
    assert _rows(page, "coming") == ["d0", "d1", "d2", "d3", "d4"]


def test_time_bound_sections_lead_the_first_column_and_the_rest_balance():
    tasks = [_task(f"t{n}", "2026-10-07") for n in range(3)] + [_task(f"s{n}") for n in range(4)]
    notes = [{"uid": "p", "title": "p", "pinned": 1}]
    page = secretariat.build(TODAY, tasks, [], [{"uid": "h", "title": "h"}], notes)
    assert page["left"][0]["key"] == "tasks_today"
    assert {s["key"] for s in page["right"]} == {"habits", "someday"}
    assert [s["key"] for s in page["left"]] == ["tasks_today", "notes"]  # the shorter column takes the next section


def test_a_page_with_only_notes_is_one_column():
    page = secretariat.build(TODAY, [], [], [], [{"uid": "p", "title": "p", "pinned": 1}])
    assert page["left"] == [] and [s["key"] for s in page["right"]] == ["notes"]


def test_an_empty_page_has_no_sections_and_a_clear_day():
    page = secretariat.build(TODAY, [], [], [])
    assert page["sections"] == [] and page["empty"] and page["clear"]


def test_the_moment_is_sleep_or_leisure_inside_an_allocation_else_clear_on_a_clear_day():
    page = secretariat.build(TODAY, [], [], [])
    allocations = [{"kind": "leisure", "start": "18:00", "end": "22:00"}, {"kind": "sleep", "start": "22:00", "end": "24:00"}]
    assert secretariat.moment("19:30", allocations, page)["kind"] == "leisure"
    assert secretariat.moment("19:30", allocations, page)["until"] == "22:00"
    assert secretariat.moment("23:00", allocations, page)["kind"] == "sleep"
    assert secretariat.moment("10:00", allocations, page)["kind"] == "clear"
    busy = secretariat.build(TODAY, [_task("today", "2026-10-07"), _task("old", "2026-10-01")], [], [])
    assert secretariat.moment("10:00", allocations, busy) == {"kind": "busy", "until": "", "label": "",
                                                              "left": {"overdue": 1, "events": 0, "tasks": 1}}
    work = [{"kind": "work", "start": "09:00", "end": "12:00", "aim": "Essay"}]
    assert secretariat.moment("10:00", work, busy)["label"] == "Essay"


def test_the_moment_names_the_event_running_now():
    page = secretariat.build(TODAY, [], [_event("class", "2026-10-07T10:00", "2026-10-07T12:00")], [], now_hm="11:00")
    m = secretariat.moment("11:00", [], page)
    assert m["kind"] == "now" and m["item"]["uid"] == "class" and m["until"] == "12:00"


def test_a_sleep_allocation_past_midnight_holds_until_morning():
    page = secretariat.build(TODAY, [_task("today", "2026-10-07")], [], [])
    night = [{"kind": "sleep", "start": "23:00", "end": "07:00"}]
    assert secretariat.moment("06:30", [], page, night)["kind"] == "sleep"
    assert secretariat.moment("23:30", night, page)["until"] == "07:00"
    assert secretariat.moment("08:00", night, page, night)["kind"] == "busy"


def test_a_clear_day_points_to_the_next_thing():
    page = secretariat.build(TODAY, [_task("soon", "2026-10-09")], [], [], now_hm="10:00",
                             later_events=[_event("trip", "2026-10-08T07:00")])
    assert page["clear"] and page["next"]["item"]["uid"] == "trip"


def test_a_thin_page_reads_in_one_column_in_order():
    page = secretariat.build(TODAY, [_task("soon", "2026-10-09")], [_event("trip", "2026-10-08T07:00")], [],
                             people=[{"uid": "c1", "full_name": "Ana"}])
    assert page["thin"] and page["left"] == [] and [s["key"] for s in page["right"]] == ["tasks_week", "next_days", "people"]


def test_people_make_a_section():
    page = secretariat.build(TODAY, [], [], [], people=[{"uid": "c1", "full_name": "Ana"}])
    assert _rows(page, "people") == ["c1"]


@pytest.mark.parametrize("hour, expected", [(6, "Good morning, Ada"), (13, "Good afternoon, Ada"), (21, "Good evening, Ada")])
def test_greeting_follows_the_hour(hour, expected):
    assert secretariat.greeting(hour, "Ada") == expected


def test_greeting_without_a_name():
    assert secretariat.greeting(9) == "Good morning"


def test_a_task_just_completed_stays_in_its_list_after_open_ones():
    # HO-5 (audit 2): an overdue task checked off moments ago stays in Overdue, done; "Tasks due today" holds only today's.
    tasks = [_task("done-now", "2026-10-02", "done"), _task("open", "2026-10-07"), _task("done-today", "2026-10-07", "done")]
    page = secretariat.build(TODAY, tasks, [], [])
    assert _rows(page, "tasks_today") == ["open", "done-today"] and _rows(page, "overdue") == ["done-now"]
    assert secretariat.moment("12:00", [], page)["left"]["overdue"] == 0


def test_then_never_names_the_event_running_now():
    # HO-4 (audit 2): an event starting this minute (stored with seconds) was both "Now" and "Then".
    events = [_event("lunch", "2026-10-07T12:00:00"), _event("gym", "2026-10-07T18:00")]
    page = secretariat.build(TODAY, [], events, [], now_hm="12:00")
    assert page["next"]["item"]["uid"] == "gym"


def test_a_completed_task_is_not_in_progress_or_someday():
    page = secretariat.build(TODAY, [_task("t", status="done")], [], [])
    assert page["sections"] == []


def test_agenda_runs_30_days_with_overdue_and_deadlines_first():
    tasks = [_task("old", "2026-10-02"), _task("soon", "2026-10-09"), _task("far", "2026-12-30"),
             _task("done", "2026-10-08", "done"), _task("undated")]
    events = [_event("e1", "2026-10-07T09:00"), _event("e2", "2026-11-05T09:00"), _event("e3", "2026-11-20T09:00")]
    deadlines = [{"title": "Trip deadline", "date": "2026-10-20", "text": "Due 20 Oct", "color": "gray"}]
    sections = secretariat.build_agenda(TODAY, tasks, events, deadlines)
    names = {s["title"]: [x["item"]["title"] for x in s["entries"]] for s in sections}
    assert names == {"Overdue": ["old"], "Today": ["e1"], "This week": ["soon"],
                     "Later": ["Trip deadline", "e2"]}


def test_notes_are_every_pinned_note_and_the_two_most_recently_opened():
    notes = [{"uid": "p", "pinned": 1}, {"uid": "a"}, {"uid": "b"}, {"uid": "c"}, {"uid": "never"}]
    page = secretariat.build(TODAY, [], [], [], notes, ["b", "gone", "c", "a"])
    assert _rows(page, "notes") == ["p", "b", "c"]


def test_a_thin_page_takes_the_latest_transactions_last_and_a_full_one_does_not():
    money = [{"uid": "m1", "title": "Bread", "day": "2026-10-14", "amount_text": "-4.00 RON", "color": "gray", "icon": "x", "icon_color": "gray"}]
    thin = secretariat.with_money(secretariat.build(TODAY, [_task("a", "2026-10-07")], [], []), money)
    assert [s["key"] for s in thin["sections"]] == ["tasks_today", "money"] and thin["right"][-1]["rows"] == money and not thin["left"]
    full = secretariat.build(TODAY, [_task(f"t{i}", "2026-10-07") for i in range(8)], [], [])
    assert secretariat.with_money(full, money) is full
    empty = secretariat.build(TODAY, [], [], [])
    assert not secretariat.with_money(empty, money)["empty"] and secretariat.with_money(empty, [])["empty"]
