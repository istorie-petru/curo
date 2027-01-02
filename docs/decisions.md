# Curo: decisions

Every change from Curodav 5.9 (dev 6cfc9878) to Curo, with how it was, what was good or bad about it, and why it changed.
Newest decisions last. István's own words are dated; the rest are the reasons the work took, open to his veto.

## D1. Start from Curodav's code, not from zero

- Before: the plan's phase 0 was a new skeleton (`rewrite/`), to grow plugin by plugin.
- Good: clean, small. Bad: months before it could open István's data; tonight's goal (23:15) was a Curo that uses all of the
  5.9.0 server's data in the morning.
- Now: Curodav's tested code (4,700 tests) is the scaffolding, and each phase rewrites one plugin properly. `rewrite/` stays for
  the plugin contract of the later phases. Everything touched is challenged, not copied as it was (István 23:24b).

## D2. Plugins decide what is visible; data never goes away

- Before: modules (notebook, library, finance, ...) switched routes on and off; a switched-off module answered 404 everywhere,
  the API too, and its workers stopped.
- Good: simple. Bad: one module could hold several things István sees as separate (the Library was books, films, music, games and
  feeds), and turning it off looked like losing data.
- Now (István 23:14, "plugins are all about what is visible, not what exists"): `plugins.py` lists the plugins, the pages each
  one shows (`PAGES`) and the old modules they switch (so old code keeps working). A hidden plugin's pages answer 404 and its
  things stay out of the web search, but the API, MCP and phone apps keep answering, and nothing is deleted.

## D3. Curo never reads Curodav's names or folders

- Before: Curodav read `CURODAV_X` and `CC_X` settings and looked in `~/.curodav`.
- Bad for Curo: a Curo on the same machine would have picked up Curodav's database and login by accident.
- Now: Curo reads `CURO_X` (copied to the `CC_X` names the old code reads), keeps data in `~/.curo` or `/srv/curo`, and its
  database is `curo.sqlite`. Data comes over only through `curo-ctl import` (D10).

## D4. Everything can be off, the secretary too

- Before: Home and the secretary were always there.
- Now (István 23:05, "when all is off, Curo is empty"): with every plugin off, Home shows "Nothing is on" with the way to
  Settings, Plugins, and the header stays (search, bell, avatar), so nobody is stuck.

## D5. A plugin brings what it needs and takes its users along

- Before (Curodav and tonight's first cut): turning Curotrack off was refused until each of its five players was off, one by one;
  turning a player on was refused until Curotrack was on.
- Bad: five round trips for the same end, the kind of friction István called out before (2026-11-09).
- Now: turning Curoread on turns Curotrack on too, and turning Curotrack off turns its players off too; a note says what else
  changed. Refused only when the server forces a plugin on (`CURO_PLUGINS`).

## D5b. Home without the secretary

- With Curodav (the secretary) off but other plugins on, Home opens the first plugin that is on (Curonotes' notebook, Purse,
  Curotrack...); "Nothing is on" shows only when nothing is.

## D6. One list on Settings, Plugins

- Before: the modules page and a separate "settings of each app" list above the switches, which pushed the switches off screen.
- Now: one row per plugin: name, one line on what it shows, its settings in the ⋯ menu while it is on, and a real switch.
  Habits and Contacts are rows under Curodav. Bold, left-border accents and explaining text stay out (canon rules).

## D7. Pineart, the Vault and Captures leave

- István 22:42: the Vault and Captures are dropped; Pineart is rebuilt as its own app (its own thread).
- Removed: their pages, routes, workers, settings, MCP tools, search kinds, phone pairing offers and tests. Pineart's tables
  (`art_*`) stay untouched inside an imported database, so Pineart's own import can read them later; nothing reads them in Curo.
- Pictures and Photos are plain folders in Explorer now, no longer filled by an app.
- Old Pineart and Captures phone tokens stay listed until revoked (so nothing breaks silently), but they are no longer offered.

## D8. Feeds and saved links become Curocast

- Before: Feeds lived inside Pineart (5.9.1 plan) with articles and bookmarks.
- Now (István 22:42 and 23:14, "articles stay in Curocast"): Curocast has its own page (`/curocast`, Unread, All, Saved, Links,
  Feeds), a reader pane, and Curocast's settings. Old `/feeds` addresses lead to the same view. Saved links lost their picked
  covers (that was Pineart's art). Podcasts come with the Curotrack phase. Curotrack will list the followed shows and sources
  (István 23:21); episodes and articles stay in Curocast.

## D9. Plack becomes Curotrack and its players

- Before: Plack with parts Books, Asiart, Video, Games.
- Now (István 22:55, 23:04, 23:21): Curotrack (`/curotrack`, everything tracked) and the players Curoread (books, comics, manga),
  Curofinn (anime, films, series), Curogame (games), Curosound (music). Old `/plack/...` addresses lead to the page that took the
  part over. Articles are Curotrack's and Curocast's, not Curoread's. The deeper rewrite (episodes and pages "if done right", play
  and skip counts, a real play = over 60%) is the Curotrack phase, last.
- The stored keys of the web apps stay "plack" and "sound", so an imported database keeps its addresses.

## D10. Data comes over with `curo-ctl import`, and Curodav is only read

- Curodav's database is opened read only and copied with SQLite's backup API: safe while Curodav runs, and the copy is
  consistent. Reading a stopped Curodav's database could leave root-owned `-wal`/`-shm` files that would stop Curodav from
  opening its own database; the import removes the side files it made.
- `--dry-run` reads only and prints what comes over, what stays behind and why, the settings carried, the size and the free space.
- A Curo database already there is never overwritten without `--replace`, and then it is kept beside, renamed.
- Paths that named Curodav's folders (in any table but the search indexes) are pointed at Curo's.
- Tested on a real 5.9.0 database (GitHub tag v5.9.0 plus its seed script): every page opens on the imported data.

## D11. What the import leaves behind

- Curodav's backups (Curo makes its own), the Vault (`*.kdbx`), Captures (`apps/`), Pineart's pictures (`libraries/Art`),
  restic, caches, and Curodav's Syncthing folder: its keys are Curodav's device, and two servers with one device id would confuse
  every paired computer. Syncthing is marked off in the copy; Curo's own uses other ports (8395, 22100) when turned on after the
  switch.
- Phone push subscriptions are dropped from the copy: they belong to Curodav's address, and both servers would otherwise send
  every reminder twice. Allowing notifications on Curo's address gives Curo its own.
- Settings that are about where Curodav lives or its own choices (database path, port, sign-in secret, modules) are not
  carried; the rest become `CURO_X`. Curo keeps its own sign-in secret.

## D12. Curo and Curodav side by side on one server

- Port 8300 (Curodav 8000, its previews 8100+), nginx 8380, `/srv/curo`, user `curo`, `curo-ctl` and `curo-update`.
- Own cookie names (`curo_session`, `curo_two_step`, `curo_media_*`): browsers send cookies to every port of a host, so with
  Curodav's names a sign-in to Curo would have replaced Curodav's cookie and signed István out of Curodav. Never log him out.
- `curo-ctl network setup` beside Curodav (2026-12-26, for the trial week): Curo gets its own host (suggested `curo.<Curodav's zone>`)
  as one more route on Curodav's tunnel, in front of the catch-all; its nginx site is added with a reload, nothing of Curodav's is
  removed, and a config cloudflared refuses or a tunnel that does not come back is put back. `network remove` takes only that route.
  Why not refuse, as before: a week living only on Curo needs it away from home and on the phone. `--take-over` stays the switch.
- Modules Curodav's .env forced on (CC_MODULES / CURODAV_MODULES) join the module switches in the copy, so their plugins stay on.
- The book library is copied by default (`--library=share` keeps one, read by Curo; `skip` leaves it out): both apps writing one
  Calibre `metadata.db` at once is how a library gets damaged.

## D13. curo-ctl is Curodav's ctl, trimmed

- Kept: install, update with migration dry runs and rollback, revert, backups, network, apps, extras, system watchdog, preview.
- Removed: Atlas (moved to Cphy), Radicale retirement (Curo starts after it), Captures' split and AI, Pineart's app host.
- Added: `import`. The branch is `dev` until Curo 6 (`CURO_BRANCH`).

## D14. Names and version

- The interface says Curo (Curodav stays as the secretary plugin's name), Curotrack, Curosound, Curocast, Purse.
- The phone apps were renamed with Curo (D15); the pairing link became `curo://` then, so a code made in Curo opens Curo's apps
  and never Curodav's.
- Names that devices and tools already know stay as they were: backup files (`curodav-<date>-<kind>.sqlite.gz`), the
  backup disk's marker, Syncthing folder ids (`curodav-home`), the pairing code's salt. Renaming them would only break pairings
  and restores for no gain anyone sees.
  Curo 7 renamed the backup files and the marker after all (D57), reading the old ones as well, so nothing breaks.
- Version 6.0.0-dev; the first stable is Curo 6 (István 23:14). The API contract (`api/kept.json`) was reset as Curo 6's.

## D15. The phone apps go with Curo, beside Curodav's

- Five apps, in `android/` of this repository (copied from curodav-sdk): Curodav Mini (the secretary's app, named after the
  plugin), Curoread (was Plack: books and the reader), Curosound (was Sound), Curocast (was Feeds), Purse.
  Pineart has its own project; Captures was dropped; Curotrack is not on the phone (23:14), so the phone's Plack is now the
  reader, Curoread.
- New application ids `org.curo.<app>` (the suffix is the server's app key, so pairing hands tokens over by package name as
  before). Before: `org.curodav.<app>`. Why: with the old ids a Curo build would replace the Curodav app on the phone, and both
  must run while Curodav is still in use. The Kotlin packages (`org.curodav.*`) stay: renaming them changes nothing anyone sees.
- Everything two installs could fight over is Curo's own now: the pairing link (`curo://pair`), the in-app links
  (`curo-notes://`, `curo-plack://` ...), the phone account type (`org.curo.mini.contacts`, the "Curo" account in Contacts and
  Calendar), the hand-over broadcast and its signature permission (`org.curo.action.PAIR`).
- Version: release 1 for Curo 6.0.0, and it needs a 6.0.0 server; a development server (6.0.0-dev) counts as 6.0.0, a 5.9.0
  Curodav is "too old", which is the right warning for a phone pointed at the wrong server. The update check and source links
  point at istorie-petru/curo (private: the check finds nothing and stays quiet).
- On the server the app is named Curoread on Settings, Connections (it was Curotrack). The API did not change, so the apps
  needed no other change to talk to Curo.

## D16. The desktop goes with Curo too

- `desktop/` (copied from curodav-gnome): the package is `curo-desktop`, the command `curo`, the Python package
  `curo_desktop`, application and D-Bus names `org.curo.*`, its folders `~/.config/curo`, `~/.local/share/curo` and so on,
  the background unit `curo-desktop.service`, its own Syncthing on 8486/22020 and the away pipe on 22021 (were 8484/22010/22011),
  the GNOME Calendar/Contacts sources `curo-calendar`, `curo-tasks`, `curo-contacts`, the keyring entries under "curo".
  Why: all of these are per computer, so Curodav's desktop and Curo's would otherwise share a config, a keyring entry, a
  Syncthing and a calendar, and one would undo the other.
- Kept: names the server writes and the desktop only reads (`@curodav` event uids, `curodavid` in sources.bib, the
  `curodav-music` Syncthing folder ids, `Music/.curodav`), for the same reason as D14.
- Desktop apps today: Curodav for Desktop (the window), Curodemic, Curodemic Text, Curosound. Curonotes and Curoread for
  Desktop are open (István 23:04).

## D17. Getting Curo onto the server

- The repository is private, so the server gets a read-only deploy key and an ssh alias `github-curo` (docs/DEPLOY.md).
  Before: the public curodav repository needed nothing. A personal token was the other way; a deploy key reads one repository
  only and can't write, and it never passes through a chat.
- `curo-ctl import` takes the empty database a fresh `install` leaves without asking for `--replace` (it is still kept aside).
  Before: the first import after install refused, a step every first-time user would trip over.
- `install` lets home and Tailscale addresses (192.168/16, 10/8, 172.16/12, 100.64/10) reach port 8300 when ufw is on.
  Curodav's `network setup` locked the host to ssh only, so Curo at home would have been unreachable without it. Nothing from
  outside is let in.
- `deploy/` (nginx, the tunnel, the firewall, Docker) now speaks Curo's ports: it still sent everything to Curodav's 8000/8080,
  which `curo-ctl network setup` would have pointed at Curodav after the switch.

## D18. The header's + follows the plugins

- With the secretary off, the + (a new task or event) is gone and `/quick/add` is "not found", like every page of a plugin
  that is off. Before: it opened a task form for a plugin that is off.

## Open, for the phases

- Collections in Explorer are still "automatic locations"; István wants real .md files where he picks the place (23:14).
- Curonotes vs Curodemic still share the old Notebook; the split (quick notes and journal vs lecture notes and articles) is
  phase 2 and 3.
- Highlights and "send to note" belong to Curodemic (23:14); today they still live in the reader.
- Curoread on the phone still shows films; they belong to Curofinn, which has no phone app yet.

## D19. Small fixes, keeping the Curodav look (2026-12-26)

István 08:22: "don't strive too far from the Curodav look ... just fix smaller aspects, settings etc". So no new look; these only:
- Settings home: the About text describes Curo (plugins), not Curodav's "one file, library". The "Apps" group is "Plugins", the name of the page it opens.
- Plugins page: the players (Curoread, Curofinn, Curosound, Curogame, Curocast) sit under Curotrack the way Habits and Contacts sit under Curodav, and show once Curotrack is on. Options get their own icons instead of an arrow.
- Profile: the Bio hint no longer mentions Pineart (gone from Curo).
- Notebook: Entries and Sources are Curodemic's. With only Curonotes on, the Notebook shows Notes alone, and those pages answer "not found".
- Purse is called Purse on its own pages too (header, settings, export); Curosound's search says Curosound.
- No broken pictures and no Pineart left: a banner whose file is gone (an import without files) counts as none, so the accent shows; Syncthing no longer offers a Pineart folder (an old one keeps working), Sound's cover picker has no Pineart tab, the profile menu and the storage list don't name it, and the OPML import returns to Curocast's settings. The Documents PDF language row shows only while Documents is on.
- Kept on purpose: Curotrack and its players stay out of the sidebar and open from the avatar menu (István 2026-12-24); the parts of Curotrack share one menu and their Home ends with "Elsewhere" (István 2026-12-23).

## D20. Curotrack tracks, its players read and play (István 2026-12-26)
- Curotrack is built like AniList: Home, Browse, then Collections. No Tracking, Library or Genres pages; their old addresses lead Home.
- Home is only what you hold: a shelf per kind of what is in progress ("Watching · Anime", See all opens that kind's collection), Recently finished, the year, Recent activity. No suggestions.
- Browse (#/browse, the old Search) is discovery from the sources: the kinds as chips, genres for anime and manga, trending and popular shelves, the source search. Every result shows its status when it is already held, and + adds it as planned.
- Collections: one built in per kind (Books, Manga, Comics, Anime, Series, Films, Games, Articles), shown when it holds something or is pinned. They are not stored rows: hidden, pinned, their order and each one's view are kept in app_meta (plack_lists), changed from the collection's ⋯ menu, never deleted. Then the user's own collections, hand-picked or by rules; rules can now combine kinds, ask for a keyword or genre, and a rating at least (a favourites collection is a rating rule; no new favourite field).
- The collection window is calm, rows only: Name, then "Add a detail" as the card's last row (the kit's vf-add-detail line; its menu holds the details and, while no rule is set, the rules); a collection with rules has "Add a rule" as the last row of its Rules card. A rule's × shows only while its row is pointed at; right click or long press offers Remove this rule. The only buttons are Done and the head's ⋯ and ×. Only the rules that are set show, each as one row in plain words ("Books, Series", "★★★★ or more") with its own remove; kinds are a checkable menu, the years one row. A hand-picked collection has no rules. The order is the page's Sort, not a rule row.
- Curotrack's Home (2026-12-26, after AniList): each block once and hidden when empty: a card of figures per kind (total, finished, mean score, hours read for books, episodes watched where videos are on the server) with a bar to the next round number; one In progress row across kinds; the six most held genres with a share bar; the ten authors held most (by entries, then mean score; a circle each, as Curosound's artists, cropped toward the top from the cover of their best rated entry since the server keeps no picture of a person, else their initials on a tint; the same circle on Authors, an author's page, search and the players' people panel; See all opens Authors; István 2026-12-26 after AniList's Staff row); Activity cards from the entries' own dates (added, started, finished), 12 at a time; Favourites (rated 80 and up) per kind. Recently added and per-kind shelves are gone. No figure the server does not hold.
- Curotrack's Browse (after TMDB): a banner with the first trending work (cover, a line of its summary, Add as planned); where the source lists trending per period (Open Library: today, this week, this year) one Trending shelf with a switch, otherwise no switch. No backdrops: the sources give covers only.
- One icon picker: a collection's icon uses the kit's look picker (cd-look) as tags, spaces and habits do, with no colours (it then reads as the icon's name). Curotrack's own picker is gone. In every look picker the chosen icon and the open category show in the selected colour, not a filled accent.
- A view never picked follows the size: a grid up to 24 entries, a list beyond; a picked view is kept for that collection.
- A collection groups its entries by status in the kind's own words (Reading, Read, Not tracked…); each group folds. List, table or grid per collection; sort, filter and Group by status in the header's panel.
- The players (Curoread, Curofinn, Curogame) have Home, Library with its kinds, Genres and collections; no Tracking, no suggestions, no status filter. Their Library shelves are by reading and playing (Reading now, Not started, Finished). An entry in Curotrack opens in its player ("Read in Curoread").
- One place is lit at a time, the deepest one you are in: the collection you are in, and an entry keeps the collection it was opened from. The lit place is the selected colour (accent 18%) with plain text and an accent icon in Curo's sidebar (expanded and rail), the Curotrack, Sound and Notebook sidebars, the Explorer tree and the avatar menu.

## D21. The players read and play; Curotrack tracks (2026-12-26)

István 10:28: "rethink how the Reader type pages are imagined ... a browse (downloaded only), adding, and collections that are
different ... reading as default, not all books are planned. Series should feel and work like albums in Sound." He said yes to this reading (10:41).
- Curoread, Curofinn and Curogame keep Curotrack's page frame but have their own sidebar: Home, Browse, then their collections. Tracking, Library and Genres stay in Curotrack (static/plack/players.js, players.css; plack.js only hands it what it draws with).
- Browse holds only what has a file on the server (games have none, so every game). The header + adds files as before.
- Collections belong to Curotrack or to one player (migration 193, `part`; set when made, never moved). One made before goes to the player that holds all its entries (a smart one: the player its Kind rule names); mixed or empty ones stay Curotrack's.
- "Reading" (Watching, Playing) is built in and fills itself: what you set In progress, or opened and did not finish. A downloaded book gets no status, so nothing is "planned" by being on the server. Planned stays a Curotrack status.
- A book series, a comic run or a film series (two or more of one kind with the same series name) is one cover in Browse, with the count on its corner. It opens like a Curosound album: big cover and title, one round button for the next one, then numbered rows with progress and ⋯. A TV show with episodes opens the same way, with season headings; its full details are one click away (info button).
- Fixed: the avatar menu marked Curotrack on /curoread, /curofinn, /curogame and Curo on /curocast. It now marks the app whose address you are on, and a player's own three rows are its settings, Browse and Collections.
- A player's Settings is its own page: Reading and its collections, then links to what it shares with Curotrack (genres, rating scale, sources, Library care, Curo's settings).
- István 10:47-10:48: Home goes on with three equal cards side by side, not one banner; series and shows share one table (#, Title, Year or Length, Progress) under a compact head with a small cover and the actions beside it.
- On the phone (2026-12-26): one code, two apps (`android/apps/plack`, flavours `read` and `finn`). Curoread keeps Plack's id so it updates in place; Curofinn is `org.curo.finn` with its own token in Settings > Connections. Tabs Home, Browse (only with a file or videos), Collections (Reading or Watching, then the app's own made on the web); a series and a show open as albums (season headings, numbered rows, one round button). Tracking stays in Curotrack. Curofinn has its own blue (brand.json `finn`, `CurodavApp.Finn`). The Kotlin client is generated from this repository's server again (webapp/scripts/build_api_clients.py writes android/core/sdk); Pineart's and Captures' calls left it, as they left the server. Open: collections are made on the web only.
- Open: a hand-picked collection shows its icon, not its first covers.

## D22. Curocast is a web app of its own (2026-12-26)

- Before: Curocast was a Curo page (base.html, the main sidebar, Unread/All/Saved/Links/Feeds as header tabs, a reader under the list).
- Now (István 10:29, "a different webapp page, not the same as Curodav"; plan and mockups first, he took every recommendation at 10:40):
  its own page like Curosound's and Curotrack's, on the same header bar, kit and look. Its sidebar has Unread, Saved, Links, the
  feeds by keyword (feeds without one listed by name), All feeds, Podcasts (later) and Settings; the list sits beside the article,
  which scrolls on its own; a phone shows the list, then the article, with Unread, Saved, Links and Feeds at the foot.
- Start page is Unread. An article shows the text its feed sends, with Read on the site; Curo fetches no full pages.
- The header's one + takes any address: a feed (or a site with one) is followed, any other page is saved in Links.
- Its settings (what new feeds start with, OPML import and export) are in the app; the address stays in Curo's Settings.
- Addresses are `#/`, `#/all`, `#/saved`, `#/kw/<keyword>`, `#/feed/<uid>`, `#/links`, `#/feeds`, `#/settings`; old `/feeds` links land there.
- Mockups and screenshots: project files curocast-app/.

## D23. Settings in the table look; Plugins in labelled groups; Calm header by default (2026-12-26)

- Before: every Settings section was a bordered card with lines between its rows and an UPPERCASE title; the Settings home was one
  such card; the lit header tab was a grey fill (calm) or an underline; the phone bar lit Settings on every settings page.
- Now (István 13:17, "follow the new table rules and highlight look rules"): a section has no box, a small grey title in normal case
  with one thin line under it, rows of at least 44px with no lines and an 8px gap, a grey tint with round corners on hover
  (rules K14). The Settings home is the same rows. The lit tab is the selected colour with plain text, no underline; Settings is never
  lit in the phone bar (the tab inside Settings is the one lit place). Windows opened from Settings keep their soft cards.
- Plugins (István 13:20): Curodav, Curodemic and Curotrack are labels, not switches. Under Curodav: Tasks, Calendar, Explorer,
  Habits, Contacts and Notes (Curonotes); under Curodemic: Academic, Documents, Notebook and Citation system; under Curotrack:
  Curotrack and its five players; Purse under More. Tasks, Calendar, Explorer (curodav) and Academic, Notebook, Citation system
  (Curodemic) are new parts that switch on their own (`plugins.Option`, with the modules each shows). A plugin made of parts is on while
  one of them is: the last part off turns it off, and one part on brings it back showing only that part.
- Header bar (István 13:17): Calm is the default; only an account that picks Banner keeps it (app_meta header_look = "banner").
- István 13:33: the header's Add has the bar's see-through look like its other buttons, and every sidebar button is only its icon,
  with no coloured square (apps and spaces alike); the lit one has the accent icon.
- István 14:45 ("why hasn't Academic and Teaching merged in this preview"): the merge marked a database only when it had Teaching
  classes to move, so a new Curo or a preview kept an empty Teaching page beside Academic. Now Teaching shows no page of its own while
  it holds no class of its own (`academic_merge.lives_in_academic`): no sidebar link, its home opens Academic, its programmes are listed
  there. A database with classes not moved yet keeps Teaching until the move.
- István 16:08 (Academic "doesn't look that good when the page is small"): I study, I teach and Soon left the column on the left of the
  week for a right side panel (K10b, resizable, its header button hides it). Below 1180px the panel folds away and the button opens it
  over the week; a click outside or Escape closes it (right_sidebar.js, `data-rsb-overlay`). Phones see the week first.

## D24. Curotrack has its own database and worker (István 2026-12-26)

István 13:14: "Remove the old library tables and build its own worker and database"; he said yes to the plan at 13:39.
- Before: Curotrack and its players read the Library's tables in Curo's database, and its long jobs ran as threads of the web app.
- Now: Curotrack's 18 tables (entries, editions, handles, ratings and criteria, kinds, progress log, collections, highlights,
  bookmarks, reading state and time, Find details answers, the book store, video files and places) live in
  `plugins/curotrack/curotrack.sqlite` beside `curo.sqlite`, with their own migration series from 1 (curotrack_db). Every connection
  attaches it as `track`, so SQL that names a table without a schema finds it there; the secretary files that still read it by SQL
  are the joints in tests/core/table_reach.json, which become API calls later.
- Migration 194 moves the rows (Curo's copy is the truth while it holds a table, so a move an update rolled back is replaced), checks
  count and keys per table, then drops the old tables; Curo's database is copied first. `python -m src.curotrack_move check` shows
  what would move; `revert --yes` puts the tables back for an older Curo. A database by another name gets its own Curotrack file.
- The automatic backups stay one file: Curotrack's tables are folded into the copy as Curodav kept them, and a restore moves them
  out again at its start. restic copies `plugins/*/*.sqlite` too; `curo-ctl import --replace` sets an old Curotrack file aside.
- The worker (curotrack_worker) runs while Curotrack is on and takes the queue in `track_jobs`: Library jobs of Settings (Calibre,
  Find details, the music scan), Library care, reading a changed Calibre library. Stop in the bell reaches it through the job row.
  Without the worker (tests, scripts) the work runs in the calling process as before.
- Not moved: Sources and citations (Curodemic, sources.bib), the highlight-to-note tables, Curosound's music tables (its own
  database next), the files on disk.

## D25. Spaces are views of Home, not sidebar links (István 2026-12-26)

- Asked: "retire groups from the sidebar and instead have them integrated as different views for home, only even then we could
  customize what spaces we want to become a view".
- Before: the sidebar listed the spaces under the apps (Curodav since 5.1.0), each opening its own page with Overview, Agenda and
  Board; Settings, Appearance, Sidebar could hide the whole Spaces section.
- Now: the sidebar holds only the apps. Home's header switch reads Home, then every space chosen as a view (deps.home_views); a
  space's page keeps its address (/groups/<name>) and its content, lights Home in the sidebar and the phone bar, and shows Home's
  switch with itself lit. A space's view chooses it: the group "Home" with Visible (Shown/Hidden) and Position, the same stored
  sidebar_show and sidebar_order, so the spaces that were in the sidebar are Home's views without a migration.
- Why: the spaces were a second list of places beside the apps, and Home is where the secretary's "what is on" lives; a space is
  that same picture cut to one part of life. Home never had Agenda and Board in its header, so a space shown as a view does not
  either (they stay at ?view=agenda and ?view=board); a space that is not a view keeps its own Overview, Agenda, Board.
- Many views scroll sideways in the header (phone and desktop), and the lit one is brought into sight (ui/kit/header.js).
- Update (István 2026-12-26 18:48, "rework a bit how spaces+home look"): a space shown as a view has Home's own layout (Events
  today, tasks due, Notes, Other reminders) cut to the space, in place of the older Overview with its small grey headings; its
  tags sit above as chips (All, then each tag) that narrow it further (?scope=). Its Notes list up to 8 of its notes, the latest
  opened then the latest changed; the Journal button stays on Home. With nothing on the left the page is one column. A space
  with a colour of its own shows it as a dot on its tab. Home's Notes heading no longer shows on a space with no notes.

Update (István 2026-12-26 19:58, "adaptive and modular, in one word smart"): Home is built from sections (secretariat.build):
Overdue (with its count), Events today (events already over fold into "N earlier today", the running one says "Now · until"),
Tasks due today, Tasks due this week, Habits, Next days, In progress, Coming up, Someday, People (a space's contacts) and Notes.
A section without rows is left out. The page holds about 26 rows shared by the sections present (4 to 10 each); the rest folds
into a grey "N more" row that opens a window with every row and a link to Tasks, Calendar, Notebook, Contacts or Habits
(GET /home/list/{section}). Coming up looks two weeks past Sunday, and past a quiet stretch up to four months until it has
three things (holidays, then exams): deadlines, exams, birthdays, days off and dated tasks, with "In 3 weeks" and the date.
Time-bound sections lead the first column, the others go to the shorter one; a page with fewer than six rows reads in one
column. Home shows the hour: a clear day ("Today is clear", the next thing, Add a task / Add an event / Write a note), a leisure
allocation (Pick a book, Pick a film when their players are on, Write in the journal, Quick note), a sleep allocation (rest, Note
it down, the first thing tomorrow); a new Curo says "A clean start". An empty space offers to add a task or a note, a thin space
offers the same under what it has. Not done: a Files section for spaces (nothing yet says which files belong to a space).

## D26. One database per plugin (István 2026-12-26, gap 3 of the 8 before Curo 6)

- Curotrack's way (D24) is now one helper, `plugin_db`, instead of a copy per plugin: a plugin describes its tables and its migration
  series once (`PluginDB`) and gets the file `plugins/<key>/<key>.sqlite`, the ATTACH under its key on every connection, the move with
  its checks, `check`, `revert`, and the fold-in the backups use. Curotrack runs on it unchanged (schema `track`, migration 194).
- Moved, each into its own file: Curosound (the 13 music tables), Purse (accounts, transactions, scheduled, limits), Curocast (feed
  sources, items, links, with migration 195's podcast columns), Documents (Texign's jobs), Curodemic (the 10 Academic tables,
  `sources`, the highlights `book_annotations` and the 3 highlight-note tables). The highlights leave Curotrack's file for Curodemic's
  (D28): `plugin_db.move_between` hands a table a plugin gave up to its new owner at a start (an empty one there is only dropped).
  `table_owners` names these owners, and `tests/core/table_reach.json` the files that still read them by SQL (they work through the
  ATTACH; they become API calls later).
- Stay in Curo's database, and why: the secretary (tasks, events, contacts, habits, time) and the shell (accounts, sessions, spaces,
  labels, notifications, search, sync, the change feed) — the change feed's triggers sit on tasks and events, and a trigger cannot
  reach another file. The notebook (`notebook_*`, notes' search, glossary/entries, `notebook_citations`): its rows are Curonotes',
  Curodemic's lecture notes and Documents' documents in the same tables, so it cannot go to one plugin without splitting rows; that is
  its own step. Pineart's `art_*` tables are left alone (Pineart is being re-added on its own).
- When: the other plugins move at the end of a start, after the modules' migrations (which made their tables in Curo's database),
  not in a numbered migration. Each move is two transactions that each write one file — rows into the plugin's file and checked, then,
  holding Curo's write lock, checked again and the old tables dropped — because a transaction across two WAL files is not atomic as a
  whole. A crash between them leaves Curo's tables, and the next start moves again. Checked = the same row count and every row's
  content (all columns, EXCEPT), not only keys. Both files are copied first (`*.before-plugin-move-*`). `app_meta`
  `plugin_db_moved:<key>` records the move; a plugin whose move fails is logged and keeps its tables in Curo's database (still found).
  An empty table made again in Curo's database after the move is dropped at the next start; one with rows is logged and left.
- Rules from now on: a moved plugin's schema change is a migration in its own series, never one of Curo's or a module's (a CREATE
  without a schema lands in Curo's database). Code that makes a table with CREATE ... IF NOT EXISTS at run time asks
  `plugin_db.owned` first (sources.schema does). "Does this table exist" asks `pragma_table_list`, which sees every attached file,
  not `sqlite_master`, which is Curo's alone (Academic and Sources checks were changed). A step that copies Curo's database to put it
  back on failure copies the attached plugin files too (`plugin_db.copy_attached`, the Academic merge). A plugin that is off keeps its
  file attached: off hides pages, not data.
- Tools: `curo-ctl plugins move --check [KEY]` (what is where, then the whole start tried on a copy), `curo-ctl plugins move [KEY]`
  (now, Curo stopped), `curo-ctl plugins move --revert [KEY]` (tables back into curo.sqlite for an older Curo; this version moves them
  out again at its next start); `python -m src.plugin_move` underneath, `python -m src.curotrack_move` kept.
- The automatic backups stay one file with every plugin's tables folded in; restic copies `plugins/*/*.sqlite`; `migrate check` and
  the backup rehearsal take the plugins' files along; `curo-ctl import --replace` sets every plugin file aside and the import's first
  start fills new ones.
- Tried on a copy of István's Curodav database (read through a read-only connection, never written): the dry run changed nothing; the
  start moved every table and each plugin's rows matched Curo's right before the move (rows and content); revert put them back with
  integrity ok and the next start moved them again; a second start moved nothing.

## D27. Curocast plays podcasts; Curotrack lists the shows (2026-12-26)

- Before: Curocast's sidebar showed "Podcasts, later" (D8); a podcast's feed was read as articles without its audio.
- Now (István 2026-12-26, gap 4 of the Curo 6 pitch, "start these and finish them"): a feed whose items carry audio is a podcast
  (`feed_sources.kind`), found the same way as any feed: the header's + or Follow a podcast. Its episodes stay in Curocast, apart
  from the articles: Unread, Saved, keywords, Mark all read and the phones' /api/v1/feeds articles never show them. Migration 195
  adds the columns (podcast_columns, safe twice).
- The podcasts read as the feeds (István 2026-12-26, layout B from mockups, because the first Podcasts page moved the title and had a
  play button on every row): the sidebar has a Podcasts group like Feeds (New episodes, then each show with its new count), and New
  episodes and a show are lists like Unread, day by day, in the same list column. An episode opens beside the list like an article,
  with the one Play (Go on, Pause, Play again) there. With nothing open, New episodes shows the
  episode to go on with and a show shows its picture, words and a Play. What to show on New episodes: new, in progress, saved, all.
- One rule for all of Curocast (István 2026-12-26): a click is not reading. What was opened or played is seen (`feed_items.seen`,
  Curocast's migration 3): no dot, not counted, still listed as unread. Read is set by hand (Mark as read, Mark all read, Mark heard)
  or, for an episode, by hearing past three quarters of it (it was: less than 30 s or 5% left). Marking unread or New again makes it
  call again. "No episode stays new" only quiets. /api/v1 items carry `seen` too, and the Android Curocast app opens an article as seen.
- Collections (István 2026-12-26, for many news feeds and podcasts): one stream from several sources, articles and episodes together,
  newest first (src/feeds_collections.py, Curocast migration 4). A source may sit in several collections (picked on a card over one
  each). They took the keyword folders' place: each keyword in use became a collection, an OPML import files new feeds by folder the
  same way; the keyword stays on the source for the API and the OPML export. "Play the new episodes in order" plays the collection's
  episodes not heard, oldest first, one after another; playing anything else by hand ends that turn. Mark all read in a collection
  reads its articles and only quiets its episodes (an episode is read by hearing it). Every add sits in the header's + menu.
- The player sits at the foot of every Curocast place: back 15 s, play, ahead 30 s, where it is, speed (kept on the browser), lock
  screen keys. Where it stopped goes to the server every 15 s, on pause, after a jump and when the page closes, so another browser
  goes on from there. Heard = past three quarters (read then too); at the very end it starts at 0 again.
- The audio comes through Curo (`/curocast/data/episodes/<uid>/audio`, Range passed on): the page's rules allow media from Curo
  only, the host never sees the browser, and each hop must be a public address. Nothing is downloaded to keep; the show's picture is
  kept once in `plugins/curocast/covers/`.
- Curotrack lists each show followed as an entry of kind Podcast, In progress, its progress = episodes heard of those kept (the one
  count Curotrack shows as typed, because Curocast keeps it true). Unfollowing marks it Dropped, following again takes the same entry
  up. Curotrack's "Listen in Curocast" opens the show.
- Left for later: podcasts in the phone app (the typed /api/v1 FeedSource does not carry the new fields yet), episodes kept offline,
  podcast search (a directory would mean a third-party service).

## D28. Highlights are Curodemic's (2026-12-26)

István 2026-12-25 23:14: "Curodemic owns highlights, citing and sources; highlighting in the readers stays possible, sending to a
note only when Curodemic is on". It was gap 5 of the "8 things before Curo 6" (2026-12-26: "start these, and finish them").
- Before: the reader wrote every highlight into the book's "Highlights: <title>" note and showed "Copy with citation", "Cite as", the
  note switch and "Cited in" whatever was on. Curodemic had no place that showed highlights; only the note editor's picker listed them.
- Now a reader (web and phones) always highlights. While Curodemic's citation system is off, nothing goes into a note, the reader shows
  "Copy" instead of "Copy with citation" and has no About tab (Cite as, Reference, Highlights note, Cited in), and /notebook/highlights
  answers "not found". While it is on, a new highlight goes into its book's note as before (phone highlights too now, once even when
  sent twice), and one made while it was off is sent by hand: "Send to its note" in the reader (popover and row menu) or the send
  button on the new Notebook > Highlights tab (after Sources). That page holds every highlight grouped by book, searches quote, note
  and title, filters by colour and "Not in a note yet", and a row opens the book at it (`?highlight=<uid>`). "Remove highlight and its
  quote in the note" shows only for one that is in the note. The editor's picker moved to /notebook/highlights/pick.
- Where the rows live: the highlights (book_annotations) go into Curodemic's own database with its other tables, by the one-database-
  per-plugin move (plugin_db, D26), not into Curotrack's. book_annotations.py and book_highlight_notes.py are Curodemic's files.
- Why: highlights are study material, so their notes and citing belong with sources and citations; Curotrack keeps the lists, Curoread
  the reading.
- Update 2026-12-26 22:27, István: "The highlights and sources should be in the same place, a source can be created automatically after
  a highlight is made, and it appears attached to it." Now a highlight made while Curodemic is on makes its book's source from the
  Curotrack entry when it has none (even for a book opted out of the note); books highlighted while it was off, or brought by the
  importer, become sources when Sources opens. The Highlights tab is gone: Sources counts each source's highlights on its row, its Show
  filter ("With highlights", "Highlights not in a note yet") and a colour filter put each source's highlights under it, and a source's
  window lists its highlights. /notebook/highlights leads to Sources with highlights shown.

## D29. Installable by a stranger (2026-12-26)

Gap 2 of the Curo 6 pitch: the only way in was a Debian 13 server, a terminal and a deploy key. István picked: the repository
goes public when Curo 6 ships, so everything below points at the public address now and works for strangers from that day.
- One line, `curl -fsSL https://raw.githubusercontent.com/istorie-petru/curo/HEAD/scripts/install.sh | sudo bash`, checks the
  machine (system, systemd, 64-bit, memory, 3 GB free), fetches Curo, runs `install --guided` with the questions read from the
  keyboard (the script itself came down the pipe), turns on the system's security updates and prints the address. Run again,
  it changes nothing. Before: clone by hand, then `curo-ctl install`, whose questions a piped script could not even ask.
  `HEAD` in the address is whatever the default branch is, so the line stays right when main takes over from dev.
- The sign-in is made before Curo listens: a machine on the internet never shows an open setup page to whoever comes first.
  With nobody at the keyboard, `CURO_USERNAME`/`CURO_PASSWORD` give it (`install --user= --password-env=`; the password never
  goes on a command line, which anyone on the machine can read).
- Ubuntu 24.04 and newer are supported beside Debian 13: most rented servers and beginners' machines run Ubuntu, and nothing in
  curo-ctl was Debian-only except the security-updates origin, which now names Ubuntu's too.
- Calibre and LibreOffice (well over a gigabyte) come only with `library install`. Before: every install and update pulled
  them, though the guided question said book tools were optional; a secretary on a Raspberry Pi waited for them.
- A fresh install no longer prints the "curo-ctl now works part by part" news meant for Curodav's old flag forms, nor a full
  status dump, and the health check's wait no longer shows raw curl errors.
- Fixed on the way: on hosts with `fs.protected_regular=2` the first install died writing `.env` (root may not open a file the
  app user owns in the sticky shared folder); it is now written aside and put in place, and an empty `.env` left by a cut
  install is made again.
- Docker: the image is `ghcr.io/istorie-petru/curo` (it still published as `curodav`), for amd64 and arm64 (Raspberry Pi, most
  NAS boxes), with tzdata so `TZ` sets the reminders' time zone, a health check, and its data in `/data/curo.sqlite`. Before:
  compose pulled an image that never existed. The ghcr package must be made public with the repository.
- The setup and sign-in pages show the Curo icon (the `command` icon they asked for was never in their page, so the heading
  had an empty gap) and the account's accent colour (they were blue while the app is green). Setup says "Welcome to Curo".
- The first-visit guide links only to what is on: it pointed a fresh Curo at the Library, Plack and Academic, all off, so
  three of its four rows opened "not found". It now has Plan your day, Write a note, Choose what Curo shows (Settings,
  Plugins) and Connect your phone, plus books and Academic when their plugins are on.
- docs/INSTALL.md is the guide for someone who has never run a server; README starts with the one line.

## D30. Pineart is a Curo plugin again (István 2026-12-26)

- Before: D7 took Pineart out of Curo to become its own app with its own accounts (Pineart 2.0, built 2026-12-25 and 26, never
  deployed), and Captures was merged into it as photos.
- Now (István 16:14, "we fully drop again multi user. we will accept curo get a bit heavy again. we will not keep pineart on it's own";
  16:15 "start migration"): Pineart is a plugin under More, beside Purse, for one person, on Curo's sign-in. There is no standalone
  Pineart and no extra accounts. What changed against Curodav's Pineart:
  - Photos: HEIC and camera RAW are kept as they came, with a JPEG shown beside them; when, with what camera and where a photo was
    taken (places from a GeoNames list beside the code, nothing leaves the server); a near-copy found on upload offers "Review" in
    the Duplicates window. Migration art:004_photos.
  - Collections: the feed and the boards of one tag, Art, Pictures and Inspiration to start; one place lit in the sidebar; a
    collection is a page of its boards then its pictures; a photo with camera details gets the Pictures tag. Migration art:005.
  - Settings > Feed shows only: the Feed keeps pictures with any of the tags chosen (per browser).
  - Links and articles stay Curocast's (D8): Pineart has no Articles, Bookmarks or Links pages and no link calls.
- The art_* tables stay in curo.sqlite (as Curodav kept them, so an imported database already has them); its own database
  comes with the other plugins' (plugin_db, D26). `curo-ctl import` brings `libraries/Art` over again.
- Not brought back yet: the phone app (not in Curo's Android apps, so not offered for pairing), search and MCP hits for pictures,
  the picture picker of other pages.

## D31. Web apps live only under Curo's address (István 2026-12-27)

- Before: each web app (Curotrack, Curosound, Curocast, Pineart) could have a host name of its own, given in Settings, Web
  apps or by `curo-ctl apps add sound sound.<domain>`; `deploy.env` kept it as `APP_<KEY>` and `EXTRA_DOMAINS`, the tunnel
  routed it, the app opened that host at the app's page and counted it as a local name for sign-in.
- Now (14:39, "remove the posibility to have pineart for example a different domain, all sit under /pineart"): one address,
  each app a path under it (`/curotrack`, `/sound`, `/curocast`, `/pineart`, `/curoread`, `/curofinn`, `/curogame`). Gone:
  the Address row in Settings, Web apps (it shows where the app opens), `curo-ctl apps add` and `apps remove` (`apps` lists the
  paths), `APP_<KEY>`, `EXTRA_DOMAINS`, the host-to-app redirect, and `scripts/web_app_address.py`. `curo-ctl import` drops
  the addresses kept by Curodav; `curo-ctl adopt` and `network setup` take routes of such hosts to Curo out of the tunnel.
- Curodav's own hosts on a shared tunnel (pineart.example.org) are Curodav's and stay.

## D32. The Calendar's views carry Academic's right panel (István 2026-12-27)

- 14:45, "steal the accademic's page sidebar and port it acordingly to the calendar pages, for all the three views there": 4 weeks,
  Plan and Week have Academic's panel (the kit's side panel, K10b: `--side-w` wide, drag edge, header button; below 1180px it folds away and the
  button opens it over the grid). Plan and Week keep their sheet from the bottom bar on a phone.
- In it, on every view: the month to jump from (each day opens the same view there, a picked tag filter stays) and Today (the
  next event still to come, events, tasks due, overdue). Plan and Week keep All day, Time and Habits under them; 4 weeks lists
  what is soon after today. Built from what the view read (calendar_side.py): no query more while today is on screen.
- Filters stay out of the panel: the search bar is becoming the place for them.

## D33. Music, Books and Films go one way by rsync; volumes sync both ways with Syncthing and hold no songs or films (István 2026-12-27)

- 16:32, "Rsync yes, especially for anything that is one way too. Syncthing for custom volumes, that work both ways, and contains
  no database (so normal files, md txt etc). Add a rule to never allow mp3 or mp4 on these volumes or the explorer. Streaming
  baked in all the apps so they work flowless, and at the highest quality if posible". Syncthing's single connection gave a
  first copy of 122 GB of Music at about 40 MB/s; rsync over SSH runs at the disk's or the network's speed.
- **The door**: Curo's own sshd instance, `curo-mirror-sshd` on port 2222 (the machine's sshd is not touched), its own ed25519
  host key, keys only, one user `curo-mirror` whose login shell is `mirror-serve`, ufw open only from 10/8, 172.16/12,
  192.168/16 and 100.64/10. curo-ctl sets it up at install and on every update (scripts/ctl/mirror.sh, deploy/mirror/).
- **Keys**: the app never writes an authorized_keys file. It keeps {computer: ed25519 key} in data/mirror/keys.json; the
  root-owned `mirror-keys` (AuthorizedKeysCommand) writes each line itself: home ranges only, `restrict`, `mirror-serve <computer>`
  as the only command. A computer sends its key at pairing (`rsync_key`) or later (POST /api/v1/sync/rsync/key, signed); removing
  it removes the key, and the door refuses it at once.
- **Reading only**: `mirror-serve` takes music, books or films, finds the folder in data/mirror/modules.json (the folders
  syncthing_service.target shares: Music, Books, Videos), accepts it only inside Curo's data or files folder, and runs
  `rrsync -ro` there. Any other name, a write, or another command is refused; a missing or empty folder exits 77 with
  "curo: module unavailable", which a computer takes as a hard stop (never a reason to delete its copy).
- GET /api/v1/sync/rsync gives each mirror's files, bytes and newest change, so a run knows what it should bring and stops before
  deleting far more. Once a computer has a key it leaves the Syncthing folders of Music, Books and Films (its files stay);
  desktops that never sent one keep them.
- **No songs or films in α, a volume or Templates**: upload, copy, move in and a rename to such a name are refused with where they go
  (Sound or Curotrack, Import); Syncthing's patterns for α and every volume pass none either way (added to the patterns of folders
  shared before). Songs and films there already stay, are listed, and may move inside the same α or volume or go to their app.
- **Streaming**: the API sends the original song, film (`original=true`) and book with Range, Content-Length and no gzip; nginx
  no longer spools a film to its temp files before sending it. Sound on the phone plays the copy on the phone and else streams the
  original; Plack streams the original and asks for the repackaged copy only when the phone cannot play it.

## D34. A fresh install is checked first and a server can examine itself (István 2026-12-27, "Fix everything we identified")

- **Before anything is written** (`curo-ctl install`): under 1 GB of memory or 4 GB of free disk it stops with how to give the
  machine more (`pct set`, `pct resize`); under 2 GB (3 GB beside Curodav) or 10 GB it warns and installs. The memory cap
  (10-limits.conf) is written by the update the install runs, before Curo first starts.
- **Differences-only backups start only when Start is pressed** in Settings, Backups, on every install, not only after the import:
  their first snapshot reads and writes every file. A server whose repository already holds snapshots counts as started.
- **An import always resumes**: a mark (`.import-running`) says where it was; the same command continues, writes only what is not
  in place, sets Curo's earlier database aside once and asks no `--replace` for its own work; stopped in Curo's migrations, it
  runs only those. The dry run says what is in place, what it needs, and about how long it takes (80 MB/s, 1,500 files/s).
- **`curo-ctl doctor [--fix]`**: settings for curo.service that curo-ctl did not write (`systemctl set-property` leaves them in
  system.control, where they beat the limits), day-old temporary files, an import's staging copy with nothing to continue,
  upload parts never finished, the firewall missing 8300, the folder sync port or 2222, and DNS (no server, github.com not
  found, the address public but still "not found" here). Settings files go to /var/backups/curo-doctor with how to put them back.
- **`network setup` ends with the check from outside**: `nslookup <host> 1.1.1.1` and `curl --resolve`, and why a router may
  remember "not found" for minutes.
- **The away pipe asked without Upgrade gets the plain 404**, never the sign-in redirect (a5c963b fixed nginx; this keeps a
  proxy's mistake from looking like a sign-in problem).

## D35. No Curogame: games are only tracked, in Curotrack (István 2026-12-27)

- **Curogame was a design oversight**: games are not played in Curo, so there is nothing for a player to do. The plugin, its page,
  its settings page, its sidebar entry and its row on the Plugins page are gone. A stored choice that names it is read without it.
- **Every game stays**: entries, ratings, hours and covers live in Curotrack's database as before, under its Games collection.
  Collections that belonged to Curogame are listed as Curotrack's (plack_collections.GONE_PARTS). `/curogame` and the old
  `/plack/games` lead to Curotrack.
- **Steam is a Curotrack source**: Settings, Plugins, Curotrack, Online sources lists it with the others (title, year, studio and
  cover from the Steam store, no key). SteamDB has no public interface; IGDB would need a Twitch developer key.
- **The phone players never show games** (Curoread used to show them while Curogame was on).

## D36. Curo replaces Curodav with one step that can be undone (István 2026-12-27)

`curo-ctl network setup --take-over` only skipped beside mode and ran the stand-alone path (a new tunnel and a Cloudflare login).
`curo-ctl takeover` replaces it:

- **The same tunnel.** Curodav's hosts lead to Curo's nginx on 8380. Its old app hosts redirect to their path under the main
  address. No tunnel, login or DNS record is made.
- **Nothing of Curodav's is deleted.** Its services are disabled, its nginx site is unlinked, and `/srv/curodav` stays as it is.
  The files the import hard-linked change owner only.
- **Everything is written down first** (`shared/takeover/`), so `--undo` puts back every piece. The container snapshot remains
  the last way back.
- **Curo is not restarted.** Nobody is signed out of it, and the address only pauses while cloudflared restarts.
- **`--final` goes all the way** (István 2026-12-27: "I want a full migration, that could be saved only by the snapshot"). After the
  takeover it deletes Curodav, its leftovers beside it and its user, with the snapshot as the only way back. It checks first that
  nothing of Curo leads into what goes: a shared library, a setting, a link, or a Syncthing folder. It asks for the word `remove`.

## D37. A plugin's tables are read only by the plugin's own code (MG-3, 2026-12-28)

- Before: 49 places in 31 files read another plugin's tables by SQL (`tests/core/table_reach.json`). They worked because every
  plugin database is attached to one connection, but they tied the plugins together and would break once a plugin moves (MG-1).
- Now none do, and `table_reach.json` is empty, so a new one fails `tests/core/test_table_reach.py`. The rest of Curo asks:
  - **Curotrack**: `curotrack_interface.py` (editions, whether an entry exists, counts, titles, kinds and spaces, a space renamed,
    the old handles for the migrations before 186), `curotrack_history.py` (an entry's undo snapshot), `db/citations.py` (the
    entry functions that were in `db/notebook.py`).
  - **Curodemic**: `academic_interface.py` (class series and exam events, a slot, readings, period shelves), `academic_history.py`
    (the undo snapshots of semesters and disciplines, out of `api_history.py`), `sources.handles` and `sources.plack_entry_merged`,
    `book_annotations.exists`.
  - **Purse** `finance.counts` and `account_uid_named`, **Curocast** `feeds.link_cover` and `picture_gone`, **Pineart**
    `art.sensitive_tag_names` and `art.counts`, **Curosound** `music.find_songs`.
- Some files belonged to the plugin all along and are now counted as its own: `api_media.py` (Curotrack), `explorer_music.py`
  (Curosound), `study_page.py` and `citation_handles.py` (Curodemic).
- Calls between plugins are plain Python calls into the owner's functions, not HTTP: in-process, as fast as the SQL was. In MG-1
  these files become `plugins/<key>/interface.py`.

## D38. A new database starts from Curodav 5.9.0's schema in one step (CQ-4, 2026-12-28)

- Before: a new database ran all of Curodav's migrations, 1 to 189 (94 of them, in 14 `migrations_*.py` files), and `init_schema`
  ran about 70 upgrade steps for databases older than the runner (columns added, old NOT NULLs relaxed, labels turned into
  spaces, contacts' old phone and address columns), on every start. Only a database from before Curodav 5.9.0 needed any of it.
- Now `src/baseline.sql` is the schema those migrations leave on an empty database. A new database is made from it with 1 to 189
  recorded as applied, then runs Curo's own migrations from 190. The upgrade code and its tests are gone.
- Checked: a new database made the new way and one made the old way have the same tables, columns, indexes, triggers, rows and
  folders, in Curo's file and in every plugin's. A database the old code made opens with nothing to do.
- A database without all of 1 to 189 is older than Curodav 5.9.0 and is refused, untouched, with that said. István ran
  `curo-ctl takeover --final`, so no such database is left to upgrade. The numbers stay known, so a database that has them is
  not taken for one from a newer release.
- `baseline.sql` is never edited: a change to the schema is a new migration, as before.

## D39. Entries, the glossary and a note's citations are Curodemic's (MG-2 part 1, 2026-12-28)

- The citation system's entries (kinds, fields, subjects, sections, references), the entries a note mentions and the sources it
  cites live in `plugins/curodemic/curodemic.sqlite` (Curodemic migration 2), with the entries' search index. Their code is
  `db/entries.py` and `entries_history.py`; `db/notebook.py` keeps only what every note has.
- Why: these rows mean something only with Curodemic's citation system; with them in the shell, Curonotes and Documents carried
  tables they never use, and the shell named a plugin's data. The notes themselves move in part 2.
- A Curodemic that already had its own database before this gets the new tables joined in once (`PluginDB.joined`, a marker per
  table): copied, compared row for row, then dropped from Curo's file, as every move since D26.
- The search index is made in the database its table lives in (`search_index.schema_of`), so the shell keeps one search without
  knowing where a plugin's rows are.

## D40. The phone apps call the server only through the generated client (MG-5, 2026-12-28)

- The SDK's last hand-written requests (browse and search for new things, adding one, the profile, the bell, a contact's photo, a
  note's text, saving a note, the names, a note's picture, Plack's library page) are the generated client's calls now. The
  contract already carried what had kept them apart (a block's id, a collection's `part`); the picture routes gained an optional
  `v`, the version a cache keys on.
- Left hand-made on purpose: streams written straight to a file (a book, a file download, an upload in parts) and the addresses a
  player or an image loader opens (songs, videos, covers), which are URLs, not calls.
- Songs and videos are named by their uid in every call and address (`Track.ref`, `VideoFile.ref`, the uid or, in a copy kept
  before it came, the number), so the numbers can leave the API (MG-4).

## D41. Songs and videos are named by uid only (MG-4, 2026-12-28)

- The API no longer sends the numbers beside a song's or a video's `uid` (`id`, and `ids` beside `uids`), and no longer takes
  them in an address or a body: a number is 404, as a uid nobody has. The numbers stay inside the server, where the tables join
  on them. `stable_ids.outward` takes them off an answer at the routes; `stable_ids.named` puts the uid in the number's place.
- Why now: Curo 6 sent both for one release, as planned, so the phones could move first (D40). The phone apps of this release
  name songs and videos by uid and read no number; they are installed with the server, so no phone is left asking by number.
- `api/kept.json` lists the 14 answer fields under "removed" with this reason. The hub's own Explorer pages
  (`/music/track/{n}/...`) are not the API and keep the number.
- Not done here: the second half of the issue, one name for a field that two endpoints spell differently. It needs a list of
  such fields first; none is known to break anything.

## D42. A phone's token ends only after 400 days unused (AP-6, 2026-12-28)

- A personal token (each phone app's, a script's) stops working once it has gone `IDLE_TTL` (400 days) without a call; each
  call starts the wait again. A phone in use is never signed out (the rule that István is never logged out holds), and a
  phone lost in a drawer stops opening the account by itself. 400 days matches the connector's rolling refresh, so an app
  opened once a year keeps working.
- The rest of AP-6 was already there: the phones keep their token encrypted with the Keystore (AN-10), every app is in
  Romanian, and failures go through one calm page and status line (AN-7, AN-11). The developer registration is dropped: the
  apps are installed with adb and from the F-Droid repo.

## D43. Curonotes holds every note (MG-2 part 2, 2026-12-28)

- István's pick: every note, its fields, links, pictures, versions, files index, folder pages and search index live in
  Curonotes' own database (`plugins/curonotes/curonotes.sqlite`, src/curonotes_db.py, migration series from 1). Curo's
  database gives the tables up once, at the end of the first start of this version, by the same copy, compare and drop as the
  other plugins (D26). A lecture note still opens in Curodemic's full editor; Curodemic and Documents now need Curonotes, so
  turning one of them on turns Curonotes on.
- The shell's schema no longer makes any note table (db/schema.py, notes_files, note_versions, note_templates), since an
  unqualified CREATE always lands in Curo's database. The builtin fields are seeded after the plugin files are attached.
- The search index moved with the notes (src/note_search.py), its triggers in Curonotes' file; search_index re-exports it.
- Nothing outside Curonotes reads its tables by SQL any more: the API, history (note_history.py registers itself like
  entries_history), backups, data checks, tag renames, the Explorer and Curodemic's Academic and Teaching ask
  src/notes_interface.py. table_reach.json stays empty.
- Snapshots: a restic snapshot's database, when opened for a window or a restore, now has the snapshot's plugin databases
  folded in, as the automatic backups' files already did, so a note can still be brought back from one.

## D44. Plugins get folders inside webapp, Purse first (MG-1, 2026-12-28)

- A plugin's code moves into `webapp/src/plugins/<key>/`, as István asked (plugin folders inside webapp/, not the rewrite/ tree).
  The plugin switches that were src/plugins.py are now the package's `__init__.py`, so `from . import plugins` still works.
- Purse is first: purse_db, finance, finance_pages, finance_stats and routers/finance became plugins/purse/db.py, finance.py,
  pages.py, stats.py and router.py. table_owners gives Purse `plugins/purse/*.py`. Curocast followed (db, feeds, feed_parse,
  collections, podcasts, router, api), then Curosound (db, music, explorer, the music_* parts without their prefix,
  music_tags as file_tags, routers sound/music/api_music/api_music_care as router, music_router, api, api_care), and Documents (documents_db as db, the texign package as
  plugins/documents/texign; its worker still starts as `python -m` from webapp/), and Pineart (art, collections, edit, images, photos, places,
  router, api; the places list stays in src/data), and Curonotes (every note file: the notebook_* and note_* parts without
  their prefix, db/notebook.py as notebook_db, api_notebook as service, routers notebook, notebook_export and api_notebook as
  router, export_router and api). The db facade still re-exports the notes' accessors, so `db.get_notebook_document` works. Curodemic followed (its
  academic_*, university_*, teaching_*, sources* and highlight parts keep their names; curodemic_db as db, db/entries.py as
  entries_db; its routers as teaching_router, sources_router, highlights_router). Curonotes still reads two lists of Curodemic's
  entries directly: a joint left for the contract work. Curotrack came last (curotrack_* without the prefix, api_media as
  media_service, db/media, db/citation_library and db/citations as media_db, citation_library and citations_db, its routers as
  router, api, api_video, media_router and opds_router; calibre_schema.sql with it). `db.media`, `db.entries`, `db.notebook` and
  the like still answer, from the db facade. table_owners' schema files are now each plugin's db.py, so the accessor files
  (media_db, notebook_db...) are scanned like any other. The backend rules (no SQL, no wall clock in routers) also walk each plugin's router and api. The other plugins follow one at a time, and
  rewrite/ goes once they are all moved.
- With every plugin in its folder, rewrite/ (the first sketch of the shell and its contract) is deleted, as István said (2026-12-28).
  What is left of the contract (no plugin imports another, the shell names none) is checked in webapp as the joints go.

## D45. Books, music and films live in their players' own folders, out of the Explorer (MG-6, 2026-12-29)

- István picked "Into each player's own folder": music is `data/plugins/curosound/files` (its cache, bin and incoming beside it,
  `plugins/curosound/cache|bin|incoming`), books are `plugins/curoread/files`, films are `plugins/curofinn/files`
  (src/media_places.py names them; music.place, book_store.folder_for and video.folder ask it).
- He also picked "only in Curoread and Curotrack": books leave the Explorer, and so do songs and films. No Books, Music or Videos
  folder in Collections, no book cards or book files in the tree, no Music app in the Explorer's sidebar, no "Upload songs/videos".
  Articles and the rest of the Library keep their cards. A song, book or film in α still has "Add to Curosound/Curoread/Curofinn",
  which moves it into that player's folder.
- The move is one rename per folder at the first start of this version (`media_places.move_waiting`, before the schedulers):
  a listing with every size before and after and the SHA-256 of 64 sample files, renamed back on any difference. It is refused,
  and the old place left as it is with a line in the log and the bell, when the new place already holds files or is on another
  disk (a copy is not a rename). A local build's link moves as a link. Syncthing folders at the old places are paused for it and
  pointed at the new ones (with their .stfolder marker). `curo-ctl media check` shows what would move and changes nothing.
- Backups: the players' cache and bin are left out of snapshots like the old MusicCache and MusicBin; the media count as media in
  Storage. Pineart's Art stays in `libraries/Art` (not part of MG-6).
- Why: a book was in two places (Curoread and the Explorer's Collections/Books), and the music lived apart from Curosound's
  database. One owner per kind of file is the plugin contract (laws L1): a plugin owns one database and one files folder.

## D46. The Explorer holds only the user's own files (MG-7, 2026-12-29)

- MG-7 first made the Library's cards and the lists real Markdown files. István then said they are leftovers: "explorer is kept
  only for the normal data the user uploads". So Curo writes no file of its own items into the Explorer any more: no cards of
  Library entries or articles, no links to an entry's files, no lists. Collections/Articles and Collections/Library go (their
  files were Curo's own; it removes only what it wrote, then the folders once empty). Collections keeps Notes (α), Pictures,
  Photos and the Maps Atlas left.
- Entries, articles and their files stay in Curotrack, Curoread and Curocast, where they were always opened from. A file in α
  still has "Add to ...", which brings it into its app.
- Why: the cards were a copy of the database that nothing else read, and two places for one thing is how data goes stale.

## D47. Pictures and Photos are ordinary folders in α (2026-12-29)

- István, after D46: "In explorer I don't want to view the data managed by others" (neither folder was Pineart's: Pineart keeps
  its files in libraries/Art). He picked turning both into ordinary folders inside α.
- At the first start (`media_places.fold_into_alpha`, before the media move) every file of Collections/Pictures and
  Collections/Photos moves by rename into `α/Pictures` and `α/Photos`, keeping its subfolders; a name already taken gets " (2)".
  Songs and videos (phone clips) go to Curofinn's folder, `plugins/curofinn/files/Phone videos/`, since no media live in α (D33).
  Syncthing's empty marker goes with the emptied folders; a folder on another disk is left and logged.
- Collections now holds only α (Notes) and the Maps Atlas left. No folder beside α takes only one kind of file any more, and
  "Add to Photos" is gone.
- Maps too (István 2026-12-29, "make it an ordinary folder that can be deleted"): what Atlas left in Collections/Maps moves
  into `α/Maps` the same way, and old map figures in notes and documents link there. Collections on disk is α alone now.
- Fix (2026-12-29, found by a thread testing dev): Curosound keeps songs, plays, favourites, lyrics and its move history by
  FULL path, so after the music moved every song said "That is no longer here". `media_places.repoint_rows` swaps the old folder
  for the new one in those rows right after the move, and at every later start while any row still names the old place (a dev
  build that moved before the fix). A song a scan already found again at the new path gives way to the old row, which keeps its
  id. Playlists, books (book_store) and films (video_files, video_places) keep paths relative to their folder and need nothing.

## D48. Curodesk, and one plain name per part (2026-12-29)

- István: the web plugins kept their Curo-prefixed names (Curonotes, Curotrack, Curoread...) while the phone and desktop apps
  had plain ones, and those two sets already disagreed (Sound on the phone, Music on the desktop). "Curodav" as the core's
  name also confused people, since it was the old app's.
- He settled one name per part, the same on the web, the phone and the desktop: Secretary (curodav), Notes (curonotes),
  Scholar (curodemic), Documents, Money (purse), Tracker (curotrack), Library (curoread), Movies (curofinn), Music
  (curosound), Feeds (curocast) and Art (pineart). Mini stays the name of Secretary's phone app. This replaces "Purse
  everywhere" and the phone names Read, Movie and Sound.
- The app is called **Curodesk** (his pick, 2026-12-29): curo from curator, kuro (black in Japanese) and a secretary's desk.
  "Curo" alone had only a dead namesake on GitHub, but Curodesk had none at all; Blackdesk and KuroiDesk were taken.
- Only what people see changes. Under the hood everything stays `curo`, because it is short: plugin keys, databases and
  their folders, page and API addresses, `curo-ctl` and `curo-update`, packages, `org.curo.*` app ids, the phone's account,
  the desktop's sync folder, cookies, user agents, the server's `name` in `/api/v1/server` (the phone contract checks it) and
  the two-step issuer (an authenticator keeps the name it was given).
- In Romanian the plain names translate (Muzică, Fluxuri, Bibliotecă, Notițe, Bani, Filme, Artă, Secretariat); Tracker and
  Scholar stay as they are. The phone launcher names stay English, as before.

## D49. Art (Pineart): keywords, groups and collections; the graph rules go (2026-12-30)

- István: retire the red "Type" and "Categories" keyword groups, keep the keyword graph but give each collection its own view,
  keep the name collections, add a Collections and a Groups table in Settings, General, make NSFW a collection, and start a new
  installation with almost nothing ("keep only the ones the user creates"). "Tag" stays "keyword": Curo's own tags are another
  thing that never reaches Pineart.
- A keyword is in at most one group (the art_categories table and the keyword's `category`, named Group on the page). A group,
  and a single keyword besides, is in any number of collections (art_category_collections, art_keyword_collections). A collection
  no longer shows a tag of its own. Five come with Art and can be renamed, not deleted: Art, Photos (also every photo with
  camera details not saved from the web, with no keyword added), Inspiration, Wallpaper and NSFW. No group or keyword is made.
- NSFW is a collection: its keywords, on their own or through their group, are the sensitive ones (art.SENSITIVE replaces the
  keyword's sensitive flag, which the phone's switch still sets). Opening it on the web is the old NSFW mode, for one tab.
- The graph rules are gone (table, API, web and phone pages). They hid a line between two groups when a third already joined
  them, and gated the search (Characters only after a Show). Per-collection views and dropping the Anime keyword (on 80% of
  the pictures) remove the first need; the search now offers only keywords that share a picture with every one picked.
- Migration art:007 carries over a group's one collection, a sensitive keyword (into NSFW) and a picture with an old collection
  tag (that keyword into the collection); collection tags on no picture are deleted, Pictures is renamed Photos.

## D50. Every app opens by its name today, with or without # (2026-12-31)

- István: "allow for multiple entrances to the subwebapps... curocast is not even the current name, it's feed". Each app keeps
  its one page (/curocast, /curotrack...) and gets more ways in (plugins.ADDRESSES, routers/app_addresses.py, mounted last so a
  page of its own always wins): its name today and the names it had. /secretary, /notes, /scholar, /money (/purse),
  /tracker (/plack), /library, /movies (/films), /music, /feeds (/podcasts opens Podcasts), /art (/pictures).
- The # question: for all, never needed. The one-page apps (Tracker, Library, Movies, Music, Feeds, Art) keep their views
  after # so moving inside them never reloads, but every one of their addresses also takes the view as a path:
  /feeds/links, /curocast/links and /curocast#/links all open the same view. Path pages (Money, Notes...) pass the rest on:
  /money/accounts opens /finance/accounts. A name of an app that is off answers "not found", like its page.
- /library alone is the Library part now (/curoread); an old Library address with a query (?open=, ?layout=) still lands in
  Tracker, as in 5.9.0.

## D51. Feeds: a Home, Following at the foot, pins, and collections that are pages of their own (2026-12-31)

- Before: collections were a small window; the sidebar listed every feed and podcast, which does not hold at ~50 sources; New
  episodes and Unread were two places of their own.
- István: collections are "a page like any other" (keywords make them by themselves, an icon of their own, search the feeds to
  add, MCP can make and change them); favourites are pinned and only they stay in the sidebar; every feed and podcast moves to
  the sidebar's foot above Settings; one Home joins the new episodes and the unread, "inspired from Tracker, Library and Music".
- Collections: `#/collections` lists them; one opens a View window (rules M2, M13): Name, Icon (cd-look), Keywords; What it
  gathers lists the ones picked by hand (X takes one out) and folds those brought by a keyword into one row per keyword; Add opens
  a Find window (kind, search). A collection's keyword matches a source's own keyword (`feed_sources.keyword`), not words in an
  article; members by keyword are worked out when read. Curocast migration 5: `feed_collections.icon`, `.keywords`.
- Pins: `feed_sources.pinned` (migration 5). With any source of a kind pinned, the sidebar shows the pinned ones and the one open;
  with none, those with something new. Pin or unpin from a source's ⋯.
- Following (`#/feeds`): every feed and podcast, with the filter Everything, Feeds, Podcasts; at the sidebar's foot, and the
  fourth place of the phone's bar (Home, Saved, Links, Following).
- Home (`#/`): Go on listening (the episode in hand), three figure cards like Tracker's home (articles today, this week and each
  of the last seven days; new episodes, time left to hear, heard in seven days; what is followed and the busiest feed), New
  episodes as cards of even height with a play button, and Unread as a table (Title, Feed, When; rules K14). No collections there.
  `#/unread`, `#/all` and `#/podcasts` stay, reached by See all and the search; the sidebar marks Home for them.
- MCP: `list_feed_collections`, `save_feed_collection` (name, icon, keywords, sources, add, leave) and `edit_feed` (title,
  keyword, importance, kept, pinned); none deletes. `/api/v1` gains nothing yet: `pinned` stays out of the typed model until the
  phone app shows pins.

## D52. Each Android app has its own version (2026-12-31)

- István: "why do we need to update all at the same time, even if no new features for them, make the android versions app
  based, out of sync with each other." Reverses the one shared version of 2026-12-12 (Curodav's "6.5.5.0 Focșani" scheme).
- Each app keeps the RELEASE.WEB plus a city form, but the release number, its city, its minimum server and its release day
  are the app's own (`android/release.properties`: `<app>.release`, `.minServer`, `.released`). All seven start from the last
  shared release, 4.6.0.0 Delphi, so every version code keeps rising and phones update in place. Library and Movies are one
  module (two flavours) and still have a version each.
- An app is released only when it changed for its users: `tools/release.sh plan` shows each app's own commits and the shared
  code's since its last release, `start APP` begins its next number, `build` and `publish` act only on the apps in
  development. Each gets its own tag (`android-<app>-v5.6.0.0`) and GitHub release titled "Music 5.6.0.0 Ephesus"; the
  F-Droid repo keeps each app's two newest. A server release no longer moves any app's version.
- The update check reads the app's key from its own manifest (`org.curodav.app`) and looks for that app's APK name in every
  release, so a newer Music release never offers Mini an update. Before, any newer release counted for every app, and the APK
  was matched on a name passed by each screen: Settings, About passed the visible name, which no APK carries since the renames
  (Music, Money, Library, Movies and Art got the release page, not their APK), and the avatar card's "Plack" gave Movies
  Library's APK.

## D53. Tracker takes in Library and Movies on the web (MG-9, Curo 7, 2027-01-01)

- István (card, 2026-12-31): "Tracker takes them in." Reverses D20/D21 on the web only: one page (`/curotrack`, plack.html +
  plack.js), one sidebar and tab bar. `players.js`, `players.css` and the Library/Movies favicons are gone.
- Library and Movies are Tracker's options now (plugins.py, `extras`): turning one on turns Tracker on, turning one off leaves
  Tracker on. `plugins.is_on("curoread")` keeps its answer for code and phones. A choice kept before (no `"v"`) is upgraded once:
  a part that was not on becomes an option that is off, unless the server forced it on through the old Library module.
- An entry shows Read or Play when its part is on and it has a file; list and collection pages get a Where filter
  (Any / On the server). `/curoread`, `/curofinn`, `/library`, `/movies` and the other old names lead to `/curotrack`, `?open=`
  kept. Home's "Pick a book/film" opens the Books or Films list.
- Settings > Web apps keeps a Library and a Movies view (reader, folder, online sources, phone app), with no address, profile
  menu link or on switch of their own.
- Collections keep their `part` column because the phone Library and Movies apps filter by it. The web shows all of them, so no
  data moves. Phones, desktop and the reader are untouched.

## D54. The overlap tidy-ups: Articles leave Tracker, a source and its entry link, Music and Art stand alone (Curo 7, 2027-01-01)

From the overlap audit of 2026-12-31 (recommendations 2 to 5, done with MG-9 under the consolidation direction):
- TR-3: Articles leave Tracker. A web article lives in Feeds (Saved or Links), a cited one in Scholar's Sources. Tracker's page no
  longer lists, counts or offers the Articles kind; rows kept before stay in the database and MCP still reads them. István's server
  held none (checked through MCP before hiding).
- TR-4: a source and its Tracker entry point at each other. The source window's "Open in Tracker" opens `/curotrack?open=`, and an
  entry cited in Scholar shows "Scholar · Source · Open in Sources" in its details, asked from `/notebook/sources/entry/<uid>`, which
  makes nothing. It shows only while Sources is on.
- MG-10: Music stands alone. It no longer needs Tracker: its pages, API, Explorer folder, search and MCP follow Music's own switch
  (`curosound`, not Tracker's `library`); lookups go through the shell's `web_lookup.py`, the period helper is `clock.period`, and
  the music scan is Music's own background job (`curosound/scan_job.py`, its state in `music_scan_job`). MusicBrainz is listed under
  Settings > Web apps > Music. A music scan queued in Tracker's worker before Curo 7 is skipped.
- MG-11: Art drops its dead Links part (the Links view, its window and cards, their calls and styles): links are Feeds' alone (D8,
  D30). The `links` key of Art's answer stays empty for the phone app.

## D55. A plugin that is off answers no API and no MCP either (PL-3, Curo 7, 2027-01-02)

- Before (D2): a plugin that was off hid its pages only; its API and its MCP tools kept answering, so a token or an AI connector could
  still read and change the data of a plugin the owner had switched off.
- Now (István 2027-01-02, "Both off (PL-3 as written)"): the plugin's part of `/api/v1` (`plugins.API_PARTS`, longest address first)
  answers 404 `{"error": "plugin_off", "message": "<Name> is off on this server."}` for every method, and its MCP tools
  (`mcp_server._MODULE_OF`) are not listed and answer "Unknown tool" when called. The same holds for a part that can be hidden on its
  own (Tasks, Calendar, Habits, Contacts; Academic, Notebook, the citation system). Data stays; on again, everything answers.
- The shell's own stays on: sign-in, server, plugins, search, spaces and tags, notifications, reminders, changes, device sync, backups,
  what is playing (`/api/v1/media/now`) and `/api/v1/files`, the storage that the notes' desktop and phone sync read, beside the
  Explorer's pages.
- Clients: the desktop Secretary keeps an edit it could not send (`held`) and keeps what it pulled before, instead of dropping either;
  the phone apps already read `/api/v1/server` and fail quietly in the background.

## D56. The database backups are encrypted with the backup password (BK-1, Curo 7, 2027-01-02)

- Before: the copies in `<backup_dir>/snapshots` were plain gzip; only restic's snapshots were encrypted.
- Now: each copy is the gzip encrypted with AES-256-GCM, in records of 1 MiB, with a key scrypt makes from the backup password and
  a salt of its own (`backup_crypt.py`). The password is restic's (secrets.json, never in a backup), made with the first backup when
  restic is not installed. Names stay as they were, so the tiers, fingerprints, second disk and Settings are unchanged; plain copies
  from before are encrypted once at start, checked before they take their place. When restic's repositories exist but their password
  is missing, a copy is kept plain and the bell says so: a plain copy beats none.
- Left as they were: the picture copies (files, not the database), the JSON export of Settings, Data, the unpacked copies Settings
  keeps open for a while (`.opened-<pid>`, gone when the server stops) and the update snapshots of `curo-update`.

## D57. Curodav's leftover names go where nothing else reads them (CQ-6, Curo 7, 2027-01-02)

- New backups are `curo-<when>-<kind>.sqlite.gz`, a second disk set up now gets `.curo-backup-disk`, and downloads (feeds OPML,
  API reference, Tracker export and sources, Academic exports) and temporary folders are called curo-. The old backup names and
  the old marker are still read, listed, copied to the second disk and pruned by the tiers, so a restore or a disk from before
  keeps working (this narrows D14).
- Staying, because another side reads them: the `cdv_` token prefix (the phone apps' pairing checks it until they accept both),
  the restic host `curodav` (restic groups, lists and forgets snapshots by host: a new host would hide the older snapshots), the
  `x-curodav-*` headers, the `curodav-media` format, the Syncthing folder ids, `.curodav-books` and `curodav-contents.json` in the
  person's folders, and the phone apps' token names. Laws L5.3.

## D58. Articles are a kind of their own beside Books (Curo 7, István 2027-01-02)

- Journal and conference papers come back to Tracker as Articles, next to Books, each one with its one PDF (1 entry = 1 file).
  Web pages stay in Feeds, so D54's hiding (TR-3) now holds for web pages only.
- The kind is set by hand first: the Kind row of Edit details (Book or Article), the API's `type`, or the AI connector
  (`plack_edit_details`, `plack_save_item`). A type changed by a person is remembered and never moved by a rule.
- A PDF dropped into Tracker reads its pages (pdfinfo) and the first DOI on its first two pages (pdftotext). With a DOI it is an
  article, unless the DOI carries an ISBN or Crossref calls it a book; Crossref fills the title, authors, journal, volume, issue
  and page range. Without one, Library care's "Articles by pages" rule (off by default, under 60 pages) decides.
- The same rule lists, under Library care > Short books, the books already held that are that short (by the reader's count or a
  typed page number); "Make articles" moves them with one Undo. Article PDFs are kept in Curo's own store, never in a Calibre
  library, so the book checks and lookups leave them alone.
