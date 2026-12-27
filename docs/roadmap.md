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

## Plugins and switches (PL)

- PL-0 Decide "Always on" against "every plugin can be off": Notes and Documents show Always on in Settings, Plugins but are tickable
  in Welcome (audit 1 and 2, D4). On the preview this comes from CC_MODULES forcing nine modules, which also means switching cannot
  be checked there; decide whether the preview keeps forcing them.

- PL-1 Switching Tasks off takes tasks away everywhere (audit 2, L1.1). Home's Overdue, Tasks due today and Coming up
  (`routers/dashboard/widgets.py`) ask `plugins.is_on("tasks")`; `header_views("tasks", …)` drops List and Board while Tasks is off
  (Habits keeps its own page and search label); Habits gets its own rail entry while Tasks is off, so it stays reachable. Test with
  Tasks off: Home has no task section, /habits links to no 404.
- PL-2 The 404 of a switched-off plugin's page says that the plugin is off and links to Settings, Plugins, instead of "does not exist,
  or it was deleted" (audit 2, L1.1, F7).
- PL-3 An option held on by the server's settings (`CC_MODULES`, `CURO_PLUGINS`) shows "Always on" like a plugin does:
  `plugins.rows()` gives every option `forced: False` (src/plugins.py:301), so its switch looks like it works and does nothing
  (audit 2; seen on a preview, where Academic stayed visible after its switch was turned off).

## Windows and views (WI)


- WI-1 First: the due time of a task is kept and shown (audit 2, M13, data loss). `_task_view_form.html:22` shows Due with `day` and
  edits it with `date_field(task.due_at[:10])`, so picking a date drops 19:00. Start and Due use `date_time_field` as events do, shown
  with `fmt_dt`. Test: editing the due date of a timed task keeps its time.
- WI-2 One object opens one way (audit 2, M1, K2, L4.4). `/tasks/<id>` and `/events/<id>` open their list or Home with the window on
  top (`?open=`), as Welcome does; the bare page with a cover band and no header goes. On a phone the sheet keeps the desktop panel's
  head (no coloured cover). This also ends the event page writing All day as "No" instead of its switch.
- WI-3 In the panel, rows that always have a value (Status) stay in sight instead of waiting under "Add a detail" (audit 2, M13).

## Home, Welcome and spaces (HO)


- HO-1 Welcome uses the rows and switches of Settings, Plugins instead of checkbox tiles (M5); Plan your day, Write a note and
  Connect your phone leave the body (into ⋯, or dropped; M13); no how-to line (F7); its title differs from Set up's "Welcome to Curo". Needs István's yes.
- HO-2 An empty Home is one quiet empty state with no buttons and no instructions (K8, F7); the header's + adds everything. Needs István's yes.
- HO-3 Space pages (Hobbies, …) lose "Add a task" and "Write a note" under their list; on a space page the rail no longer marks Home,
  and "Home" stops meaning both the page and the first space tab (one of the two gets another name). Dropping the two buttons needs István's yes.
- HO-4 Home's "Then" never names the event that is "Now" (an event starting this minute counted as both).
- HO-5 "Tasks due today" shows no done tasks of earlier days, or its heading says they were done today.

## Dates and lists (DL)


- DL-1 One way to write a date on every list: Home's pills ("Today 17:00", "Tomorrow"); no "Tmw"; overdue as a red pill, never red
  text (F4, F5). One spelling, "In progress", in the list, the board and Home. Needs István's yes.
- DL-2 One list look (K14): no lines between rows in Notebook and Habits; on hover a task's select box takes the status circle's place
  instead of sitting beside it; the picked row on Home is the rounded row tint, not a band over the title.
- DL-3 Phone lists use the width they have: titles end in dots only where the row is full (Tasks, Notebook); a task's tag pills wrap
  without running under the chevron.

## Calendar (CA)


- CA-1 Under 600px the calendar opens on Plan (or a list of days) instead of 4 weeks, which shows two letters per event on a phone;
  a choice of 4 weeks made by hand is remembered (L4.7). Needs István's yes.

## Notebook and journal (NB)


- NB-1 Journal is always listed in Notebook's side list (today it appears only once you are on `?view=journal`); an empty journal says
  "No entries yet"; its "This week" leaves the body (M13).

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
