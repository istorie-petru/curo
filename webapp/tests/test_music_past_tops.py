"""Each month's and year's Top is kept as it stood when that time ended, apart from the playlists (István 2026-12-27)."""

from datetime import date

from src import db
from src.plugins.curosound import listening as music_listening


def _play(conn, path, day, n=1):
    for i in range(n):
        conn.execute("INSERT INTO music_plays (uid, path, at, day, seconds, title, artist) VALUES (?, ?, ?, ?, 60, ?, 'Band')",
                     (f"{path}-{day}-{i}", path, day + "T10:00:00", day, path.split("/")[-1]))
    conn.commit()


def test_ended_months_and_years_are_kept_once_and_listed_apart(tmp_path):
    with db.connect(tmp_path / "t.db") as conn:
        _play(conn, "A/one.flac", "2025-11-03", 3)
        _play(conn, "A/two.flac", "2025-11-04", 1)
        _play(conn, "A/two.flac", "2025-12-10", 5)
        _play(conn, "A/three.flac", "2026-01-02", 2)
        got = music_listening.collections(conn, date(2026, 1, 15))
        keys = [c["key"] for c in got]
        assert "top-2026" in keys and "top-2025" not in keys, "only this year's top still grows"
        past = [c for c in got if c["key"].startswith("past-")]
        assert [c["key"] for c in past] == ["past-2025", "past-2025-12", "past-2025-11"]
        assert past[2]["name"] == "Top of November 2025" and past[2]["tracks"] == ["A/one.flac", "A/two.flac"]
        assert past[0]["tracks"] == ["A/two.flac", "A/one.flac"], "the year's order: most played first"
        # kept as it stood: plays added later to an ended month change nothing, and nothing is kept twice
        _play(conn, "A/three.flac", "2025-11-20", 9)
        again = [c for c in music_listening.collections(conn, date(2026, 2, 2)) if c["key"].startswith("past-")]
        assert [c["key"] for c in again] == ["past-2026-01", "past-2025", "past-2025-12", "past-2025-11"]
        assert again[-1]["tracks"] == ["A/one.flac", "A/two.flac"]
        # a song moved since is found at its new place
        conn.execute("INSERT INTO music_moves (old, new, at) VALUES ('A/one.flac', 'B/one.flac', '2026-02-01')")
        conn.commit()
        moved = [c for c in music_listening.collections(conn, date(2026, 2, 2)) if c["key"] == "past-2025-11"][0]
        assert moved["tracks"] == ["B/one.flac", "A/two.flac"]
