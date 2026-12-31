# Curo's website

Home, Features with a page per plugin, Apps, Install, Roadmap, Releases, Privacy and About. The documentation is the
repository's wiki. Built by `build.py` (Python 3 standard library only) and published with GitHub Pages by
`.github/workflows/site.yml`, on every push to `dev` or `main` that touches `site/` and once a day for new releases.

```bash
cd site && python3 build.py dist     # SITE_URL=https://... sets the address used in links that must be absolute
```

- `content.py` holds the words: plugin pages, Privacy and About. `VOICE.md` says how Curo talks; read it before writing.
- `data/roadmap.json` is the Roadmap page (Now, Next, Later).
- Releases come from this repository's GitHub Releases: a release with APKs is a phone release, any other is a Curo
  release. `data/releases.json` keeps the last successful fetch for when GitHub cannot be reached.
- Plugin pages are named by the part (`tracker.html`); the plugin key's old address (`curotrack.html`) is a small page
  that points there. The build stops when a page other than Releases still uses an old part name (Curotrack, Purse...).
- `static/shots/` are screenshots of a demo account with made-up data (no real person's data, ever), in light and in
  dark mode (`name-dark.webp`), 1440×900 at scale 2 saved as WebP 1440 wide (780 for phone shots). `take_shots.py` takes
  them all from a running `./run.sh preview`; its seeded data still needs to look like a real week before the shots are
  retaken with it (Curo 7, issue #133).

Every page is a flat file in the output root, so relative links work under any path. The pages load nothing from other
sites, run no scripts and set no cookies; dark mode follows the system.
