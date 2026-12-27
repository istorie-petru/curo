# Plan

Full plan (living doc): https://claude.ai/artifact/4DQPetbBwXK2nadTbc33h1. Decisions by István, 25 December 2026.

| Phase | Builds | Gate |
| --- | --- | --- |
| 0 | Skeleton: plugin contract and its tests, shell app, one database per plugin, migrations, workers, importer dry run, curo-ctl | Empty Curo runs; a plugin turns on and off; contract tests pass |
| 1 | curodav: sign-in, spaces and tags (shell); tasks, calendar, allocations, reminders, Today, Explorer; habits and contacts (switchable) | Old secretary data imported from a server copy; Mini and GNOME work against it |
| 2 | Curonotes | Quick notes and journal imported |
| 3 | Curodemic | Notes render as in old Curodav; citations resolve |
| 4 | Documents, Finance | Same PDFs; totals match to the cent |
| 5 | Curotrack | Every Plack entry, rating and status imported |
| 6 | Curoread, Curofinn, Curosound, Curocast | Books, films, songs, feeds and podcasts work; files moved with a move list |
| 7 | Switch | A week of daily use with nothing missing; old Curodav read-only, then removed |

## Status

- Phase 0: done (see the commit log).
