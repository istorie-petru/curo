---
title: Writing conventions for documents
status: v1 (2026-10-09)
---

These rules apply whenever Claude writes or edits a rules document, the canon, the roadmap, the log, a temporary plan, a wiki page or a changelog.

## W1 Readability

Write for a person reading it cold. Plain words, full sentences, short paragraphs separated by a blank line. Say what something is before saying how it works. No fragments, arrow chains or shorthand that only makes sense inside a thread.

## W2 Length

A document over 200 lines is split into smaller documents by topic. One file is exempt because István wants it in one piece: `canon.md`. It stays readable by keeping one numbered section per feature, short lists and no repeated text. Compact wiki documentation may also be longer, with clear headings.

## W3 Bold

Bold is used rarely, only for a term being defined or one warning that must not be missed. It is never used for emphasis in ordinary sentences, in every list item, or as a substitute for a heading.

## W4 Lists

Lists are short, a handful of items at most. If a list grows past that, turn it into paragraphs, a table with real columns, or split it under subheadings. Never nest lists more than one level. A list item is a full thought, not a keyword.

## W5 Structure

One idea per paragraph. Headings describe the content in plain words and don't skip levels. Front matter (title, status, date) at the top of rules and plan documents. Dates are written as 2026-10-09.

## W6 Editing existing documents

When changing a rules document, update it in place, keep its length within the limits above, and record what changed and why in the changelog or the decision line, not in the text itself. Never leave a note like "added today" in the body.

## W7 Where developer notes live

Curo's `docs/` holds these and nothing else:

| File | For | Holds |
|---|---|---|
| `plan.md`, `decisions.md` | István and agents | The rebuild's phases; what Curo is and why it changed from Curodav (D numbers) |
| `laws.md` | agents first | What every change keeps (L numbers) and the recurring bugs (R numbers) |
| `INSTALL.md`, `DEPLOY.md` | István | Installing and deploying |
| `canon.md` | István and agents | What each feature is, how it behaves and how it looks, web and phone together. Settled decisions only, the newest replacing the old in place |
| Roadmap boards on GitHub: [Curo web](https://github.com/users/istorie-petru/projects/5), [Curo Android](https://github.com/users/istorie-petru/projects/6) and [Curo desktop](https://github.com/users/istorie-petru/projects/7) | István and agents | Every change still to do, one issue per item, titled by its ID |
| `rules/` | agents first | How to build: these rule documents, numbered |

There is no features or design folder, and no dated plan or audit kept beside them. Root `CLAUDE.md` is the agents' way in and only points here.

A plan, audit, review or mockup made to get a decision is temporary. It lives in `work/` (or in the cloud project files) with `status: temporary` in its front matter. Once István decides, the decision goes into `canon.md`, the open work into `roadmap.md`, and the temporary file is deleted in the same commit. `work/` is empty when nothing is waiting for a decision. Old documents are in git history, not kept as files.

## W8 Keeping canon, roadmap and log true

When a thread finishes a roadmap item, it closes the item's issue on its roadmap board, and writes what was decided into the feature's section of `canon.md`, in the same commit as the work's notes.

When István decides something new, the matching canon line is changed in place; the old wording is not kept beside it. A new feature gets a new numbered section in `canon.md` and in `roadmap.md`, in the same order in both.

Roadmap items have an ID made of the section's two letters and a number (NB-3). IDs are never reused. Agreed items are wanted; Ideas need István's yes first. Order inside a list is priority.

Decisions also saved in Claude's project memory are written into `canon.md` too, so István can read them; memory keeps only pointers and working facts.
