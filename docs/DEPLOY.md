# Putting Curo on the Curodav server

Curo runs beside Curodav and never touches it: its own user (`curo`), folder (`/srv/curo`), port (8300), sign-in cookie and
public address, so Curodav keeps running and nobody is signed out of it. Curodav's data is only read.

Every command below goes into the server's console (Proxmox) as the usual user. Paste one block at a time.

## 0. Take a snapshot of the container first

A snapshot is the whole container as it is now, Curodav and its data included, so anything below can be undone at once.
In Proxmox's web page: pick the container, then Snapshots, Take Snapshot, name it `before-curo`. Or in the shell of the
Proxmox host itself (not inside the container), with the container's number, for example 101:

```bash
pct snapshot 101 before-curo --description "Before installing Curo beside Curodav"
pct listsnapshot 101
```

To go back to it (the container stops and returns exactly as it was; anything written since is gone):

```bash
pct rollback 101 before-curo && pct start 101
```

If Proxmox says the storage cannot take snapshots (a plain directory storage), make a backup instead:
`vzdump 101 --mode snapshot --compress zstd`, restored from the web page under Backups. For a virtual machine, not a
container, the commands are `qm snapshot` and `qm rollback`. Delete the snapshot after the trial week
(`pct delsnapshot 101 before-curo`): it grows as the container changes.

## 1. Let the server read the private repository (once)

The repository is private, so the server gets its own read-only key:

```bash
sudo install -d -m 700 /root/.ssh
sudo ssh-keygen -t ed25519 -N "" -C curo-server -f /root/.ssh/curo_deploy
printf 'Host github-curo\n  HostName github.com\n  User git\n  IdentityFile /root/.ssh/curo_deploy\n  IdentitiesOnly yes\n  StrictHostKeyChecking accept-new\n' | sudo tee -a /root/.ssh/config >/dev/null
sudo cat /root/.ssh/curo_deploy.pub
```

Copy the line it prints (`ssh-ed25519 ... curo-server`) into
https://github.com/istorie-petru/curo/settings/keys/new with any title. Leave "Allow write access" off. Then check it:

```bash
sudo ssh -T github-curo
```

It answers "Hi istorie-petru/curo! You've successfully authenticated". That is all it does.

## 2. Install Curo

```bash
sudo git clone -q -b dev git@github-curo:istorie-petru/curo.git /tmp/curo-boot
sudo /tmp/curo-boot/scripts/curo-ctl install
```

At "Set an admin username now?" press Enter: the import brings Curodav's account. The install ends with
"Installed and started curo.service" and lets home and Tailscale addresses reach port 8300 through the firewall.

## 3. Bring Curodav's data over

```bash
sudo curo-ctl import --from /srv/curodav --dry-run
```

The dry run only reads. It lists what comes over, what stays behind (backups, Vault, Captures, Pineart's pictures, Curodav's
Syncthing), which plugins will be on, and whether it fits on the disk. If it says it fits:

```bash
sudo curo-ctl import --from /srv/curodav
```

It asks once, stops Curo for the copy, starts it again and checks it. Curodav keeps running the whole time. The dry run says
how much it needs and about how long it takes. If the import stops (a full disk, a lost terminal), run the same command
again: it continues, keeping what is already copied, and asks for no `--replace` for its own half-done work.
`sudo curo-ctl doctor` names an import that stopped.

When a full copy does not fit and Curodav and Curo are on one disk, the import links instead of copying (the dry run's
"Files:" line says which, `--media=link` or `--media=copy` chooses yourself): songs, films, books and pictures from 1 MB are
hard links to Curodav's files and take no second place on the disk; databases, notes and settings are real copies.
Linked files stay Curodav's: Curo reads them, and a change Curo tries on one (a song's tags) is refused. Deleting in one app
leaves the other's file. Syncthing's `.stversions` folders stay behind. If the dry run says Curo's user cannot read some
files, run the command it gives.

The container cannot see how full the Proxmox thin pool really is, so a real copy over 20 GB (or a quarter of the free
space) waits for `--yes-big`: check `lvs` on the Proxmox host first.

The book library is copied, so the two apps never write one Calibre library at once. If the dry run says the copy does not
fit, use `--library=share` instead: Curo then reads Curodav's library where it is, but cannot add books to it.

Open `http://<server address>:8300/` at home (or over Tailscale) and sign in with Curodav's account and password.

## 4. Give Curo its own address outside home

```bash
sudo curo-ctl network setup
```

It sees that Curodav owns the Cloudflare Tunnel and leaves it so. It asks for Curo's own hostname and suggests one beside
Curodav's (Curodav on `app.example.com` makes it suggest `curo.example.com`); press Enter to take it. Then it:

- adds Curo's nginx site on 127.0.0.1:8380 and reloads nginx (Curodav's site on 8080 is not touched);
- adds one route for Curo's host to Curodav's tunnel, in front of the catch-all, keeping a copy of the old config
  (`/etc/cloudflared/config.yml.bak-curo-...`); if cloudflared refuses the new config, nothing changes;
- restarts the tunnel: Curodav's address pauses for a few seconds, nobody is signed out;
- adds the DNS record for Curo's host.

After a minute or two Curo is at `https://<Curo's host>/`. Curodav stays at its own address. Curodav's own
`curodav-ctl network setup` keeps Curo's route if it is ever run again.

## 5. Check

```bash
sudo curo-ctl status
```

`core`, `nginx`, `tunnel` and `public` should all say running. `sudo curo-ctl logs core` shows Curo's log if one does not.
`mirrors` says running when the one-way mirrors' SSH door is up (port 2222, home network only, D33): a paired desktop reads
Music, Books and Films from it with rsync. `firewall` lists 8300, the folder sync port and 2222 as open at home.

## During the trial week

- New things go only into Curo. Curodav still has everything up to the import and keeps sending its own reminders.
- Phone: sign in to the browser at Curo's address. The Curo phone apps pair from Curo's Settings, Connections.
- `sudo curo-update` brings new versions from the `dev` branch until Curo 6.
- Importing again (Curo's data so far is kept aside, renamed): `sudo curo-ctl import --from /srv/curodav --replace`.

## Taking Curo away again

```bash
sudo curo-ctl network remove
sudo curo-ctl remove core
```

The first takes Curo's route out of the tunnel and its nginx site away; Curodav's config is as it was before step 4. The
second deletes `/srv/curo` with all of Curo's data. Curodav is not touched by either. The DNS record for Curo's host stays in
Cloudflare until you delete it there.

## When Curo replaces Curodav

Take a snapshot of the container first (step 0) and keep it: it is the way back to the server as it was. Then:

```bash
sudo curo-ctl takeover --check
```

This only reads and lists what will change: Curodav's services (`curodav.service`, `curodav-watchdog.timer` and
`curodav-watchdog.service`, `curodav-piper.service`, `radicale.service` on an old Curodav; its Syncthing and its backups run inside
`curodav.service`), the hosts on its tunnel and where each will lead, its nginx site, the ports that come free, and how many files
Curo still shares with Curodav (the import's hard links, which still belong to Curodav's user).

```bash
sudo curo-ctl takeover
```

It asks for `yes`, then:

1. Writes Curo's redirects (`/etc/nginx/sites-available/curo-takeover`): each old app host (`pineart.<zone>`, `sound.<zone>`,
   `plack.<zone>`, `captures.<zone>`) answers with a redirect to its path under the main address (`/pineart`, `/sound`,
   `/curofinn`, `/pineart`).
2. Points every host of Curodav's tunnel that led to Curodav (127.0.0.1:8080 or :8000) at Curo's nginx (127.0.0.1:8380). It is the
   same tunnel: no new tunnel, no Cloudflare login, no DNS change. Routes to other services stay, and so does `curo.<zone>`.
   cloudflared checks the new config first; a tunnel that does not come back gets the old config and nothing else changes.
3. Switches off Curodav's nginx site (the link in sites-enabled; the file stays).
4. Stops and disables Curodav's services.
5. Gives Curo the files it shares with Curodav: their owner changes, nothing is copied, so tag edits and renames work. A book
   library that is still inside `/srv/curodav` (`import --library=share`) stays Curodav's.
6. Makes Curodav's main address Curo's (`DOMAIN_APP` in deploy.env, `PROXY_MODE=takeover`).

`/srv/curodav` is never changed or deleted, and Curo is never restarted, so nobody is signed out of it. Everything it changes is
written down first in `/srv/curo/shared/takeover/`. Running it a second time changes nothing. `curo-ctl status` then shows
`takeover  done  took over from Curodav on <date>`.

```bash
sudo curo-ctl takeover --undo
```

This puts it back from that record: the files' old owners, the tunnel's config as it was, Curodav's nginx site (Curo's redirects
go), and Curodav's services as enabled or running as they were. Curo keeps running at `curo.<zone>`. The record is kept as
`takeover.undone-<time>`. If the undo is not enough, roll the container back to the snapshot.

### All the way: Curodav removed

```bash
sudo curo-ctl takeover --final --check
sudo curo-ctl takeover --final
```

The first only reads. It shows the takeover above and then what goes for good, with sizes:

- `/srv/curodav`: the app, its data, its Syncthing, its backups and the library inside it.
- Curodav's library, files and backup folders, where its settings put them elsewhere.
- The leftovers of older work beside it: `/srv/curodav-*` (for example `curodav-books-rescue`) and `/srv/radicale` with its archive.
- Its unit files, its nginx site, `curodav-ctl` and `curodav-update`, `/usr/local/lib/curodav`, the watchdog's state, its cron,
  logrotate and sudoers files, and the `curodav` user and group.

It also says how much disk that frees. A song or book Curo shares by hard link stays on the disk: Curo keeps its link.

The second does the takeover if it has not run yet, then removes all of it. It asks for the word `remove`. Before anything changes,
it refuses, and lists why, when:

- Curo's book library is still inside a folder that would go (`import --library=share`).
- Curo's settings (`.env`, `deploy.env`) or its Syncthing configuration name such a folder.
- A link in Curo's data or library leads into one. Hard links are fine.
- Curo does not answer.

Once the takeover has run, files still owned by `curodav` in Curo's folders also stop the removal (the takeover hands them to Curo
first). Folders that hold Curo, or are inside it, are never removed: `/srv/curo` stays Curo's home, and the ports stay. A second
run does nothing. Afterwards `takeover --undo` refuses: only the container's snapshot brings Curodav back, so take it first. On
the Proxmox host:

```bash
pct snapshot 113 before-curo-6
```

and to go back:

```bash
pct rollback 113 before-curo-6
```

What changes for the people using it:

- Curo's address is the old Curodav one; `curo.<zone>` keeps working too. Curodav's sign-ins end with Curodav: sign in to Curo
  there with your Curo (formerly Curodav) account.
- The phone apps are Curo's own (`org.curo.sound`, `org.curo.pineart`, `org.curo.plack`, `org.curo.finn`, `org.curo.feeds`,
  `org.curo.purse`, `org.curo.mini`), installed beside Curodav's (`org.curodav.*`), not over them. One already signed in at
  `curo.<zone>` keeps working. To use the main address, change the server address in the app and sign in once. Curodav's apps are
  not looked after against Curo: uninstall them once Curo's work.
- Desktop folder sync keeps its pairing: the pipe answers on every Curo address, and the home address does not change.
- Phone push notifications belong to an address: allow them again in Curo's apps.
