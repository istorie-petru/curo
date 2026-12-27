# Curo

Curo is a self-hosted secretary with plugins, the rebuild of Curodav. Curo itself is a shell (sign-in, spaces and tags, search,
notifications, API, MCP, backups, the kit and the plugin switches). Everything a person uses is a plugin, and every plugin can
be switched off; with all of them off, Curo is empty. A plugin only decides what is visible: its data stays when it is off,
and the API and MCP keep answering.

| Plugin | What it shows | Comes with |
| --- | --- | --- |
| Curodav | The secretary: Home, calendar, tasks, time allocations, Explorer; Habits and Contacts can each be off | |
| Curonotes | Quick notes and the journal | |
| Curodemic | Notebook (lecture notes, articles), sources, citations, highlights; Academic (university and teaching) | |
| Documents | Documents, worksheets and their PDFs | |
| Purse | Accounts, transactions and spending limits | |
| Curotrack | The lists of what you read, watch, hear and play (like AniList or Goodreads) | |
| Curoread | Books, comics and manga, with the reader | Curotrack |
| Curofinn | Anime, films and series, with the player | Curotrack |
| Curosound | Music, with the player | Curotrack |
| Curocast | Feeds, articles, saved links and podcasts | Curotrack |
| Pineart | Pictures you collect and photos you keep: a feed, boards and collections | |

Turning a player on turns Curotrack on with it; turning Curotrack off takes its players along (Settings, Plugins says so).

Versions: Curo counts its own, from 6, as MAJOR.YY.MMDD: Curo 6, released on 27 December 2026, is 6.26.1227 (a second release
the same day adds .1). Releases are on `main`; `dev` is where work happens. What changed in each: CHANGELOG.md.

## Install

On a machine that stays on, with Debian 13+ or Ubuntu 24.04+:

    curl -fsSL https://raw.githubusercontent.com/istorie-petru/curo/HEAD/scripts/install.sh | sudo bash

Three questions, a few minutes, and it prints the address to open. On Windows, macOS or a NAS, Docker:
`docker compose up -d` with deploy/docker/docker-compose.yml. The whole guide, written for someone who has never run a
server: [docs/INSTALL.md](docs/INSTALL.md).

## Try it on your own machine

    cd webapp
    ./run.sh preview          # throwaway seeded copy, no login, first free port from 8310
    ./run.sh                  # your own data in ~/.curo, http://127.0.0.1:8300
    ./check.sh                # tests (./check.sh --full for all of them)

## On the server, beside Curodav (István's move)

Curo has its own everything, so it runs next to a Curodav that keeps working: `/srv/curo`, the user `curo`, port 8300,
nginx on 8380, its own sign-in cookie (signing in to Curo never signs you out of Curodav) and its own `curo-ctl`.

Step by step, with the read-only deploy key the private repository needs: docs/DEPLOY.md. In short:

    sudo git clone -b main git@github-curo:istorie-petru/curo.git /tmp/curo-boot && sudo /tmp/curo-boot/scripts/curo-ctl install
    sudo curo-ctl import --from /srv/curodav --dry-run     # reads only: what would come over, how big, whether it fits
    sudo curo-ctl import --from /srv/curodav               # copies (or hard-links media when a copy won't fit); Curodav keeps running

Then open `http://<server>:8300/` at home and sign in with your Curodav account. Updates come from `main`, the
releases (`CURO_BRANCH=dev` follows development instead).

Beside Curodav, `curo-ctl network setup` gives Curo its own address on Curodav's tunnel (for example `curo.` in front of your
domain) and changes nothing of Curodav's; `sudo curo-ctl takeover` hands the main address to Curo when you decide to switch
(`--check` first shows what changes, `--undo` gives it back; docs/DEPLOY.md).

## Where things are

- `webapp/src/plugins.py`: the plugins, what each one shows, and the switch.
- `webapp/src/curodav_import.py` and `scripts/ctl/import.sh`: bringing a Curodav server's data over.
- `scripts/curo-ctl`, `scripts/ctl/*.sh`: installing and looking after Curo on a Debian 13 or Ubuntu 24.04 host; `scripts/install.sh` is the one-line installer.
- `android/`: the phone apps (Curodav Mini, Curoread, Curosound, Curocast, Purse); `./gradlew assembleDebug`.
- `desktop/`: Curo on the GNOME desktop (`curo` command, window, Curodemic, Curosound); see desktop/README.md.
- `docs/INSTALL.md`: installing Curo anywhere (one line, Docker, first visit, phones, away from home, upkeep).
- `docs/DEPLOY.md`: putting Curo on the Curodav server.
- `docs/decisions.md`: every change from Curodav, how it was, why it changed.
- `docs/canon.md` and `docs/rules/`: what each feature is (Curodav's canon, kept here now) and how to build it.
- The roadmap boards [Curo web](https://github.com/users/istorie-petru/projects/5), [Curo Android](https://github.com/users/istorie-petru/projects/6) and [Curo desktop](https://github.com/users/istorie-petru/projects/7): everything still to do, one GitHub issue per item, titled by its ID (SW, PL, UX, CQ, MG, AP).
- `docs/laws.md`: the laws every change keeps (plugins, databases, the typed API, the component kit, names, speed, tests) and the bugs that kept coming back.
- `docs/plan.md` and https://claude.ai/artifact/4DQPetbBwXK2nadTbc33h1: the phases of the rebuild.
- `rewrite/`: the first skeleton of the plugin contract (phase 0), kept for the later phases.
