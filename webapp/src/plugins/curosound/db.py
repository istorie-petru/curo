"""Curosound's own database: `plugins/curosound/curosound.sqlite` beside Curo's, with its own migration series from 1 (plugin_db).

It holds Curosound's music: the tracks found in the music folder, plays, favourites, playlists, lyrics, the care log and the lookups.
Every connection Curo opens attaches it as the schema `curosound`, so the SQL in music*.py finds these tables without naming a schema,
and may still join them with Curo's own. Curo's database gave them up at the first start of this version (plugin_db.move_waiting); a
schema change from now on is a new migration here, never one of Curo's or a module's.
"""

from __future__ import annotations

import sqlite3

from ... import plugin_db

TABLES = ("music_tracks", "music_favourites", "music_plays", "music_playlists", "music_playlist_tracks", "music_moves", "music_changes", "music_album_lookups", "music_latin", "music_lyrics", "music_lyrics_state", "music_origins", "music_release_languages")

# The tables as they were when they left Curo's database.
TABLES_SQL = """
CREATE TABLE IF NOT EXISTS music_tracks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        path TEXT NOT NULL UNIQUE,
        size INTEGER NOT NULL DEFAULT 0,
        mtime INTEGER NOT NULL DEFAULT 0,
        title TEXT NOT NULL DEFAULT '',
        artist TEXT NOT NULL DEFAULT '',
        albumartist TEXT NOT NULL DEFAULT '',
        album TEXT NOT NULL DEFAULT '',
        tracknumber INTEGER NOT NULL DEFAULT 0,
        discnumber INTEGER NOT NULL DEFAULT 0,
        date TEXT NOT NULL DEFAULT '',
        genre TEXT NOT NULL DEFAULT '',
        duration REAL NOT NULL DEFAULT 0,
        mb_albumid TEXT NOT NULL DEFAULT '',
        has_cover INTEGER NOT NULL DEFAULT 0,
        added_at TEXT NOT NULL, artists TEXT NOT NULL DEFAULT '', releasecountry TEXT NOT NULL DEFAULT '', language TEXT NOT NULL DEFAULT '', guess_language TEXT NOT NULL DEFAULT '', auto_language TEXT NOT NULL DEFAULT '', filled_mtime INTEGER NOT NULL DEFAULT 0, uid TEXT NOT NULL DEFAULT '', loudness REAL, loudness_peak REAL, loudness_mtime INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS music_moves (old TEXT PRIMARY KEY, new TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS music_origins (
        artist TEXT PRIMARY KEY,
        country TEXT NOT NULL DEFAULT '',
        mbid TEXT NOT NULL DEFAULT '',
        state TEXT NOT NULL DEFAULT 'found',
        at TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS music_release_languages (release TEXT PRIMARY KEY, language TEXT NOT NULL DEFAULT '', at TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS music_latin (
        text TEXT NOT NULL,
        kind TEXT NOT NULL,
        latin TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (text, kind));
CREATE TABLE IF NOT EXISTS music_playlists (uid TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
        rules TEXT NOT NULL DEFAULT '', picture BLOB, picture_at TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
        deleted_at TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS music_playlist_tracks (playlist_uid TEXT NOT NULL, position INTEGER NOT NULL, path TEXT NOT NULL,
        title TEXT NOT NULL DEFAULT '', artist TEXT NOT NULL DEFAULT '', PRIMARY KEY (playlist_uid, position));
CREATE TABLE IF NOT EXISTS music_plays (uid TEXT PRIMARY KEY, path TEXT NOT NULL, at TEXT NOT NULL, day TEXT NOT NULL,
        seconds INTEGER NOT NULL DEFAULT 0, title TEXT NOT NULL DEFAULT '', artist TEXT NOT NULL DEFAULT '', album TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS music_favourites (path TEXT PRIMARY KEY, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS music_lyrics (path TEXT PRIMARY KEY, synced TEXT NOT NULL DEFAULT '', plain TEXT NOT NULL DEFAULT '',
        source TEXT NOT NULL DEFAULT '', at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS music_changes (id INTEGER PRIMARY KEY AUTOINCREMENT, batch TEXT NOT NULL, at TEXT NOT NULL,
        kind TEXT NOT NULL, summary TEXT NOT NULL, path TEXT NOT NULL, data TEXT NOT NULL, picture BLOB, undone_at TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS music_lyrics_state (path TEXT PRIMARY KEY, stamp TEXT NOT NULL, state TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS music_album_lookups (album TEXT PRIMARY KEY, state TEXT NOT NULL, at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_music_tracks_album ON music_tracks(albumartist, album);
CREATE UNIQUE INDEX IF NOT EXISTS idx_music_tracks_uid ON music_tracks(uid) WHERE uid != '';
CREATE INDEX IF NOT EXISTS idx_music_plays_day ON music_plays(day);
CREATE INDEX IF NOT EXISTS idx_music_changes_batch ON music_changes(batch);
CREATE TRIGGER IF NOT EXISTS music_tracks_uid AFTER INSERT ON music_tracks WHEN NEW.uid = '' BEGIN UPDATE music_tracks SET uid = lower(hex(randomblob(8))) WHERE id = NEW.id; END;
"""


def _tables(conn: sqlite3.Connection) -> None:
    conn.executescript(TABLES_SQL)


def _past_tops(conn: sqlite3.Connection) -> None:
    """Each month's and year's Top mix kept as it stood when the period ended (István 2026-12-27: to find and play them again
    later; they leave All Playlists once their time has passed). `tracks` is a JSON list of [path, title, artist]."""
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS music_past_tops (key TEXT PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL, since TEXT NOT NULL,
            until TEXT NOT NULL, tracks TEXT NOT NULL DEFAULT '[]', saved_at TEXT NOT NULL);
    """)


DB = plugin_db.register(plugin_db.PluginDB("curosound", "Curosound", TABLES, (
    (1, "Curosound's tables, as they were when they left Curo's database", _tables),
    (2, "Each month's and year's Top mix, kept when its time ends", _past_tops),
)))
