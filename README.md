<p align="center"><img src="docs/images/icon.png" alt="Curodesk" width="96" height="96"></p>

<h1 align="center">Curodesk</h1>

<p align="center"><b>Curate what's yours.</b><br>A secretary on a server you run.</p>

<p align="center">
<a href="https://github.com/istorie-petru/curodesk/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/istorie-petru/curodesk?filter=v*&label=release"></a>
<a href="LICENSE"><img alt="License: AGPL-3.0" src="https://img.shields.io/badge/license-AGPL--3.0-blue"></a>
<a href="https://istorie-petru.github.io/curodesk/fdroid/repo"><img alt="F-Droid repository" src="https://img.shields.io/badge/F--Droid-repository-1976d2?logo=f-droid&logoColor=white"></a>
<a href="https://istorie-petru.github.io/curodesk/"><img alt="Website" src="https://img.shields.io/badge/website-curo-555"></a>
</p>

Curodesk keeps your day on one calm page: tasks, calendar and habits first. Then notes, study, money and what you read,
watch and hear, each a plugin you switch on when you need it. It runs on a machine you own and opens in any browser,
on Android and on the GNOME desktop.

No Curodesk cloud, no account with us, no subscription, no telemetry. Your notes are Markdown, your books are EPUBs, your
music is music: your files open without Curodesk, so you can always leave.

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/home-dark.webp"><img src="docs/images/home.webp" alt="Curodesk's Home page: today's events, the tasks that are due and the reminders after them"></picture></p>

**Contents:** [Is this for you?](#is-this-for-you) · [What's inside](#whats-inside) · [Apps](#apps) ·
[Install](#install) · [Try it on your own computer](#try-it-on-your-own-computer) · [Documentation](#documentation) ·
[Versions and license](#versions-and-license)

## Is this for you?

A good fit if:

- You keep a lot in your head (a student, a teacher, a writer, a researcher) and want your tasks, notes, money and
  media in **one place you own**. Curodesk is for one person; there are no shared accounts or team features, by design.
- You, or someone you know, can run a small server: a spare PC, a Raspberry Pi, a small VPS or a NAS with Docker.

Probably not a fit if:

- Several people need to share it, or you want real-time collaboration.
- You use an iPhone. The phone apps are Android only; the web app works in any browser.
- You would rather not run a server at all. There is no hosted version.

## What's inside

Curodesk is a small core with plugins around it. Each part has one plain name, the same on the web, on Android and on the desktop. Turn a plugin off and it is gone from every page; its data stays for
when you want it back.

| | |
| --- | --- |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/calendar-dark.webp"><img src="docs/images/calendar.webp" alt="The week view of the calendar with classes, meetings and plans"></picture> | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/tasks-dark.webp"><img src="docs/images/tasks.webp" alt="Tasks grouped by when they are due"></picture> |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/academic-dark.webp"><img src="docs/images/academic.webp" alt="Academic: the week's classes, with the courses you study and the classes you teach"></picture> | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/curotrack-dark.webp"><img src="docs/images/curotrack.webp" alt="Tracker's Home with books and series in progress"></picture> |

**The secretary**

- **Secretary**: Home with today's events, what is due and what comes next; tasks, a calendar with four weeks at a
  glance and a week with hours, time set aside for work, leisure and sleep, habits with fair streaks, contacts, and
  Explorer, your files as real files.
- **Notes**: quick notes and the journal.

**Study, writing and money**

- **Scholar**: the notebook for lecture notes and articles, sources kept once and cited everywhere, highlights,
  and Academic, one page for the courses you study and the classes you teach.
- **Documents**: worksheets, tests and documents, printed as PDFs.
- **Money**: accounts, transactions, spending limits and insights, entered by you.

**What you read, watch and hear**

- **Tracker**: the lists of the books, comics, films, series, anime, games and music you follow, with progress,
  scores and collections. Its players switch on with it:
- **Library** reads books, comics and manga. **Movies** plays anime, films and series. **Music** plays your music.
  **Feeds** follows feeds, saved links and podcasts.
- **Art**: the pictures you collect and the photos you keep, with boards and collections.

**In every part of Curodesk**: one search box, reminders on every device you pair, five themes with light and dark,
English and Romanian, backups and updates that roll back if something fails, and a documented API with a connector
for AI assistants that can never delete.

## Apps

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/phone-home-dark.webp"><img src="docs/images/phone-home.webp" alt="Curodesk's Home on a phone" width="260"></picture> &nbsp; <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/phone-tasks-dark.webp"><img src="docs/images/phone-tasks.webp" alt="Tasks on a phone" width="260"></picture></p>

**Android**: Mini (the secretary on your phone), Library, Movies, Music, Feeds, Art and Money, each talking to your own server. Install them
from Curodesk's F-Droid repository with Droid-ify, F-Droid or Neo Store: add
`https://istorie-petru.github.io/curodesk/fdroid/repo` with the fingerprint
`C28B2B16E66533BABC5320FBE7902DCF7A9935174780BCA2B34DF8CC656EF316`. The APKs are also attached to each
[release](https://github.com/istorie-petru/curodesk/releases).

**GNOME desktop**: Secretary, Notes, Library and Music, from Curodesk's own signed package repositories.

<details><summary>Arch Linux</summary>

```bash
curl -fsSL https://istorie-petru.github.io/curodesk/curo-packages.asc | sudo pacman-key --add -
sudo pacman-key --lsign-key 96890AF1846DBC4577904A0CD136362C43302596
printf '\n[curo]\nServer = https://istorie-petru.github.io/curodesk/arch/$arch\n' | sudo tee -a /etc/pacman.conf
sudo pacman -Syu curo-desktop curo-notes curo-library
systemctl --user enable --now curo-desktop.service
```
</details>

<details><summary>Debian and Ubuntu</summary>

```bash
curl -fsSL https://istorie-petru.github.io/curodesk/curo-packages.asc | sudo gpg --dearmor -o /usr/share/keyrings/curo.gpg
echo 'deb [signed-by=/usr/share/keyrings/curo.gpg] https://istorie-petru.github.io/curodesk/debian stable main' | sudo tee /etc/apt/sources.list.d/curo.list
sudo apt update && sudo apt install curo-desktop curo-notes curo-library
systemctl --user enable --now curo-desktop.service
```
</details>

## Install

On a machine that stays on, with Debian 13 or Ubuntu 24.04 and newer:

```bash
curl -fsSL https://raw.githubusercontent.com/istorie-petru/curodesk/HEAD/scripts/install.sh | sudo bash
```

Three questions, a few minutes, and it prints the address to open. It makes your sign-in before Curodesk listens and turns
on the system's security updates. Updates come from `main`, the releases, with `sudo curo-update`.

On Windows, macOS or a NAS, use Docker:

```bash
docker compose -f deploy/docker/docker-compose.yml up -d
```

The whole guide, written for someone who has never run a server, is [docs/INSTALL.md](docs/INSTALL.md): the first
visit, pairing phones, reaching Curodesk away from home, and upkeep. Coming from Curodav? `curo-ctl import` brings your
data over while Curodav keeps running; see [docs/DEPLOY.md](docs/DEPLOY.md).

## Try it on your own computer

This runs in the project folder, touches nothing outside it and goes away with it.

```bash
cd webapp
./run.sh preview          # a throwaway copy with made-up data, no sign-in
./run.sh                  # your own data in ~/.curo, at http://127.0.0.1:8300
./check.sh                # the tests (./check.sh --full for all of them)
```

## Documentation

- The website: [istorie-petru.github.io/curodesk](https://istorie-petru.github.io/curodesk/), with a page for every plugin.
- The [wiki](https://github.com/istorie-petru/curodesk/wiki): [a tour](https://github.com/istorie-petru/curodesk/wiki/Tour), every plugin, the [Android](https://github.com/istorie-petru/curodesk/wiki/Android-Apps) and [desktop](https://github.com/istorie-petru/curodesk/wiki/Desktop-Apps) apps, [curo-ctl](https://github.com/istorie-petru/curodesk/wiki/curo-ctl-Reference), [moving from Curodav](https://github.com/istorie-petru/curodesk/wiki/Moving-from-Curodav), the API and how the code is built.
- The guide for a first install, written for someone who has never run a server: [docs/INSTALL.md](docs/INSTALL.md).
- What is coming: the roadmap boards for [the web](https://github.com/users/istorie-petru/projects/5),
  [Android](https://github.com/users/istorie-petru/projects/6) and [the desktop](https://github.com/users/istorie-petru/projects/7).
- For contributors: [docs/laws.md](docs/laws.md) holds the rules every change keeps (plugins, one database per
  plugin, the typed API, names, speed, tests); [docs/decisions.md](docs/decisions.md) explains every change from
  Curodav; `webapp/` is the server, `android/` the phone apps, `desktop/` the GNOME apps, `scripts/` the installer and
  `curo-ctl`.
- Security issues: [SECURITY.md](SECURITY.md).

## Versions and license

Curodesk counts its versions from 6, after Curodav 5.9, and names them by date: MAJOR.YY.MMDD. Curo 6, released on
28 December 2026, is 6.26.1228; a second release the same day adds .1. Releases are on `main`; work happens on `dev`.
What changed in each: [CHANGELOG.md](CHANGELOG.md).

Curodesk was called Curo until its first stable release. Under the hood it still is: the commands (`curo-ctl`,
`curo-update`), the packages, the Android app ids and the folders keep the short name `curo`.

Curodesk is free software under the [GNU Affero General Public License v3.0](LICENSE).
