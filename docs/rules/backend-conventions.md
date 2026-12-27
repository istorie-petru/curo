---
title: Backend conventions
status: DRAFT v1 (2026-10-09), built from the wiki's Architecture and Code Style pages plus a scan of webapp/src; needs your edits
---

Most of this already exists in the wiki (Architecture, Code Style & Structure). This file keeps the rules that still apply, adds the ones the roadmap needs, and marks which ones become **[core test]**s. Where the wiki and this file disagree, this file wins once approved and the wiki gets updated.

## B1 Existing rules we keep

- Guiding rule: tasks, events and contacts are the primary objects; a shelf is a name they point at, with no lifecycle or delete endpoint. Groups, Projects and Published Lists are behaviors over that pool, never new object types.
- A feature is a vertical slice: `db.py` accessor, optional pure module, router, template, optional JS, its own test file.
- `db.py` functions take the connection first, commit internally, and return plain dicts. Synced rows have a string `uid`.
- A form POST always redirects to a fresh GET; it never re-renders itself.
- Don't store anything that can be computed on read. No compatibility layers: migrate and delete the old path.
- Secrets come from the environment or a local `.env`, never from source.
- `./check.sh` is green before a change counts as done, and the full suite before a release (P5).

## B2 New and sharpened rules

1. **Routers don't touch SQL.** A router never calls `conn.execute`; it calls a `db.py` accessor. The core test passes with an empty allow-list.
2. **Pure logic lives outside handlers.** Anything that is "just math" goes in a pure module with a unit test, never inline in a handler.
3. **Schema changes go through numbered, idempotent migrations** (decided 2026-10-09), run on startup by `src/migrations.py`, never edited after release. A destructive migration copies the database file first. A migration can safely run twice. Every migration has a test that applies it to a copy of the previous schema. Changes that reshape or drop data do it in one migration (no expand-and-contract phases); take a backup before running it. The password-reset token migration for existing installs is the first case.
4. **Write endpoints answer two ways:** a plain form POST (redirect, flash) and an AJAX call that returns the affected region's HTML or a small JSON status. A failed validation returns a structured error `{field, message}` so the UI can raise the toast the frontend rules require (no inline error markup from the server). **[core test]** checks that validation failures use the structured shape.
5. **The server decides ordering, sections, pagination and "what counts as overdue".** The client never recomputes them (existing rule, now explicit).
6. **Time:** store UTC, convert with the configured Timezone setting at the edge; never use the container's local clock. The five failing date tests today (overdue, week boundaries) point at tests that rely on the real current date, so tests must inject "today" instead. **[core test]** forbids `date.today()`/`datetime.now()` in routers outside one clock helper.
7. **Auth and recovery:** every route except login and static assets requires a session. Passwords are hashed; the recovery token is stored viewable (decided 2026-10-09), shown only on an authenticated Settings page, regenerated after each reset. Reset in dev is a dev-mode-only command. **[core test]** walks every route and fails on an unauthenticated one that isn't allow-listed.
8. **Sync (CalDAV/CardDAV/WebDAV):** anything that syncs must round-trip through a real iCalendar/vCard property (pseudonym, role, etc. need a mapping decision before they are added). Which field is the primary synced name is a setting, not hard-coded.
9. **File size:** a module is split when it reaches **1,500 to 2,200 lines**, and the split happens in the thread already working in it (never as drive-by work). Below 1,500 it stays whole; above 2,200 a split is the first task of the next change there. `db` and the dashboard router are packages of modules under the range, and the core test fails for any module over 2,200 lines.
10. **Errors and logging:** handlers don't swallow exceptions silently; unexpected errors are logged with the route and object id, and the user sees a toast with a plain message.
11. **Deleting data:** user data is never hard-deleted without the confirm flow from the frontend rules; bulk operations (search-and-replace, bulk edit, bulk delete) require a preview step and report counts.
12. **Dependencies:** no new third-party dependency or vendored JS without asking first (existing working-style rule).
13. **Moving files under a synced folder:** a migration or job that moves files in bulk runs inside `syncthing_hold.hold(conn, [paths], reason)` and calls `held.moved(old, new)` when a whole folder changes place, so no Syncthing folder sends the move as deletions (FS-4). A dry run on a copy never touches Syncthing.

## B3 Testing

- Tests call the router function directly with seeded data and assert on the database outcome.
- Backend **core tests** (always run, `webapp/tests/core/`): no SQL in routers, no wall-clock calls outside the clock helper, every route authenticated unless allow-listed, structured validation errors, migrations apply cleanly to a copy of the previous schema.
- A bug fix includes a regression test that fails before the fix.

## B4 Open points for you

1. **Comment style conflict:** the wiki says comment the current reason, not history; the codebase (and my working-style note) carries dated, history-heavy comments. Which wins? I'd keep the wiki rule for new code and prune history only when touching a function.
2. (settled) Rule 3: numbered, idempotent migrations. Still to check: how `db.py` does it today.
3. Rule 9: is a hard line count acceptable, or just the guidance?
4. Anything backend-specific you want that I haven't covered (API shape for a future mobile app, background jobs, backups)?

## B5 Logging (added 2026-10-09)

1. **Levels:** every log line has one of four levels the user can filter by: **all** (debug/verbose), **important** (info), **warnings**, **errors**. Verbose logs are allowed and encouraged; the level decides visibility, not whether something is logged.
2. **Two destinations:** the app logs to **journald** (structured: level, component, route, object id) and to an in-app **live log view in Settings** fed from the same stream, updating live. Same levels and same filters in both.
3. **Radicale logs are separate:** shown as their own source/tab, never mixed into the app's lines.
4. **No new log page for end users' events:** user-visible problems use the **toast system**. The Settings log view is for diagnosis.
5. **Toast on failure:** whenever something can't load, can't function, or an error or warning is raised for a user action or page region, a toast also appears (plain message, no stack trace). A log line without a toast is allowed only for background work the user never triggered; a toast without a log line is not allowed.
6. **One logging helper** (`log.py`) used everywhere; handlers don't call `print` or build their own loggers. **[core test]** forbids `print(` and ad hoc `logging.getLogger` outside the helper.
7. **Never log secrets** (passwords, recovery token, session ids); a core test scans log calls for known secret field names.

## B6 Comments (decided 2026-10-09)

- Code comments are minimal: a file docstring saying what the file owns, and an inline comment only where a careful reader would otherwise misunderstand the code (a non-obvious side effect, an edge case, a forced workaround).
- No history, no dates, no "same as X", no "Peter asked for". That belongs in the feature's section of `canon.md`.
- Each feature has one section in `docs/canon.md` holding its purpose and decisions. A file docstring names that section (for example "canon: 6. Notebook").
- When touching a function with a long historical comment, move any decision still in force into `canon.md` and cut the comment down.
- This replaces the earlier "match the heavy-comment convention" working-style note; the root `CLAUDE.md` is updated to match.
