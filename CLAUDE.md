# Working on Curo

Curo is the rebuild of Curodav (old code: istorie-petru/curodav, server tree `webapp/`). Read README.md, docs/plan.md and docs/laws.md first. docs/laws.md holds the laws every change keeps and the recurring bugs (R1-R14) they answer.

## The plugin contract (the target; each plugin's code is in `webapp/src/plugins/<key>/` since MG-1, D44)

- Curo is a shell; everything else is a plugin under `webapp/src/plugins/<key>/` (the switches are `webapp/src/plugins/__init__.py`).
- A plugin owns one database (`plugins/<key>/<key>.sqlite`) with its own migration series from 1, and one files folder.
- A plugin never imports another plugin, except `plugins.<need>.interface` of a plugin in its `needs`.
- The shell never imports a plugin and never names one in its code.
- Every plugin can be off; off means its pages and its part of the API answer 404, its MCP tools are hidden, and it leaves the sidebar and the search, while its data stays (D2, D55, laws L1.1).

## How code is brought over

- Copy from old Curodav, then cut: no compatibility code for old formats (only the importer reads them).
- A part counts as done only with its tests moved and passing.
- Files stay under about 2,000 lines (a long style sheet or script is kept as parts in a folder, joined by `scripts/build_static_bundle.py`, JOINED: edit the parts); routers run no SQL; logging through `src/log.py`.
- Every importer is safe to run twice (match on the old uid) and never writes to the old database.

## Git

- Work on `dev`; releases go to `main` as MAJOR.YY.MMDD versions (Curo 6 on 28 Dec 2026 = 6.26.1228; same day again adds .1). Curo counts its own versions from 6 (6.0.0-dev now; the first stable is Curo 6). No AI trailers in commit messages.
- `./check.sh` before every commit.
