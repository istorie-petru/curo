---
title: Components
status: v1 (2026-12-21), the component kit of 5.9.0
---

Every shared part of the interface is one element or one service of the kit in `webapp/src/static/ui/kit/`. The hub, Sound, Plack, Pineart and Captures all load the same built files, `static/ui/kit.js` and `static/ui/kit.css`. This page says when to use which part. Each kit file starts with a comment that lists every option.

## K1 How the kit works  **[core test]**

- Plain custom elements in the light DOM, named `cd-*`. No framework, no build chain, no Shadow DOM. `uv run python scripts/build_static_bundle.py` only joins the files; run it after a change.
- An element's markup is written in its script and nowhere else. A template writes the tag with its attributes, mostly through a macro in `_modal.html`, `_inputs.html`, `_view_rows.html` or `_form_rows.html`. A script writes `cd("switch", { name, label, onchange })`.
- Attributes are read once, when the element enters the page. After that its properties change it. `.make()` builds an element before it is in the page.
- An input element behaves like an input: `.value` (or `.checked`) and a native `change` that bubbles. `name`, `form`, `id` and `data-*` end up on the real input inside, so a form sends what it always did.
- `kit.css` gives every element its size before the script runs (`:not(:defined)`), so nothing jumps.
- Content that comes later (a swapped region, a window) is handled by `cd.onContent(fn)`, which also runs once for the page. An element needs nothing.
- `kit.css` also holds the weights: no bold anywhere, 500 for a window title and the filled button (F11).
- Texts inside the kit go through `tr("…")` and have their Romanian in `src/i18n/ro/core.json`.
- `tests/core/test_component_kit.py` fails when a page builds its own window, menu, placement, right click, toast, empty state or date field.

Do not copy a part to change it. Give the element an option, or a class of the page's own, and every app gets the fix.

## K2 Windows

`<cd-window>` is the only window. Windows stack, the page behind does not scroll, and on a phone a window is a sheet that is dragged down to close. Escape, Tab, Ctrl+Enter and the browser's Back always act on the top one.

| Use | How |
|---|---|
| A page of the server in a window | the `modal` macro in the template, `data-modal="/tasks/1"` on the link |
| A window made by a script | `const w = cd.window({ title, body, done, submit })`, then `await w.result` |
| A yes or no question | `await cd.confirm("Delete this album?", { confirmLabel: "Delete" })` |
| Files to send | `cd.window.upload({ title, accept, files, send, onDone })`; `cd.send(url, form, { signal, onprogress })` sends one with its progress |
| Files that become entries | `cd.window.add({ title, accept, files, receive, plan, page, drop, done })`; `cd.add(picker, o)` for a server window; `cd.add.page`, `cd.add.find`, `cd.add.pick`, `cd.add.text`, `cd.add.cover` draw a page (`ui/kit/add.js`) |

- Attributes: `data-modal-kind` (view, reader, new, upload, find, action, question), `data-size`, `title`, `back`, `back-name`, `form`, `save`, `save-icon`, `cancel-url`, `done-url`. Slots: `cover`, `subtitle`, `suffix`, `menu`, `more`, `extra`, `save`, `options`. The macro fills them; the kit draws the footer of each kind.
- Every script window names its kind: `cd.window({ kind, size, … })`, kind being view, reader, new, find or action; the width comes from it, so no `maxWidth`. `cancel: "Cancel"` without `done` gives Cancel alone, for a window whose choices are its body.
- A script's View window: `cd.window({ kind: "view", menu, title, body: [cd.rows("Playlist", cd.openRow("type", "Name", input), …)] })`. `menu` takes `cd.menu` entries for the ⋯ beside X, Delete last. `cd.rows(title, ...rows)` is a soft card, `cd.openRow(icon, label, ...control)` a row whose input is always open; in a template they are `vi_rows('Title')` and `open_row(icon, label, attrs=)`.
- Services: `cd.window.open(url)`, `.swap(url)` (another window in the open one's place, with no step back), `.close()`, `.refresh()`, `.isOpen()`, `.markChanged()`.
- A window opened from a window replaces it and keeps its own history entry: Back, Escape and the header's chevron all return to the one before. Back asks first when something typed would be lost.
- Without `form` the window shows Done; with it, Cancel and Save.
- Do: give `canClose` when typed text could be lost. Don't: write a `modal-header`, an overlay or a `<dialog>`.

## K3 Menus and right click

| Part | When | How |
|---|---|---|
| `<cd-menu label="More actions">` | the ⋯ of a row, card or header, written by a template | its children are the items: links, buttons, forms, `<hr>`, `<div submenu="View">`; `slot="trigger"` replaces the ⋯; `find="Search"` puts a search box above more than seven items |
| `cd.menu(button, items, options)` | a menu a script opens | items are `{ label, icon, onSelect, checked, danger, key, items, href }`; `null` starts a group |
| `cd.contextMenu(target, items)` | a right click, a long press or Shift+F10 | the same items as the row's ⋯, or a function that returns them |

- Every menu, dropdown and picker opens through `cd.popover`, which puts it on one layer (`--z-floating`) above windows, stacked windows and bars. Never give a panel a z-index of its own.
- A row that holds a `<cd-menu>` already answers a right click with it.
- An item that a hold starts to drag carries `data-cd-hold`: its menu opens when the finger is lifted without having moved.
- `data-cd-row` marks a row whose menu should open from anywhere in it.
- Delete comes last, with `danger`.
- Text boxes, films and anything with `data-native-menu` keep the browser's menu.
- Don't: listen for `contextmenu` yourself.

## K4 Floating things

- `cd.popover({ panel, anchor })` shows any panel of your own beside a button. It closes on a press outside, on Escape, on Tab and when the page scrolls.
- `cd.place(panel, { anchor | point | rect, side, align })` only places it, and `cd.floating.open(close, { panel, anchor })` registers it. A panel that is placed must be registered, so only one thing is open at a time.
- An open panel keeps its side and follows its button when the page scrolls (`scroll: "follow"`, as dropdowns do). It closes when the button leaves the screen.
- A search or add box inside a panel sits in a `cd-panel-head` or `cd-panel-foot`: it stays in place and only the list scrolls.
- `cd.area()` is the usable part of the screen: without the header, the phone's bottom bar, the notch and the on-screen keyboard. Nothing floating leaves it.
- Don't: work out `top` or `left` by hand. The page geometry that may (a calendar bar, a masonry, a drag) is listed with its reason in the core test.

## K5 Choices

`<cd-choice mode name label>` with `<cd-option value checked icon color group>` children is the one dropdown.

| Mode | For |
|---|---|
| `single` | one of several, closes on a pick |
| `select` | several, "None" when empty |
| `names` | several, listed by name (tags, people, artists) |
| `filter` | several, "All" when none or all are ticked |
| `custom` | your own panel in `slot="panel"` |

- `.value` is a text, or a list for several. `.options` replaces the options.
- The search box comes by itself above seven items; `search="always"` or `"never"` decides otherwise. With `allow-new` the search box also adds what was typed.
- `remote="/address"` lets the server search. `empty` is the word for nothing picked.
- `<cd-tags>` is the tag form of it. `<cd-look colors icons>` picks a colour and an icon in one panel. `<cd-segmented>` shows a few choices side by side: use it for two to four short words.

## K6 Fields

| Element | What it is | Attributes worth knowing |
|---|---|---|
| `<cd-switch>` | a yes or no that takes effect at once | `name`, `checked`, `label` |
| `<cd-search-field>` | the one search box | `label`; `icon="plus"` for "add new" |
| `<cd-stepper>` | a small number between a minus and a plus | `min`, `max`, `step` |
| `<cd-date-field>`, `<cd-time-field>` | a day or a time, picked from its menu only (the box is read-only) | `value`, `min`, `max`, `required`, `compact` |
| `<cd-date-time-field>` | a day with its time: one box and one menu, the calendar beside the times | `value`; `part="start"` and `part="end"` inside one `[data-dtr]` move together, and a switch with `.dtr-allday` there leaves the times out |
| `<cd-parts>` | several parts that only make sense together: one line of text in the row, one menu with a line (`vf_part`) for each | `label`, `empty` (the words while it is empty); `data-say` and `data-join` on a line shape the text |
| `<cd-recurrence>` | Repeats and Ends | `name`, `value` (an RRULE) |
| `<cd-reminders>` | minutes before, ticked or typed | `name`, `value` |
| `<cd-upload>` | one file box, pressed or dropped on | `accept`, `multiple`, `large`, `crop="square"`, `pineart` |
| `<cd-uploads>` | the list of an Upload window: a drop zone, one row a file, Upload and Cancel (M9) | `max`, `field`, `done-url`, and those of `cd-upload` |
| `<cd-page-drop>` | the card shown while files are dragged over the page | `title`, `folders`; the property `onFiles` |
| `<cd-picture ratio>` | an upload with a second tab for Pineart | wraps a `<cd-upload>` |

Plain text, long text, numbers and passwords stay native inputs, written by the macros in `_inputs.html` or by `cd.field(label, input)` in a script.

## K7 Rows that save themselves

`<cd-row icon label field url empty>` shows a value and swaps in its editor on a press. It says Saving…, then a tick says Saved. A refused save puts the old value back and a toast says why. Only the row repaints.

- From the server: `url` and `field`, with the editor in `<template slot="edit">`.
- From a script: `cd("row", { key, icon, label, value, edit: "text", save })`. `edit` is `text`, `long`, `number`, `date`, `choice`, `choices` or a function.
- As an element: it fires `cd-save` with `{ key, value, wait(promise) }`. Pass your request to `wait` and the row does the rest.
- In a form saved by Done: `form-row`, `key`, `open` and `unset`, with the slots `show` and `edit`. An unset row waits under "Add a detail".
- Before and after a click a row looks the same (choice A, 2026-12-22). The `show` slot writes the words the input will show (a date through the `day` filter, a choice by its option's name, a coloured answer as its pill), and the kit draws the input on the same line height with no frame. An input is typed or picked, never both (István, 2026-12-22): text, long text, number and link are typed, with no menu, chevron or spinner arrows; a day, a time, a choice, tags, Look, reminders and recurrence are picked, and a search box lives inside the menu, never in the row. A row whose input opens a menu ends in one chevron (16px, muted), closed (`.vf-chev`, added by cd-row) and open (the input's own caret) in the same place; a typed input has none. Every floating panel opens from its button's side in 140 ms (a phone sheet rises in 200 ms) and closes with an 80 ms fade, in `cd.popover`; reduced motion gets a plain fade. No colour dot in a date value. A row whose only input is `<cd-switch>` is always open and marked `data-always`.
- `<cd-inspector>` holds rows in a side panel.
- `cd.saving(node)` gives the same sign to anything else: `.done()` or `.failed()`.

## K8 What the app says back

- `cd.toast(message, { variant, actions })` for a result or an error. An error names the field.
- `cd.toast.next(options)` shows it after the next page has loaded.
- `<cd-empty title icon text>` for an empty page, list or search: a short title and at most one action.
- Forms that ask or offer Undo carry an attribute: `data-delete-undo`, `data-archive-undo`, `data-confirm-sheet`. The list is at the top of `kit/forms.js`.

## K9 Lists and pages

- `<cd-pill color icon href>` or `cd.pill(name, { color })`: one coloured name.
- `<cd-breadcrumb>`: the way up, as links.
- `<cd-bulk-bar prefix merge edit delete>`: the bar for ticked rows.
- `<cd-all-apps>` with `<cd-app group href icon current>`: the app switcher.
- Repeatable rows are attributes, not an element: `data-rows-host`, `data-rows-add`, `data-rows-remove`.

## K9b Where you were

After Done, a save, a reload, Back or Forward, a list is as long as it was and scrolled where it was (István 2027-01-01, "a standardized and easy way so this bug disappears"). `cd.keep` (ui/kit/keep.js) is the only way; no app keeps scroll or row counts by hand.

- A page drawn by the server needs nothing: a reload or Back puts its scrolled boxes back, and a region refresh (`ccApi.refreshRegion`) keeps lengths and place.
- A list that grows (Load more, Show more, endless scroll) is registered once: `cd.keep.list(name, { count, more })`. `count()` says how many rows it shows; `more()` brings the next part (a promise is fine) and answers `false` when there is none.
- A page drawn by a script calls `cd.keep.restore()` each time it arrives at an address and has drawn its first rows: Back, Forward and a reload grow the lists back and scroll to the place; a click starts at the top. `cd.keep.scrollIn(el)` names its scrolling box when it is not the window.
- Drawing the same address again (after Done or a save) goes through `cd.keep.hold(redraw)`; something that covers the list on the same address (a phone's article) takes `cd.keep.mark()` first and calls what it gives back when it closes.
- A save that loads the same address again calls `cd.keep.next()` first. The search words in the address are `cd.searchKeep`'s.

## K10 Header bar

`<cd-header-bar>` (`kit/header.js`). Templates write the tag and slotted children only: `page_header_narrow`, `app_header` and `header_bar()` write it.

- Attributes: `side`, `app`, `look="calm"`, `banner`, `plain` with `back-href`, `up-href` (only a real parent), `undo`, `nav`, `today` (the calendar's Today in Up's place: `header_bar(today={href, current})`).
- Slots: `search-spec` (JSON from `header_bar()`), `search`, `title`, `tools` (default), `views`, `add`, `panel`, `end`, `keep`.
- A `.filter-dropdown` child moves into the Filters panel, and `filters-attr` leaves the panel for the app to fill.
- Pages keep at most two tools besides Add, and nothing folds into ⋯ on its own.

## K10b Side panels

- Every right sidebar is a side panel: add `cd-side` to it (kit.css "Side panel"). It touches the header bar, is page white with one thin left line, and is `--side-w` wide (420px; the drag edge of right_sidebar.js sets `--rsb-w`).
- A panel about one thing opens with `.cd-side-head`: `.cd-side-pic` (40px picture or icon), `.cd-side-title` (title, quiet line under it), then its tools, ⋯ and X last. Its foot holds only the main button (Done, Add).
- Its rows (`cd-inspector` or the server's `vi-rows`) sit in soft grey cards by themselves, as in View windows. A panel for finding your way (folders, outline, days) keeps calm rows.
- Never give a side panel its own width, background or top gap.

## K11 Pictures, sound and film

- `cd.crop({ source, ratio, title })` or `<cd-crop>`: the one crop editor. `<cd-upload crop="cover">` opens it by itself.
- `<cd-slider label value step>`: a bar that is dragged or moved with the arrow keys, from 0 to 1. `input` while it moves, `change` when it is let go.
- `cd.player(options)`: the queue, shuffle, repeat and media keys behind every music bar; the page paints its own bar. `<cd-player>` is a small player around one file.
- `cd.video(video, options)`: the same controls and keys under every film, on the page's own layout. `<cd-video src>` brings its own.

## K12 What stays outside, and why

| Part | Why |
|---|---|
| Buttons and links | native, with the classes of F3 |
| Icons | the `icon()` macro and `cd.icon()` draw plain SVG; an element would add nothing |
| Header tabs, split buttons, cards, a status word (`cell-tag`) | only styles |
| Full-screen viewers (Captures, Plack's film, the readers) | each is a page of its own; their controls, menus and windows are the kit's |
| The Notebook editor's suggestion boxes | they belong to the editor; they are placed and registered by the kit |
| Calendar bars, masonry, the time scrubber, drag ghosts | page geometry, not floating things |

## K14 Tables  **[core test]**

One table look everywhere (István 2026-12-23, "uniform the tables look"; `kit/table.css`, test `tests/core/test_table_look.py`).

- Every table of data takes the class `cd-table`: a real `<table class="cd-table">` with `<thead>` and `<tbody>`, or a grid of rows: `.cd-table` holding one `.cd-table-head` and `.cd-table-row` lines (the owner sets only `grid-template-columns`).
- The look: no box around it; heads small, grey, normal case, never bold, one thin line under them, kept on screen while the page scrolls; rows 44px with no lines between them and an 8px gap, so highlights never touch; the main column (the first, or the one after a select box, or `.cd-table-main`) in the body size, the rest small and grey; `.is-num` to the right in even figures; hover tints the row grey (`--row-hover`) and a picked row (`.selected`, `.is-selected`, `.chosen`, `aria-selected`) green (`--accent-subtle`), both with round corners (`--radius-md`), as the Tasks list; never a square or full-bleed tint; a row's ⋯ marked `.cd-table-more` shows on hover.
- An app's stylesheet sets columns, widths and wrapping only, never head or row sizes, lines, uppercase or a head band. A box of another colour sets `--cd-table-bg` for the sticky heads.
- Not tables of data: tables written in a note or a document (content, printed as the document) and a widget's plain link list without heads.

## K13 Adding a part

1. Look for an element that nearly fits and give it an option.
2. Otherwise add it to the kit file it belongs to, with its use in the comment at the top.
3. Give it a size in `kit.css` for the moment before it is defined.
4. Check it with the keyboard, on a phone and in the dark theme.
5. Add its entry here.
