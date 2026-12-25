# Curo

Curo is a self-hosted shell with plugins, the rebuild of Curodav. Curo itself is only a shell (account, spaces and tags,
search, notifications, API, MCP, backups, the kit and the plugin switches). Everything a person uses is a plugin, and every
plugin can be switched off: with all of them off, Curo is empty.

| Plugin | What it holds | Needs |
| --- | --- | --- |
| curodav | The secretary: tasks, calendar, time allocations, Today, reminders, Explorer; habits and contacts (each can be off) | |
| Curonotes | Quick simple notes and the journal | |
| Curodemic | Notebook, sources and citations, Academic (university and teaching) | |
| Documents | Worksheets, articles, books, plans, slides; PDF | |
| Finance | One-month ledger, accounts, transfers, limits | |
| Curotrack | A tracker first, like AniList | |
| Curoread | Books, articles, comics, manga | Curotrack |
| Curofinn | Anime, films, shows | Curotrack |
| Curosound | Music | Curotrack |
| Curocast | Podcasts and feeds | Curotrack |

The plan: https://claude.ai/artifact/4DQPetbBwXK2nadTbc33h1 (phases 0 to 7, see docs/plan.md).

## Run it

    uv sync
    CURO_DATA=/tmp/curo uv run curo-ctl run        # http://127.0.0.1:8300
    ./check.sh                                     # tests

Curo keeps its data in its own folder (CURO_DATA, ~/.curo, /srv/curo on a server) and its tool is `curo-ctl`, so it runs
beside old Curodav without touching it. Old data comes in with `curo-ctl import --from /srv/curodav` (a dry run unless
`--real`).
