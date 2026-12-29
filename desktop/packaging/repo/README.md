# Curo's own package repositories for the desktop (built, not published)

István's pick (2026-12-23): no Flatpak sandbox, not on the AUR. Curo for GNOME installs from Curo's own signed
repositories on GitHub Pages, the same idea as the F-Droid repo for the phone apps. Three packages: `curo-desktop`
(Secretary, Music and the background service), `curo-notes` and `curo-library`. They replace curo-curodemic,
curo-curonote and curo-curoread.

Signing key: "Curo packages", RSA 4096, fingerprint `96890AF1846DBC4577904A0CD136362C43302596`. Its keyring is
`~/.curo-signing/gnupg`, with copies in `~/Documents/Curo signing keys/`. It is never kept in git.

## Build

```
desktop/packaging/repo/build.sh            # into ~/.cache/curo-packages/site
```

The script needs makepkg and repo-add (Arch). The Debian side is written by `deb.py`, so it needs no dpkg or reprepro.
It produces:

- `arch/x86_64/`: `curo.db` (signed) and the three `.pkg.tar.zst` files, each with its `.sig`.
- `debian/`: `pool/main/*.deb` and `dists/stable/` (`InRelease`, `Release.gpg`).
- `curo-packages.asc`: the public key.

## Publish (needs István's go, and Pages, which needs the repository public or GitHub Pro)

The `packages` branch holds every package repository side by side: `fdroid/`, `arch/`, `debian/` and
`curo-packages.asc`. site.yml lays that branch over the website, so the repositories appear under
`https://istorie-petru.github.io/curodesk/`.

## What it looks like for the user

Arch:
```
curl -fsSL https://istorie-petru.github.io/curodesk/curo-packages.asc | sudo pacman-key --add -
sudo pacman-key --lsign-key 96890AF1846DBC4577904A0CD136362C43302596
printf '\n[curo]\nServer = https://istorie-petru.github.io/curodesk/arch/$arch\n' | sudo tee -a /etc/pacman.conf
sudo pacman -Syu curo-desktop curo-notes curo-library
systemctl --user enable --now curo-desktop.service
```

Debian / Ubuntu:
```
curl -fsSL https://istorie-petru.github.io/curodesk/curo-packages.asc | sudo gpg --dearmor -o /usr/share/keyrings/curo.gpg
echo 'deb [signed-by=/usr/share/keyrings/curo.gpg] https://istorie-petru.github.io/curodesk/debian stable main' | sudo tee /etc/apt/sources.list.d/curo.list
sudo apt update && sudo apt install curo-desktop curo-notes curo-library
systemctl --user enable --now curo-desktop.service
```
