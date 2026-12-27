from curo_desktop.secretary import ics


def test_event_round_trip_keeps_mapped_fields():
    e = {"uid": "ev-1", "title": "Seminar; modern, history", "description": "Line one\nLine two", "location": "Room 112",
         "start_at": "2026-12-23T10:00:00", "end_at": "2026-12-23T11:50:00", "all_day": False, "status": "CONFIRMED", "reminders": [10]}
    text = ics.to_vevent(e)
    back = ics.from_vevent(text)
    assert ics.curodav_uid(ics.uid_of(text)) == "ev-1"
    assert ics.digest("events", back) == ics.digest("events", e)


def test_all_day_event_end_is_exclusive_in_ical_and_inclusive_in_curodav():
    e = {"uid": "d", "title": "Holiday", "start_at": "2026-12-24T00:00:00", "end_at": "2026-12-26T23:59:00", "all_day": True}
    text = ics.to_vevent(e)
    assert "DTEND;VALUE=DATE:20261227" in text
    back = ics.from_vevent(text)
    assert back["end_at"].startswith("2026-12-26") and back["all_day"]


def test_task_status_and_due_round_trip():
    t = {"uid": "t", "title": "Grade worksheets", "status": "done", "due_at": "2026-12-23T17:00:00"}
    back = ics.from_vtodo(ics.to_vtodo(t))
    assert back["status"] == "done" and back["due_at"].startswith("2026-12-23T17:00")


def test_vcard_round_trip_with_unicode_and_long_lines():
    c = {"uid": "c", "full_name": "Ștefan Ionescu-Brătianu", "org": "Liceul Teoretic", "phones": [{"type": "cell", "value": "+40 700 000 000"}],
         "emails": [{"type": "work", "value": "s@example.org"}], "notes": "ă" * 120, "birthday": "1990-05-01"}
    text = ics.to_vcard(c)
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))
    back = ics.from_vcard(text)
    assert ics.digest("contacts", back) == ics.digest("contacts", c)


def test_utc_times_from_gnome_become_local_floating_times():
    text = "BEGIN:VEVENT\r\nUID:x\r\nDTSTART:20261223T100000Z\r\nDTEND:20261223T110000Z\r\nSUMMARY:x\r\nEND:VEVENT"
    back = ics.from_vevent(text)
    assert len(back["start_at"]) == 19 and "Z" not in back["start_at"]


def test_a_task_due_on_a_day_comes_back_from_gnome_unchanged():
    """GNOME gets a day's deadline as that day at midnight and hands it back so; seen as a change, an exam's deadline was sent
    and refused every round (2026-12-27)."""
    t = {"uid": "t", "title": "Exam", "status": "active", "due_at": "2026-11-03"}
    text = ics.to_vtodo(t)
    assert "DUE:20261103T000000" in text
    back = ics.from_vtodo(text)
    assert ics.digest("tasks", back) == ics.digest("tasks", t) and ics._norm("due_at", back["due_at"]) == ics._norm("due_at", t["due_at"])
    assert ics._norm("due_at", "2026-11-03T09:00:00") != ics._norm("due_at", "2026-11-03")  # a real time still counts
