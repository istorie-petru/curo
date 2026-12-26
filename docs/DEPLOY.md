# Putting Curo on the Curodav server

Curo runs beside Curodav and never touches it: its own user (`curo`), folder (`/srv/curo`), port (8300) and sign-in
cookie, so Curodav keeps running and nobody is signed out of it. Curodav's data is only read.

Every command below goes into the server's console (Proxmox) as the usual user with `sudo`.

## 1. Let the server read the private repository (once)

The repository is private, so the server gets its own read-only key:

```bash
sudo install -d -m 700 /root/.ssh
sudo ssh-keygen -t ed25519 -N "" -C curo-server -f /root/.ssh/curo_deploy
printf 'Host github-curo\n  HostName github.com\n  User git\n  IdentityFile /root/.ssh/curo_deploy\n  IdentitiesOnly yes\n  StrictHostKeyChecking accept-new\n' | sudo tee -a /root/.ssh/config >/dev/null
sudo cat /root/.ssh/curo_deploy.pub
```

Copy the line it prints (`ssh-ed25519 ... curo-server`) into
https://github.com/istorie-petru/curo/settings/keys/new with any title. Leave "Allow write access" off.

## 2. Install Curo

```bash
sudo git clone -q -b dev git@github-curo:istorie-petru/curo.git /tmp/curo-boot
sudo /tmp/curo-boot/scripts/curo-ctl install
```

At "Set an admin username now?" press Enter: the import brings Curodav's account.

## 3. Bring Curodav's data over

```bash
sudo curo-ctl import --from /srv/curodav --dry-run
sudo curo-ctl import --from /srv/curodav --library=share
```

The dry run only reads and says what would come over and whether it fits. `--library=share` lets Curo read Curodav's
book library where it is instead of copying it (`--library=copy` makes Curo its own copy; `skip` leaves books out).
It asks once, stops Curo for the copy, starts it again and checks it.

Open `http://<server address>:8300/` at home (or over Tailscale) and sign in with Curodav's account.

## Later

- `sudo curo-update` brings new versions from the `dev` branch until Curo 6.
- The phone apps (Curo, Curosound, Curoread, Curocast, Purse) connect to `http://<server address>:8300` at home.
  Settings, Connections in Curo makes their pairing codes.
- Reaching Curo from outside (its own Cloudflare host) waits for the switch from Curodav: `curo-ctl network setup`
  refuses while Curodav owns the tunnel. See decisions.md, D12.
- Importing again later: `sudo curo-ctl import --from /srv/curodav --replace` keeps Curo's database aside, renamed.
