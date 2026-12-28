---
title: Curodav's features in Curo
status: checklist (2026-12-28, SW-5); every feature of Curodav 5.9.0, marked kept, moved or dropped, with the decision behind it
---

# Curodav's features in Curo

Every part Curodav 5.9.0 had, and where it is in Curo 6. **Kept** = same place, same behaviour. **Moved** = it lives in a plugin
or under another name now. **Dropped** = gone on purpose; the decision says why. Decisions are in `docs/decisions.md`.

## The secretary

| Curodav | Curo | Where now |
| --- | --- | --- |
| Home (Secretariat), Today, the moment line | Kept | Curo's Home; spaces are Home's views (D25) |
| Tasks: list, board, subtasks, work sessions, recurring | Moved | Curodav plugin, option Tasks (D4) |
| Calendar: 4 weeks, week, plan, recurring events, past events | Moved | Curodav plugin, option Calendar; Academic's right panel (D32) |
| Time allocations (Work, Leisure, Sleep, Transport) | Moved | Calendar |
| Habits (counted, avoid, pauses, archive) | Moved | Curodav plugin, option Habits |
| Contacts and organisations | Moved | Curodav plugin, option Contacts |
| Reminders, notifications, the bell, phone push | Kept | Shell (push needs Curo's own address, D11) |
| Spaces and tags | Kept | Shell |
| Search | Kept | Shell, kinds follow the plugins (D2) |
| Projects pages | Moved | Spaces; old addresses redirect |
| Timeline | Kept | Curodav plugin |
| Quick capture | Kept | Header's + follows the plugins (D18) |

## Files

| Curodav | Curo | Where now |
| --- | --- | --- |
| Explorer: file tree, volumes, Bin, viewers, .csv and .bib editors | Moved | Curodav plugin, option Explorer |
| Collections in Explorer (Music, Books, Notes...) | Kept | Become real Markdown files in MG-7 |
| Syncthing for the library, music and folders | Moved | Only two-way volumes of plain files; media goes one way by rsync (D33) |
| Incoming folder | Kept | Explorer |
| Pictures and Photos folders filled by Pineart and Captures | Moved | Plain folders in Explorer (D7); Pineart keeps its own pictures (D30) |

## Notes and study

| Curodav | Curo | Where now |
| --- | --- | --- |
| Notebook: Markdown notes as files, the full editor | Moved | Curodemic, option Notebook, for lecture notes and articles; quick notes in Curonotes (data split in MG-2) |
| Journal and templates | Moved | Curonotes |
| Wikilinks, callouts, timelines in notes | Moved | Curodemic's notes (Curonotes has none, by design) |
| Sources, entries, citations, endnotes, glossary | Moved | Curodemic, option Citation system |
| Highlights (readers) | Moved | Curodemic; a highlight makes its book's source (D28) |
| University (courses, timetable, exams, absences, grades) | Moved | Curodemic, option Academic (`/academic`) |
| Teaching (syllabus, lesson plans, question bank) | Moved | Academic inside Curodemic; full merge in AP-3 |
| Documents (Texign: worksheets, exams, PDFs) | Moved | Documents plugin |
| Forgesmith, mdpdf | Moved | Inside Documents and Curosound, as in Curodav |
| Atlas (map making) | Dropped | Moved to Cphy, outside Curo (D13) |

## Media

| Curodav | Curo | Where now |
| --- | --- | --- |
| Plack: tracking books, comics, films, series | Moved | Curotrack (D9, D20, D21) |
| Library (Calibre books) | Moved | Curotrack and Curoread; `--library=copy\|share\|skip` on import (D12) |
| Book reader, OCR, read aloud (Piper), OPDS | Moved | Curoread |
| Manga and comics | Moved | Curoread |
| Video player, films, series, anime | Moved | Curofinn |
| Games | Moved | Only tracked, in Curotrack; Steam gives their details (D35) |
| Sound: player, lyrics, covers, Library care, Guess the song, loudness | Moved | Curosound |
| Feeds and saved links | Moved | Curocast, which also plays podcasts (D8, D27) |
| Pineart | Moved | Pineart plugin again, under `/pineart` (D30, D31) |
| Captures (photos, multi-user) | Dropped | D7; kept as its own app outside Curo |
| Per-app addresses (subdomains) | Dropped | Web apps live under Curo's one address (D31) |

## Money and safety

| Curodav | Curo | Where now |
| --- | --- | --- |
| Finance | Moved | Purse plugin |
| Accounts vault (passwords) | Dropped | D7 |
| Two-step sign-in, sessions, OAuth for apps | Kept | Shell |
| Backups, restore, restic differences-only backups | Kept | Shell; Curo makes its own, Curodav's stay behind (D11) |
| Logs, data health, storage | Kept | Settings, Data |

## Platform

| Curodav | Curo | Where now |
| --- | --- | --- |
| Typed API (`/api/v1`, OpenAPI, generated clients) | Kept | Shell; the browser's client is `static/api/curo-api.js` |
| MCP server for AI | Kept | Shell, named curo; tools follow the plugins' data (D2) |
| Themes (Fidelity, Nord, Gruvbox, Black, White), English and Romanian | Kept | Shell |
| Settings: General, Core, Modules, Apps, Connections, Data | Moved | Settings in the table look, Plugins page in labelled groups (D23) |
| `curodav-ctl`, `curodav-update` | Moved | `curo-ctl`, `curo-update` (D13) |
| Radicale | Dropped | Gone before Curo started (D13) |
| Phone apps (Mini, Plack, Sound, Pineart, Purse, Feeds, Captures) | Moved | Mini, Read, Movie, Sound, Curocast, Money, Art (D15); Captures dropped |
| GNOME apps | Moved | Secretary, Notes, Library, Music (D16) |
