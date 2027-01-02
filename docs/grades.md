---
title: Grades of Curo's laws and principles
status: v1 (2027-01-01)
---

# Grades

Every law and principle is graded by the same five yes-or-no facts, so a grade can be recomputed by anyone
(`uv run python scripts/grade_laws.py` from `webapp/`, which reads the table below and runs each guard):

| Fact | Points |
| --- | --- |
| Guard: a test in `tests/` | 2 (a script run by hand: 1; review only: 0) |
| Runs by itself: CI runs the guard on every change | 1 |
| Passes today | 1 |
| Covers all of it: every route, page, file or plugin, on a realistic amount of data | 1 |
| No exceptions: the guard carries no list of known breaks, or that list is empty | 1 |

A = 6, B = 5, C = 4, D = 2-3, F = 0-1. L8 holds how threads work on István's PC and is graded by incidents instead, as are the rules of how the work is done that no
code can test (L4.2, L4.7, L7.1, L7.2, L7.5; Guard `incidents` in the table): no repeat of
their R bugs in 30 days. The goal for Curo 7: no law below B and every Q principle at B or better.

`grade_laws.py --write` puts the latest grades in the table's last column; `--check` fails when a law falls below its last grade.
CI runs `grade_laws.py --check --no-scripts` on every change (job `grades`): the hand scripts need a preview or minutes of
seeding, so there they count as not passing, and the table is written the same way.

The table the script reads (one row per law; guard paths from `webapp/`; `all` says whether the guard covers all of it; `known`
names the file of known breaks, if any):

<!-- grades: begin -->
| Law | Guard | All | Known | Grade |
| --- | --- | --- | --- | --- |
| L1.1 | tests/test_curo_plugins.py | yes | | A |
| L1.2 | tests/test_curo_plugins.py | yes | | A |
| L1.3 | tests/test_curo_plugins.py | yes | | A |
| L1.4 | tests/core/test_plugin_names_rule.py | yes | tests/core/plugin_names_known.txt | B |
| L1.5 | tests/test_route_owners.py | yes | tests/route_owners_known.txt | B |
| L1.6 | tests/test_plugin_imports.py | yes | tests/plugin_imports_known.txt | B |
| L2.1 | tests/test_plugin_db.py | yes | | A |
| L2.2 | tests/core/test_table_exists_rule.py | no | | B |
| L2.3 | tests/test_plugin_db.py | no | | B |
| L2.4 | tests/test_short_write_locks.py | no | | B |
| L2.5 | tests/core/test_table_owners.py tests/core/test_table_reach.py | yes | tests/core/table_reach.json | A |
| L2.6 | tests/test_migrations.py | yes | | A |
| L2.7 | tests/test_curodav_import.py | yes | | A |
| L2.8 | tests/test_syncthing_hold.py | no | | B |
| L3.1 | tests/test_api_contract.py | no | | B |
| L3.2 | tests/test_api_contract.py | yes | | A |
| L3.3 | tests/test_api_contract.py | yes | | A |
| L3.4 | tests/test_curo_plugins.py | yes | | A |
| L3.5 | tests/test_api_errors.py tests/test_api_contract.py | no | | B |
| L3.6 | tests/test_list_changes.py | no | | B |
| L3.7 | tests/test_web_tokens.py tests/test_security_hardening.py | no | | B |
| L3.8 | tests/core/test_table_reach.py | no | tests/core/table_reach.json | B |
| L3.9 | scripts/measure.py --check | yes | | D |
| L3.10 | tests/test_security_headers.py | no | | B |
| L4.1 | tests/core/test_component_kit.py tests/core/test_table_look.py tests/core/test_context_menus.py | yes | | A |
| L4.2 | incidents | | | |
| L4.3 | tests/core/test_floating_ui_rules.py | yes | | A |
| L4.4 | tests/core/test_modal_contract.py | no | | B |
| L4.5 | scripts/measure_windows.js | yes | | D |
| L4.6 | tests/core/test_i18n.py tests/core/test_modal_label_rules.py | no | | B |
| L4.7 | incidents | | | |
| L5.1 | tests/test_curo_names.py | yes | | A |
| L5.2 | tests/core/test_one_name.py | yes | | A |
| L5.3 | tests/core/test_one_name.py | no | | B |
| L6.1 | scripts/measure.py --check | no | | D |
| L6.2 | scripts/measure.py --check | no | | D |
| L6.3 | tests/test_contacts_list_parts.py tests/test_light_pages.py | no | | B |
| L7.1 | incidents | | | |
| L7.2 | incidents | | | |
| L7.3 | tests/core/test_side_by_side.py | no | | B |
| L7.4 | tests/core/test_testing_rules.py | no | | B |
| L7.5 | incidents | | | |
| L7.6 | tests/core/test_tests_name_real_things.py | no | | B |
| Q1 | scripts/measure.py --check | no | | D |
| Q2 | tests/test_vanish_guard.py tests/test_backup_pruning.py tests/test_curodav_import.py | no | | B |
| Q3 | tests/test_quiet_when_idle.py | no | | B |
| Q4 | tests/test_works_offline.py | no | | B |
| Q5 | tests/test_outside_hosts.py | no | | B |
| Q6 | tests/test_keep.py | no | | B |
| Q7 | tests/core/test_icons_in_sprite.py tests/test_light_pages.py | no | | B |
| Q8 | tests/core/test_no_leftovers.py | no | tests/core/no_leftovers_known.txt | C |
<!-- grades: end -->

