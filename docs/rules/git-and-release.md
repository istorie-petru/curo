---
title: Git, commits, tags and releases
status: draft for Gate 1 sign-off
---

Goal: a public GitHub history that looks deliberate (one commit per finished piece of work, tagged, with a changelog), while local development stays messy and fast.

## G1 Branches

- `main` and `preview` are the only branches that ever reach GitHub. `main` is never force-pushed and its pushed commits are never rewritten (fix forward).
- `preview` holds the next release's candidate, `vX.Y.Z-rc.N`: the prepared release commit with only its version marked, one commit on top of GitHub's `main`, pushed by `./git-push.sh --preview --push` only on István's go each time. It is a release in every way but the tag (István 2026-12-20): never a continuous dev build. Each push replaces it (the only force-push allowed, with a lease). No `-rc` tag is made, since tags publish the Docker image.
- Local dev branches (`dev/<short-topic>`, e.g. `dev/pill-system`) are never pushed themselves. Commit on them as often as needed, with any message.
- All threads share one local dev branch in one working tree, and each commits only its own paths (P2).

## G2 Getting work onto main

1. When a piece of work is finished and the test suite is green, squash the dev branch into one commit on `main` (`git merge --squash`).
2. One release a month (István 2026-12-24, was weekly): finished work waits for the next release and is grouped by feature, never pushed item by item. At most two commits a day reach `main` in any case. Hotfixes (item 6) are the only exception.
3. Each commit on `main` is a release: `Release vYEAR.MONTH.FIX: <title>`, where the title is a short, catchy name for the release (see Release titles below). The same commit updates `VERSION`, the three `pyproject.toml` files (root, `webapp/`, `gnome/`), `webapp/src/release.py` (version and title, shown in the Settings banner), `CHANGELOG.md`, and `uv.lock` (re-run `uv lock`).
4. Before it is published, the release commit is tried on the real server with the real data as candidate `vX.Y.Z-rc.N`, with the same care as the release: the full suite green on that very tree, `./measure.sh --check` within its budget (2026-12-23), the changelog section written, István's go to push it. `./git-push.sh --preview --push` pushes it, he runs `sudo curodav-update --preview`, tries it, and returns with `sudo curodav-update --back`. A fix makes a new release commit and a new candidate (rc.N+1).
5. Tag it `vX.Y.Z` and cut a GitHub release from the tag with the changelog entry as its notes. `./git-push.sh --publish X.Y.Z` does that, and refuses a `main` that is not the candidate last pushed (typing `untested` overrides it, for István only). `git-push.sh` also automates the squash and bump; it no longer pushes by itself.

6. Hotfix: when a published release makes the app unusable, the first aid is `sudo curodav-update --revert` (the release before, with its data; anything saved since the update is lost, it asks first). The fix is a patch release with only the fix, built on `main` and never on the dev branch, so no unfinished work comes along. It skips the weekly rhythm and the daily limit, but still goes through a short candidate (item 4): about ten minutes on the server, with the full suite running meanwhile. The fix is then carried into the dev branch.

## G3 Versions and tags

- Calendar versions from the first release of the one repository (István 2026-12-24, replacing 6.0.0): `YEAR.MONTH.FIX`, such as `2027.1.0` for January 2027's release and `2027.1.1` for a fix. The first is `2026.12.6`, the release that was to be 6.0.0, out before the new year (István 2026-12-25); pass it to `git-push.sh`, which would otherwise pick `2026.12.0` after it. Server and GNOME share it; the Android apps have their own versions (D52, below). A release with a migration or a new package is a month's release, never a fix. `./git-push.sh "<title>"` without a version takes this month's.
- Each Android app has its own version and is released only when it changed (D52): RELEASE.WEB plus a city, such as Music `5.6.0.0 Ephesus` while Mini stays at `4.6.0.0 Delphi`, set per app in `android/release.properties` and released with `android/tools/release.sh` (tags `android-<app>-v…`, one GitHub release per app). Version code = release × 1,000,000 + web major × 10,000 + minor × 100 + patch, so each app's code only rises. A server release never moves an app's version; the shared tags `android-v1.6.0.0` to `android-v4.6.0.0` held every app and stay as they are.
- Every public-facing commit has a tag. There is no untagged commit on `main`.

## G4 Commit messages

- Public (`main`): `Release vX.Y.Z: <title>`. Body: terse bullets for what and why, which carry the descriptive detail the title leaves out. No `Co-Authored-By` or other AI trailers, ever.
- Local dev commits: free-form, kept short. They disappear when squashed.

## G5 Release titles

- A release title names the release, it does not list its changes. It is representative and memorable, two to five words, in sentence case: `v3.7.0: Notebook browser, editor, tables` rather than `v3.7.0: Updated Notebook Browser & Editor`, `v3.8.0: Taxonomy table and duplicates` rather than a list of every feature.
- The same title is used in four places: the release commit subject, the GitHub release title (`vX.Y.Z: <title>`), the `TITLE` in `webapp/src/release.py`, and the Settings banner (`v3.7.0: Notebook browser, editor, tables`). `git-push.sh "<title>" X.Y.Z` writes all of them from its first argument.
- The `## [X.Y.Z]` heading in `CHANGELOG.md` stays a bare version; the bullets under it are the descriptive notes.
- Existing release commits predate this rule. Auditing and renaming them is a separate step in the next phase; until then, do not rewrite published history.

## G6 Documentation

- Planning docs live in `docs/` of Curo's private repository (canon, laws, decisions, roadmap, rules).
- Public docs live in the wiki repo (`curodav-wiki/`), pushed separately from the app.
- `LOCAL_RELEASE_GUIDE.md` and the helper scripts are local-only (gitignored).
