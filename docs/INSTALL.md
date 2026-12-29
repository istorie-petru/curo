# Installing Curo

Curo is your own secretary (tasks, calendar, reminders, notes) that lives on a computer you own instead of someone else's
cloud. You install it once on a machine that stays on, then use it from any browser and from the phone apps.

This guide assumes no experience with servers. Pick the way that fits what you have:

| You have | Use | Time |
| --- | --- | --- |
| A spare computer, a mini PC, a Raspberry Pi 4/5 or a rented server (VPS) | [The one-line install](#the-one-line-install) | 10 minutes |
| Windows, a Mac, or a NAS (Synology, QNAP, Unraid, TrueNAS) | [With Docker](#with-docker) | 10 minutes |
| Only want to look first | [Try it on your own computer](#try-it-on-your-own-computer) | 2 minutes |

What Curo needs: a 64-bit machine with 2 GB of memory (3 GB beside Curodav; under 1 GB the installer stops) and 4 GB free disk
(10 GB or more for your books, music and backups). The installer checks both before it changes anything. It does not need
to be powerful: an old laptop is plenty for one person.

## The one-line install

For a machine with **Debian 13** or newer, or **Ubuntu 24.04** or newer. If it has nothing on it yet, install Debian
(https://www.debian.org/distrib/) or Ubuntu Server (https://ubuntu.com/download/server) first; the defaults are fine.

1. Open a terminal on that machine (or connect to it with `ssh`, which is what a rented server gives you).
2. Paste this line and press Enter:

   ```bash
   curl -fsSL https://raw.githubusercontent.com/istorie-petru/curodesk/HEAD/scripts/install.sh | sudo bash
   ```

3. It asks three questions:
   - **Username and password**: what you will sign in with. Choose a real password; this is your whole life's organiser.
   - **Reach it from outside?** Answer `N` for now. You can add it any time (see [Away from home](#away-from-home)).
   - **Book tools, PDF export?** Answer `N` unless you know you want them; they are big downloads and can be added later.

4. Wait a few minutes. At the end it prints an address like `http://192.168.1.20:8300/`. Open it in a browser on any
   device at home and sign in.

That is all. Curo now starts by itself whenever the machine starts, makes its own backups three times a day, restarts
itself if it ever freezes, and the system's security updates install themselves (never with a reboot).

Running the same line again on a machine that already has Curo changes nothing, so it is safe to try twice.

## With Docker

Docker runs Curo in a box on Windows, macOS, a NAS or any Linux, without touching the rest of the machine.

1. Install Docker: **Docker Desktop** on Windows or macOS (https://www.docker.com/products/docker-desktop/); on a NAS, its
   Docker or "Container Manager" app; on Linux, https://docs.docker.com/engine/install/.
2. Make a folder called `curo` and save this file in it as `docker-compose.yml`:
   https://raw.githubusercontent.com/istorie-petru/curodesk/HEAD/deploy/docker/docker-compose.yml
   (on a NAS, paste its contents into a new "project" or "stack" instead).
3. Open a terminal in that folder and start it:

   ```bash
   docker compose up -d
   ```

4. Open http://localhost:8300 (or `http://<the NAS's address>:8300`) and **make your account on the page that appears**.
   Do this right away: until an account exists, whoever opens the address first makes it.

Set your time zone so reminders ring on time: in `docker-compose.yml`, change `TZ: ${TZ:-UTC}` to, for example,
`TZ: Europe/Bucharest`, then `docker compose up -d` again.

- **Updating**: `docker compose pull && docker compose up -d`
- **Your data** is in the Docker volume `curo_data`; Curo also keeps its own backups inside it. Back up that volume and you
  have backed up everything.
- The Docker version leaves out the very large extras (Calibre and LibreOffice for Word and RTF books, TeX Live for PDF
  export of notes). Everything else is there.

## Try it on your own computer

For a look before you commit, on Linux or macOS with `git` and `uv` (https://docs.astral.sh/uv/) installed:

```bash
git clone https://github.com/istorie-petru/curodesk.git && cd curo/webapp
./run.sh preview
```

It opens a throwaway Curo filled with made-up data, without a sign-in, and forgets everything when you stop it (Ctrl+C).

## The first visit

After signing in, a short **Start here** page opens:

- **Plan your day**: tasks, the calendar and reminders. The `+` at the top adds a task or an event from any page.
- **Choose what Curo shows**: Curo starts with the secretary and quick notes. Settings, Plugins turns on more: Curodemic for
  study, research and teaching; Documents; Purse for money; and Curotrack with its players for books, films, music and
  podcasts. Turning a plugin off only hides it; its data stays.
- **Connect your phone**: Settings, Connections shows one code that pairs every Curo phone app.

**Load the demo** on that page fills Curo with a small made-up example; **Remove the demo** takes it all out again.

## Phones

The Android apps (Curodav Mini for the secretary, Curoread, Curosound, Curocast, Purse) pair with one code from Settings,
Connections. Open Curo **at the address the phone will use** before you make the code: at home that is the
`http://192.168.x.x:8300` address the installer printed. Phones accept a plain `http://` address only at home (or over
Tailscale); anywhere else Curo needs an `https://` address, which the next section gives it.

## Away from home

At home Curo works straight away. To reach it from anywhere (and to use the phone apps away from home) it needs a web address
with `https://`. The simplest way is free:

1. Own a domain (a few euros a year from any registrar) and add it to a free Cloudflare account, which walks you through it.
2. On the Curo machine:

   ```bash
   sudo curo-ctl network setup --domain=curo.example.com
   ```

   It prints a link once: open it, sign in to Cloudflare and pick your domain. After that `https://curo.example.com` is
   your Curo, and the machine needs no open ports at all (it also closes them, except `ssh`).

Already have a reverse proxy (Caddy, nginx, Traefik)? `sudo curo-ctl network setup --proxy=manual` and point it at
`127.0.0.1:8380`. With Docker, put your proxy in front of port 8300.

**On a rented server (VPS)** the machine is on the internet from the start, so set up the web address the same day and do
not use Curo over plain `http://` from outside: passwords would travel unprotected.

## Keeping it well

| What | How (on the Curo machine) |
| --- | --- |
| See how everything is | `sudo curo-ctl status` |
| Update to the newest version | `sudo curo-update` (it tries the update on a copy first and goes back by itself if something fails) |
| Undo the last update | `sudo curo-update --revert` |
| Copy backups to a second disk too | `sudo curo-ctl backup disk /mnt/your-disk` |
| Make a backup now | `sudo curo-ctl backup now` |
| Forgot the password | `sudo curo-ctl login reset` |
| Look for trouble (stale service settings, leftovers, closed ports, DNS) | `sudo curo-ctl doctor`, then `sudo curo-ctl doctor --fix` |
| Add the big book tools, natural voices, PDF export | `sudo curo-ctl library install`, `voice install`, `texign install` |
| Everything else | `curo-ctl help` |

Backups live on the same disk as Curo unless you add a second disk; a disk that dies takes both with it, so do add one.
The differences-only backups (restic) stay off until you press Start them in Settings, Backups: their first snapshot reads and
writes every file, so pick a quiet moment. The ordinary backups of the databases run from the first day.

## If something goes wrong

- **The install stopped.** Read the last lines it printed; they say what failed. Fix that and run the same line again: it
  carries on where it stopped.
- **"Curo needs Debian 13 or newer, or Ubuntu 24.04 or newer"**: the system is too old. Upgrade it, or use Docker.
- **"Could not fetch Curo" or "Could not download uv"**: the machine cannot reach the internet (or a firewall blocks
  github.com, astral.sh or pypi.org).
- **The outside address says "not found"**: `curo-ctl network setup` prints two lines to run on another computer
  (`nslookup <host> 1.1.1.1` and a `curl --resolve` check). If they work, your router remembers the "not found" from
  before the record existed: wait a few minutes or restart it. `sudo curo-ctl doctor` checks this server's own DNS too.
- **The address does not open from another device**: check both are on the same network, and that the address is the one the
  installer printed. `sudo curo-ctl status` should say `core running`.
- **The time is wrong in reminders**: `sudo timedatectl set-timezone Europe/Bucharest` (your own zone), and
  `sudo timedatectl set-ntp true` so the clock stays right.
- **Something else**: `sudo curo-ctl logs core` shows what Curo itself says. Open an issue with those lines at
  https://github.com/istorie-petru/curodesk/issues.

## Removing Curo

`sudo curo-ctl remove all` takes Curo away with all its data, after asking. With Docker: `docker compose down -v` (the `-v`
deletes the data volume too; leave it out to keep your data).
