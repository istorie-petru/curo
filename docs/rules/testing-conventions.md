---
title: Testing conventions
status: v2 (2026-10-10), audit applied; awaiting final Gate 1 sign-off
---

## T1 What a test is for

A test exists to protect one **behavior or rule someone depends on**, and it has to answer three questions in its name or docstring:

- **What does it protect?** (a user-visible behavior, a data guarantee, or a project rule)
- **Why would breaking it matter?** (what the user or the app loses)
- **Who does it help?** (the user, the next developer/agent changing this code, or the release process)

A test that can't answer these is deleted or rewritten. A test is not a record of how the code was written, and it is never written to make a coverage number look good.

## T2 The four kinds of test

| Kind | Protects | Where | Runs |
|---|---|---|---|
| **Core** | the project rules in the conventions docs (no bare controls, no SQL in routers, authenticated routes, measured icon size, ...) | `tests/core/` | always, first |
| **Behavior** | a feature's user-visible outcome and what lands in the database | `tests/<feature>/` | always |
| **Unit** | a pure function's logic (recurrence, streaks, layout packing) | next to the behavior tests of that feature | always |
| **Integration** | talking to real external things (Radicale/CalDAV, browser rendering) | `tests/integration/` | marked `slow`/`live`; run before a release and in CI, skipped when the service isn't there |

Core tests come from the rules, and every rule in a conventions doc tagged **[core test]** has one. A rule isn't done until its core test passes with an empty allow-list.

## T3 Rules for writing a test

1. **Test the outcome, not the plumbing:** assert on what the user sees or what is stored, not on which helper was called.
2. **Never assert on source text.** A test that reads a CSS file or template and checks that a string is present (e.g. `".widget-row-time{white-space:nowrap}" in css`) breaks on any harmless edit and proves nothing about behavior. Use a rendered-output assertion, a computed-style check in a browser test, or a core test that scans for a rule violation.
3. **One reason to fail.** A test checks one behavior. A test with several unrelated asserts is split.
4. **No dependence on the real clock, the real timezone or test order.** "Today" is injected; each test builds its own data.
5. **Names say what and when:** `test_overdue_tasks_appear_in_agenda_widget`, not `test_phase6_slice_c`. Files and classes are named by feature, never by the phase, slice, audit or date they were written in.
6. **Fast by default.** A test over 1 second is either marked `slow` or fixed. `./check.sh` runs what a change needs in seconds; the whole suite runs in parallel in about 4 minutes (P5).
7. **A bug fix ships with a regression test** that fails without the fix, named after the behavior, not the ticket.
8. **Deleting a feature deletes its tests in the same change.** No orphaned test files.
9. **Duplicates are merged.** Two tests asserting the same behavior from different directions keep the clearer one.
10. **Flaky tests are fixed or deleted the day they are found.** They are never retried or skipped silently.

## T4 Where the suite stands

The audit and rework (Phase T) is done. The suite has about 4,100 tests, grouped by feature, with the core, behavior, unit and integration folders and the `core`, `slow` and `live` markers in place. The history-named files were renamed by feature, the dashboard tests were split into `tests/dashboard/`, and the core allow-list is empty.

## T5 Decisions

- Tests are split into core, behavior, unit and integration folders with markers (2026-10-09).
- Asserting on source text is banned outright. The roughly 200 existing source-text tests were deleted, and no browser test set is added. Layout and drag behavior is checked by hand in the browser while the UI is built (2026-10-09).
- Phase T ran before Phase C (2026-10-09).
- The clock is injected per feature as each phase touches the area, not in one pass (2026-10-09).

## T6 Temp folder

The suite sets `tmp_path_retention_policy = "failed"` in `pyproject.toml` and removes its whole base temp folder after a green run (`tests/conftest.py`). Each test database is megabytes, so a full run used to leave 8 to 12 GB in `/tmp/pytest-of-<user>`. A red run keeps only the failed tests' folders.

## T7 How the suite runs

Speed is tested too: `./measure.sh --check` holds every API route and page to `measure/budget.json`, queries exactly and time loosely, and `check.sh` runs it after the tests when server code changed (P5).

`./check.sh` in `webapp/` picks the tests for a change: the core tests, every test file that imports a changed module, and every test file whose name shares a word with a changed path. `--files` names the files, `--full` runs everything, and anything after `--` goes to pytest. It runs on pytest-xdist workers, 2 by default and 4 with `--full`; `CHECK_WORKERS` sets the number.

Because the tests run side by side, a test never relies on another test's files, ports or global state. `tests/conftest.py` switches off what an app start would do in the background: Radicale is off unless a test is marked `live`, and the timing-stats thread does not start, since its last write after an app stops could land in a folder pytest is already removing.

