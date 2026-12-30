# Curo for GNOME: design rules

Settled with István on 2026-12-24 while trying the app. Every later part follows these rules; change one only when he asks.

## The four apps (Curo 6, István 2026-12-27)

0. Curo for GNOME is four apps: Secretary (`org.curo.Secretary`: Overview, Upcoming, Manage with volumes and syncing),
   Notes (`org.curo.Notes`: Curodemic and Curonote in one, with the text window), Library (`org.curo.Library`: Curoread,
   with articles) and Music (`org.curo.Music`: Curosound). Below, Sound means Music, Curodemic means Notes and Curoread means Library.

## Windows

1. One window per item. Opening a task, event or habit shows it ready to change: there is no separate view window and edit window.
2. A window shows only the rows that hold something. Empty fields come back through "Add a Detail".
3. No loose text in windows: no explanations, no hints, no "This week".
4. Buttons are GNOME's own, and the user's theme draws them. Cancel goes on the left and the action on the right. A window that only changes things at once has Close.
5. Clicking outside a window closes it. If something was typed and not saved, it asks "Discard changes?" first.
6. Every window has a set width and a minimum height. Narrower than 360 px it becomes a bottom sheet.
7. A list's add button is a + beside its heading. Actions are full-width rows. A destructive action comes last, in red, and asks first.
8. A toast shows only after the server has saved. A batch gives one toast, and a change that is easy to slip on has Undo.

## Rows

9. Every row starts with the same 32 px circle: a task's level, a habit's state for today, an event's first tag icon.
10. Pills have no coloured background. Times and dates are grey text (red when late), and a status is an icon, not a word.
11. Tags use the web's Lucide icons (bundled, `gui/tag_icons/`) and the web's 24 tag colours, so an item looks the same in both.
12. An item opened in place shows two rows at most. Everything else goes in its edit window, opened with the pencil.

## Items

13. A task has a level, not done or not done: To Do, In Progress, Waiting, Done.
14. An event is edited as a start date and time and an end date and time. Upcoming shows the start and the end.
15. Dates and times use Curo's own picker, like the web's: a month grid and a quarter-hour list (the end's list shows lengths). Tags use a dropdown with search.
16. A habit opens in place. A yes/no habit shows an 18-week heatmap and a counted one shows 30-day bars with the target as a line. Its window has Today only, with minus, plus and an amount.

## Settings and files

17. Settings has four pages, General first: General, Reminders, Files, Advanced. No over-explaining.
18. Quiet hours are GNOME's Do Not Disturb on a schedule (From and To as menus). Curo has no quiet mode of its own and turns Do Not Disturb off only if it turned it on.
19. Folders and volumes live in Manage. A new volume needs only a name, then Create, and its folder can be picked when adding it.
20. An opened volume shows Paused and Folder. Its edit window has the name (a new name reaches the server and the other computers), the folder (click it to move the volume), Kept on this computer, and Stop Syncing last.
20a. No synced folder has a fixed place. Setting one up (a server folder, a new volume, joining one) opens the GNOME folder picker at
    the user's Music, Pictures, Videos or Documents folder, and it can be moved later from its edit window. Folders set up before
    this stay in ~/Curo. In the terminal: `curo folders keep <kind> --path <folder>`.
21. Music, Books, Videos and Pineart are copies of the server's. They only receive, go into an empty folder only, and what is changed here is put back into the Bin. The Bin keeps files 90 days.
22. Curosound plays the synced Music volume. Another folder can be picked in Sound's Settings; it is only read (rule 27).

## GNOME Files and the top bar

23. Files shows a small mark on every synced folder and what is in it (synced, syncing, paused, problem) and lists the synced folders in its sidebar. Only sidebar lines Curo added are ever changed.
24. Right-click on a synced folder: Pause Syncing or Resume Syncing, Open in Curo, Stop Syncing… (it asks first, in the window). On a folder of yours: Make This a Volume. On a part of Music, Books or Videos: Server Only.
25. Files and the top bar ask Curo's service over the session bus (org.curo.Service, `src/curo_desktop/dbus.py`) and know nothing themselves.

## Sound

26. Curosound is its own window and app (org.curo.Sound), calm like the web's Sound: one header bar over the whole
    window (Back, one search in the middle, the menu), the places at the left with no header of their own, the queue as a right
    panel, a flat player bar (shuffle, previous, play, next, repeat; ♥, lyrics, queue, volume at the right). Lists have no box
    or lines: a 32 px cover at the left, title and artist (one line sits in the middle), the time in grey, ♥ and ⋯ on hover.
    Albums, Artists (round pictures: artist.jpg, else one of their covers) and Genres are cover grids as on the web. Search
    finds songs, albums, artists and playlists as you type. The lyrics fill the window over the blurred cover; Esc leaves.
    Long lists and grids are made as they scroll; lists, pages and lyrics are kept until the library changes and covers are
    made ahead, so moving between pages is instant. The window moves when dragged anywhere empty, the lyrics view too, and
    the lyrics view keeps the window's own buttons (close…). Right-click opens the same menu as ⋯ where useful: songs, album,
    artist and genre cards, sidebar playlists, the queue. Nothing in Sound explains itself: no hint lines, subtitles or
    advice, in Settings and on empty pages alike (István, 2026-12-24).
    Every page starts with its title under the search. Albums, playlists, mixes, genres and artists open with the web's
    header: the picture (a cover; four album covers; or made art from the name), what it is, the name big, a line of facts,
    then Play, Shuffle and ⋯; an artist adds Popular, Albums, Singles and EPs, Appears On. The volume sits in the bar.
    Settings, titles only (no explanations): Playback (gapless, crossfade 0–12 s that never fades the next track of
    the same album, even loudness, volume at 0 pauses, step back), Output (where it plays), Library, Lyrics (size; Latin readings, which the service keeps from Curo,
    names with the songs and lyrics a few each round, so Sound stays offline), Start, Curo. Both apps have their own
    icon (packaging/icons: full colour and symbolic), from the Curo mark and Sound's violet.
27. Songs, covers and lyrics are the local Music files; everything else is Curo's (István, 2026-12-24 14:45): likes, plays,
    playlists, mixes, the daily mix and tops come through the background service, which asks the server and keeps the answer
    for offline use, and tells Sound when it changed. Sound itself never goes online. With another folder picked in Settings,
    Curo's playlists and mixes still show, songs not in that folder greyed, and what is changed there stays on this computer.
    Closing the window while music plays keeps it playing; GNOME's media controls (MPRIS) drive it, both ways (play state,
    repeat, shuffle, volume).
28. Covers and lyrics come only from inside the song files (files are hubs: no sidecar files), never looked up online.
29. Likes, plays and playlist changes (add, remove, reorder by dragging or Move Up/Down, also several picked at once) wait in a
    small outbox that the background service sends in order; the music files are never changed. A playlist's ⋯ menu also
    edits its name and description, sorts it once, removes duplicates and deletes it (with Undo); a playlist's and an artist's
    picture are chosen there too and sent to Curo at once, so the web, the phone and Sound show the same one (István,
    2026-12-30). Library care, adding songs, song covers, Guess the song and statistics stay on the web.
29a. Every picture has one shape whatever the theme (gui/sound_art.py): an artist a circle, everything else a square with
    the web's corners (8 px, 4 px on rows). A mix shows four album covers or the web's made picture (same hash, colours and
    layouts as sound.js mixArt); a playlist its own picture, else its first song's cover; an artist's face follows the web's
    rule (own picture, else the most played song's cover). Covers are kept as small JPEGs; a cover found nowhere is looked
    for again after six hours, and a server that can't be asked notes nothing. Artist and album under every song are links,
    underlined on hover.

## Three standing criteria (István, 2026-12-25)

Every part, now and later, is checked against these three.

30. Connection. Being offline is a normal state. Curo says so once with one calm notification, keeps working from what it
    has, queues what was done, and sends it when the server is back. It syncs at once after the computer wakes or the network
    changes, without waiting for its next round.
31. Size. A change far beyond the usual (thousands of files, or many tasks, notes or playlists, gone or rewritten in one run)
    is an urgency block: sync with the server stops for what it touches, and one window asks what to do: restore what
    changed, keep the changes, disconnect this computer, or connect again later. The per-folder delete fuse stays underneath
    it. The block covers records sent through the API as well as files.
32. Modularity. Every feature can be turned on or off, changed and fitted to the person. The features are there; the person
    decides. Settings shows each one as a switch or a choice, and turning one off leaves nothing running for it.
33. Records as files (FS-12). Tasks and events can be kept as .ics files in ~/.local/share/curo/files/Tasks and …/Calendar
    (Curo's own data stays out of the home folder; a Folder row moves them), one file
    per item, named after its title; each kind is off until switched on in Settings, Files, As Files. Edits from any program
    go back after the grace window; a deleted file sends the delete and leaves the item's copy in the Curo Bin (90 days),
    and dropping that copy back brings it again; a missing folder is made again, never read as everything deleted.

## Curonote (2026-12-26)

34. Curonote (org.curo.Curonote, `curo curonote`) is the desktop side of the Curonotes plugin: quick notes and the journal, nothing
    else (no wikilinks, lecture notes or documents: those are Curodemic's). A small window (460 × 640, down to 360 wide) with one
    header bar: + at the left, Notes and Journal in the middle, search and the menu at the right. A note opens on its own page
    with its title as the first line; the file keeps its name while typing and takes the new title when the page is left.
    The folder is only one the person picks (no automatic place); until then the window shows Choose Folder. It writes the same
    files as Curodemic and the web (Quick Notes/<title>.md, Journal/<year>/<YYYY-WW>.md), so one folder can be open in both.
    The journal is the week's file, ‹ and › a week back and on; today's heading ("## Saturday 26 December") is shown ready to
    write under and written only once something is typed. A folder that is gone, or that lost many notes in one read
    (urgency numbers), is never read as deleted: what was there stays shown, nothing is written, and a banner offers to read
    the folder again. `curo curonote quick` opens only the quick note window; text written before a folder is picked waits in
    Curo's data folder and comes in once one is. Parts: Journal, Day Headings, Search, Quick Note Window, Faint Markdown.

## Curoread (2026-12-26)

35. Curoread (org.curo.Curoread, `curo curoread [uid]`) follows the web's Curoread pages (decisions D20, D21) in the Curodav
    look and Sound's calm: one header bar (sidebar, Back, one search in the middle, the menu), the places at the left (Home,
    Browse, then Reading and Curoread's own collections, + beside their heading to make one), every page starting with its
    title. Home: Continue Reading as three equal cards, then Reading and Recently Added on the left, Figures and Collections on
    the right. Browse holds only what has a file on the server, as covers (or a list); a series (two or more of one kind with
    the same series name, manga and comics one kind) is one cover with its count, and opens like a Sound album: a compact
    head (small cover, name, facts, Read Next, ⋯), then numbered rows with the year and how far each got. Reading fills
    itself (In progress, or opened and not finished); nothing is planned by being downloaded. Statuses and finding books stay
    in Curotrack.
36. A book reads a chapter at a time from the server's text, kept once read (as Curodemic reads); the Aa menu has size, System,
    Light, Sepia, Dark and the font; a selection offers the four highlight colours and Copy. A comic or manga reads page by
    page from its archive (CBZ or ZIP), fetched once and kept; manga goes right to left (Preferences can change it), the
    whole page or its width. Any other file opens in another app. The place read is one place per book, shared with the web
    and the phone, kept and sent later when offline.
37. Copies kept offline live in Curo's cache unless another folder is picked; a download goes to a part file and is renamed
    when whole, never leaves less than 512 MB free, and is removed only by the person. The library list is kept for offline;
    one card in the bell says the shelves are what this computer has. A list from the server that lost far more than usual is not
    taken: the kept one stays and a banner offers "Take the New List". Parts: Home, Reading, Collections, Figures, Keep
    Offline, Highlights, Series as One Cover.
38. Every app has a bell in its header bar, just left of the main menu (István 2026-12-26, as the web and the phone): what the
    app is reading, refreshing, loading or downloading goes there, never a spinner in the header or a toast in the corner.
    Two tabs, Notifications and Processes, each line a card. A notification with a key replaces the one before it (one
    "Offline") and goes when the state is fine again; the count of unread ones sits on the bell. A process shows its
    progress and puts a dot on the bell; a short load that ends well leaves no card, a long one stays as Finished until
    cleared, one that fails stays and also shows one toast. Toasts stay for answers to what the person just did (Saved,
    Copied, Undo). A placeholder spinner inside a page that is filling in is not a status and stays. Curonote's small
    window shows the bell only while it holds something. Code: gui/bell.py.
39. Sound's Filters are a button beside the search in the header bar, opening a menu as the web's Filters panel: Genre,
    Decade, Country and Language where the songs have them, Liked, and the page's own Order; on search results also what
    to Show (All, Songs, Albums, Artists, Playlists). Short lists are rows of round choices, long ones a drop-down you can
    type in; the number of filters set sits on the button. The button shows only on pages with a list. Code:
    gui/sound_filters.py, music/filters.py.
