"""The words of Curo's site. Kept apart from build.py so the copy can be read and edited on its own; see VOICE.md."""

ICONS = {  # Lucide paths, MIT licence
    "curodav": '<path d="M8 2v4"/><path d="M16 2v4"/><rect width="18" height="18" x="3" y="4" rx="2"/><path d="M3 10h18"/><path d="m9 16 2 2 4-4"/>',
    "curonotes": '<path d="M13.4 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7.4"/><path d="M2 6h4"/><path d="M2 10h4"/><path d="M2 14h4"/><path d="M2 18h4"/><path d="M21.378 5.626a1 1 0 1 0-3.004-3.004l-5.01 5.012a2 2 0 0 0-.506.854l-.837 2.87a.5.5 0 0 0 .62.62l2.87-.837a2 2 0 0 0 .854-.506z"/>',
    "curodemic": '<path d="M21.42 10.922a1 1 0 0 0-.019-1.838L12.83 5.18a2 2 0 0 0-1.66 0L2.6 9.08a1 1 0 0 0 0 1.832l8.57 3.908a2 2 0 0 0 1.66 0z"/><path d="M22 10v6"/><path d="M6 12.5V16a6 3 0 0 0 12 0v-3.5"/>',
    "documents": '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M10 9H8"/><path d="M16 13H8"/><path d="M16 17H8"/>',
    "purse": '<path d="M19 7V4a1 1 0 0 0-1-1H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v4h-3a2 2 0 0 0 0 4h3a1 1 0 0 0 1-1v-2a1 1 0 0 0-1-1"/><path d="M3 5v14a2 2 0 0 0 2 2h15a1 1 0 0 0 1-1v-4"/>',
    "curotrack": '<path d="M3 3v16a2 2 0 0 0 2 2h16"/><path d="m19 9-5 5-4-4-3 3"/>',
    "curoread": '<path d="M12 7v14"/><path d="M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z"/>',
    "curofinn": '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M7 3v18"/><path d="M3 7.5h4"/><path d="M3 12h18"/><path d="M3 16.5h4"/><path d="M17 3v18"/><path d="M17 7.5h4"/><path d="M17 16.5h4"/>',
    "curosound": '<path d="M3 14h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-7a9 9 0 0 1 18 0v7a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3"/>',
    "curocast": '<path d="M4 11a9 9 0 0 1 9 9"/><path d="M4 4a16 16 0 0 1 16 16"/><circle cx="5" cy="19" r="1"/>',
    "curogame": '<line x1="6" x2="10" y1="11" y2="11"/><line x1="8" x2="8" y1="9" y2="13"/><line x1="15" x2="15.01" y1="12" y2="12"/><line x1="18" x2="18.01" y1="10" y2="10"/><path d="M17.32 5H6.68a4 4 0 0 0-3.978 3.59c-.006.052-.01.101-.017.152C2.604 9.416 2 14.456 2 16a3 3 0 0 0 3 3c1 0 1.5-.5 2-1l1.414-1.414A2 2 0 0 1 9.828 16h4.344a2 2 0 0 1 1.414.586L17 18c.5.5 1 1 2 1a3 3 0 0 0 3-3c0-1.545-.604-6.584-.685-7.258-.007-.05-.011-.1-.017-.151A4 4 0 0 0 17.32 5z"/>',
    "phone": '<rect width="14" height="20" x="5" y="2" rx="2"/><path d="M12 18h.01"/>',
    "monitor": '<rect width="20" height="14" x="2" y="3" rx="2"/><path d="M8 21h8"/><path d="M12 17v4"/>',
    "globe": '<circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/><path d="M2 12h20"/>',
    "server": '<rect width="20" height="8" x="2" y="2" rx="2"/><rect width="20" height="8" x="2" y="14" rx="2"/><path d="M6 6h.01"/><path d="M6 18h.01"/>',
    "lock": '<rect width="18" height="11" x="3" y="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
    "power": '<path d="M12 2v10"/><path d="M18.4 6.6a9 9 0 1 1-12.77.04"/>',
    "shield": '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/>',
    "palette": '<circle cx="13.5" cy="6.5" r=".5" fill="currentColor"/><circle cx="17.5" cy="10.5" r=".5" fill="currentColor"/><circle cx="8.5" cy="7.5" r=".5" fill="currentColor"/><circle cx="6.5" cy="12.5" r=".5" fill="currentColor"/><path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.926 0 1.648-.746 1.648-1.688 0-.437-.18-.835-.437-1.125-.29-.289-.438-.652-.438-1.125a1.64 1.64 0 0 1 1.668-1.668h1.996c3.051 0 5.555-2.503 5.555-5.554C21.965 6.012 17.461 2 12 2z"/>',
    "plug": '<path d="M12 22v-5"/><path d="M9 8V2"/><path d="M15 8V2"/><path d="M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z"/>',
    "github": '<path d="M15 22v-4a4.8 4.8 0 0 0-1-3.5c3 0 6-2 6-5.5.08-1.25-.27-2.48-1-3.5.28-1.15.28-2.35 0-3.5 0 0-1 0-3 1.5-2.64-.5-5.36-.5-8 0C6 2 5 2 5 2c-.3 1.15-.3 2.35 0 3.5A5.403 5.403 0 0 0 4 9c0 3.5 3 5.5 6 5.5-.39.49-.68 1.05-.85 1.65-.17.6-.22 1.23-.15 1.85v4"/><path d="M9 18c-4.51 2-5-2-7-2"/>',
    "menu": '<path d="M4 6h16"/><path d="M4 12h16"/><path d="M4 18h16"/>',
}

# Plugin pages: key, name, short line for cards, page title, lead, screenshot (or None), caption, features [(title, text)], needs, apps
PLUGINS = [
    ("curodav", "Curodav", "The secretary: Home, tasks, calendar, files",
     "Curodav, your secretary", "Curodav is the heart of Curo. It keeps your day on one calm page: what is on, what is due and what comes next.",
     "calendar", "The week: classes, meetings and plans, with the tasks of each day beside them.",
     [("Home", "Today's events, tasks due today and this week, and the reminders coming up. Spaces such as Work or Family can be views of their own."),
      ("Tasks", "A list grouped by when things are due, a board for projects, and tags and spaces to sort them."),
      ("Calendar", "Four weeks at a glance, a week with hours, and a plan view. Repeating events, all-day events and reminders."),
      ("Time set aside", "Mark hours for work, leisure, sleep or travel, and see how your week is really spent."),
      ("Habits", "Daily or on chosen days, a count such as glasses of water, or something to avoid. Streaks count what was due, not every day."),
      ("Contacts", "People with their details and notes, on the web and in Curodav Mini. Habits and Contacts can each be switched off."),
      ("Explorer", "Your files as real files, in folders and volumes, with a Bin for what you delete."),
      ("Search and notifications", "One search box for everything, and reminders on every device you pair.")],
     [], ["Curodav Mini for Android", "Curodav for Desktop (coming)"]),
    ("curonotes", "Curonotes", "Quick notes and a journal",
     "Curonotes", "Write a thought down before it is gone. Curonotes opens a small window, saves as you type, and keeps every note as a Markdown file you can open anywhere.",
     None, "",
     [("A small window", "New notes open in a light window over what you were doing, not a full-screen editor."),
      ("A journal", "One note a day if you want it, found again by date."),
      ("Plain Markdown", "Each note is a real .md file in a folder you choose. Open it with any editor."),
      ("Tags and spaces", "Sort notes the same way you sort tasks and events.")],
     [], ["Curodav Mini for Android", "Curonotes for Desktop (coming)"]),
    ("curodemic", "Curodemic", "Study, teaching, sources and citations",
     "Curodemic, for study and teaching", "Curodemic is for people who learn, teach and write. Courses, timetables, lecture notes and sources live together, and citations write themselves.",
     "academic", "Academic shows the week's classes, with what you study and what you teach beside it.",
     [("Academic", "Courses with their timetable, odd and even weeks, rooms, exams, coursework, attendance and grades."),
      ("Teaching", "Classes you teach, a year plan of units and hours, lesson plans for each lesson, and tests on the calendar."),
      ("The Notebook", "A full editor for lecture notes and articles, with headings, tables, callouts and timelines."),
      ("Sources and citations", "Keep your sources once and cite them in Chicago style or others. The bibliography follows."),
      ("Highlights", "Highlight in Curoread and send the passage to a note, with its citation."),
      ("Readings and homework", "Each course keeps its reading list and homework, and the overdue ones come to Home.")],
     [], ["Curodemic for Desktop (coming)"]),
    ("documents", "Documents", "Worksheets, articles and real PDFs",
     "Documents", "Documents turns your notes into finished pages: worksheets, tests, letters and articles, typeset and saved as PDFs.",
     None, "",
     [("Kinds of document", "Worksheets, tests, articles, letters and more, each with a layout that fits it."),
      ("Your details once", "Name, school or institution are filled in for you."),
      ("Templates", "Start from one of yours and change only what is new."),
      ("Real PDFs", "Print, send or keep them. They are files in your Explorer.")],
     ["Curodemic, for sources and citations in documents"], []),
    ("purse", "Purse", "Accounts, spending and limits",
     "Purse", "Purse shows where your money went this month, in a few calm lines. Write a payment in seconds on the phone and see the year when you want it.",
     "purse-insights", "Insights shows the months of the year and where the money went.",
     [("One month at a glance", "Income, spending, what is left and what went into savings."),
      ("Accounts", "Bank, savings, cash and credit cards, each with its balance and trend."),
      ("Tags and limits", "Tag spending and set a monthly limit for the tags that matter."),
      ("Insights", "Each month of the year, and the tags that took the most.")],
     [], ["Purse for Android"]),
    ("curotrack", "Curotrack", "Lists of what you read, watch, hear and play",
     "Curotrack", "Curotrack keeps the lists of the things you love: books, comics, films, series, anime, music and games, with what you finished, what you are on and what is next.",
     "curotrack", "Curotrack's Home: what you are on, your authors and what changed lately.",
     [("Everything in one list", "Books, manga, comics, films, series, anime, games and albums, each with its own kind of progress."),
      ("Status and scores", "Planned, in progress, on hold, finished or dropped, with a score in the scale you like."),
      ("Collections", "Your own shelves, by space, genre or anything else."),
      ("Details found for you", "Covers and details looked up from public sources when you ask, never without it."),
      ("Stats", "What you finished each month, and how this year compares with last."),
      ("The players", "Curoread, Curofinn, Curosound, Curogame and Curocast open what Curotrack lists.")],
     [], []),
    ("curoread", "Curoread", "Books, comics and manga to read",
     "Curoread", "Curoread is the reader for the books, comics and manga on your server. It remembers your page on every device.",
     None, "",
     [("A reader for each kind", "EPUB and PDF books, comics and manga page by page."),
      ("Your place, everywhere", "Stop on the phone and go on at the desk."),
      ("Highlights", "Mark passages as you read. With Curodemic on, send them to a note with their citation."),
      ("Read aloud", "Have a book read to you by a voice that runs on your own server."),
      ("A home that encourages", "What you are reading, your streak and what you finished, with no pressure.")],
     ["Curotrack"], ["Curoread for Android", "Curoread for Desktop (coming)"]),
    ("curofinn", "Curofinn", "Anime, films and series to watch",
     "Curofinn", "Curofinn plays the films, series and anime you keep on your server, and marks the episode you watched in Curotrack.",
     None, "",
     [("Series like albums", "Seasons and episodes laid out the way you would expect."),
      ("Continue watching", "Pick up where you stopped."),
      ("Collections", "Your own lists, and a Watching list that fills itself.")],
     ["Curotrack"], ["Curofinn for Android"]),
    ("curosound", "Curosound", "Your music, with lyrics",
     "Curosound", "Curosound is a player and a keeper for your own music. Albums, artists and playlists, with synced lyrics and good covers.",
     None, "",
     [("Your library, tidy", "Fix tags, covers and loudness, and find songs that are missing details."),
      ("Synced lyrics", "Words that follow the song, full screen if you like."),
      ("Plays that count", "A play counts only when most of the song was heard."),
      ("Replay", "Your year in music as a short printable summary."),
      ("Guess the song", "A small game with your own library.")],
     ["Curotrack"], ["Curosound for Android", "Curosound for Desktop (coming)"]),
    ("curocast", "Curocast", "Feeds, saved links and podcasts",
     "Curocast", "Curocast follows the sites and podcasts you care about. New articles wait in Unread, sorted by the keywords you choose.",
     "curocast", "Curocast with an article open: feeds by keyword on the left, the reading pane on the right.",
     [("Feeds by keyword", "Group what you follow as History, Teaching or anything else."),
      ("Saved and Links", "Keep an article for later, or save a link you found anywhere."),
      ("Podcasts", "Follow a show, listen in the browser, and your place is kept to the second."),
      ("Quiet by design", "A new feed shows its newest few articles, not a flood.")],
     ["Curotrack"], ["Curocast for Android"]),
    ("curogame", "Curogame", "The games you play",
     "Curogame", "Curogame lists the games you are playing, the ones you finished and the ones you want to try, next to your books and films.",
     None, "",
     [("Playing, finished, next", "The same calm lists as the rest of Curotrack."),
      ("Hours and scores", "Track hours played and rate what you finished.")],
     ["Curotrack"], []),
]

PRIVACY = """
<h2>Your data stays with you</h2>
<p>Curo runs on a server you own or rent. Your tasks, notes, money and media are stored there and nowhere else. There is no Curo cloud and no account with us: there is nothing for your data to be sent to.</p>
<h2>Nothing is shared without an account</h2>
<p>Curo has no public links. Nothing in it can be opened by someone who does not have an account on your server.</p>
<h2>Looking things up</h2>
<p>When you ask Curo to find details for a book or a film, it asks a public source, such as Open Library, for that one title. It never sends your lists. You can switch these lookups off.</p>
<h2>The AI connector</h2>
<p>If you connect an AI assistant to Curo, it can read and write your notes and tasks through your own server, with a token you create and can revoke. It can never delete anything.</p>
<h2>This website</h2>
<p>This site has no analytics, no trackers, no cookies and no web fonts. It is a set of plain pages.</p>
<h2>The phone apps</h2>
<p>The apps talk only to your server. They collect nothing and send no usage data.</p>
<h2>Security</h2>
<p>If you find a vulnerability, please report it privately first, as described in the security policy on GitHub.</p>
"""

ABOUT = """
<h2>Why Curo exists</h2>
<p>Most of us keep our days in a dozen apps: a to-do list here, a calendar there, notes in a third, a reading tracker, a budget app, a music service. Each one rents us a corner of our own lives.</p>
<p>Curo puts those corners back in one place that you own. It starts as a secretary, because the day comes first, and grows only as far as you want it to.</p>
<h2>The name</h2>
<p>Curo comes from curator: someone who looks after a collection with care. Hence the tagline, <em>Curate what's yours.</em></p>
<h2>What we believe</h2>
<ul>
<li><strong>Calm over clever.</strong> Fewer buttons, quieter pages, no edit modes. Things are simply editable.</li>
<li><strong>Your files are real files.</strong> Notes are Markdown, books are EPUBs, music is music. If Curo disappeared tomorrow, your files would still open.</li>
<li><strong>Off means gone, not lost.</strong> Switch off what you do not use. Its data stays and comes back when you switch it on.</li>
<li><strong>It should run for a year without you.</strong> Curo looks after itself, makes its own backups and keeps working without updates.</li>
<li><strong>Nothing public, ever.</strong> There are no share links to leak.</li>
</ul>
<h2>Where it came from</h2>
<p>Curo is the successor of Curodav, a self-hosted secretary that grew plugin by plugin. Curo rebuilds it as a small shell with everything else as a plugin, and counts its versions from 6. If you ran Curodav, Curo can bring all of your data over.</p>
<h2>Free software</h2>
<p>Curo is free software under the GNU Affero General Public License 3.0. You can read, change and share the code. There is no paid edition.</p>
"""
