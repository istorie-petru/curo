# Curo's own package repository (plan, not published)

István's pick (2026-12-23): no Flatpak sandbox, not on the AUR. Curo for GNOME installs from Curo's own signed
repository on GitHub Pages, the same idea as the F-Droid repo for the phone apps.

## What it looks like for the user (Arch)

```
# once
sudo pacman-key --recv-keys <CURODAV KEY ID> && sudo pacman-key --lsign-key <CURODAV KEY ID>
printf '[curodav]\nServer = https://istorie-petru.github.io/curodav/desktop/arch/$arch\n' | sudo tee -a /etc/pacman.conf
# then, like any package
sudo pacman -Syu curo-desktop
systemctl --user enable --now curo-desktop.service
```

Debian/Ubuntu gets the same from `https://istorie-petru.github.io/curodav/desktop/debian` (a signed `apt` repo, `.deb`
built from packaging/debian).

## How a release would publish (needs István's go)

1. `makepkg` in packaging/arch on a clean chroot (CI), sign with the repo key (`gpg --detach-sign`).
2. `repo-add -s curodav.db.tar.gz curo-desktop-*.pkg.tar.zst` into the `arch/x86_64` folder of the gh-pages branch.
3. Debian: `dpkg-buildpackage`, then `reprepro includedeb stable` into `debian/`.
4. Push gh-pages (one commit per release, like the F-Droid repo).

Open before the first publish: its place on the `curo` repository's Pages, a repo
signing key (kept like ~/.curodav-signing/fdroid-repo.*, never in git), and István's go for both.
