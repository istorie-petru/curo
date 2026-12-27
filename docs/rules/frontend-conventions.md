---
title: Frontend conventions
status: v6 draft (2026-10-29), modal and input rules moved to modals-and-inputs.md
---

These extend the wiki's UI Design Guide (mirrored there once approved). "Primitive" = a shared component built once and reused. Rules marked **[core test]** are enforced by a core test (see the end).

## F1 Modals and inputs

Everything about modal windows, the inputs inside them, dropdowns, the upload input, split modals and keyboard use is in `modals-and-inputs.md`. Which element or service draws each of them is in `components.md`.

## F2 Architecture

- Presenting data lives only on the bare page or in a view modal. Quick fields may be edited in place in a view modal (modals-and-inputs.md, View modals); everything else is edited in an edit modal.
- Inline editing exists in two places. The status dropdown on a task row in the Tasks list, and the rows of a view modal (`<cd-row>`, components.md K7), where a click swaps the value for an app component (date field, textarea, status dropdown) and saves at once. Everything else is edited in an edit modal.

## F3 Buttons

- `icon + label` buttons in page headers, toolbars and bulk bars always show only the icon (horizontal space is limited); modal footers keep their shelves. Shelves are one word, two only if one is short. Icon-only buttons carry an `aria-label` and a tooltip.
- Touch/hit targets are judged on their measured rendered size (a browser test reads the real bounding box after AJAX swaps and CSS resizes settle), never on the CSS value alone.

## F4 Text, icons and color

- Text is never colorized. Text color is only the theme's text tokens (primary, secondary, tertiary, and the status tones used for errors). Color belongs to a pill, an icon badge or a background, never to a word.
- Icons have a minimum rendered size at desktop 100% zoom: **16px** (proposed; today `.icon-sm` renders about 12.75px with a 12px floor). Compact variants don't go below the minimum; they change spacing instead of shrinking the glyph. **[core test]** measures the rendered size of icons.
- If the data model has its own color (shelf, group, project, Type), that color is used and the item is shown as a pill. An icon colored by its own entity (a group glyph in the sidebar) is allowed only inside a pill or an icon badge, not as a loose colored glyph.

## F5 Pills

- One pill system (icon + color) for user- or app-created limited-choice items. One pill per row, one width per data type, one display style per data type.

## F6 Events, cards and grids

- **Event look.** A calendar event is the planner's block (`week-event`, filled with the event's color, dark ink on light themes). A timetable of recurring classes uses the same solid block, in one general week with no dates, drawn at the height it needs and never scrolled. No module draws its own event block, and no left accent stripe or colored border is used.
- **Card grids.** A set of cards sits in `.card-grid`, which puts as many cards per row as fit (`--card-min` sets the minimum card width, 240px by default) and lets the last row stretch, so a row of four widgets never leaves an empty slot. A module never hard-codes a column count or builds its own `auto-fill` grid. Cards in one grid share one height and one radius.
- **One component per job.** Before adding a class, search `style.css` for a component that does the same job. A near-duplicate (a second stat tile, a second pill color set, a second card) is a violation; extend the existing component with a modifier instead. The tag and pill color classes are one set (`.tag-<color>`, `.pill-<color>`).
- **Clickable pills.** A tag pill is a link to its label page filtered to that tag (`tag_pill` does this by default). Pass `link=false` only where the pill sits inside another link or is the page's own heading. A pill is never made clickable by hand-written markup.

## F7 Quiet text

- Explain nothing the control already says. No sentence describes what a button, switch or field does when its label does; no empty-state or modal carries a how-to line. Hint text follows the Inputs rule: Settings only, and only for a setting that is not intuitive.
- Counts, units and "(optional)" are not written into labels. Optional is the default.

## F8 Empty states

- One consistent empty-state component across the app (icon, short title, optional action). A bespoke "nothing here" markup is a violation. Covers empty pages, empty lists, empty dropdowns and searches with no results.

## F9 Errors and validation

- Validation errors appear as toasts, not inline text. A toast names the problem and the field in plain words.

## F10 Floating menus and bars  **[core test]**

- Any floating menu, popover or bar (a selection bar, a context menu, a submenu) closes on a click or tap outside it, on Esc, and whenever another floating element opens (F15). A submenu counts as part of its parent. The button that opened it counts as inside, so pressing it again toggles. In the Notebook editor every such element registers with `NotebookFloating.open`, and a core test fails for a script that floats a menu without it.

## F11 Color and readability

- Contrast is governed by a readability index, not a flat ratio: things meant to stand out (events in the planner, accents, selected states) must read clearly against the theme, lighter on dark themes and darker on light themes. Ordinary content uses the standard text contrast. `src/readability.py` computes the index for each accent in both themes (3:1 against the page surfaces on the dark theme, 1.5:1 on the light theme, whose accents are soft pastels with dark ink since 2026-10-11; 4.5:1 for the text on it in both) and its core test must pass.
- No underline on links (hover, active, focus). Exemption: links inside note body text keep a color affordance so they stay findable.
- No bold in the interface (István, 2026-12-21): titles, labels, values, pills, tabs, list rows and `<b>` or `<strong>` in a template are all regular. Case, place and a muted color say what matters (size on a page, never in a window). Only a window's title and the filled button are 500 (`--font-weight-strong`). Text a person wrote or reads keeps its bold (`--font-weight-text`): notes, long text fields, the paper of Documents and worksheets, print. **[core test]**

## F12 Editor

- The editor is Tiptap and its undo is kept. Each custom node or command must be undoable and must keep scroll position with localized refreshes and no visual flash.

## F13 Core tests

Core tests always run with the normal suite and encode the rules above. They live in `webapp/tests/core/`. First set: no bare controls or `placeholder=` in templates (with an allow-list that shrinks as areas are migrated), one search component (`<cd-search-field>`), no native `<select>`, `<datalist>` or date/time/colour/range inputs in templates or scripts, no placeholder text in scripts, every window a `<cd-window>`, dropdown search threshold, one empty-state component, no nested-modal markup, accent readability for both themes, measured hit-target size for icon-only buttons. A rule is not "done" until its core test passes with an empty allow-list.

## F14 The page frame (István 2026-12-12)

Every page has the same frame: the main sidebar on the left, the header bar on top (search, Filters, the page's few buttons, view tabs), and the page itself. There is no second left column and no side column of the page's own. A page is one of three kinds:

- List pages (Contacts, Tasks, Library, Finance, Accounts, Habits, Home, Search, Calendar) open an item in the one right panel. The page opts in with `{% block main_attrs %} data-panel-page{% endblock %}`; `static/ui/kit/window.js` docks the item's view window at 1100 px and wider. On a phone it stays a bottom sheet.
- Writing pages: a note, an article or a text file opens as a centred window, as in 5.5 (Full screen fills the window). Documents and Atlas are full-width pages.
- A note's own page and every Settings page keep the 5.5 header (István 2026-12-12): no search bar, a Back chevron to the parent, then the page's own buttons. `page_header_narrow(..., bar=false)` asks for it; `/settings` pages get it on their own (`data-plain`).
- Media pages are a full-width grid with a full-screen viewer. Explorer uses the main sidebar. Sound, Pineart and Captures are apps of their own (István 2026-12-12): each keeps its own left sidebar with its places, under the same Curodav header; on a phone the sidebar is a drawer (Captures) or a bottom bar (Pineart).

Views are header tabs (`views=` on `page_header_narrow`). Documents and Atlas are views of the Notebook (István 2026-12-12): its tabs end with them and their pages carry the Notebook header (`notebook_page.tabs`); they have no sidebar link of their own. Each tab is a list like Notes (István 2026-12-18): rows with a small icon or map picture, the right sidebar to narrow them, New as a window that asks first (Title, then Start from or the map's region, year and type). A row opens the designer or the maker: left what it is made of (Parts, Layers), middle the pages or the map, right the picked part's or layer's settings, Up back to the list (`crumbs`); neither has an Open window. Spaces, tags, sources, health checks and the like are picked in the header's Filters panel (`filters=` on `header_bar`), never in a column.

The right panel is part of the page: the page's own white, a thin left edge, no coloured cover strip, a plain title with the item's small icon or avatar. Its rows follow M13's calm rule: the same soft cards as in the centred window, only filled rows show, the rest wait under "Add a detail" (`vf_row(..., unset=, key=)` and `vf_add_detail`, or by themselves).

On a phone the header is one row: the search field, Add, More and the avatar. The page's own buttons open under the bar from More; the bell shows only while something is unread; the app chip, Up and Forward are left out.

## F15 Where floating menus open, and one at a time  **[core test]**  (István 2026-12-13)

- Every floating menu in every web app (Curodav, Sound, Pineart, Captures, Plack, the readers): ⋯ menus, dropdowns, split-button arrows, context menus, header Filters, the bell, date pickers, autocomplete lists, popovers.
- It opens below its button, or above it when there is more room there; a side panel or submenu opens to the right, or to the left when there is more room there. It lines up with the button's start edge (or end edge for ⋯ menus) and never leaves the screen (8 px margin). One taller than the room scrolls inside. A context menu opens at the pointer and flips up or left the same way.
- Only one is ever visible. Opening one closes every other, except the ones it was opened from (a dropdown inside the Filters panel keeps the panel open).
- How: `cd.menu`, `cd.contextMenu`, `cd.popover` and the elements do it by themselves; a panel that is none of these uses `cd.place` and `cd.floating.open` (components.md K4). The Notebook editor's `NotebookFloating.open` registers its top-level elements itself. Never compute a menu's position by hand.
- Core test: `tests/core/test_component_kit.py` (a placed panel must register; no top or left worked out by hand outside the listed page geometry).

## F16 Web apps use Curodav's parts, not copies  **[core test]**  (István 2026-12-17)

- Sound, Plack, Pineart and Captures build their pages in the browser with the elements and services of the kit (components.md), the same ones the hub's templates write. There are no script twins any more: a part has one source, its kit file.
- No own day inputs, upload zones, page-drop overlays, windows, menus, right clicks or crop frames in their scripts; `tests/core/test_component_kit.py` and `test_shared_ui_rules.py` fail on them.

- Selected (2026-12-22): a selected row, item, day or option uses `--selected-bg` (opaque, mixed from the accent and the surface) and, where it needs an edge, `--selected-ring`; an event keeps its own colour and gets the ring and a lift. Never a faint translucent tint for selection.
