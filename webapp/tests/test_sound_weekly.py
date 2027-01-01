"""The Weekly random mix: new each Monday, the same all week, going outward from songs to albums to artists you know,
weighed by what you play when there is something played."""

from collections import Counter
from datetime import date

from src.plugins.curosound import weekly as w

MONDAY = date(2027, 1, 4)


def song(path, artist, album, plays=0, favourite=False, genre="", year="", last=""):
    return {"path": path, "artist": artist, "albumartist": artist, "album": album, "artists": [artist], "album_artists": [artist],
            "plays": plays, "favourite": favourite, "genre": genre, "date": year, "last_played": last}


def library():
    """Three artists you know (one album heard of each, one not), and eight you have never heard."""
    out = []
    for a in ("Known1", "Known2", "Known3"):
        out += [song(f"{a}/Heard/{i}", a, "Heard", plays=3 if i == 0 else 0) for i in range(6)]  # one played, five not
        out += [song(f"{a}/Other/{i}", a, "Other") for i in range(6)]
    for n in range(8):
        out += [song(f"New{n}/Alb/{i}", f"New{n}", "Alb") for i in range(4)]
    return out


def step(path):
    return 0 if "/Heard/" in path else 1 if "/Other/" in path else 2


def test_a_small_library_gets_no_mix_and_a_week_keeps_its_mix():
    assert w.weekly(library()[: w.SMALLEST - 1], MONDAY) == []
    week = w.weekly(library(), MONDAY)
    assert len(week) == w.SIZE and len(set(week)) == w.SIZE
    assert all(w.weekly(library(), date(2027, 1, d)) == week for d in range(4, 11))  # Monday to Sunday
    assert w.weekly(library(), date(2027, 1, 11)) != week
    assert w.week_start(date(2027, 1, 10)) == MONDAY


def test_it_goes_outward_from_songs_to_albums_to_artists_and_leaves_heard_songs_out():
    week = w.weekly(library(), MONDAY)
    steps = [step(p) for p in week]
    assert steps == sorted(steps) and set(steps) == {0, 1, 2}
    # A third each: 15 unheard songs on the heard albums, 18 songs of the unheard albums, the rest new artists.
    assert Counter(steps)[0] >= 6 and Counter(steps)[1] >= 6 and Counter(steps)[2] >= 6
    assert not any(p.endswith("/Heard/0") for p in week)


def test_no_album_or_artist_takes_over_while_others_can_come():
    week = w.weekly(library(), MONDAY)
    albums = Counter(p.rsplit("/", 1)[0] for p in week if step(p) == 2)
    assert max(albums.values()) <= w.PER_ALBUM
    assert all(a.split("/")[0] != b.split("/")[0] for a, b in zip(week, week[1:]) if step(a) == step(b) == 2)


def test_with_nothing_played_it_is_simply_random_and_a_small_library_is_all_of_it():
    fresh = [song(f"A{n}/X/{i}", f"A{n}", "X") for n in range(20) for i in range(3)]
    week = w.weekly(fresh, MONDAY)
    assert len(week) == w.SIZE and len(set(week)) == w.SIZE
    one = [song(f"Solo/X/{i}", "Solo", "X") for i in range(12)]
    assert sorted(w.weekly(one, MONDAY)) == sorted(t["path"] for t in one)


def test_played_songs_fill_only_when_nothing_new_is_left_rested_longest_first():
    heard = [song(f"A{n}/X/0", f"A{n}", "X", plays=1, last=f"2026-12-{n + 10:02d}") for n in range(14)]
    new = [song("B/Y/0", "B", "Y")]
    week = w.weekly(heard + new, MONDAY)
    assert week[0] == "B/Y/0" and week[1:4] == ["A0/X/0", "A1/X/0", "A2/X/0"] and len(week) == 15


def test_what_you_play_weighs_the_pick():
    """Among artists never heard, the genre you play most is picked far more often over many weeks."""
    played = [song(f"P{n}/X/0", f"P{n}", "X", plays=10, genre="Jazz") for n in range(3)]
    jazz = [song(f"J{n}/Y/{i}", f"J{n}", "Y", genre="Jazz") for n in range(30) for i in range(2)]
    metal = [song(f"M{n}/Y/{i}", f"M{n}", "Y", genre="Metal") for n in range(30) for i in range(2)]
    count = Counter()
    for week in range(20):
        for p in w.weekly(played + jazz + metal, date.fromordinal(MONDAY.toordinal() + 7 * week), size=20):
            count[p[0]] += 1
    assert count["J"] > 1.5 * count["M"]
