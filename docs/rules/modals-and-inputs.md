---
title: Modals and inputs
status: v6 draft (2026-10-29) for Gate 1, split out of frontend-conventions.md
---

These rules cover every modal window and every input in the app. They extend `frontend-conventions.md`, which keeps the general rules (architecture, buttons, text and color, pills, empty states). Rules marked **[core test]** are enforced by a core test in `webapp/tests/core/`.

## M1 Modal kinds and the skeleton  **[core test]**

Every modal is written with the `modal` macro in `_modal.html`, which writes one `<cd-window>`; the kit draws its header, body and footer (components.md K2). No template builds them by hand. Pages that also open as a modal (Settings pages, Taxonomy, the dashboard customiser, the citations list) are pages, not modals, and keep their own layout.

A modal is exactly one of five kinds. A view shows an object as a quiet table of rows, edits its quick fields in place (see View modals below), and has one filled Done; the object's other actions, Delete last, are in the ⋯ of its header. A form creates or edits an object, with Cancel, the retire button on edit and the primary. A pick chooses from a list and returns to the form that opened it; it never creates the object itself. A question asks one thing in one sentence, with its choices in the body. A manage panel stays open for several small changes and has a single Done. Size is one of three tokens: small, medium (the default) or large. A split modal is a form of medium size that the split macro widens.

Positions are fixed so the user learns them once. The header holds, left to right, the Back chevron (only when the modal was opened from another modal), one title, the ⋯ of a view (`done_menu`, `retire`) and the close button; a cover sits above the title row. The footer holds, left to right, Cancel (ghost, no icon; a view has none), the retire button of a form, a spacer, extras that open something else (ghost), and the one filled primary at the far right. An unused slot stays empty so the others do not move. Back is only ever the header chevron and always returns without closing; Cancel only ever closes, and a form asks to discard unsaved changes.

The retire button opens a small menu with Archive (or Restore) and then Delete, which is in the danger tone and always asks. With a single action it opens no menu. Archive and Delete appear nowhere else in a modal. In a view modal Delete is the last item of the ⋯ in the header; when deleting has real options, such as this event, this and the following, or all of a series, each is an item of its own.

The primary names one predictable verb: Create for a new object, Save for an existing one, Choose in a pick, Done in a view, and the action's own word in a question (Delete, Merge, Move). The macro picks Create or Save from `creating`. A save with real variants, such as the scope of a repeating event, uses the split primary, which never holds a destructive action. Each verb keeps one icon.

**Nested modals never exist.** Opening a modal from a modal replaces it, and the modal system works like a browser: the user can go back through the modals they visited and always return to the original window. Opening is always `data-modal`. Saving a form opened from a view returns to the view, and saving one opened from a page closes.

## M2 Edit windows are retired (approved 2026-11-30)

A modal is a view, a question or an action (upload, import, unlock, quick add, new note, bulk edit, new folder, rename). There is no form kind for objects. An object is shown and changed in its view: every field edits in place, including recurrence, reminders, repeatable rows, photos and files. In the explorer, the right inspector shows the same rows and edits them the same way, and it can sit next to an open view. New makes a draft object and opens its view; an empty draft is deleted when the view closes. Settings that are not objects are edited on their Settings page, never in a window. The form kind and the rules below about forms stay in force only for the windows not yet moved; each one is deleted once its view does everything (plan-next-2026-11-26/retire-edit-windows.md).

## M3 Organisation windows (approved 2026-12-05)

The windows for the things that organise other things (tag, space, holiday, time block, frontmatter field, rating criterion, entry type, entry subject, account type, published list) are views with one field per row, grouped under small section titles in soft cards (`vf_group` in `_view_rows.html`). Every action except Done sits in one three-dots menu in the header, beside the close button (the `menu` argument of the `modal` macro): Open page, Duplicate, Merge, Archive, Delete, as far as each applies. Their footer holds only Done, so the retire button rules below do not apply to them. Their Settings lists use the same one menu per row. A list inside such a window (the fields of an entry type or account type, the options of a frontmatter field) is also one row per item, with a remove button at the end and an Add line under the last row.

## M4 What a modal body may contain  **[core test]**

A modal body holds only these things, so every modal reads the same way:

| Part | What it is |
|---|---|
| Canonical rows | the composed rows in the table below, always through their macro |
| Fields | one basic input from `_inputs.html` inside a `field`, with its own shelf above it |
| Read-only values | a value shown inside a form that cannot be edited there, visually distinct from inputs |
| Repeatable rows | a list of the same small row with an add button (phones, emails, authors, tags of a shelf) |
| Details | the one collapsible section for rarely used fields (below) |
| Split panes | the main pane and the side pane of a split modal (below) |
| One sentence | the single sentence of a question, or of a notice that an object is read only here (`modal-sentence`) |
| A live status line | one `role="status"` line that reports what the modal just detected or did (the import preview) |
| A list | the rows of a pick, a manage panel or a view, built from the shared row and empty-state components |

Nothing else goes in a body. In particular a modal has no paragraphs explaining how it works, no hint text, no placeholder text, no tables of reference information and no headings other than the split pane titles and the section titles of a view. If a field needs explaining, its shelf or its value list is wrong. Placeholder and hint text exist only in Settings entries, kept minimal, and only where the setting isn't intuitive. A dropdown's empty-selection text is a plain value word such as "None", never an instruction. **[core test]** The test renders every modal route and checks the rendered body, so a partial cannot hide a violation.

## M5 The canonical inputs  **[core test]**

There are two levels. Basic inputs are the single controls in `_inputs.html` and the component templates; a bare HTML control in any other template is a violation. Canonical rows compose basic inputs into a row that means one thing; a hand-built version of one is a violation.

| Basic input | Macro or component | Use |
|---|---|---|
| Text | `text_input` | one line of text, also url, email and tel types |
| Long text | `textarea_input` | several lines; grows with its content |
| Number | `number_input` | a number without increment arrows, in any browser |
| Stepper | `stepper` (`<cd-stepper>`) | a small count changed one at a time, with its own buttons |
| Password | `password_input` | only on the login, profile and reset pages, the Accounts vault's master key windows and the window that shows the backup password |
| Search | `search_input` / `<cd-search-field>` | the magnifier box, with an `aria-label` and no placeholder |
| Date, time, a day with its time | `_date_time_fields.html` (`<cd-date-field>`, `<cd-time-field>`, `<cd-date-time-field>`) | the custom date and time fields; never a native picker |
| Dropdown | `_widget_list_multiselect.html` (`<cd-choice>`) | single or multiple choice from a list (see Dropdowns) |
| Switch | `switch_input` | any yes or no choice in a modal |
| Upload | `upload_input` | attaching a file in a form (see Upload input) |
| Radio, checkbox | `radio_input`, `checkbox_input` | only inside dropdown panels, list selection and weekday picks |

| Canonical row | What it is | Macro |
|---|---|---|
| Title + date | the title and the date selector (date, time, all-day) as one row | `_form_rows.html` |
| Look | one dropdown combining color and icon, the only color and icon picker | `_look_picker.html` |
| Image | an avatar or cover button opening the unified upload modal | `_detail_cover.html`, contact avatar |
| Shelves and tags | multiselect with search and add-new merged | `_labels_row.html`, `_tag_row.html` |
| Status / Type | single-choice pill dropdown | `_status_type_row.html` |
| Contacts | people selector with search | `_contacts_row.html` |
| Linked items | tasks and events linked to this object | `_linked_items.html` |
| Recurrence | friendly recurrence picker with the friendly display | `_form_rows.html` |
| Reminder | offset picker | `_form_rows.html` |

A yes or no choice in a modal is a switch, never a checkbox. **[core test]** The all-day choice inside the date selector is part of that canonical row and keeps its square box, because it changes the row it sits in rather than answering a question.

## M6 Field layout

Modals use two columns by default; an important input may take its own full row. Under 720px they collapse to one column. Rows containing inputs all share the same total width, however many inputs are in the row. Boxes that share a row never wrap onto another row; they shrink instead. **[core test]**

Every input has its own visible shelf, placed above it. A row of several inputs gives each one its own shelf, so a date and a time are two labelled inputs, never one shelf over a pair. A shelf is a noun, never an instruction or a format description. **[core test]**

A modal uses one font size for everything in it, in every app: header, shelves, values, pills and buttons. Nothing in it is bold (István, 2026-12-21): hierarchy comes from case and a muted color, never from size. Only the window title and the filled button use `--font-weight-strong` (500). **[core test]** Every input and every row of inputs has the same height, the upload input included. A compact variant may change spacing and width, but not the height of the control, and inline editing in a table is the only place a smaller control is allowed. The inline editors of a view modal are the other exception: they take the row's label and its 44px height instead of a shelf above the control.

## M7 Main body, Details and the side pane

A form body has up to three places for fields. Which one a field goes to is decided by how often it is changed, not by what kind of data it holds.

The main body holds what makes the object: its title, its dates and time, its shelf and tags and its status or type, in that order, then any other field that is filled in most of the time. A first-time user who fills only the main body gets a complete, useful object.

Details is the one collapsible section at the end of the main body, written with `details_start` and `details_end`. It holds fields that are rarely changed, fields with a safe default, and anything a first-time user can skip: people, linked items, recurrence, reminders, location and links, identifiers such as ISBN or DOI, notes and descriptions. It is always called Details; there is no second section called Other or Advanced, and Details never nests. It starts closed on a new object and opens by itself when any field inside it holds a value, so a stored value is never hidden. Within Details, fields that describe the object come first and switches that change its behaviour come last. A form with fewer than about six fields has no Details.

The side pane exists only in a split modal and holds a second body that belongs beside the first (the next section). A field never moves to the side pane just because the main body is long; that is what Details is for.

## M8 Split modals

A split modal shows two panes side by side: the main pane on the left with the object being created or edited, and the side pane on the right. It is used in exactly three cases, each of which exists today.

| Case | Side pane holds | Example |
|---|---|---|
| Context | read-only information that helps fill the form: what is coming up, or existing items whose title matches the one being typed | the new-item window |
| Two scopes | the same object at a wider scope, edited in the same form | one event and its whole series |
| Parent and child | a child object edited together with its parent, chosen in the side pane | a work and its edition |

A modal that does not match one of these is not a split modal. Not a reason for a split: a long form (use Details), a preview of the object (that is the view), a list to choose from (that is a pick) or help text (not allowed at all). Question, pick and small modals are never split.

The split is written with `split_start`, `split_side` and `split_end` from `_modal.html`, inside the body and inside the form when both panes belong to one form. The header keeps one title; each pane has its own small heading in the body. The panes are 1.15 to 1, separated by a line.

The side pane is collapsible. Its heading carries a toggle button that folds the pane into a narrow strip at the right edge, which narrows the modal back to the medium width; pressing the strip opens it again. The state is remembered per modal kind on the device, so a user who never wants the coming-up list stops seeing it. Collapsing only hides the pane: its fields stay in the form and are saved with it, and a side pane holding a field that is invalid opens itself before the form reports the error. Under 720px the side pane stacks under the main pane and starts collapsed to its heading.

## M9 Upload input

There is one way to attach a file in a modal: the upload input, `upload_input` in `_inputs.html`, sitting in a field with its shelf like any other input. It looks like a text box of the normal height with an upload icon and the word Choose; the whole box is also a drop target and highlights while a file is dragged over it. Once a file is chosen or dropped, the box shows the file's name and a clear button, and a stored file shows its name as a link with the same clear button, which marks it for removal on Save. It is keyboard reachable like any input: Tab focuses it, Enter or Space opens the file picker, and the clear button is the next Tab stop.

The large variant, a drop zone that fills the body, is used only where choosing a file is the whole purpose of the modal: Upload windows and the first step of an Add window. Images (banner, avatar, contact photo, cover) never use the upload input in a form; they use the Image row, which opens the unified upload modal. That modal has the drop zone in the body and the current image with an Edit button that re-opens the crop editor on it; Delete is in the ⋯ of its header. A new contact is a hidden buffer contact from the moment the form opens, so its photo can be uploaded and cropped before Save; Save makes it real and every other exit deletes it.

An Upload window (`modal(kind="upload")` with `<cd-uploads>`, or `cd.window.upload` in a script) never sends by itself (István 2026-12-21). Files are listed first, each with an X that takes it off the list. Upload sends them one by one with a bar each. Cancel stops: files that arrived are ticked, the others stay listed. A refused file says why, and Try again sends it once more. Closing while files are being sent asks first. Once everything has arrived, only Done is left. A file dropped on a page opens this window with the file listed. All upload windows are this one. A script window that only uploads pictures closes by itself after Upload; an import shows its result and Done.

An Add window (`cd.window.add`, or `cd.add` on a server's `<cd-uploads>`) starts as an Upload window. After Upload each file gets its own page: details left as rows, search right, Skip and Add in the footer, "2 of 5" in the title. One file is one entry. Nothing is added before Add, and leaving with files not added asks first. Library, Plack and Sound add with it; Sound's album page, Plack's show episodes and Plack's manga folder are the only pages holding several files.

A New window (`modal(kind="new")`) has View's soft card with open rows, 560px wide and as tall as its fields. The usual fields come first; rarely used ones, and those a template leaves empty, wait under "Add a detail". Footer: Cancel at the left, Create (with its arrow, where it has one) at the right. Nothing exists before Create: a new playlist, album or volume is made by it, not by typing. A new task keeps "Coming up" beside it, and is 920px wide.

A Find window (`kind="find"`) has the few inputs or filters at the left, and the search with what it found at the right (880px, `size="large"`; 560px without a left side). On a phone the left side goes on top. Footer: Cancel, then Use, Show, Replace or the like. Where one click on a tile already is the choice (Add to playlist, Add to board, Add a part, From Pineart, a highlight), Cancel stands alone. A script's window puts its two sides in `.find-cols`; a radio list of results is `.find-list` with `.find-hit`.

An Action window (`kind="action"`) has one to five inputs, each under its label in a box, and one gray line saying what changes (`.modal-sentence`). 440px, or 560px (`size="medium"`) for a table or many fields. Footer: Cancel, then the action's own word with its icon. The line in the window takes the place of a second "Are you sure?" (merging tags). A window that edits rows of its own (a limit, a token, a vault entry) is an Action too, with rows and its Delete in ⋯.

A Question window (`modal(kind="question", choices=[…])`) is one sentence; each answer is a button of the footer, the dangerous one last and red. Focus starts on the red answer, so Enter deletes as it confirms any other prompt, and Esc cancels (István 2026-12-22); the same holds for a script's danger window without a field and for the `cd.confirm` toast. On a phone three answers stand under each other. A yes or no asked by a script stays `cd.confirm`.

A Reader window (`kind="reader"`) shows a text, a picture or a film, 880px or the full screen. What was saved, or a player's buttons, stand at the left of the footer, Done at the right; Download, settings and the rest are in ⋯. A Save of its own shows before Done, an image's only once something changed.

## M10 Settings windows

A window opened from a Settings page that changes settings (not one that creates an object) uses the pages' own rows: each row has its name and an optional hint on the left and its control on the right, in soft rounded cards grouped under small section titles (`window_group`, `form_select_row`, `form_switch_row` and `item_row` in `_settings_rows.html`). This replaces the shelf above the box for these windows only. Forms that create or edit an object (a semester, a criterion, a lookup source) keep the shelves.

## M11 Dropdowns  **[core test]**

A dropdown is `<cd-choice>` in single or multiple mode, and its panel floats above the page. With more than 7 items the search box turns on automatically (the macro counts the options; no per-site flag). A dropdown that supports adding new items and can exceed 7 items merges "create new" and search into one control. Search and add boxes look identical (hint text excepted).

## M12 Keyboard and focus

Every modal, dropdown, picker and input can be used without a mouse. There is no browser test set (testing-conventions.md), so the keys are checked by hand in the browser when a component changes; the core test checks that every dropdown and icon button carries a name a screen reader can read. **[core test]**

In a modal, focus moves to the first field on open and returns to the opener on close. Tab and Shift+Tab move in visual order and stay inside the modal, including any dropdown panel opened from it. Esc closes the innermost open thing only: an open dropdown or menu first, then the modal (back to the previous one when the back stack has one), asking to discard unsaved changes. Enter submits a form from a one-line text input; Ctrl+Enter (Cmd+Enter) submits from anywhere in the form, a long text box included.

A dropdown opens with Enter, Space, Alt+Down or Down on its button. While it is open, Up and Down move through the options, Home and End jump to the ends, and typing goes to the search box when it has one. Space toggles the option with focus; Enter picks it, and in a single-choice dropdown Enter also closes it. Enter in the search box picks the first match, or adds the typed name in a dropdown that adds new items, and never submits the form. Esc and Tab close it, Esc returning focus to its button and Tab moving on to the next field.

Menus (the retire menu, the split primary's alternatives, row menus) open with Enter, Space or Down, put focus on their first item, and use Up, Down, Home, End and Esc the same way. The date and time fields, the stepper, the recurrence and reminder pickers and the repeatable rows follow the same keys for their own parts. Every interactive element shows a visible focus ring when reached by keyboard and never when clicked.

## M13 View modals

The rows sit on soft cards under small titles (István 2026-12-21): `vi_rows('Title')` writes one, and every card has a title that names what it holds. A card with nothing to show hides. An empty row of something that exists waits under "Add a detail": the kit does it by itself; `data-keep` on a row, or on a parent of it, keeps it in sight (a weight, a date the page counts on). A new thing shows its rows open. Days are written in full with the `day` filter (Yesterday), times with `fmt_dt`, never as stored.

A view modal is a table of rows with a label on the left and the value on the right, each row 44px tall, written with `_view_rows.html` (`vi_rows`, `vi_row`, `vi_link`). Linked tasks, events and contacts are compact rows with the date at the right and past items gray, never cards. A person is always shown with a small circle avatar to the left of the name.

A quick field is edited in place: clicking the value swaps in the app's own component for it (date field, textarea, text input, dropdown) and `<cd-row>` saves it at once to the object's update-field route. The editor closes after a save, on Escape, when the pointer or the focus goes elsewhere, and a failed save restores the old value and shows a toast. The editors have no border, no focus shadow and no outline, and show the window's own background; this style is scoped to `.vi-edit` and never reaches a form. Structural fields (recurrence, schedules, repeatable rows, photos) and every new object stay in the edit modal, which keeps its original layout and is reached with Edit fields in ⋯.

A view that is its own form (`data-view-form`) edits a buffer, not the object: a changed row stays open, nothing is sent until Done, and Done saves the whole form once. A refused save keeps the window open with what was typed and says why; leaving with the close button, Escape or a click outside asks to discard unsaved changes. A change that would remove things asks first, and Done waits for the answer. A lone start and end time keep their length when the start moves (the end moves with it) instead of reporting an error.

A module adds its own plain rows or sections and may add actions to ⋯ through `done_menu`; the core window knows nothing about the module.

One input per row, always (István, 2026-12-09). A view row holds exactly one input, never a second dropdown, a checkbox or a range beside it. Settings that only refine another value get their own rows in a titled section after the main rows, shown only while they apply: a repeating event or task keeps one dropdown in Repeats, and Ends, Holiday calendar and each weekend day follow under "Recurrence rules" (`_recurrence_rules_section.html`). An occurrence's own times are a card "This occurrence", not a second range inside When. **[canonical]** **[core test]**

A clicked row reveals exactly one input. A value with several parts takes one of two forms. Parts that are useful alone are rows of their own, always there: Starts, Ends and All day; Street, City and Postal code; one row for each phone, email and network. Parts that only make sense together are one row whose click opens one menu: a day and its time (`<cd-date-time-field>`), a source and its pages, a work session (`<cd-parts>` with `vf_part` lines). `vf_part` is used only inside `<cd-parts>`. Nothing overflows its row: a label has at most 16 characters in English and in Romanian (a core test checks both), a value ends in dots or wraps between words. A row looks the same before and after a click (István, 2026-12-22): the input takes the shown words' place, size, colour and line height, with no frame; a row that opens a menu shows one chevron in the same place closed and open, so only the caret or the opened menu shows that it is open. Menus open with a short ease from their button. The shown words are the input's own: a date says "Today 09:00" in both and is picked, never typed, a choice shows its pill in both, a choice row shows the answer's name. A yes or no shows its switch at all times. Measure with `ROWS=1 node scripts/measure_windows.js` after a change to a window: it clicks every closed row and names each one that looks different once open. It opens the plugins' script windows too, and fails a View that holds a control that is not the kit's or a picture in its body (P7).

An empty input in a row says a few quiet words in the muted color, "Add a phone", "Add a date", or just "Add" where no better words were written, at the place the value will stand. They leave when the cursor enters. The words are the row's own `.vi-empty` text; `cd.quietAll` puts them in, so a template never writes a placeholder.

Buttons live only in the header's ⋯ and the footer (István, 2026-12-09 and 2026-12-21). A modal body holds no buttons: in a view the main action, Cite, New note, Restore and the like are items of ⋯, and the footer has Done alone. What acts on one row of a list (remove, bring back) is an icon button in that row. Dropdown triggers, segmented tabs and the rows themselves are not buttons in this sense. A view with a side pane (a library entry) opens wide (`data-modal-wide`) so both columns have room. **[canonical]**

Full screen only where a text is read or written (István, 2026-12-09): a note, a text or Markdown file, a feed article (`data-modal-full` in the body). Event, task, entry and settings windows never show the button, even with a description field. Two-state choices that belong together (Saturday and Sunday) are one dropdown, never two switches.

One library entry is one file, never more (István, 2026-12-09, permanent). No window, route or importer attaches several files to one entry, and Add to the library takes a single file (several are refused). Its layout: the few inputs (Kind, Space, File) on the left, Search and its results on the right.
