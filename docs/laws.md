---
title: Curo's laws
status: v2 (2027-01-01): Q1-Q8 principles and the grades added; v1 (2026-12-27) checked against dev b06b9f6
---

# Curo's laws

What every change to Curo must keep. `docs/decisions.md` says what Curo is and why it changed from Curodav; this file says how it
is built and what must never happen again. A report cites a law by its number, such as L3.2, and a recurring bug by its R number.

How it fits with the older rules:

- Curodav's rule documents (copied to `docs/rules/`, prefixes P, F, K, M, B, T, W, G, A, N) and its canon (`docs/canon.md`) still apply to Curo's
  `webapp/`, because Curo is Curodav's code (D1). Where this file speaks, it wins. Where a rule names a Curodav place (port 8000,
  `~/.curodav`, `curodav-ctl`), read Curo's (L8).
- `CLAUDE.md`'s plugin contract describes the target. The running code is `webapp/`, whose plugins each have a folder
  `webapp/src/plugins/<key>/` (MG-1, D44) and reach the rest of the contract plugin by plugin (L1.6). Until then, where the two disagree, L1 says which holds today.
- Each law says what guards it: a core test, a script, or review only. A law guarded by review only is the first place an audit looks.

## L1 The shell and its plugins

1. A plugin decides what is visible and what answers (D2, D55). A plugin that is off answers 404 on its pages and on its part of
   the API (`API_PARTS`, `plugin_off`), lists no MCP tools and refuses them, and leaves the sidebar, the search and Settings. It keeps
   its data and its database file attached; on again, everything answers as before. The shell's own API always answers.
   Guard: `tests/test_curo_plugins.py`.
2. Every plugin can be off, the secretary too; with all off, Curo is an empty Home with the way to Settings, Plugins (D4).
   Guard: `tests/test_curo_plugins.py`.
3. A plugin brings what it needs and takes its users along, and the refusal or the cascade names them (D5). Guard: `tests/test_curo_plugins.py`.
4. Plugins, their pages and options are listed once, in `webapp/src/plugins/__init__.py`. No page, template or script keeps its own list of
   what a plugin shows. Code asks `plugins.page_visible(path)` or `modules.is_enabled(...)`, never compares plugin names itself. Guard: `tests/core/test_plugin_names_rule.py` (the comparisons left from before are in
   `tests/core/plugin_names_known.txt`, which may only shrink).
5. A new route belongs to one plugin's `PAGES`, or to the shell. Guard: `tests/test_route_owners.py` (a route in a plugin's folder is in
   its `PAGES`, `API_PARTS` or `SETTINGS`; those left from before are in `tests/route_owners_known.txt`, which may only shrink).
6. The target (`CLAUDE.md`): a plugin lives in `webapp/src/plugins/<key>/` (true since MG-1), imports no other plugin except the
   `interface` of what it needs, and the shell never names one. New plugin code is written toward it: one plugin's code in files
   named for it, reaching other plugins through the API or the hub contract (L3.8), not through their tables.

## L2 Databases, transactions and moving data

1. One database per plugin (D26): `plugins/<key>/<key>.sqlite`, its own migration series from 1, attached under its key on every
   connection. A moved plugin's schema change is a migration in its own series, never one of Curo's (a CREATE without a schema
   lands in Curo's database). Guard: `tests/test_plugin_db.py`.
2. "Does this table exist" asks `pragma_table_list`, which sees every attached file, never `sqlite_master`. Code that makes a table at
   run time asks `plugin_db.owned` first. A step that copies Curo's database to put it back copies the plugin files too
   (`plugin_db.copy_attached`). Guard: `tests/core/test_table_exists_rule.py` (the first sentence; the rest is review).
3. A transaction never spans two database files and calls that atomic; a move between files is two transactions, each checked
   (rows and content), with a copy of both files first (D26).
4. Write transactions are short (R1). A background job or a long loop commits in batches of at most a few hundred rows or about a
   second of work, never holding the write lock while it reads files, calls the network, converts a book or waits on a thread.
   Every connection sets `busy_timeout` (5 s in `db/core.py` and `plugin_db.py`); a job that can meet a lock retries its batch, and
   a write that still fails is logged with the job's name, never swallowed. Writes open `BEGIN IMMEDIATE` (`isolation_level` in
   `db/core.py`): a deferred transaction that writes a plugin's file and then Curo's own is refused at once, with no busy wait,
   when another connection wrote there in between. Guard: `tests/test_short_write_locks.py`.
5. Every table and every source file has an owner in `src/table_owners.py`; code reads another owner's tables only through the API or
   the hub contract. `tests/core/table_reach.json` lists today's joints and may only shrink. Guard: `tests/core/test_table_owners.py`,
   `tests/core/test_table_reach.py`.
6. Migrations are numbered, run once, can run twice, and take a backup first. A migration never imports today's code to reshape old
   data: it carries its own copy of what it needs, so a very old database still upgrades (R7). Whether the database existed is
   decided per run, never once per process (R7).
7. Every importer is safe to run twice, matches on the old uid, and never writes to the old database (it opens it read-only).
   Guard: `tests/test_curodav_import.py`.
8. Moving or renaming files under a synced folder runs inside `syncthing_hold.hold(...)` (B2.13). Guard: `tests/test_syncthing_hold.py` (the hold itself; that every move
   uses it is review).

## L3 The typed API

`/api/v1` and MCP are one service layer. Curodav's A rules hold; these are the Curo forms of them and the rules added since.

1. One contract. Every route names its answer model (`src/api_models/`) and a short `operation_id`; what a call sends is
   `takes(Model)` (bodies in `src/api_models/bodies*.py`). The models describe, the handler gets the JSON as it came. Guard:
   `tests/test_api_contract.py`.
2. After a change to a route or a model, run `uv run python scripts/build_api_clients.py` from `webapp/` and commit
   `api/openapi.json`, `src/static/api/curo-api.js` (with its `.types.js`) and, when `android/` is beside it, the phone client in the
   same commit. A phone client that was edited by hand or left behind is a bug (R9). Guard: `tests/test_api_contract.py` (the phone
   client only when the Android tree is present).
3. The API only grows: no field renamed or removed, no newly required body field, without a reason listed in `api/kept.json`
   (`scripts/api_kept.py`). A new ability is announced in `/api/v1/server` `features`; clients ask for a feature, never a version.
4. The API of a plugin that is off answers 404 with `error: plugin_off` (L1.1). What a phone or a desktop app needs to know about
   plugins it reads from `/api/v1/server`, by plugin key; a client never guesses a plugin from an older module name, and it keeps what
   it holds and what it has not sent yet when it meets `plugin_off`.
5. Errors: 422 with `error` and `message` for a body that cannot be used, 409 `conflict` with `detail.current` for a change made from
   an older copy (`If-Match` or `expected_updated`), never a 500 for bad input. Every refusal, failure and contract mismatch goes to
   Settings, Logs through `api_log`, and what a page meets itself goes to `POST /api/v1/problems`. Never a token, a password or a value.
   Guard: `tests/test_api_errors.py` (every call that takes a body, with one it cannot read), `tests/test_api_contract.py`.
6. Lists page by cursor; long kept lists take `since=` and answer `cursor`, `partial`, `removed`. Bulk writes answer counts.
7. Tokens are hashed, scoped and revocable; each phone app has its own scopes, and a new route names its scope and is tested with a
   token that lacks it. `/api/v1` refuses the session cookie: a web page uses its own short token, media use the `curo_media_<app>`
   cookie. No call deletes a whole item; Teaching is read-only.
8. A plugin with its own worker reaches Curo only through `/api/v1` and the hub contract (app links, the changes feed, the bell), with
   its own app token (A7).
9. Every `/api/v1` route has its line in `measure/budget.json` (L6).
10. The contract is private: FastAPI's `/docs`, `/redoc` and `/openapi.json` stay off; Settings, Connections, API reference shows it.

## L4 The Web Components kit

Curodav's K and M rules hold; these are the parts that were broken before and must be watched.

1. Every shared part of the interface is a `cd-*` element or a `cd` service from `webapp/src/static/ui/kit/`: light DOM, plain JS, no
   framework, no Shadow DOM, no build chain. Run `uv run python scripts/build_static_bundle.py` after a change there. A page never
   builds its own window, menu, placement, right click, toast, empty state, date field or table look. Guard:
   `tests/core/test_component_kit.py`, `test_table_look.py`, `test_floating_ui_rules.py`, `test_context_menus.py`.
2. Do not copy a part to change it: give the element an option or the page a class (K1).
3. Every floating thing opens through `cd.popover` on the one layer `--z-floating`, above every window; never a z-index of its own.
   Only one floating thing is open at a time (R5). Guard: `tests/core/test_floating_ui_rules.py`.
4. Every window is `<cd-window>` of one of the seven kinds; the kind gives its width and footer. Back, Escape and the chevron go to
   the window before. Nothing starts, uploads or is created before its button is pressed.
5. A row looks the same before and after a click; an input is typed or picked, never both; a clicked row shows one input (R6).
   Guard: `scripts/measure_windows.js` with `ROWS=1` on a preview, by hand.
6. No bold anywhere; weight 500 only for a window title and the filled button. Labels stay within 16 characters in both languages.
   Texts in the kit go through `tr()` with their Romanian. Guard: `tests/core/test_i18n.py`, `test_modal_label_rules.py`.
7. A change to the kit, `style.css`, `base.html` or a macro file is looked at, not only tested (R6): the windows and menus it touches
   opened at 390, 900 and 1280 wide, light and dark, English and Romanian, with screenshots in the report.

## L5 Names

1. Curo never reads Curodav's names, folders or cookies (D3): `CURO_X` settings, `~/.curo` and `/srv/curo`, `curo.sqlite`, its own
   cookie and its own `curo-ctl`. Data comes over only through `curo-ctl import`. Guard: `tests/test_curo_names.py`.
2. One name everywhere: Curo and the plugin names of the README in every message, setting, phone app and document. The phone apps'
   link scheme is `curo://`, written the same in the server and in every manifest (R10). Guard: `tests/core/test_one_name.py`.
3. Internal names left from Curodav may stay only where another side reads them, and a new name is never a Curodav one; nothing a
   person sees says Curodav except the secretary plugin's own name. Since Curo 7 (CQ-6) backups are `curo-<when>-<kind>.sqlite.gz`,
   the second disk's marker is `.curo-backup-disk` and downloads and temporary folders are called curo-; the old backup names and
   marker are still read. Guard: `tests/core/test_one_name.py` (the interface's texts). What stays, and why: the `cdv_` token prefix (the phone apps' pairing checks it), the restic host
   `curodav` (snapshots are grouped and listed by host), the `x-curodav-*` headers, the `curodav-media` format and the Syncthing
   folder ids (the desktop and phone apps and older exports use them), `.curodav-books` and `curodav-contents.json` (they sit in the
   person's own folders), and the phone apps' token names (they mark which app a token is for).

## L6 Speed

1. Every API route and page is held to `measure/budget.json` by `./measure.sh --check`, which `check.sh` runs after server changes:
   not one query more, not much slower (1.3 times and 25 ms). A change that rightly costs more writes the budget again in the same
   commit and says why. Guard: `measure.sh --check`.
2. No per-row query in a list (R8). A background loop never sets the schema up again on each pass (R8).
3. Long pages load in parts of 200 rows. The first load of a page stays within what the kit and its own app need (FR-13).

## L7 Tests

1. `./check.sh` before every commit, naming your own files in a shared tree; the full suite runs in the cloud, never on István's PC
   while other threads work.
2. A test that fails at random is a bug, reported the day it is seen and fixed or deleted, never retried or skipped (R3).
3. Tests run side by side: a test never depends on another's files, ports, global state or background thread. An app started in a
   test starts no watcher, scheduler or worker it does not stop (R4). Guard: `tests/core/test_side_by_side.py` (fixed ports and
   files; the rest is the parallel run itself).
4. No test reads the real clock or timezone: "today" is injected. No test asserts on source text.
5. A bug fix ships with a test that fails without it, named after the behaviour.
6. A test that names a kind, plugin or route checks that it exists (R11). Guard: `tests/core/test_tests_name_real_things.py` (the
   plugins and modules tests switch or force).

## L8 Working on István's PC

1. Never log István out: never restart, stop or replace his server or browser session, never reset secrets, sessions or the login
   (R2). His Curo is port 8300 with `~/.curo`, his Curodav port 8000 with `~/.curodav`: neither is used for checks.
2. Checks run on a throwaway copy: `./run.sh preview` (first free port from 8310). Stop what you start, by its process id.
3. The PC has no swap: one heavy job at a time, only with no game running and 8 GB free, under a memory cap; no builds in `/tmp`
   (R12).
4. Never leave test data or odd names in a database István uses; demo items made for screenshots are deleted and the report says so.
5. Only what was asked is changed. A look or behaviour nobody asked for is not slipped in with other work (R13).
6. Screenshots reach István inside Claude (a private artifact gallery), never only as a folder path.
7. Other threads share the tree: touch only your files and commit with `git commit -m "..." -- <paths>`.

## Q Principles

What Curo promises a person, each held by a test that fails CI when it breaks and a number it is measured against. The L laws say
how Curo is built; the Q principles say how it must feel. Made 2027-01-01 from the audit before Curo 7 (issues QA-1 to QA-14).

1. Speed. On a library of 5,000 items of each kind, every page and `/api/v1` call answers in 150 ms of server time or less, every page
   is ready (DOMContentLoaded) in 300 ms on a desktop and 600 ms at phone speed (4x slower processor), and the first page after a
   start is no slower than the rest. Nothing is read, packed or sent that the page does not show. Guard: QA-2.
2. Never lose data. An emptied or unmounted folder, a restore, an import run twice, an update or a migration never drops what a
   person entered. When more than half of a folder's files vanish at once, the index keeps them and the bell says so. Backups
   hold the person's files as well as the databases. Guard: QA-3.
3. Quiet when idle. With nobody using it the server walks no folder, calls no outside source and uses about no processor; a
   background job runs because something changed, not on a timer. A phone app wakes only with a network. Guard: QA-4.
4. Works without the internet. With every outside source unreachable, every page opens within Q1's times and says what it could not
   fetch; a source that failed is not asked again on every click. Guard: QA-5.
5. Nothing leaves unasked. The server connects only to the sources listed in one place, and only for a job the person started or
   switched on; nothing is ever shared with someone without an account. Guard: QA-6.
6. Keep your place. After Done, Back or a reload every list comes back at the same length and scroll (`cd.keep`, rule K9b). Guard:
   QA-7.
7. Light pages. A page's first load carries at most 250 KB of script and 100 KB of styles it does not use, nothing that could be
   kept is sent again on every page, and no picture is sent at more than twice the size it is shown. Guard: QA-8,
   `tests/core/test_icons_in_sprite.py`, `tests/test_light_pages.py`.
8. No leftovers. No code that nothing calls, no file that nothing loads, no table made only to be moved; every list of known
   rule breaks may only shrink. Guard: QA-9, `tests/core/test_no_leftovers.py`.

## Grades

Every law and principle has a grade from A to F, recomputed from five yes-or-no facts by `scripts/grade_laws.py`: see
`docs/grades.md`. The goal for Curo 7: no law below B and every Q principle at B or better.

## R Recurring bugs

Each came back at least twice, or cost István something real. The law that answers it is beside it.

| R | What kept happening | Where it was seen | Law |
| --- | --- | --- | --- |
| R1 | "database is locked" from background threads holding a long write while requests waited, and from deferred writes that reach a second database file | Curodav full runs; CU-8 in Curo (2c26d24, 2121211) | L2.4 |
| R2 | István logged out: his session ended by restarts, secret resets, or the PC hanging under load | 2026-12-03 twice, P3 "has gone wrong twice" | L8.1, L8.3 |
| R3 | Tests that pass alone and fail under ./check.sh: the file tree's two passes at once; Calibre started under the app's Python (uv puts the venv first on PATH; `book_text.tool_env`); tests that read before a background job ended | 14df1152; CU-8, 2121211, f2785f1 | L7.2, L7.3 |
| R4 | Every app start left a thread or an inotify handle behind (watchers started in tests and never stopped) | 5f4bc74a | L7.3 |
| R5 | Menus and pickers under windows or the header: a z-index of their own, or a broken CSS line that dropped the layer | 8968c222; the multiselect portal Enter bug of 2026-10-02 | L4.3 |
| R6 | A kit or CSS change passed every test while breaking what no test sees: bold back, empty states worse, rows changing on click | 2026-12-21 "canon rules you broke"; 324ac021 | L4.5, L4.7 |
| R7 | Old databases that no longer upgrade: a migration importing today's code, "did the database exist" kept per process | b1be07e2, 0ad3ef29 | L2.6 |
| R8 | Pages and loops getting slower unseen: per-row queries, schema set up again on every pass of every loop | 9cc72ffe, b10534f8 (223 to 37 queries) | L6 |
| R9 | The phone client behind the server or edited by hand, so the apps broke on a field | d144190 "generated from this server again" | L3.2 |
| R10 | Names drifting between server and apps: pair links on the old scheme, Curodav words on Curo screens | c217446, edf3151 | L5 |
| R11 | Tests naming a kind, plugin or route that no longer exists, so they tested nothing | 65a0d1f | L7.6 |
| R12 | The PC froze out of memory: emulator, Gradle and a full test run together, builds in `/tmp` (RAM) | 2026-12-05, 2026-12-18 | L8.3 |
| R13 | Changes nobody asked for, later reverted, and test data left in his database | 695d0637; Curotrack test collection 2026-12-26 | L8.4, L8.5 |
| R14 | Duplicates on a second run: a reconnecting computer added a second entry, an import run twice | 2283b966 | L2.7 |
