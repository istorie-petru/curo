---
title: Curo roadmap
status: living (from 2026-12-27); everything still to do before and after Curo 6. Finished items leave this file and go into docs/decisions.md.
---

# Curo roadmap

Built from the rebuild plan (https://claude.ai/artifact/4DQPetbBwXK2nadTbc33h1), the open points of `docs/decisions.md`, the CU items
of Curodav's roadmap and the two audits of 2026-12-27 (first: https://claude.ai/artifact/CDjCYx5ZPE64nuLZpk3uVB, second:
https://claude.ai/artifact/SL5KydwFBBhFCwEgQjrdqe). IDs are never reused; higher in a list means sooner. Laws are in `docs/laws.md`.

## Server and the switch (SW)

- SW-1 Push the commits on István's PC to GitHub (89 on dev as of 2026-12-27). Waits on István.
- SW-2 Server install: `ssh-copy-id` from the PC, `curo-ctl install`, `curo-ctl import --from /srv/curodav --dry-run`, then the import. Waits on István.
- SW-3 Phone and desktop apps tried against the real server (CU-1 for Curo).
- SW-4 One full test run in the cloud (`./check.sh --full`): shared CSS changed on 2026-12-27.
- SW-5 Checklist of every Curodav feature marked kept, moved or dropped, for István to confirm.
- SW-6 Switch week: both run side by side, then Curodav read-only, then removed one release later after a full backup.
- SW-7 Find and write down gaps 1, 6, 7 and 8 of the "8 things before Curo 6" (2 to 5 are done: D26 to D29).

## Plugins really off (PL)

- PL-1 A plugin that is off leaves everywhere: Academic off still serves /university and keeps its rail icon; Tasks off still shows tasks on Home and leaves List and Board tabs (404) in Habits; Habits has no way in of its own (audit 2).
- PL-2 "Always on" vs "every plugin can be off": Notes and Documents show Always on in Settings but are tickable in Welcome. Decide, then make the two screens agree (audit 1 and 2, D4).
- PL-3 An off plugin's page says it is off, with a link to Settings, Plugins, not "does not exist, or it was deleted" (audit 2).
- PL-4 The preview forces nine modules on (CC_MODULES), so switching plugins cannot be checked there (audit 1).

## Windows and workflow (UX)

- UX-1 One task, one window: a direct link gives a bare page with a cover band and no header, Home gives a side panel, a phone a sheet with a blue cover. Same for events, whose page writes All day as "No" (audit 2).
- UX-2 A task's due time shows in its own window ("Today" there, "Today 19:00" on Home); Status and Tags not hidden under Add a detail (audit 2).
- UX-3 Welcome: switches as in Settings, no buttons or how-to line in the body, a title different from Set up's (audit 2).
- UX-4 Empty Home and space pages: at most one action, no instructions; the header's + does the rest (audit 2).
- UX-5 One way to write a date: pills everywhere, no "Tmw", no red text, "In progress" in one spelling (audit 2).
- UX-6 Calendar on a phone opens on Plan or a list of days; four weeks stays a choice (audit 2).
- UX-7 The journal has a way in: in Notebook's list, or the Notes plugin's own rail entry; its empty state without a body button (audit 2).
- UX-8 One header everywhere: Settings with a title and search, Explorer at most two tools besides Add, the rail lit on the space you are in, "Home" not both page and first space (audit 2).
- UX-9 A wrong password keeps the username and focuses the password (audit 2).
- UX-10 No explaining lines or coloured words: Explorer's inspector hint, Academic's odd and even weeks line and orange words, Set up's paragraph (audit 2).
- UX-11 Home: "Then" never names the event that is "Now"; done tasks from past days not under "Tasks due today", or the heading says why (audit 1 and 2).
- UX-12 Phone lists use the whole width before cutting titles; the task page's tag pill stays clear of the chevron (audit 2).
- UX-13 New task: Due filled rather than Start, Tags row aligned, the Time tab named so it reads as a time allocation (audit 2).
- UX-14 Habits agree with themselves: "On track" with red days, a single box on Home against 0/8 on Habits, header tools that change between tabs (audit 2).
- UX-15 One list look (K14): no lines in Notebook and Habits, one control on a task row's hover, Home's picked row a rounded tint (audit 2).
- UX-16 No Content Security Policy error when a plugin switch flips; no notification badge on a fresh install (audit 2).

## Code and speed (CQ)

- CQ-1 Trace CU-8 once more after the lock fix (2c26d24): full runs without "database is locked", and the two book-reader tests that fail under parallel load.
- CQ-2 The speed check measures every GET: 67 routes are skipped for lack of test data to name in their address (audit 1).
- CQ-3 126 source files name Curodav's local canon as their document; point them to Curo's decisions or laws (audit 1).
- CQ-4 Compatibility code for old layouts and formats outside the importer: 111 places, such as the file tree's 21 old folders, the old citations addresses, Explorer's old pages (audit 1).
- CQ-5 Seven files over about 2,000 lines: style.css, pineart.js, pineart.css, plack.js, texign/designer.py, documents/designer.js, db/notebook.py (audit 1).
- CQ-6 Curodav names inside, when touched: backup file names, the second disk's marker, restic's host, CURODAV_I18N, curodav-api.js, the cdv_ prefix (audit 1, L5.3).
- CQ-7 CONTRIBUTING.md written for Curo: no Curodav wiki pages or release story (audit 1).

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
