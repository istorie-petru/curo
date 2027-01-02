---
title: Working in threads
status: v1 (2026-12-09)
---

How a Claude thread works on Curodav from start to report. The other rule documents say what good code and docs look like; this one says how the work is done and shown. Rules are cited by their heading number, for example P4.

## P1 Before starting

Read the root `CLAUDE.md`, then the rule documents for the area you touch. For a big change or a rework, plan first: ask the key design questions as numbered options and show what the result will look like before building. Once a plan is agreed, carry on without asking again; stop only for a real design question or a blocker.

Reply in István's language (English or Romanian, never German). His examples illustrate an idea; never apply them to real data.

## P2 The shared tree

All threads work in one folder on István's PC, on one local dev branch. Other threads have uncommitted and staged work in the same tree at the same time.

- Touch only the files your task needs. Never revert, reformat or stage someone else's changes.
- Commit with `git commit -m "..." -- <your paths>`, never `git add -A` or `./git-commit.sh`, and check that your new files are in the list.
- Local commits on the dev branch need no approval. Pushing anything, tagging and releases need István's explicit go (see G).
- Don't touch a file another thread is known to be editing; if you must, say so in the report.

## P3 Never log István out

Never restart, stop or replace a server or browser session he is running, never reset secrets, sessions or the login, and never use port 8000 or `~/.curodav` for your own checks. This has gone wrong twice.

## P4 Running the app

Check your work on a throwaway copy: `./run.sh preview` from `webapp/` starts the app with its own seeded database in `/tmp/curodav-preview-<port>`, every module on, no login, on the first free port from 8100. Pass a port to pick one (`./run.sh preview 8102`). Delete the folder to start fresh. Stop the server when you are done.

On the PC, memory is limited: one preview server per thread, a small Android emulator, Gradle limited, and close what you start. When the PC shell is not available, run the same preview in the cloud from a copy of the branch.

The PC has no swap: when memory runs out it freezes instead of killing a process (it froze on 2026-12-18). So a heavy job (a download, a data build, states or tiles, snapshots, a Gradle build) runs only when no game runs (`pgrep -f 'steamapps|factorio|cs2'` finds nothing) and `free -h` shows at least 8 GB available, one at a time, under a cap: `systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0 <command>`. A job the cap kills is made smaller (smaller batches, streamed to disk), never given a higher cap.

## P5 Tests

- Before every commit, run `./check.sh` from `webapp/`. It runs the core tests plus the tests tied to the changed files, in parallel. In a tree other threads share, name your own files: `./check.sh --files src/foo.py src/static/foo.js`.
- When the tests pass and server code changed, `check.sh` runs the speed check too (`./measure.sh --check`, about 15 s): a new database with made-up rows, every API route and page held to `measure/budget.json`. A route may not run one query more, nor get much slower (1.3 times and 25 ms). When a change rightly costs more, or makes something faster, write the budget again (`./measure.sh --check --write-budget`) in the same commit and say why in its message.
- When a test fails, rerun only that test while fixing it (`./check.sh --files ... -- -k name`).
- The full suite (`./check.sh --full`, about 4 minutes) runs in the cloud, never on the PC while other threads work. It runs before every release and after a change to shared code, which `check.sh` points out.
- A test that fails at random is reported in the same turn, with the cause if found (T3.10).

## P6 Sensitive places

These need extra care, a test, and a line in the report whenever they are touched:

| Place | Why it matters |
|---|---|
| Login, sessions, secrets, API tokens, MCP OAuth, the public-route list, security headers | a mistake locks István out or opens his data |
| Migrations and the database schema | they change real data on the server; they need a backup and a test on a copy |
| Anything that deletes, moves or renames files or rows (bin, explorer, imports, Syncthing folders) | data loss; music and video history is keyed by path |
| Sync: Syncthing shares, offline sync, the phone apps' API | the phones and the PC depend on it |
| The Accounts vault | encrypted passwords |
| Shared UI pieces (`base.html`, `_modal.html`, `_inputs.html`, `style.css`, `bundle_*.js`) | they change every page |
| Deploy and release scripts (`curodav-ctl`, `curodav-update`, `git-push.sh`) | they run on the server |

## P7 The report

Before any report that shows a window, a menu, a row or a page, check the windows with the measurer, in the preview, on the PC or in the cloud (István 2026-12-31: a Feeds window shipped with hand-made bordered dropdowns and a Picture row, both against written rules):

    ./run.sh preview 8390          # seeds Feeds, Tracker and Music too, so their windows open
    node scripts/measure_windows.js http://127.0.0.1:8390        # from webapp/; ROWS=1 also clicks every row (M13)

It opens every window of the server and of the plugins (Feeds, Tracker, Music), at three widths and in both languages, and ends with exit code 1 when a View window holds a control that is not the kit's (a hand-made button, a select, a box with its own border) or a picture inside its body (a Picture row, a cover button, an upload zone; pictures come from the ⋯ menu). A report is not sent while it ends with 1: fix the window, or say in Rules followed why the rule does not hold there. A new window a script draws gets its line in `PLUGIN` in the same commit, so the measurer opens it next time. `ONLY=plugins PICK=Feeds LANGS=en` runs a part. In the cloud `require("playwright")` finds the browser by itself; on the PC give `PLAYWRIGHT=`.

A change to a page also runs the button budget (CQ-8, István 2026-12-11: an added feature adds no buttons):

    node scripts/measure_buttons.js http://127.0.0.1:8390        # from webapp/; exit code 1 when a page is over its number

It counts the buttons on the first screen of each page at 1440 × 900, in the header bar and in the body, against `scripts/button_budget.json`. The numbers only shrink: a change that takes buttons away runs it with `LOWER=1`, which writes the new lower numbers, in the same commit. A page over its number is not shown until a button goes into a menu.

Every finished piece of work ends with one reply in this order. Keep it short; leave out a part that has nothing to say, except Sensitive places.

1. What changed, in István's words, one or two sentences.
2. Screenshots of every screen that changed, desktop (1440 wide) and phone (390 wide), light mode, from a preview server. Attach them; name files by screen, like `3-notebook-toolbar-phone.png`.
3. Check this yourself: three to five steps, each with a link or the exact place to click, saying what he should see.
4. Rules followed: the rule numbers the work depended on (for example F3, M2, B2.1), and the measurer's last line. Any rule broken, with the reason.
5. Sensitive places: each one from P6 that was touched, the risk, and how it was checked. If none, write "none".
6. Tests: what ran (`./check.sh`, which files, how long), and what still fails, including failures that were already there.
7. Open: what is not done or needs his decision, in one or two lines.

Threads report progress on their checklist while they work and never stop without saying so.
