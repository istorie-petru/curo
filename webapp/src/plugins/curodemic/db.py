"""Curodemic's own database: `plugins/curodemic/curodemic.sqlite` beside Curo's, with its own migration series from 1 (plugin_db).

It holds Curodemic's Academic (periods, courses' sheets, timetable, units, evaluations, attendance, grades, lessons), its sources, the
highlights in books and the notes made from them, and the citation system's entries (with their kinds, subjects, sections, references
and search index), the entries each note mentions and the sources each note cites (MG-2: these came from Curo's database later, by
migration 2, each table moving once at the end of a start). Every connection Curo opens attaches it as the schema `curodemic`, so the SQL in
university*.py, academic*.py, sources.py, book_annotations.py, book_highlight_notes.py finds these tables without naming a schema, and
may still join them with Curo's own. Curo's database gave them up at the first start of this version (plugin_db.move_waiting); a schema
change from now on is a new migration here, never one of Curo's or a module's.
"""

from __future__ import annotations

import sqlite3

from ... import plugin_db

# The entries' tables, in the order rows move (a kind before its entries, an entry before what hangs on it). entries_fts is rebuilt.
ENTRY_TABLES = ("entry_kinds", "entry_kind_fields", "entry_subjects", "glossary_terms", "glossary_term_sections", "glossary_term_references",
                "glossary_section_refs", "notebook_glossary_terms", "notebook_glossary_excluded_terms", "notebook_citations")
TABLES = ("university_semesters", "university_sheet", "university_slots", "university_milestones", "university_topics",
          "university_topic_classes", "university_readings", "university_lessons", "university_attendance", "university_grades",
          "sources", "book_annotations", "book_highlight_notes", "book_highlight_blocks", "book_highlight_optout", *ENTRY_TABLES)

# The tables as they were when they left Curo's database.
TABLES_SQL = """
CREATE TABLE IF NOT EXISTS university_semesters (
            uid TEXT PRIMARY KEY,
            shelf_name TEXT NOT NULL,
            name TEXT NOT NULL,
            start_date TEXT,
            end_date TEXT,
            class_end_date TEXT,
            exam_start TEXT,
            exam_end TEXT,
            created_at TEXT
        , holiday_calendar TEXT, credits_target REAL);
CREATE TABLE IF NOT EXISTS university_topics (
            uid TEXT PRIMARY KEY,
            semester_uid TEXT NOT NULL,
            discipline_tag TEXT NOT NULL,
            number INTEGER NOT NULL,
            title TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'lecture',
            importance INTEGER NOT NULL DEFAULT 0
        , hours REAL);
CREATE TABLE IF NOT EXISTS university_topic_classes (
            topic_uid TEXT NOT NULL,
            event_uid TEXT NOT NULL,
            PRIMARY KEY (topic_uid, event_uid)
        );
CREATE TABLE IF NOT EXISTS university_slots (
            series_uid TEXT PRIMARY KEY,
            semester_uid TEXT NOT NULL,
            discipline_tag TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'lecture',
            weeks TEXT NOT NULL DEFAULT 'all'
        , continues TEXT);
CREATE TABLE IF NOT EXISTS university_readings (
            task_uid TEXT PRIMARY KEY,
            semester_uid TEXT NOT NULL,
            discipline_tag TEXT NOT NULL,
            author TEXT,
            citation_id TEXT
        , locator TEXT, category TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS university_sheet (
            semester_uid TEXT NOT NULL,
            discipline_tag TEXT NOT NULL,
            key TEXT NOT NULL,
            label TEXT NOT NULL DEFAULT '',
            value TEXT NOT NULL DEFAULT '',
            position REAL NOT NULL DEFAULT 0,
            PRIMARY KEY (semester_uid, discipline_tag, key)
        );
CREATE TABLE IF NOT EXISTS university_milestones (
            uid TEXT PRIMARY KEY,
            semester_uid TEXT NOT NULL,
            discipline_tag TEXT NOT NULL,
            way_id TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            day TEXT NOT NULL DEFAULT '',
            start TEXT NOT NULL DEFAULT '',
            end TEXT NOT NULL DEFAULT '',
            location TEXT NOT NULL DEFAULT '',
            due TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            event_uid TEXT,
            task_uid TEXT,
            position INTEGER NOT NULL DEFAULT 0
        , end_day TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS university_attendance (
            event_uid TEXT PRIMARY KEY,
            semester_uid TEXT NOT NULL,
            discipline_tag TEXT NOT NULL,
            status TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        , kind TEXT NOT NULL DEFAULT '', original_start TEXT NOT NULL DEFAULT '', original_end TEXT NOT NULL DEFAULT '', moved_start TEXT NOT NULL DEFAULT '', moved_end TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS university_grades (
            semester_uid TEXT NOT NULL,
            discipline_tag TEXT NOT NULL,
            item_id TEXT NOT NULL,
            grade REAL NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (semester_uid, discipline_tag, item_id)
        );
CREATE TABLE IF NOT EXISTS book_annotations (uid TEXT PRIMARY KEY, citation_uid TEXT NOT NULL, section INTEGER NOT NULL DEFAULT 0, quote TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, cfi TEXT NOT NULL DEFAULT '', color TEXT NOT NULL DEFAULT 'yellow');
CREATE INDEX IF NOT EXISTS idx_book_annotations_citation ON book_annotations(citation_uid, section);
CREATE TABLE IF NOT EXISTS book_highlight_notes (citation_uid TEXT PRIMARY KEY, notebook_uid TEXT NOT NULL, automatic INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS book_highlight_blocks (annotation_uid TEXT PRIMARY KEY, notebook_uid TEXT NOT NULL, block_ids TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS book_highlight_optout (citation_uid TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS sources (
    uid TEXT NOT NULL,
    edition TEXT NOT NULL DEFAULT '',
    handle TEXT NOT NULL COLLATE NOCASE,
    type TEXT NOT NULL DEFAULT 'book',
    title TEXT NOT NULL DEFAULT '',
    data_json TEXT NOT NULL DEFAULT '{}',
    plack_uid TEXT NOT NULL DEFAULT '',
    plack_edition TEXT NOT NULL DEFAULT '',
    created_at TEXT,
    updated_at TEXT,
    PRIMARY KEY (uid, edition)
);
CREATE TABLE IF NOT EXISTS university_lessons (
            event_uid TEXT PRIMARY KEY,
            semester_uid TEXT NOT NULL,
            discipline_tag TEXT NOT NULL,
            plans TEXT NOT NULL DEFAULT '[]',
            worksheet TEXT NOT NULL DEFAULT '',
            note TEXT NOT NULL DEFAULT ''
        );
CREATE INDEX IF NOT EXISTS idx_university_topics_discipline ON university_topics(semester_uid, discipline_tag, number);
CREATE INDEX IF NOT EXISTS idx_university_topic_classes_event ON university_topic_classes(event_uid);
CREATE INDEX IF NOT EXISTS idx_university_milestones_discipline ON university_milestones(semester_uid, discipline_tag);
CREATE INDEX IF NOT EXISTS idx_university_attendance_discipline ON university_attendance(semester_uid, discipline_tag);
CREATE UNIQUE INDEX IF NOT EXISTS idx_sources_handle ON sources(handle COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_sources_plack ON sources(plack_uid);
CREATE INDEX IF NOT EXISTS idx_university_lessons_discipline ON university_lessons(semester_uid, discipline_tag);
"""


# The entries' tables, the notes' entries and citations, and the entries' search index, as they were when they left Curo's database.
ENTRIES_SQL = """
CREATE TABLE IF NOT EXISTS notebook_citations (
    notebook_uid TEXT NOT NULL,
    citation_uid TEXT NOT NULL,
    position REAL NOT NULL DEFAULT 0,
    created_at TEXT, edition_uid TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (notebook_uid, citation_uid)
);
CREATE INDEX IF NOT EXISTS idx_notebook_citations_notebook ON notebook_citations(notebook_uid);
CREATE INDEX IF NOT EXISTS idx_notebook_citations_citation ON notebook_citations(citation_uid);
CREATE TABLE IF NOT EXISTS glossary_terms (
    uid TEXT PRIMARY KEY,
    term TEXT NOT NULL DEFAULT '',
    definition TEXT NOT NULL DEFAULT '',
    created_at TEXT,
    updated_at TEXT,
    kind TEXT NOT NULL DEFAULT 'Term',
    aliases_json TEXT NOT NULL DEFAULT '[]',
    wiki_uid TEXT NOT NULL DEFAULT '',
    subject TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS entry_subjects (
    name TEXT PRIMARY KEY,
    color TEXT NOT NULL DEFAULT 'teal'
);
CREATE TABLE IF NOT EXISTS entry_kind_fields (
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    position REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (kind, name)
);
CREATE TABLE IF NOT EXISTS entry_kinds (
    name TEXT PRIMARY KEY,
    icon TEXT NOT NULL DEFAULT 'tag',
    color TEXT NOT NULL DEFAULT 'teal',
    position REAL NOT NULL DEFAULT 0,
    match_mode TEXT NOT NULL DEFAULT 'relative'
);
CREATE TABLE IF NOT EXISTS glossary_term_sections (
    uid TEXT PRIMARY KEY,
    term_uid TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    position REAL NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_glossary_term_sections_term ON glossary_term_sections(term_uid);
CREATE TABLE IF NOT EXISTS notebook_glossary_terms (
    notebook_uid TEXT NOT NULL,
    term_uid TEXT NOT NULL,
    position REAL NOT NULL DEFAULT 0,
    created_at TEXT,
    auto INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (notebook_uid, term_uid)
);
CREATE INDEX IF NOT EXISTS idx_notebook_glossary_terms_notebook ON notebook_glossary_terms(notebook_uid);
CREATE INDEX IF NOT EXISTS idx_notebook_glossary_terms_term ON notebook_glossary_terms(term_uid);
CREATE TABLE IF NOT EXISTS notebook_glossary_excluded_terms (
    notebook_uid TEXT NOT NULL,
    term_uid TEXT NOT NULL,
    created_at TEXT,
    PRIMARY KEY (notebook_uid, term_uid)
);
CREATE TABLE IF NOT EXISTS glossary_term_references (
    term_uid TEXT NOT NULL,
    ref_type TEXT NOT NULL,
    ref_uid TEXT NOT NULL,
    position REAL NOT NULL DEFAULT 0,
    created_at TEXT,
    page_start TEXT NOT NULL DEFAULT '',
    page_end TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (term_uid, ref_type, ref_uid)
);
CREATE INDEX IF NOT EXISTS idx_glossary_term_references_term ON glossary_term_references(term_uid);
CREATE TABLE IF NOT EXISTS glossary_section_refs (
    term_uid TEXT NOT NULL,
    section_key TEXT NOT NULL,
    citation_uid TEXT NOT NULL,
    page_start TEXT NOT NULL DEFAULT '',
    page_end TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (term_uid, section_key)
);
CREATE VIRTUAL TABLE IF NOT EXISTS entries_fts USING fts5(title, body, tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER IF NOT EXISTS entries_fts_insert AFTER INSERT ON glossary_terms BEGIN INSERT INTO entries_fts(rowid, title, body) VALUES (new.rowid, new.term, new.definition || ' ' || coalesce((SELECT group_concat(value, ' ') FROM json_each(new.aliases_json)), '')); END;
CREATE TRIGGER IF NOT EXISTS entries_fts_delete AFTER DELETE ON glossary_terms BEGIN DELETE FROM entries_fts WHERE rowid = old.rowid; END;
CREATE TRIGGER IF NOT EXISTS entries_fts_update AFTER UPDATE ON glossary_terms BEGIN DELETE FROM entries_fts WHERE rowid = old.rowid; INSERT INTO entries_fts(rowid, title, body) VALUES (new.rowid, new.term, new.definition || ' ' || coalesce((SELECT group_concat(value, ' ') FROM json_each(new.aliases_json)), '')); END;
"""


def _tables(conn: sqlite3.Connection) -> None:
    conn.executescript(TABLES_SQL)


def _entries(conn: sqlite3.Connection) -> None:
    conn.executescript(ENTRIES_SQL)


def fill_search(conn: sqlite3.Connection, schema: str) -> None:
    """The entries' search index, written again from the entries in `schema` once their rows arrived."""
    from ... import search_index

    _table, fts, title, body = search_index.SOURCES["entry"]
    conn.execute(f"DELETE FROM {schema}.{fts}")
    conn.execute(f"INSERT INTO {schema}.{fts}(rowid, title, body) SELECT rowid, {title.format(r='g')}, {body.format(r='g')} FROM {schema}.glossary_terms g")


DB = plugin_db.register(plugin_db.PluginDB("curodemic", "Curodemic", TABLES, (
    (1, "Curodemic's tables, as they were when they left Curo's database", _tables),
    (2, "The citation system's entries, the entries a note mentions and the sources it cites, with the entries' search index (MG-2)", _entries),
), rebuilt=("entries_fts",), after_copy=fill_search, joined=ENTRY_TABLES))
