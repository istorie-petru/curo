"""Curonotes' own database: `plugins/curonotes/curonotes.sqlite` beside Curo's, with its own migration series from 1 (plugin_db).

It holds every note (MG-2, István 2026-12-28: Curonotes holds every note; a lecture note opens in Curodemic's full editor, a quick
note in Curonotes' window, both from this one index): the notes and their properties, the fields a note can have, links between
notes, pictures, the references a note's Markdown makes, the note files' index, versions, folder pages and the search index. Every
connection Curo opens attaches it as the schema `curonotes`, so the SQL of the notes' own files finds these tables without naming a
schema. Curo's database gives them up once, at the end of the first start of this version (plugin_db.move_waiting). Curodemic and
Documents need Curonotes; the rest of Curo reads notes through notes_interface.py.
"""

from __future__ import annotations

import sqlite3

from ... import plugin_db

# In the order rows move (a field before its options, a note before what hangs on it). The search index is filled again.
TABLES = ("notebook_settings", "notebook_field_config", "notebook_field_options", "notebook_documents", "notebook_properties",
          "notebook_links", "notebook_images", "notebook_image_refs", "note_refs", "note_files", "note_template_files", "note_versions",
          "notebook_folder_readmes", "notebook_json_archive")
REBUILT = ("notes_fts", "notes_fts_pending")

# The tables as a new database makes them, with the search index and its triggers.
NOTES_SQL = """
CREATE TABLE IF NOT EXISTS notebook_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    sidebar_layout TEXT NOT NULL DEFAULT 'stacked'
);
CREATE TABLE IF NOT EXISTS notebook_field_config (
    uid TEXT PRIMARY KEY,
    key TEXT NOT NULL DEFAULT '',
    label TEXT NOT NULL DEFAULT '',
    type TEXT NOT NULL DEFAULT 'text',
    default_value TEXT,
    position REAL NOT NULL DEFAULT 0,
    builtin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS notebook_field_options (
    uid TEXT PRIMARY KEY,
    field_uid TEXT NOT NULL,
    value TEXT NOT NULL DEFAULT '',
    color TEXT,
    icon TEXT,
    position REAL NOT NULL DEFAULT 0,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS notebook_documents (
    uid TEXT PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    document_type TEXT NOT NULL DEFAULT 'full',
    note_type TEXT NOT NULL DEFAULT '',
    is_template INTEGER NOT NULL DEFAULT 0,
    created_at TEXT,
    updated_at TEXT,
    journal_week TEXT NOT NULL DEFAULT '',
    pinned INTEGER NOT NULL DEFAULT 0
, content_md TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS notebook_properties (
    uid TEXT PRIMARY KEY,
    notebook_uid TEXT NOT NULL,
    key TEXT NOT NULL DEFAULT '',
    value TEXT NOT NULL DEFAULT '',
    position REAL NOT NULL DEFAULT 0,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS notebook_links (
    source_uid TEXT NOT NULL,
    target_uid TEXT NOT NULL,
    created_at TEXT,
    PRIMARY KEY (source_uid, target_uid)
);
CREATE TABLE IF NOT EXISTS notebook_images (
    id TEXT PRIMARY KEY,
    mime TEXT NOT NULL,
    data BLOB NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notebook_image_refs (
    doc_uid TEXT NOT NULL,
    image_id TEXT NOT NULL,
    PRIMARY KEY (doc_uid, image_id)
);
CREATE TABLE IF NOT EXISTS note_refs (
    note_uid TEXT NOT NULL,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    target TEXT NOT NULL,
    PRIMARY KEY (note_uid, kind, name)
);
CREATE TABLE IF NOT EXISTS note_files (uid TEXT PRIMARY KEY, path TEXT NOT NULL, inode INTEGER NOT NULL DEFAULT 0, file_digest TEXT NOT NULL DEFAULT '', doc_digest TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS note_versions (
    uid TEXT PRIMARY KEY,
    note_uid TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    content_md TEXT NOT NULL DEFAULT '',
    refs TEXT NOT NULL DEFAULT '[]',
    revision TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    token_uid TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notebook_folder_readmes (label_name TEXT PRIMARY KEY, body TEXT NOT NULL DEFAULT '', updated_at TEXT);
CREATE TABLE IF NOT EXISTS notebook_json_archive (uid TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT '', content_json TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', archived_at TEXT NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(uid UNINDEXED, title, body, tokenize='unicode61 remove_diacritics 2');
CREATE TABLE IF NOT EXISTS notes_fts_pending (uid TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS note_template_files (uid TEXT PRIMARY KEY, path TEXT NOT NULL, file_digest TEXT NOT NULL, doc_digest TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_notebook_field_options_field ON notebook_field_options(field_uid);
CREATE INDEX IF NOT EXISTS idx_notebook_properties_notebook ON notebook_properties(notebook_uid);
CREATE INDEX IF NOT EXISTS idx_notebook_links_source ON notebook_links(source_uid);
CREATE INDEX IF NOT EXISTS idx_notebook_links_target ON notebook_links(target_uid);
CREATE INDEX IF NOT EXISTS idx_notebook_image_refs_image ON notebook_image_refs(image_id);
CREATE INDEX IF NOT EXISTS idx_note_refs_target ON note_refs(kind, target);
CREATE INDEX IF NOT EXISTS idx_note_versions_note ON note_versions(note_uid, created_at);
CREATE TRIGGER IF NOT EXISTS notes_fts_insert AFTER INSERT ON notebook_documents BEGIN INSERT INTO notes_fts_pending(uid) SELECT new.uid WHERE NOT EXISTS (SELECT 1 FROM notes_fts_pending WHERE uid = new.uid); END;
CREATE TRIGGER IF NOT EXISTS notes_fts_delete AFTER DELETE ON notebook_documents BEGIN DELETE FROM notes_fts WHERE uid = old.uid; DELETE FROM notes_fts_pending WHERE uid = old.uid; END;
CREATE TRIGGER IF NOT EXISTS notes_fts_update AFTER UPDATE OF title, content_md ON notebook_documents BEGIN INSERT INTO notes_fts_pending(uid) SELECT new.uid WHERE NOT EXISTS (SELECT 1 FROM notes_fts_pending WHERE uid = new.uid); END;
"""


def _notes(conn: sqlite3.Connection) -> None:
    conn.executescript(NOTES_SQL)


def fill_search(conn: sqlite3.Connection, schema: str) -> None:
    """Every note waits to be indexed again; the indexer reads their Markdown in the background."""
    conn.execute(f"DELETE FROM {schema}.notes_fts")
    conn.execute(f"INSERT OR IGNORE INTO {schema}.notes_fts_pending(uid) SELECT uid FROM {schema}.notebook_documents")


DB = plugin_db.register(plugin_db.PluginDB("curonotes", "Curonotes", TABLES, (
    (1, "Every note, as it was when it left Curo's database, with its search index (MG-2)", _notes),
), rebuilt=REBUILT, after_copy=fill_search))
