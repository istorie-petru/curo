---
title: Curo roadmap
status: living (from 2026-12-27); everything still to do before and after Curo 6. Finished items leave this file and go into docs/decisions.md.
---

# Curo roadmap

Built from the rebuild plan (https://claude.ai/artifact/4DQPetbBwXK2nadTbc33h1), the open points of `docs/decisions.md`, the CU items
of Curodav's roadmap and the two audits (audit 1 = code and laws, audit 2 = workflow and design) of 2026-12-27 (first: https://claude.ai/artifact/CDjCYx5ZPE64nuLZpk3uVB, second:
https://claude.ai/artifact/SL5KydwFBBhFCwEgQjrdqe). IDs are never reused; higher in a list means sooner. Laws are in `docs/laws.md`.

## Server and the switch (SW)

- SW-1 Push the commits on István's PC to GitHub (89 on dev as of 2026-12-27). Waits on István.
- SW-2 Server install: `ssh-copy-id` from the PC, `curo-ctl install`, `curo-ctl import --from /srv/curodav --dry-run`, then the import. Waits on István.
- SW-3 Phone and desktop apps tried against the real server (CU-1 for Curo).
- SW-4 One full test run in the cloud (`./check.sh --full`): shared CSS changed on 2026-12-27.
- SW-5 Checklist of every Curodav feature marked kept, moved or dropped, for István to confirm.
- SW-6 Switch week: both run side by side, then Curodav read-only, then removed one release later after a full backup.
- SW-7 Find and write down gaps 1, 6, 7 and 8 of the "8 things before Curo 6" (2 to 5 are done: D26 to D29).

## Header and frame (FR)


- FR-1 Settings and its pages get the usual header (Back, Forward, search) and their page title; Plugins is more than a back chevron.
- FR-2 Explorer keeps two tools besides Add in its header (K10); its inspector's explanation of clicks goes (F7).

## Sign-in (AU)


- AU-1 Log in keeps the username after a wrong password and puts the focus on the password.
- AU-2 Set up's window has no paragraph (M4); what it says goes into the shelves or nowhere.

## Habits (HB)


- HB-1 An avoid habit's days read the same as its section: "No sugar" under "On track" shows three red days. A counted habit
  (Drink water, 0/8) is ticked on Home the way its page counts it, not with a single box.
- HB-2 The Habits tab adds no header tools the List tab lacks, so the search box keeps its width between tabs.

## Academic (AC)


- AC-1 No explanation under the timetable ("Odd weeks top left, even weeks bottom right") and no coloured words ("No absences left",
  "Overdue work") in the side list: status goes in a pill (F4, F7).

## Small items (SM)


- SM-1 The new-task window: Due is the date a new task starts with (Start stays empty), the Tags value lines up with the other rows,
  and the "Time" tab says what it makes (a time allocation).
- SM-2 Flipping a switch on Settings, Plugins logs a Content Security Policy error (an inline style without the nonce).
- SM-3 (check) A fresh install shows a notification badge of 1 before anything has happened: find what it is and whether it should.

## Code and speed (CQ)

- CQ-5 Files still over about 2,000 lines, each split when its own thread is done with it: style.css, pineart.js, pineart.css,
  plack.js, documents/designer.js, db/notebook.py (that one goes with MG-2).
- CQ-4 Compatibility code outside the importer, removed in this order (each step changes behaviour, so each waits for its moment):
  - after the import into Curo has run on the server (SW-2): old data read at run time, converted once by a migration instead:
    reading statuses (`media._LEGACY_STATUS`), banners' inline copies, contacts' comma `tags` field, books in the old files folder
    (`book_search`, `media_books.legacy_files`), pre-1.2 VTODOs (`ical_rows`), old activity rows (`api_activity._legacy`), Documents'
    old parts and looks (`designer.OLD_PARTS`, `clean_look`);
  - after the switch week (SW-6): migrations for Curodav's old shapes (`migrations*.py`, `tags_legacy.py`,
    `migrate_legacy_contact_phone_email`, the `legacy_*` tag tables), squashed into Curo's starting schema;
  - after the phones and Claude use Curo's names (MG-5): MCP's old tool names (`mcp_server.LEGACY_NAMES`), the "read" and "write"
    token scopes (`access_tokens._LEGACY`, only once every token is issued again), `CC_MODULES=university`;
  - with István's yes, since bookmarks stop working: old addresses that only redirect (`routers/projects.py`, Plack's old parts,
    the calendar's week and timetable, `/settings/university`, University's discipline pages, Explorer's old pages and file
    reader, Settings' libraries and music, `?classic=1`).
- CQ-6 Curodav names inside, changed only when the file is touched for another reason, and never these without a migration and a
  note: backup file names and restic's host (old backups and snapshots would no longer be found), OAuth client ids `cdv-client-*`
  (registered apps would sign in again). Safe when touched: `CURODAV_I18N`, `curodav-api.js`, log names (`curodav.*`), the
  `curodav-measure` cache.

## Migrations (MG)

- MG-1 The rebuild phases 1 to 7 of the plan: each plugin in its own folder with a manifest, the shape of `rewrite/`; the shell stops naming plugins.
- MG-2 The Notebook leaves Curo's database: Curonotes (quick notes, journal) and Curodemic (lecture notes, articles) split (phases 2 and 3, D26).
- MG-3 The 49 places that read another plugin's tables by SQL become API calls (`tests/core/table_reach.json` only shrinks).
- MG-4 The numbers beside `uid` in the API go (songs, videos), then field names that differ between calls get one name (SP-15).
- MG-5 The phone apps move from hand-written SDK calls to the generated client, one app at a time, sending uids (SP-17).
- MG-6 Books, music and films move by rename with a move list and hash check, Syncthing paused, dry run first (phase 7).
- MG-7 Collections in Explorer become real .md files in a place István picks.
- MG-8 Remove the gzip copies and the pictures' own copies once the differences-only backups have run and been rehearsed on the server (SV-15).

## Apps (AP)

- AP-1 Curoread on the phone stops showing films; Curofinn gets its phone app (CU-9).
- AP-2 Decide which name today's desktop "Curodemic" keeps, then build Curonotes and Curoread for Desktop (CU-5).
- AP-3 Academic and Teaching as one Academic inside Curodemic, once programmes and competențe have a home (CU-7).
- AP-4 Mini at level 3: habits created and edited (OR-7), a note in one tap (NB-14), offline queue with clashes (OR-6).
- AP-5 Desktop Curodemic at level 3: notes, Sources, book details, reading, highlights (DK-1 to DK-5).
- AP-6 Android basics: Romanian texts (AN-2), one loading and error wrapper (AN-7), token expiry and Keystore (AN-10, needs a go), developer registration before 2027 (AN-11).
- AP-7 Package signing key and the F-Droid, Arch and Debian repositories for Curo (CU-4, SV-18). Waits on István.
- AP-8 The site and wiki for Curo 6, after questions 4 to 6 of the site plan (CU-3). Waits on István.
