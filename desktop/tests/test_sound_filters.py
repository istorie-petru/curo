"""Sound's Filters, as on the web: genre (any of a song's three), decade, liked, country and language where given, and each
list's own order; albums, artists and genres made from the songs kept."""

from curo_desktop.music import filters as F

SONGS = [
    {"title": "Sinnerman", "artist": "Nina Simone", "albumartist": "", "album": "Pastel Blues", "year": "1965", "genre": "Jazz; Soul",
     "favourite": 1, "plays": 9, "added": "2026-01-02", "path": "/m/a/1.flac", "disc": 1, "track": 2},
    {"title": "Be My Husband", "artist": "Nina Simone", "albumartist": "", "album": "Pastel Blues", "year": "1965", "genre": "Jazz",
     "favourite": 0, "plays": 1, "added": "2026-01-02", "path": "/m/a/0.flac", "disc": 1, "track": 1},
    {"title": "Ciocârlia", "artist": "Taraf", "albumartist": "", "album": "Band of Gypsies", "year": "2001", "genre": "Folk",
     "favourite": 1, "plays": 3, "added": "2026-12-20", "path": "/m/b/1.flac", "country": "RO", "language": "ro", "disc": 1, "track": 1},
    {"title": "Untagged", "artist": "", "albumartist": "", "album": "", "year": "", "genre": "", "favourite": 0, "plays": 0, "path": "/m/x.mp3"},
]


def test_filters_keep_and_count():
    assert len(F.pick(SONGS, {})) == 4
    assert [s["title"] for s in F.pick(SONGS, {"genre": "Soul"})] == ["Sinnerman"], "any of a song's genres"
    assert [s["title"] for s in F.pick(SONGS, {"decade": "1960"})] == ["Sinnerman", "Be My Husband"]
    assert [s["title"] for s in F.pick(SONGS, {"liked": "1", "country": "RO"})] == ["Ciocârlia"]
    assert F.active({"genre": "Jazz", "liked": "1", "other": "x"}) == 2


def test_choices_come_from_the_songs():
    c = F.choices(SONGS)
    assert c["genre"] == [("Folk", "Folk"), ("Jazz", "Jazz"), ("Soul", "Soul")]
    assert c["decade"] == [("2000", "2000s"), ("1960", "1960s")]
    assert c["country"] == [("RO", "RO")] and c["language"] == [("ro", "ro")]


def test_orders():
    assert [s["title"] for s in F.order_songs(SONGS[:3], "album")] == ["Be My Husband", "Sinnerman", "Ciocârlia"]
    assert [s["title"] for s in F.order_songs(SONGS[:3], "plays")] == ["Sinnerman", "Ciocârlia", "Be My Husband"]
    assert F.order_songs(SONGS[:3], "added")[0]["title"] == "Ciocârlia"
    albums = F.albums(SONGS, "year")
    assert [a["album"] for a in albums] == ["Band of Gypsies", "Pastel Blues"] and albums[1]["tracks"] == 2
    assert albums[1]["path"] == "/m/a/0.flac" and albums[1]["year"] == "1965"
    assert [a["album"] for a in F.albums(SONGS, "name")] == ["Band of Gypsies", "Pastel Blues"]
    artists = F.artists(SONGS, "plays")
    assert [a["artist"] for a in artists] == ["Nina Simone", "Taraf"] and artists[0]["albums"] == 1 and artists[0]["tracks"] == 2
    assert artists[0]["paths"].split("\n") == ["/m/a/0.flac", "/m/a/1.flac"]
    genres = F.genres(SONGS, "songs")
    assert [(g["genre"], g["tracks"]) for g in genres] == [("Jazz", 2), ("Folk", 1), ("Soul", 1)]
