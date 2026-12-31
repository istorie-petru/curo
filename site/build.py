"""Builds Curodesk's website into the folder given as the first argument. Standard library only, no JavaScript in the pages.

Every page is a flat file in the output root (index.html, features.html, curodav.html...), so relative links work on
GitHub Pages under any path. The words live in content.py; how they should sound is in VOICE.md."""
import datetime, html, json, os, pathlib, re, shutil, sys, urllib.request

from content import ABOUT, ICONS, PLUGINS, PRIVACY

HERE = pathlib.Path(__file__).resolve().parent
OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "dist")
SITE = os.environ.get("SITE_URL", "https://istorie-petru.github.io/curodesk").rstrip("/")
E = html.escape
GH = "https://github.com/istorie-petru/curodesk"
WIKI = GH + "/wiki"
REPO = "istorie-petru/curodesk"  # Curo and its phone apps are released from one repository
YEAR = datetime.date.today().year


# ------------------------------------------------------------------ releases (GitHub, with data/releases.json as fallback)
DATA = HERE / "data" / "releases.json"

def fetch():
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases?per_page=100",
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "curo-site"})
    tok = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if tok:
        req.add_header("Authorization", "Bearer " + tok)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def load_releases():
    try:
        rows = [x for x in fetch() if not x.get("draft") and not x.get("prerelease")]
        keep = [{k: r.get(k) for k in ("tag_name", "name", "body", "html_url", "published_at")}
                | {"assets": [{"name": a["name"], "browser_download_url": a["browser_download_url"]} for a in r.get("assets", [])]} for r in rows]
        DATA.write_text(json.dumps(keep, indent=1))
    except Exception as e:
        print("releases: using the saved list,", e, file=sys.stderr)
    try:
        data = json.loads(DATA.read_text())
    except (OSError, ValueError):
        data = []
    return data if isinstance(data, list) else []

def ver(r): return r["tag_name"].lstrip("v")
def vkey(r): return tuple(int(x) if x.isdigit() else 0 for x in re.split(r"[.-]", ver(r)))
def rtitle(r):
    n = r.get("name") or r["tag_name"]
    return n.split(":", 1)[1].strip() if ":" in n else ""
def day(r): return (r.get("published_at") or "")[:10]
def plain(t):
    t = re.sub(r"`([^`]*)`", r"\1", t); t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    return t.replace("**", "").strip()
def bullets(body, n=6):
    out = []
    for line in (body or "").splitlines():
        if line.startswith("- "):
            t = plain(line[2:]); lead = t.split(":", 1)[0]
            if ":" in t and len(lead) <= 45: t = lead
            elif len(t) > 170: t = t[:170].rsplit(" ", 1)[0] + "..."
            if E(t) not in out: out.append(E(t))
        if len(out) >= n: break
    return out

RELEASES = load_releases()
WEB = sorted([r for r in RELEASES if vkey(r) >= (6, 0, 0) and not any(a["name"].endswith(".apk") for a in r["assets"])], key=vkey, reverse=True)
# Phone releases: each app's own (android-sound-v5.6.0.0, D52) and the shared ones before it (android-v4.6.0.0), newest first.
PHONE = sorted([r for r in RELEASES if any(a["name"].endswith(".apk") for a in r["assets"])], key=lambda r: r.get("published_at") or "", reverse=True)

def apk_version(name, tokens):
    """The version in a signed APK's name when it is one of these apps' (curo-<app>-<version>.apk), else None."""
    m = re.fullmatch(r"curo-(%s)-(\d+(?:\.\d+){3})\.apk" % "|".join(map(re.escape, tokens)), name)
    return tuple(int(x) for x in m.group(2).split(".")) if m else None

def apk(tokens):
    """An app's newest APK, whichever release carries it: each app has its own version (D52), so the newest phone release
    may hold another app. Returns (version text, day, download link), or None."""
    best = None
    for r in PHONE:
        for a in r["assets"]:
            v = apk_version(a["name"], tokens)
            if v and (best is None or v > best[0]):
                best = (v, day(r), a["browser_download_url"])
    return (".".join(map(str, best[0])), best[1], best[2]) if best else None


# ------------------------------------------------------------------ the frame every page shares
def icon(key, size=18):
    return (f'<svg viewBox="0 0 24 24" width="{size}" height="{size}" fill="none" stroke="currentColor" stroke-width="2" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[key]}</svg>')

NAV = [("features.html", "Features"), ("apps.html", "Apps"), ("install.html", "Install"), ("roadmap.html", "Roadmap"),
       ("releases.html", "Releases"), (WIKI, "Docs")]
PAGES = []  # (file, title) for the sitemap

def frame(file, title, description, body, section=None, image="shots/home.webp"):
    PAGES.append(file)
    links = "".join(f'<a href="{href}"{" aria-current=page" if section == href else ""}>{name}</a>' for href, name in NAV)
    menu = "".join(f'<a href="{href}">{name}</a>' for href, name in NAV + [("about.html", "About"), (GH, "GitHub")])
    full = "Curodesk · Curate what's yours" if file == "index.html" else f"{title} · Curodesk"
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(full)}</title><meta name="description" content="{E(description)}">
<link rel="canonical" href="{SITE}/{'' if file == 'index.html' else file}">
<meta property="og:type" content="website"><meta property="og:site_name" content="Curodesk"><meta property="og:title" content="{E(full)}">
<meta property="og:description" content="{E(description)}"><meta property="og:image" content="{SITE}/assets/og.png"><meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#ffffff" media="(prefers-color-scheme: light)"><meta name="theme-color" content="#1b1c1e" media="(prefers-color-scheme: dark)">
<link rel="icon" href="assets/icon-192.png" type="image/png"><link rel="apple-touch-icon" href="assets/apple-touch-icon.png"><link rel="stylesheet" href="assets/site.css">
</head><body><a class="skip" href="#main">Skip to the content</a>
<nav class="top"><div class="wrap"><a class="brand" href="index.html"><img src="assets/icon-192.png" alt="" width="28" height="28">Curodesk</a>
<div class="links">{links}</div>
<div class="right"><a class="btn" href="{GH}">{icon("github", 16)}GitHub</a><a class="btn p" href="install.html">Get Curodesk</a>
<details><summary aria-label="Menu">{icon("menu")}</summary><div class="menu">{menu}</div></details></div></div></nav>
<main id="main">{body}</main>
<footer class="foot"><div class="wrap cols">
<div><a class="brand" href="index.html"><img src="assets/icon-192.png" alt="" width="28" height="28">Curodesk</a><p>Curate what's yours. A secretary on a server you run. Free software under the AGPL-3.0.</p></div>
<div><h4>Curodesk</h4><a href="features.html">Features</a><a href="apps.html">Apps</a><a href="releases.html">Releases</a><a href="roadmap.html">Roadmap</a></div>
<div><h4>Help</h4><a href="install.html">Install</a><a href="{WIKI}">Documentation</a><a href="{WIKI}/Moving-from-Curodav">Moving from Curodav</a><a href="{GH}/issues">Report a problem</a></div>
<div><h4>Project</h4><a href="about.html">About</a><a href="privacy.html">Privacy</a><a href="{GH}/blob/main/LICENSE">Licence</a><a href="{GH}">GitHub</a></div>
</div><div class="wrap" style="margin-top:28px;color:var(--fg3)">© {YEAR} Curodesk</div></footer>
</body></html>'''

def shot(name, alt, cls=""):
    w, h = (780, 1688) if cls == "phone" else (1440, 900)
    # The same demo account in Curodesk's dark mode, shown when the reader's system is dark.
    return (f'<div class="shot {cls}"><picture><source srcset="assets/shots/{name}-dark.webp" media="(prefers-color-scheme: dark)">'
            f'<img src="assets/shots/{name}.webp" alt="{E(alt)}" width="{w}" height="{h}" loading="lazy"></picture></div>')

def head(title, lead, crumb=""):
    return f'<div class="wrap page-head">{crumb}<h1>{title}</h1><p>{lead}</p></div>'

BY_KEY = {p[0]: p for p in PLUGINS}
# Each plugin page is named by the part's name (tracker.html); the plugin key's old address (curotrack.html) stays as a
# small page that points to it, so links made before Curo 7 keep working.
PAGE = {p[0]: p[1].lower() + ".html" for p in PLUGINS}
OLD_NAMES = re.compile(r"\b(Curonotes|Curodemic|Purse|Curotrack|Curoread|Curofinn|Curosound|Curocast)\b")


# ------------------------------------------------------------------ pages
def home():
    note = f"Curodesk {E(ver(WEB[0]))} is out" if WEB else "Curo 6 is on its way"
    cards = "".join(f'<a class="card" href="{PAGE[k]}"><span class="ic">{icon(k)}</span><h3>{E(BY_KEY[k][1])}</h3><p>{E(BY_KEY[k][2])}</p></a>'
                    for k in ("curonotes", "curodemic", "documents", "purse", "curotrack", "curoread", "curosound", "curocast"))
    body = f'''
<div class="wrap hero"><p class="note">{note}</p><h1>A secretary on a server you run</h1>
<p class="lead">Tasks, calendar and habits first. Then notes, study, money and what you read, watch and hear, each a plugin you switch on when you need it.</p>
<div class="btns"><a class="btn p" href="install.html">Get Curodesk</a><a class="more" href="features.html">See what it does</a></div>
{shot("home", "Curodesk's Home page: today's events, the tasks that are due and the reminders after them")}</div>

<section><div class="wrap"><h2>One calm page for your day</h2><p class="lead">Secretary puts what is on, what is due and what comes next in one place, on the web and on your phone.</p>
<div class="grid3">
<a class="card" href="{PAGE['curodav']}"><span class="ic">{icon("curodav")}</span><h3>Tasks and habits</h3><p>Overdue, today, this week. Habits with streaks that count what was due, not every day.</p></a>
<a class="card" href="{PAGE['curodav']}"><span class="ic">{icon("curodav")}</span><h3>Calendar and time</h3><p>Four weeks at a glance, a week with hours, and time set aside for work, leisure and sleep.</p></a>
<a class="card" href="{PAGE['curodav']}"><span class="ic">{icon("server")}</span><h3>Your files</h3><p>Explorer shows your files as real files, in folders and volumes, like a computer would.</p></a>
</div></div></section>

<section class="band"><div class="wrap split"><div><h2>Your week, as it is</h2><p class="lead">Classes, meetings and plans side by side, with the tasks of each day beside them.</p>
<ul class="ticks"><li>Repeating events, all-day events and reminders</li><li>Time set aside for work, leisure, sleep and travel</li><li>The same calendar on your phone with Mini</li></ul></div>
{shot("calendar", "The week view of the calendar with classes, meetings and an archive visit")}</div></section>

<section><div class="wrap"><h2>Plugins, not clutter</h2><p class="lead">Switch on only what you use. A plugin that is off disappears from every page. Its data stays, and it comes back as it was.</p>
<div class="grid4">{cards}</div><p style="margin-top:20px"><a href="features.html">All the plugins</a></p></div></section>

<section class="band"><div class="wrap split flip"><div><h2>Made for study and teaching</h2><p class="lead">Scholar keeps courses, timetables, lecture notes and sources together, and Documents turns them into worksheets and tests.</p>
<ul class="ticks"><li>Odd and even weeks in one timetable</li><li>Lesson plans for every lesson, and a year plan of units</li><li>Sources kept once, cited everywhere</li></ul>
<p style="margin-top:18px"><a href="{PAGE['curodemic']}">More about Scholar</a></p></div>
{shot("academic", "Academic: the week's classes, with the courses you study and the classes you teach beside it")}</div></section>

<section><div class="wrap split"><div><h2>What you read, watch and hear</h2><p class="lead">Tracker keeps the lists of the things you love. Library, Movies, Music and Feeds open them.</p>
<ul class="ticks"><li>Books, comics, films, series, anime, games and music</li><li>Progress, scores and your own collections</li><li>Feeds and podcasts that wait quietly in Unread</li></ul>
<p style="margin-top:18px"><a href="{PAGE['curotrack']}">More about Tracker</a></p></div>
{shot("tracker", "Tracker's Home with books and series in progress")}</div></section>

<section class="band"><div class="wrap"><h2>Yours, and only yours</h2><p class="lead">Curodesk is built on a few promises that do not change.</p>
<div class="grid3">
<div class="card"><span class="ic">{icon("server")}</span><h3>On your server</h3><p>There is no Curodesk cloud for your data to go to. No account with us, no subscription.</p></div>
<div class="card"><span class="ic">{icon("lock")}</span><h3>No public links</h3><p>Nothing in Curodesk can be opened by someone without an account on your server.</p></div>
<div class="card"><span class="ic">{icon("shield")}</span><h3>Left alone for a year</h3><p>Curodesk looks after itself and makes its own backups. Updates are tried on a copy first.</p></div>
</div></div></section>

<section><div class="wrap split flip"><div><h2>On every device</h2><p class="lead">Use Curodesk in any browser, on Android with seven small apps, and on the GNOME desktop. They all talk to your own server.</p>
<p style="margin-top:18px"><a href="apps.html">The apps</a></p></div>
<figure style="display:flex;gap:20px;justify-content:center">{shot("phone-home", "Curodesk's Home on a phone", "phone")}</figure></div></section>

<section class="band cta"><div class="wrap"><p class="quote">Curate what's yours.</p><p class="lead" style="margin:14px auto 28px">Free software. Runs on Debian or anywhere Docker does.</p>
<div class="btns"><a class="btn p" href="install.html">Install Curodesk</a><a class="more" href="{WIKI}/Tour">Take the tour</a></div></div></section>'''
    return frame("index.html", "Curodesk", "Curodesk is a self-hosted secretary with plugins: tasks, calendar and habits, notes, study, money, and what you read, watch and hear, on a server you run.", body)

def features():
    def card(k):
        return f'<a class="card" href="{PAGE[k]}"><span class="ic">{icon(k)}</span><h3>{E(BY_KEY[k][1])}</h3><p>{E(BY_KEY[k][2])}</p></a>'
    body = head("Everything Curodesk can do", "Curodesk is a small core with plugins around it. Secretary is where most people start. Add the rest when you need them.") + f'''
<div class="wrap" style="padding-bottom:40px">
<h2 style="font-size:22px;margin:16px 0 14px">The secretary</h2><div class="grid3">{card("curodav")}{card("curonotes")}</div>
<h2 style="font-size:22px;margin:40px 0 14px">Study, writing and money</h2><div class="grid3">{card("curodemic")}{card("documents")}{card("purse")}</div>
<h2 style="font-size:22px;margin:40px 0 4px">What you read, watch and hear</h2><p class="lead" style="margin-bottom:14px;font-size:16px">Tracker keeps the lists. The players open what it lists, so they switch on with it.</p>
<div class="grid3">{card("curotrack")}{card("curoread")}{card("curofinn")}{card("curosound")}{card("curocast")}</div>
</div>
<section class="band"><div class="wrap"><h2>In every part of Curodesk</h2><p class="lead">What the core gives every plugin.</p><div class="grid3">
<div class="card"><span class="ic">{icon("power")}</span><h3>Switch anything off</h3><p>Turn a plugin off and it is gone from every page. Its data stays for when you want it back.</p></div>
<div class="card"><span class="ic">{icon("palette")}</span><h3>Five themes</h3><p>Fidelity, Nord, Gruvbox, Black and White, with light and dark and your own accent colour.</p></div>
<div class="card"><span class="ic">{icon("globe")}</span><h3>English and Romanian</h3><p>The whole app, its emails and its phone apps in either language.</p></div>
<div class="card"><span class="ic">{icon("plug")}</span><h3>An open API</h3><p>A documented API with tokens you control, and a connector for AI assistants that can never delete.</p></div>
<div class="card"><span class="ic">{icon("shield")}</span><h3>Backups and safe updates</h3><p>Backups from Settings or the command line, and updates that roll back if something fails.</p></div>
<div class="card"><span class="ic">{icon("server")}</span><h3>Real files</h3><p>Notes are Markdown, books are EPUBs, music is music. Your files open without Curodesk.</p></div>
</div></div></section>'''
    return frame("features.html", "Features", "Secretary, Notes, Scholar, Documents, Money, Tracker and its players: everything Curodesk can do.", body, "features.html")

def plugin_page(p):
    key, name, short, title, lead, img, caption, feats, needs, apps = p
    groups = [("The secretary", ["curodav", "curonotes"]), ("Study and money", ["curodemic", "documents", "purse"]),
              ("Media", ["curotrack", "curoread", "curofinn", "curosound", "curocast"])]
    side = "".join(f"<h4>{g}</h4>" + "".join(f'<a href="{PAGE[k]}"{" aria-current=page" if k == key else ""}>{E(BY_KEY[k][1])}</a>' for k in ks) for g, ks in groups)
    pic = f'<figure>{shot(img, caption)}<figcaption>{E(caption)}</figcaption></figure>' if img else ""
    grid = "".join(f"<div><h3>{E(t)}</h3><p>{E(x)}</p></div>" for t, x in feats)
    extra = ""
    if needs:
        extra += f'<p class="needs">Works with {", ".join(E(n) for n in needs)}.</p>'
    if apps:
        extra += f'<p class="needs" style="border:0;margin-top:0;padding-top:0">Also as {", ".join(E(a) for a in apps)}.</p>'
    crumb = '<div class="crumb"><a href="features.html">Features</a></div>'
    body = f'''<div class="wrap page-head">{crumb}<h1>{E(title)}</h1><p>{E(lead)}</p></div>
<div class="wrap side"><nav aria-label="Plugins">{side}</nav><div class="prose" style="max-width:none">{pic}<div class="feat">{grid}</div>{extra}</div></div>'''
    return frame(PAGE[key], name, lead, body, "features.html", image=f"shots/{img or 'home'}.webp")

def apps():
    table = [("curodav", "Mini", ("mini",), "Home, tasks, calendar, habits, notes, contacts and files"),
             ("curoread", "Library", ("read", "plack"), "Your books, comics and manga, with your place kept"),
             ("curofinn", "Movies", ("finn",), "Films, series and anime"),
             ("curosound", "Music", ("sound",), "Your music, with synced lyrics"),
             ("curocast", "Feeds", ("cast", "feeds"), "Feeds, saved articles and podcasts"),
             ("purse", "Money", ("purse",), "Write a payment in seconds"),
             ("palette", "Art", ("pineart", "art"), "The pictures you collect, with boards and collections")]
    cards = ""
    for key, name, tokens, what in table:
        got = apk(tokens)
        state = f'<span class="small">Download {E(got[0])}, {got[1]}</span>' if got else '<span class="small">Comes with Curo 6</span>'
        cards += f'<a class="card" href="{E(got[2] if got else GH + "/releases")}"><span class="ic">{icon(key)}</span><h3>{name}</h3><p>{what}</p>{state}</a>'
    body = head("Curodesk on every device", "The web app does everything. The phone apps do the everyday things fast, and keep working when the connection drops.") + f'''
<div class="wrap" style="padding-bottom:40px"><h2 style="font-size:22px;margin:0 0 14px">Android</h2><div class="grid3">{cards}</div>
<p class="lead" style="font-size:16px;margin-top:20px">Install and update them from Curodesk's F-Droid repository with Droid-ify, F-Droid or Neo Store: add <code>https://istorie-petru.github.io/curodesk/fdroid/repo</code>, fingerprint <code style="word-break:break-all">C28B2B16E66533BABC5320FBE7902DCF7A9935174780BCA2B34DF8CC656EF316</code>. Then pair them all at once: open Settings, Connections in Curodesk and scan one code. The apps need your server and keep only a cache on the phone.</p></div>
<section class="band"><div class="wrap split"><div><h2>The web</h2><p class="lead">Any modern browser, on a computer or a phone. Library, Music and Feeds open as apps of their own.</p>
<ul class="ticks"><li>Works on a phone screen too</li><li>Install it to your home screen</li><li>Light and dark, five themes</li></ul></div>{shot("phone-tasks", "Tasks on a phone", "phone")}</div></section>
<section><div class="wrap"><h2>The desktop</h2><p class="lead">Native apps for GNOME: Secretary, Notes, Library and Music. They keep working offline and catch up when your server is back. Install them from Curodesk's own signed repositories.</p>
<h3 style="margin-top:18px">Arch Linux</h3>
<pre><code>curl -fsSL https://istorie-petru.github.io/curodesk/curo-packages.asc | sudo pacman-key --add -
sudo pacman-key --lsign-key 96890AF1846DBC4577904A0CD136362C43302596
printf '\\n[curo]\\nServer = https://istorie-petru.github.io/curodesk/arch/$arch\\n' | sudo tee -a /etc/pacman.conf
sudo pacman -Syu curo-desktop curo-notes curo-library</code></pre>
<h3 style="margin-top:18px">Debian and Ubuntu</h3>
<pre><code>curl -fsSL https://istorie-petru.github.io/curodesk/curo-packages.asc | sudo gpg --dearmor -o /usr/share/keyrings/curo.gpg
echo 'deb [signed-by=/usr/share/keyrings/curo.gpg] https://istorie-petru.github.io/curodesk/debian stable main' | sudo tee /etc/apt/sources.list.d/curo.list
sudo apt update &amp;&amp; sudo apt install curo-desktop curo-notes curo-library</code></pre>
<p>Then <code>systemctl --user enable --now curo-desktop.service</code>.</p></div></section>'''
    return frame("apps.html", "Apps", "Curodesk's Android apps, the web app and the GNOME desktop apps.", body, "apps.html")

def install():
    body = head("Install Curodesk", "Curodesk runs on a small server at home, a rented VPS or any computer that stays on. Pick the way that suits you.") + f'''
<div class="wrap side"><nav aria-label="On this page"><h4>On this page</h4><a href="#debian">Debian</a><a href="#docker">Docker</a><a href="#try">Try it first</a><a href="#phone">Phones</a><a href="#curodav">From Curodav</a></nav>
<div class="prose">
<h2 id="debian">On Debian (recommended)</h2>
<p>One guided command installs Curodesk as a service, with safe updates that are tried on a copy and rolled back if they fail. You need Debian 13 and <code>sudo</code>.</p>
<ol class="steps">
<li><h3>Install</h3><pre><code>git clone https://github.com/istorie-petru/curodesk.git /tmp/curo
sudo /tmp/curo/scripts/curo-ctl install --guided
rm -rf /tmp/curo</code></pre><p>It asks three plain questions: who you are, whether to reach Curodesk from outside your home, and which extras you want.</p></li>
<li><h3>Open it</h3><p>Go to <code>http://your-server:8300</code> and make your account on the setup page.</p></li>
<li><h3>Reach it from anywhere (optional)</h3><pre><code>sudo curo-ctl network setup --domain=curo.example.com</code></pre><p>This sets up an encrypted tunnel, so you forward no ports and manage no certificates.</p></li>
<li><h3>Update</h3><pre><code>sudo curo-ctl update</code></pre></li>
</ol>
<p><a href="{WIKI}/Deploying-with-curo-ctl">The full guide</a> covers extras such as text recognition and voices for reading aloud.</p>

<h2 id="docker">With Docker</h2>
<p>Works on any machine with Docker and Compose, including Windows and macOS.</p>
<pre><code>git clone https://github.com/istorie-petru/curodesk.git
cd curo/deploy/docker
docker compose up -d</code></pre>
<p>Open <code>http://localhost:8300</code> and make your account. <a href="{WIKI}/Deploying-with-Docker">More about Docker</a>.</p>

<h2 id="try">Try it first</h2>
<p>To look around on your own computer, with sample data and no account, you need Python 3.12 and <a href="https://docs.astral.sh/uv/">uv</a>:</p>
<pre><code>git clone https://github.com/istorie-petru/curodesk.git
cd curo/webapp
./run.sh preview</code></pre>
<p>It uses a throwaway database and never touches anything else. Keep it on your own machine.</p>

<h2 id="phone">Phones</h2>
<p>Install the <a href="apps.html">Android apps</a>, then open Settings, Connections in Curodesk and scan the code once to pair them all.</p>

<h2 id="curodav">Coming from Curodav</h2>
<p>Curodesk installs beside Curodav and can copy all of its data over without changing the original. <a href="{WIKI}/Moving-from-Curodav">Moving from Curodav</a> explains each step.</p>
</div></div>'''
    return frame("install.html", "Install", "Install Curodesk on Debian with one guided command, with Docker, or try it on your own computer first.", body, "install.html")

def roadmap():
    data = json.loads((HERE / "data" / "roadmap.json").read_text())
    def col(key, title, sub):
        items = "".join(f'<div class="item"><h3>{E(i["title"])}</h3><p>{E(i["text"])}</p></div>' for i in data[key])
        return f'<div class="col"><h2>{title}</h2><p>{sub}</p>{items}</div>'
    body = head("Roadmap", "What we are working on, what comes next and what we would like to do later. Plans can change; the release notes say what really shipped.") + \
        f'<div class="wrap cols3">{col("now", "Now", "Being built")}{col("next", "Next", "After Curo 7")}{col("later", "Later", "Ideas we like")}</div>'
    return frame("roadmap.html", "Roadmap", "What Curodesk is working on now, what comes next and what may come later.", body, "roadmap.html")

def releases():
    rows = ""
    for r in WEB[:12]:
        items = "".join(f"<li>{b}</li>" for b in bullets(r["body"]))
        rows += (f'<div class="rel"><div><div class="v">Curodesk {E(ver(r))}</div><div class="d">{day(r)}</div></div>'
                 f'<div><h3>{E(rtitle(r))}</h3><ul>{items}</ul><a href="{E(r["html_url"])}">Release notes</a></div></div>')
    if not rows:
        rows = '<div class="empty">Curo 6, the first stable release, is on its way. Until then you can <a href="install.html#try">try it on your own computer</a>.</div>'
    phone = ""
    for r in PHONE[:8]:
        names = ", ".join(E(a["name"]) for a in r["assets"] if a["name"].endswith(".apk"))
        shown = r["tag_name"].removeprefix("android-").lstrip("v")
        shown = re.sub(r"^[a-z]+-v", "", shown)
        phone += f'<div class="rel"><div><div class="v">{E(shown)}</div><div class="d">{day(r)}</div></div><div><h3>{E(r.get("name") or "Phone apps")}</h3><p class="d">{names}</p><a href="{E(r["html_url"])}">Downloads</a></div></div>'
    body = head("Releases", "Every Curodesk release, newest first. Curodesk counts its versions from 6.") + f'''
<div class="wrap" style="padding-bottom:60px">{rows}
<h2 style="font-size:22px;margin:48px 0 0">Phone apps</h2>{phone or '<p class="lead" style="font-size:16px;margin-top:12px">The phone apps come with Curo 6.</p>'}
<p style="margin-top:28px"><a href="{GH}/releases">All releases on GitHub</a></p></div>'''
    return frame("releases.html", "Releases", "Curodesk's releases and phone apps, newest first.", body, "releases.html")

def text_page(file, title, lead, html_body, desc):
    return frame(file, title, desc, head(title, lead) + f'<div class="wrap" style="padding-bottom:80px"><div class="prose">{html_body}</div></div>')

def moved(old, new, name):
    """The plugin page's address before Curo 7: not in the sitemap, it sends the reader on without a script."""
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{E(name)} · Curodesk</title>'
            f'<meta http-equiv="refresh" content="0; url={new}"><link rel="canonical" href="{SITE}/{new}"><meta name="robots" content="noindex"></head>'
            f'<body><p><a href="{new}">{E(name)} has moved here.</a></p></body></html>')

def not_found():
    body = '<div class="wrap page-head" style="padding-bottom:120px"><h1>This page is not here</h1><p>It may have moved. <a href="index.html">Go to the start</a> or <a href="features.html">see what Curodesk does</a>.</p></div>'
    page = frame("404.html", "Not found", "This page is not here.", body)
    PAGES.remove("404.html")
    # GitHub Pages serves 404.html at any depth, so its links and assets must be absolute.
    return re.sub(r'(href|src)="(?!https?:|#|mailto:)([^"]+)"', lambda m: f'{m.group(1)}="{SITE}/{m.group(2)}"', page)


# ------------------------------------------------------------------ write
def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "assets" / "shots").mkdir(parents=True)
    out = {"index.html": home(), "features.html": features(), "apps.html": apps(), "install.html": install(),
           "roadmap.html": roadmap(), "releases.html": releases(),
           "privacy.html": text_page("privacy.html", "Privacy", "Short, because there is little to say: Curodesk does not collect anything.", PRIVACY, "Curodesk keeps your data on your server and collects nothing."),
           "about.html": text_page("about.html", "About Curodesk", "A quiet place for the things you keep track of, on a server you own.", ABOUT, "Why Curodesk exists and what it believes.")}
    for p in PLUGINS:
        out[PAGE[p[0]]] = plugin_page(p)
    out["404.html"] = not_found()
    # Releases tell history in the names of their day; every other page uses today's part names.
    for name, page in out.items():
        found = name != "releases.html" and OLD_NAMES.search(re.sub(r"<[^>]+>", " ", page))
        if found:
            raise SystemExit(f"{name} still says {found.group(1)}: use the part's current name (content.py, data/roadmap.json)")
    for key, new in PAGE.items():
        if f"{key}.html" != new:
            out[f"{key}.html"] = moved(f"{key}.html", new, BY_KEY[key][1])
    for name, page in out.items():
        (OUT / name).write_text(page)
    shutil.copy(HERE / "site.css", OUT / "assets" / "site.css")
    for f in (HERE / "static").iterdir():
        if f.is_file():
            shutil.copy(f, OUT / "assets" / f.name)
    for f in (HERE / "static" / "shots").iterdir():
        shutil.copy(f, OUT / "assets" / "shots" / f.name)
    today = datetime.date.today().isoformat()
    urls = "".join(f"<url><loc>{SITE}/{'' if p == 'index.html' else p}</loc><lastmod>{today}</lastmod></url>" for p in PAGES)
    (OUT / "sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>')
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")
    (OUT / ".nojekyll").write_text("")
    print(f"built {len(out)} pages into {OUT}")


if __name__ == "__main__":
    main()
