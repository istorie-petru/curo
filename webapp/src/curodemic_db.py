"""Curodemic's own database: `plugins/curodemic/curodemic.sqlite` beside Curo's, with its own migration series from 1 (plugin_db).

It holds Curodemic's Academic (periods, courses' sheets, timetable, units, evaluations, attendance, grades, lessons), its sources, the
highlights in books and the notes made from them. Every connection Curo opens attaches it as the schema `curodemic`, so the SQL in
university*.py, academic*.py, sources.py, book_annotations.py, book_highlight_notes.py finds these tables without naming a schema, and
may still join them with Curo's own. Curo's database gave them up at the first start of this version (plugin_db.move_waiting); a schema
change from now on is a new migration here, never one of Curo's or a module's.
"""

from __future__ import annotations

import sqlite3

from . import plugin_db

TABLES = ("university_semesters", "university_sheet", "university_slots", "university_milestones", "university_topics",
          "university_topic_classes", "university_readings", "university_lessons", "university_attendance", "university_grades",
          "sources", "book_annotations", "book_highlight_notes", "book_highlight_blocks", "book_highlight_optout")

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


def _tables(conn: sqlite3.Connection) -> None:
    conn.executescript(TABLES_SQL)


DB = plugin_db.register(plugin_db.PluginDB("curodemic", "Curodemic", TABLES, (
    (1, "Curodemic's tables, as they were when they left Curo's database", _tables),
)))
