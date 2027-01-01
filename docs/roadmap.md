# Roadmap

What is still to do is tracked on GitHub, on three boards, [Curo web](https://github.com/users/istorie-petru/projects/5), [Curo Android](https://github.com/users/istorie-petru/projects/6) and [Curo desktop](https://github.com/users/istorie-petru/projects/7): one issue in istorie-petru/curodesk per item, titled by its ID.

## Curo 7

Curo 7 is a consolidation release: fixes, polish, checks and maintenance of what exists, no new parts. Its items are the
[Curo 7 milestone](https://github.com/istorie-petru/curodesk/milestone/1), each issue titled by its ID. IDs keep the
roadmap's areas; Curo 7 adds WS (website), UP (adding and uploading), BK (backups), TR (Tracker) and FD (Feeds).

| ID | Issue | Item |
| --- | --- | --- |
| CQ-8 | #132 | Button budget check for every page |
| CQ-9 | #150 | Window rule breaks found by the window checker |
| CQ-10 | #153 | Tooling: measure in the cloud, speed budget, disconnects logged as errors |
| CQ-6 | #88 | Rename leftover Curodav names when touched |
| WS-1 | #134 | Website: current part names, a Curo 7 roadmap, fresh screenshots |
| WS-2 | #133 | Screenshot script and a preview that looks like a real week |
| FR-3 | #135 | One header on every page: one order, one name and icon per control |
| FR-4 | #144 | The header search opens the search page |
| FR-5 | #138 | Keyboard: N for new, / for search, ? for the keys |
| DL-4 | #137 | Row actions on hover, right click and the row menu |
| DL-5 | #155 | One view menu on every page, with a default view per category |
| UP-1 | #139 | The + opens a window straight away, built like the task and event window |
| UP-2 | #140 | One progress row for uploads, with Retry |
| UP-3 | #143 | Drop files on a page to upload them |
| SM-4 | #147 | Escape on windows opened by address; right click on habit rows |
| SM-5 | #148 | Phone: tap targets and cut layouts |
| SM-6 | #151 | Contrast |
| SM-7 | #149 | Romanian words still in English |
| TR-1 | #154 | Tracker speed: every page and view on a large library, slow ones fail CI |
| TR-2 | #156 | Covers show fast in every grid, Tracker first |
| TR-3 | done (D54) | Hide Tracker's Articles view (articles live in Feeds) |
| TR-4 | done (D54) | Link a Scholar source and its Tracker entry both ways |
| FD-1 | #152 | Feeds: picture rows, phone Home cards, empty states |
| PL-3 | #114 | Turning a plugin off turns off its API and MCP tools |
| BK-1 | #113 | Encrypt normal backups |
| MG-4 | #93 | Remove numeric IDs from the API and unify field names |
| MG-8 | #97 | Remove redundant backup copies once incremental backups work |
| MG-9 | #157 | Tracker takes in Library and Movies on the web (Read/Play on the entry, old addresses redirect) |
| MG-10 | done (D54) | Music no longer needs Tracker |
| MG-11 | done (D54) | Art drops its dead Links part |
| SW-3 | #56 | Test the phone and desktop apps against a real server |

Order: checks (CQ) and TR-1's speed budget first, then WS, FR and DL, then UP, then the rest; the release gate is a green suite and checks, an
audit against Curo 6 screenshots and SW-3.
