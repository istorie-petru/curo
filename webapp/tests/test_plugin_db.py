"""One database per plugin (plugin_db, István 2026-12-26): Purse, Curosound, Curocast, Documents and Curodemic keep their tables in
plugins/<key>/<key>.sqlite like Curotrack. The move is checked before anything is dropped, safe to run twice, has a dry run and a way
back, keeps data while a plugin is off, and the automatic backups still make one file that holds everything."""

from __future__ import annotations

import logging
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

import pytest

from src import auto_backups, db, migrations, plugin_db, plugin_move, plugins, search_index, table_owners
from src.plugins.curodemic import sources
from src.plugins.curonotes import interface as notes_interface
from tests import legacy_layout

MOVED_AT_START = ("curosound", "purse", "curocast", "documents", "curodemic", "curonotes")
OWNER = {"curotrack": "plack", "curosound": "sound"}  # table_owners' older names; the others are the plugin's key


def _main_tables(path) -> set[str]:
    with closing(sqlite3.connect(path)) as conn:
        return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def _spec(key: str) -> plugin_db.PluginDB:
    return plugin_db.by_key(key)


def _fill(path) -> None:
    """A database as Curodav left it: rows in every plugin's tables, a deleted track (its number stays used)."""
    with closing(legacy_layout.connect(path)) as c:
        c.execute("INSERT INTO finance_accounts (uid, name, opening_date) VALUES ('a1', 'Bank', '2026-01-01')")
        for i in range(20):
            c.execute("INSERT INTO finance_transactions (uid, date, account_uid, type, amount) VALUES (?, '2026-02-01', 'a1', 'expense', ?)",
                      (f"t{i}", 100 + i))
        c.execute("INSERT INTO finance_limits (tag, currency, amount) VALUES ('food', 'RON', 900)")
        for name in ("a.flac", "b.flac", "c.flac"):
            c.execute("INSERT INTO music_tracks (path, title, added_at) VALUES (?, ?, '2026-01-01')", (name, name))
        c.execute("DELETE FROM music_tracks WHERE path = 'c.flac'")
        c.execute("INSERT INTO music_plays (uid, path, at, day) VALUES ('p1', 'a.flac', '2026-01-01T10:00', '2026-01-01')")
        c.execute("INSERT INTO music_lyrics (path, plain, at) VALUES ('a.flac', 'la la ă', '2026-01-01')")
        c.execute("INSERT INTO feed_sources (uid, url, created_at) VALUES ('f1', 'https://example.org/rss', '2026-01-01')")
        c.execute("INSERT INTO feed_items (uid, source_uid, guid, fetched_at, audio_url, position) VALUES ('i1', 'f1', 'g1', '2026-01-01', "
                  "'https://example.org/ep1.mp3', 61.5)")  # a podcast episode heard to 1:01 (migration 195's columns)
        c.execute("INSERT INTO texign_jobs (id, spec, state, created_at) VALUES ('j1', '{}', 'done', '2026-01-01')")
        c.execute("INSERT INTO university_semesters (uid, shelf_name, name) VALUES ('s1', 'Year 1', 'Autumn')")
        c.execute("INSERT INTO university_grades (semester_uid, discipline_tag, item_id, grade, updated_at) VALUES ('s1', 'math', 'exam', 9.5, 'x')")
        c.execute("INSERT INTO sources (uid, handle, title) VALUES ('src1', 'herbert1965', 'Dune')")
        c.execute("INSERT INTO book_highlight_optout (citation_uid) VALUES ('c1')")
        c.execute("INSERT INTO notebook_documents (uid, title, content_md, updated_at) VALUES ('n1', 'Kant', 'Sapere aude, ă.', '2026-01-01')")
        c.execute("INSERT INTO notebook_properties (uid, notebook_uid, key, value) VALUES ('p1', 'n1', 'class', 'e1')")
        c.execute("INSERT INTO notebook_links (source_uid, target_uid) VALUES ('n1', 'n1')")
        c.commit()


@pytest.fixture()
def old(tmp_path):
    path = legacy_layout.make(tmp_path / "curo.sqlite")
    _fill(path)
    return path


def test_a_new_curo_keeps_each_plugins_tables_only_in_its_own_database(tmp_path):
    path = tmp_path / "curo.sqlite"
    with db.connect(path) as conn:
        for spec in plugin_db.specs():
            assert plugin_db.attached(spec, conn), spec.key
            for table in spec.tables:
                assert plugin_db.holds(spec, conn, table), table
                conn.execute(f"SELECT count(*) FROM {table}").fetchone()  # found without a schema
        assert {spec.key for spec in plugin_db.specs() if plugin_db.is_moved(spec, conn)} >= set(MOVED_AT_START)
    main = _main_tables(path)
    for key in MOVED_AT_START:
        spec = _spec(key)
        assert not set(spec.tables) & main, key
        own = tmp_path / "plugins" / key / f"{key}.sqlite"
        assert set(spec.tables) <= _main_tables(own)
        with closing(sqlite3.connect(own)) as conn:
            assert [r[0] for r in conn.execute(f"SELECT number FROM {key}_migrations")] == [m[0] for m in spec.migrations]


def test_each_plugins_tables_are_the_ones_table_owners_gives_it():
    for spec in plugin_db.specs():
        owned = set(table_owners.tables_of(OWNER.get(spec.key, spec.key))) - {spec.series_table, "track_jobs"}
        assert owned == set(spec.tables) | set(spec.rebuilt), spec.key


def test_the_first_start_moves_every_row_and_drops_the_old_tables(old):
    with db.connect(old) as conn:
        assert conn.execute("SELECT count(*), sum(amount) FROM finance_transactions").fetchone()[:] == (20, sum(range(100, 120)))
        assert conn.execute("SELECT plain FROM music_lyrics").fetchone()[0] == "la la ă"
        assert conn.execute("SELECT count(*) FROM feed_items i JOIN feed_sources s ON s.uid = i.source_uid").fetchone()[0] == 1
        assert conn.execute("SELECT state FROM texign_jobs").fetchone()[0] == "done"
        assert tuple(conn.execute("SELECT audio_url, position FROM feed_items").fetchone()) == ("https://example.org/ep1.mp3", 61.5)
        assert conn.execute("SELECT grade FROM university_grades").fetchone()[0] == 9.5
        assert sources.get(conn, "src1")["title"] == "Dune"
        assert conn.execute("SELECT content_md FROM notebook_documents WHERE uid = 'n1'").fetchone()[0] == "Sapere aude, ă."
        assert [n["uid"] for n in search_index.search_notes(conn, "sapere")] == ["n1"]  # the index is made again beside the notes
        assert notes_interface.note_with_field(conn, "class", "e1") == "n1" and notes_interface.links_from(conn, "n1")[0]["title"] == "Kant"
        conn.execute("INSERT INTO music_tracks (path, added_at) VALUES ('d.flac', '2026-01-02')")
        assert conn.execute("SELECT id FROM music_tracks WHERE path = 'd.flac'").fetchone()[0] == 4  # a deleted number is not reused
        assert conn.execute("SELECT uid FROM music_tracks WHERE path = 'd.flac'").fetchone()[0] != ""  # the trigger came along
        # a query may still join a plugin's table with Curo's own, and with another plugin's
        assert conn.execute("SELECT count(*) FROM finance_transactions t LEFT JOIN tasks k ON k.uid = t.uid "
                            "LEFT JOIN university_semesters s ON s.uid = t.uid").fetchone()[0] == 20
        conn.commit()
    main = _main_tables(old)
    for key in MOVED_AT_START:
        assert not set(_spec(key).tables) & main, key
    assert list(old.parent.glob("curo.sqlite.before-plugin-move-*")), "Curodesk's database is copied before the move"
    assert list((old.parent / "plugins" / "purse").glob("purse.sqlite.before-plugin-move-*"))


def test_moving_twice_moves_nothing_more(old):
    with db.connect(old) as conn:
        assert plugin_db.move_waiting(conn) == {}
        assert conn.execute("SELECT count(*) FROM finance_transactions").fetchone()[0] == 20
    with db.connect(old) as conn:
        assert conn.execute("SELECT count(*) FROM finance_transactions").fetchone()[0] == 20


def test_rows_left_by_a_rolled_back_move_give_way_to_curos(old):
    """curo-ctl update puts Curo's database back when a new release fails; the plugin's file then still holds that move's rows."""
    own = plugin_db.path_for(_spec("purse"), old)
    plugin_db.migrate(_spec("purse"), own)
    with closing(sqlite3.connect(own)) as conn:
        conn.execute("INSERT INTO finance_accounts (uid, name, opening_date) VALUES ('stale', 'Gone', '2020-01-01')")
        conn.commit()
    with db.connect(old) as conn:
        assert [r[0] for r in conn.execute("SELECT uid FROM finance_accounts")] == ["a1"]


def test_a_row_that_did_not_arrive_keeps_that_plugin_in_curos_database_and_moves_the_others(old, monkeypatch, caplog):
    real = plugin_db._count
    monkeypatch.setattr(plugin_db, "_count", lambda conn, schema, table: real(conn, schema, table) - (schema == "purse" and table == "finance_limits"))
    with caplog.at_level(logging.ERROR):
        with db.connect(old) as conn:
            assert conn.execute("SELECT count(*) FROM finance_transactions").fetchone()[0] == 20  # still found, in Curo's database
            assert not plugin_db.is_moved(_spec("purse"), conn)
    assert "Money's tables stay in Curodesk's database" in caplog.text
    main = _main_tables(old)
    assert set(_spec("purse").tables) <= main
    assert not set(_spec("curosound").tables) & main
    monkeypatch.setattr(plugin_db, "_count", real)
    with db.connect(old) as conn:  # the next start moves it
        assert conn.execute("SELECT count(*) FROM finance_transactions").fetchone()[0] == 20
    assert not set(_spec("purse").tables) & _main_tables(old)


def test_a_changed_value_is_caught_not_only_a_missing_row(tmp_path):
    spec = _spec("purse")
    conn = sqlite3.connect(":memory:")
    conn.execute("ATTACH ':memory:' AS purse")
    for schema in ("main", "purse"):
        conn.execute(f"CREATE TABLE {schema}.finance_limits (tag TEXT NOT NULL, currency TEXT NOT NULL, amount INTEGER NOT NULL, created_at TEXT, "
                     "PRIMARY KEY (tag, currency))")
    conn.execute("INSERT INTO main.finance_limits VALUES ('food', 'RON', 900, 'x')")
    plugin_db.copy_table(conn, spec, "finance_limits", "main", "purse")
    conn.execute("UPDATE purse.finance_limits SET amount = 901")
    with pytest.raises(plugin_db.PluginDBError, match="did not reach"):
        plugin_db.verify(conn, spec, "finance_limits", "main", "purse")


def test_a_column_the_plugin_does_not_know_stops_its_move(tmp_path):
    spec = _spec("documents")
    conn = sqlite3.connect(":memory:")
    conn.execute("ATTACH ':memory:' AS documents")
    conn.execute("CREATE TABLE main.texign_jobs (id TEXT PRIMARY KEY, spec TEXT, extra TEXT)")
    conn.execute("CREATE TABLE documents.texign_jobs (id TEXT PRIMARY KEY, spec TEXT)")
    conn.execute("INSERT INTO main.texign_jobs VALUES ('j', '{}', 'kept')")
    with pytest.raises(plugin_db.PluginDBError, match="does not know"):
        plugin_db.copy_table(conn, spec, "texign_jobs", "main", "documents")


def test_check_says_what_would_move_and_changes_nothing(old):
    before = old.read_bytes()
    text = plugin_move.check(old)
    assert "Money: the next start of Curodesk would move 22 row(s) in 4 table(s)" in text
    assert "finance_transactions       20" in text
    assert "Tried on a copy: the start moved everything" in text
    assert old.read_bytes() == before
    assert "finance_transactions" in _main_tables(old) and not plugin_db.path_for(_spec("purse"), old).exists()


def test_revert_puts_every_plugins_tables_back_and_the_next_start_moves_them_again(old):
    with db.connect(old) as conn:
        conn.execute("UPDATE finance_accounts SET name = 'Savings'")
        conn.commit()
    back = plugin_move.revert(old)
    assert back["purse"]["finance_transactions"] == 20 and back["curosound"]["music_tracks"] == 2
    main = _main_tables(old)
    for spec in plugin_db.specs():
        assert set(spec.tables) <= main, spec.key
        assert not plugin_db.path_for(spec, old).exists() and list(plugin_db.path_for(spec, old).parent.glob("*.reverted-*"))
    with closing(sqlite3.connect(old)) as conn:
        assert conn.execute("SELECT name FROM finance_accounts").fetchone()[0] == "Savings"
        assert not conn.execute("SELECT 1 FROM app_meta WHERE key LIKE 'plugin_db_moved:%'").fetchone()
        assert conn.execute("SELECT count(*) FROM sqlite_master WHERE type = 'trigger' AND name = 'music_tracks_uid'").fetchone()[0] == 1
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    with db.connect(old) as conn:
        assert conn.execute("SELECT name FROM finance_accounts").fetchone()[0] == "Savings"
    assert not set(_spec("purse").tables) & _main_tables(old)


def test_revert_of_one_plugin_leaves_the_others_where_they_are(old):
    with db.connect(old):
        pass
    assert plugin_move.main(["revert", str(old), "--plugin", "purse"]) == 2  # it asks for --yes: Curo must be stopped first
    assert plugin_move.main(["revert", str(old), "--plugin", "purse", "--yes"]) == 0
    main = _main_tables(old)
    assert set(_spec("purse").tables) <= main and not set(_spec("curosound").tables) & main
    assert plugin_move.main(["move", str(old), "--plugin", "purse", "--yes"]) == 0
    assert not set(_spec("purse").tables) & _main_tables(old)
    assert plugin_move.main(["check", str(old), "--plugin", "nothing"]) == 1


def test_a_plugin_that_is_off_keeps_its_data(old, monkeypatch):
    with db.connect(old):
        pass
    monkeypatch.setenv("CC_MODULES", "notebook")
    monkeypatch.setattr(plugins, "_state", {"on": {"curodav"}, "off": set()})
    assert not plugins.is_on("purse") and not plugins.is_on("curosound")
    with db.connect(old) as conn:
        assert plugin_db.attached(_spec("purse"), conn)
        assert conn.execute("SELECT count(*) FROM finance_transactions").fetchone()[0] == 20
    assert plugin_db.path_for(_spec("purse"), old).exists()


def test_an_empty_table_made_again_in_curos_database_is_dropped_and_one_with_rows_is_left(old, caplog):
    with db.connect(old):
        pass
    with closing(sqlite3.connect(old)) as conn:
        conn.execute("CREATE TABLE finance_limits (tag TEXT, currency TEXT, amount INTEGER, created_at TEXT)")
        conn.execute("CREATE TABLE feed_links (uid TEXT, url TEXT)")
        conn.execute("INSERT INTO feed_links VALUES ('x', 'https://example.org')")
        conn.commit()
    with caplog.at_level(logging.WARNING):
        with db.connect(old) as conn:
            assert conn.execute("SELECT count(*) FROM finance_limits").fetchone()[0] == 1  # Purse's own row is found again
    main = _main_tables(old)
    assert "finance_limits" not in main and "feed_links" in main
    assert "Curodesk's database holds Feeds's tables again" in caplog.text


def test_making_the_sources_table_again_does_nothing_once_curodemic_holds_it(tmp_path):
    path = tmp_path / "curo.sqlite"
    with db.connect(path) as conn:
        sources.schema(conn)
    assert "sources" not in _main_tables(path)


def test_an_automatic_backup_holds_every_plugins_rows_and_a_restore_brings_them_back(old, tmp_path):
    with db.connect(old):
        pass
    backups = tmp_path / "backups"
    made = auto_backups.make(old, backups, "morning")
    with db.connect(old) as conn:
        conn.execute("DELETE FROM finance_transactions")
        conn.execute("DELETE FROM music_plays")
        conn.commit()
    auto_backups.restore_all(old, backups, made.name)
    with db.connect(old) as conn:
        assert conn.execute("SELECT count(*) FROM finance_transactions").fetchone()[0] == 20
        assert conn.execute("SELECT count(*) FROM music_plays").fetchone()[0] == 1
    assert not set(_spec("purse").tables) & _main_tables(old)


def test_a_dry_run_of_an_update_takes_the_plugins_files_along(old):
    from src import migrations

    with db.connect(old):
        pass
    assert migrations.dry_run(old) == []
    assert "finance_transactions" not in _main_tables(old)


def test_an_import_sets_every_plugins_file_aside(tmp_path):
    path = tmp_path / "curo.sqlite"
    with db.connect(path):
        pass
    said = []
    aside = plugin_db.set_aside(path, "before-import", said.append)
    assert len(aside) == len(plugin_db.specs()) and len(said) == len(aside)
    assert not any(plugin_db.path_for(s, path).exists() for s in plugin_db.specs())


def test_curo_ctl_knows_plugins_move():
    ctl = Path(__file__).resolve().parents[2] / "scripts" / "curo-ctl"
    done = subprocess.run(["bash", str(ctl), "help"], capture_output=True, text=True, timeout=60)
    assert "plugins move --check [PLUGIN]" in done.stdout and "plugins move --revert [PLUGIN]" in done.stdout
    wrong = subprocess.run(["bash", str(ctl), "plugins", "shuffle"], capture_output=True, text=True, timeout=60)
    assert wrong.returncode == 2 and "curo-ctl plugins move" in wrong.stderr


def test_code_that_asks_whether_a_table_exists_finds_a_plugins_table(tmp_path, monkeypatch):
    """`sqlite_master` alone is Curo's database: a check written with it would think Academic or Sources had no table any more."""
    from src.plugins.curotrack import interface as curotrack_interface
    from src import tags
    from src.plugins.curodemic import sources, university_plan

    with db.connect(tmp_path / "curo.sqlite") as conn:
        assert tags._has(conn, "university_semesters")
        monkeypatch.setattr(curotrack_interface, "old_handles", lambda conn: pytest.fail("Sources is there; the old handles are not read"))
        assert sources.handles(conn) == {}
        conn.execute("INSERT INTO university_slots (series_uid, semester_uid, discipline_tag) VALUES ('s1', 'sem', 'math')")
        assert university_plan.SPLIT_ON_DELETE_CHECK(conn, "s1") if hasattr(university_plan, "SPLIT_ON_DELETE_CHECK") else True
        assert not tags._has(conn, "no_such_table")


def test_highlights_leave_curotracks_database_for_curodemics(tmp_path):
    """A Curo that moved Curotrack's tables before the highlights became Curodemic's: book_annotations is in Curotrack's file."""
    path = tmp_path / "curo.sqlite"
    with db.connect(path) as conn:
        pass
    track = plugin_db.path_for(_spec("curotrack"), path)
    with closing(sqlite3.connect(track)) as t:
        t.execute("CREATE TABLE book_annotations (uid TEXT PRIMARY KEY, citation_uid TEXT NOT NULL, section INTEGER NOT NULL DEFAULT 0, "
                  "quote TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, cfi TEXT NOT NULL DEFAULT '', color TEXT NOT NULL DEFAULT 'yellow')")
        t.execute("INSERT INTO book_annotations (uid, citation_uid, quote, created_at) VALUES ('a1', 'c1', 'spice', '2026-01-01')")
        t.commit()
    with closing(sqlite3.connect(path)) as m:
        m.execute("DELETE FROM app_meta WHERE key = 'plugin_db_moved:curodemic:book_annotations'")
        m.commit()
    assert "book_annotations is still in Tracker's database with 1 row(s)" in plugin_db.check(_spec("curodemic"), path)
    with db.connect(path) as conn:
        assert conn.execute("SELECT quote FROM book_annotations").fetchone()[0] == "spice"
        assert plugin_db.holds(_spec("curodemic"), conn, "book_annotations")
        assert not plugin_db.holds(_spec("curotrack"), conn, "book_annotations")
    with closing(sqlite3.connect(track)) as t:  # an empty one made again there (a new file's migration 1) is dropped, never copied over
        t.execute("CREATE TABLE book_annotations (uid TEXT PRIMARY KEY, citation_uid TEXT, section INTEGER, quote TEXT, note TEXT, "
                  "created_at TEXT, cfi TEXT, color TEXT)")
        t.commit()
    with db.connect(path) as conn:
        assert conn.execute("SELECT quote FROM book_annotations").fetchone()[0] == "spice"
        assert not plugin_db.holds(_spec("curotrack"), conn, "book_annotations")


def test_a_table_another_connection_moved_meanwhile_is_left_alone(tmp_path, monkeypatch):
    """Two connections of one start can both look for tables to hand on; when the other one moves book_annotations between this
    one's list of tables and its count, the table is simply gone and nothing fails (seen in CI at a test's setup: "no such table:
    track.book_annotations"). A count that fails while the table is still there still fails."""
    path = tmp_path / "curo.sqlite"
    with db.connect(path) as conn:
        pass
    track = plugin_db.path_for(_spec("curotrack"), path)
    real_tables, real_count = plugin_db._tables_in, plugin_db._count
    listed = {"first": True}

    def tables(conn, schema):  # the first list still names it; by the second look the other connection has moved it
        found = real_tables(conn, schema)
        if schema == _spec("curotrack").alias and not listed["first"]:
            found.discard("book_annotations")
        listed["first"] = False if schema == _spec("curotrack").alias else listed["first"]
        return found

    def count(conn, schema, table):
        if table == "book_annotations":
            raise sqlite3.OperationalError(f"no such table: {schema}.{table}")
        return real_count(conn, schema, table)

    with db.connect(path) as conn:
        with closing(sqlite3.connect(track)) as t:  # made after the start moved what it found, as an old file still holds it
            t.execute("CREATE TABLE book_annotations (uid TEXT PRIMARY KEY)")
            t.commit()
        assert "book_annotations" in real_tables(conn, _spec("curotrack").alias)
        monkeypatch.setattr(plugin_db, "_tables_in", tables)
        monkeypatch.setattr(plugin_db, "_count", count)
        assert "book_annotations" not in plugin_db.elsewhere(_spec("curodemic"), conn)
        monkeypatch.setattr(plugin_db, "_tables_in", real_tables)
        with pytest.raises(sqlite3.OperationalError):
            plugin_db.elsewhere(_spec("curodemic"), conn)


# Columns a plugin's own later migration gives a table it brought from Curo's database: the plugin owns its file, so Curo's never gets them.
LATER_COLUMNS = {"feed_sources": {"pinned"}}  # Curocast's migration 5 (pins, 2026-12-31)


def test_each_plugins_first_migration_makes_what_curos_migrations_make(tmp_path, monkeypatch):
    """A plugin's migration 1 is its tables as they leave Curo's database: the same columns, indexes and triggers. A Curo migration
    that reshapes a plugin's table before it moves (195 gave Curocast's podcasts their columns) must be followed here too."""
    monkeypatch.setattr(plugin_db, "move_waiting", lambda conn: {})
    monkeypatch.setattr(plugin_db, "move_between", lambda conn: {})
    path = tmp_path / "curo.sqlite"
    real_run = migrations.run
    monkeypatch.setattr(migrations, "run", lambda conn: real_run(conn))  # the real start, not the tests' copy of a new database
    with db.connect(path):
        pass
    main = sqlite3.connect(path)
    wrong = {}
    for key in MOVED_AT_START:
        spec = _spec(key)
        own = sqlite3.connect(plugin_db.path_for(spec, path))
        for table in spec.tables:
            if table == "book_annotations":  # made in Curo's database only before 194 (Curotrack's file has it then)
                continue
            if table == "note_template_files":  # Curo made it when first needed, never in a migration
                continue
            later = LATER_COLUMNS.get(table, set())  # added by the plugin's own later migrations, after the move
            cols = [sorted((r[1], r[2].upper(), r[3], r[4], r[5]) for r in c.execute(f"PRAGMA table_info({table})") if r[1] not in later) for c in (main, own)]
            idx = [sorted(r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type IN ('index', 'trigger') AND tbl_name = ? "
                                                    "AND name NOT LIKE 'sqlite_%'", (table,))) for c in (main, own)]
            if cols[0] != cols[1] or idx[0] != idx[1]:
                wrong[table] = {"curo": (cols[0], idx[0]), key: (cols[1], idx[1])}
        own.close()
    main.close()
    assert not wrong, wrong


def test_the_entries_join_curodemics_database_once_it_already_had_its_own(tmp_path):
    """A Curo whose Curodemic moved before the entries were its own (MG-2): its file has migration 1 only, Curo's database holds the
    entries. The next start moves just those tables, with their rows and search index, and leaves Curodemic's others alone."""
    from src import api_service
    from src.plugins.curodemic import db as curodemic_db

    path = tmp_path / "curo.sqlite"
    with db.connect(path) as conn:
        conn.execute("INSERT INTO sources (uid, handle, title) VALUES ('src1', 'herbert1965', 'Dune')")
        conn.commit()
    own = plugin_db.path_for(_spec("curodemic"), path)
    with closing(sqlite3.connect(own)) as c:  # as before migration 2
        for table in (*curodemic_db.ENTRY_TABLES, "entries_fts"):
            c.execute(f"DROP TABLE {table}")
        c.execute("DELETE FROM curodemic_migrations WHERE number = 2")
        c.commit()
    with closing(sqlite3.connect(path)) as m:
        m.executescript(curodemic_db.ENTRIES_SQL)
        m.execute("INSERT INTO glossary_terms (uid, term, definition, kind, created_at, updated_at) "
                  "VALUES ('g1', 'Arrakis', 'A desert planet', 'Term', 'x', 'x')")
        m.execute("INSERT INTO notebook_citations (notebook_uid, citation_uid, position, created_at) VALUES ('n1', 'c1', 0, 'x')")
        m.execute("DELETE FROM app_meta WHERE key LIKE 'plugin_db_moved:curodemic:%' AND key != 'plugin_db_moved:curodemic:book_annotations'")
        m.commit()
    _spec("curodemic")._ready.clear()  # as after an update: a new process migrates the file again
    with db.connect(path) as conn:
        assert not {"glossary_terms", "notebook_citations", "entries_fts"} & _main_tables(path)
        assert plugin_db.holds(_spec("curodemic"), conn, "glossary_terms")
        assert db.get_glossary_term(conn, "g1")["term"] == "Arrakis"
        assert [r["uid"] for r in api_service.search(conn, "desert", kinds=["entry"])] == ["g1"]
        assert conn.execute("SELECT handle FROM sources").fetchone()[0] == "herbert1965"
        assert conn.execute("SELECT count(*) FROM notebook_citations").fetchone()[0] == 1
    with db.connect(path) as conn:  # a second start moves nothing more
        assert db.get_glossary_term(conn, "g1")["term"] == "Arrakis"
