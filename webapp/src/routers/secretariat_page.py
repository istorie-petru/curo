"""Renders the Secretariat page type for Home, a group or a label.

Feature notes: docs/canon.md (4. Home and search).
"""

from __future__ import annotations
from .. import i18n

from datetime import timedelta
from urllib.parse import parse_qs, quote

from fastapi import Request

from .. import clock, db, habit_view, modules, plugins, secretariat
from ..deps import EDIT_MODE_KEY, get_db, templates
from . import dashboard as dashboard_router


def _filter_options(conn) -> list[dict]:
    """Header filter choices: every project, then every other label."""
    names = db.project_picker_context(conn)["project_names"]
    others = [n for n in db.list_tag_names_in_use(conn) if n not in names]
    return ([{"value": n, "name": n, "section": "Projects"} for n in names]
            + [{"value": n, "name": n, "section": i18n.N_("Tags")} for n in others])


def _scope_deadlines(conn, scope: set[str] | None, today) -> list[dict]:
    """Deadlines of the labels in scope that are still live (not archived)."""
    from .label_pages import deadline_info

    out = []
    for name in sorted(scope or []):
        cfg = db.effective_label_config(conn, name)
        info = deadline_info(cfg, today)
        if info and info["state"] != "archived":
            out.append({"title": f"{name} deadline", "date": str(cfg["deadline_date"])[:10], "text": info["text"],
                        "color": info["color"]})
    return out


def _recent_uids(conn, notes: list[dict], fill: bool) -> list[str]:
    """The notes opened most recently; a space's view fills up with its latest changed notes, so it is never bare when nothing in it
    was opened lately (its old Overview listed them all)."""
    uids = db.recent_opened_note_uids(conn)
    if fill:
        uids = uids + [n["uid"] for n in sorted(notes, key=lambda n: n.get("updated_at") or "", reverse=True) if n["uid"] not in uids]
    return uids


def _ahead(conn, scope: set[str] | None, today, events: list[dict]) -> list[dict]:
    """The important things ahead for Coming up: tag deadlines, exams (while Academic shows), birthdays and days off (an all-day
    event over more than one day), as {kind, title, day, at, url, icon, color, item}."""
    from .label_pages import deadline_info

    out = []
    for name in sorted(scope) if scope is not None else db.list_tag_names_in_use(conn):
        cfg = db.effective_label_config(conn, name)
        info = deadline_info(cfg, today)
        if info and info["state"] not in ("archived", "overdue"):
            out.append({"kind": "deadline", "title": name, "day": str(cfg["deadline_date"])[:10], "at": "",
                        "url": f"/labels/{quote(name)}", "icon": "flag", "color": cfg.get("color") or "gray"})
    exams = set()
    if plugins.is_on("academic"):
        from ..plugins.curodemic import university_context

        exams = university_context.exam_item_uids(conn)["event"]
    for e in events:
        start, end = (e.get("start_at") or "")[:10], (e.get("end_at") or "")[:10]
        kind = ("birthday" if str(e.get("uid", "")).startswith("birthday::") else "exam" if e.get("uid") in exams
                else "days_off" if e.get("all_day") and end > start else "")
        if kind and start > today.isoformat():
            out.append({"kind": "event", "what": kind, "title": e.get("title") or "", "day": start, "at": e.get("start_at") or "",
                        "url": f"/events/{quote(str(e['uid']))}", "item": e,
                        "icon": {"birthday": "cake", "exam": "graduation-cap", "days_off": "sun"}[kind],
                        "color": {"birthday": "orange", "exam": "teal", "days_off": "green"}[kind]})
    return out


def page_data(conn, request: Request, scope_key: str | None, space: str = "", view: str = "overview") -> dict:
    """Everything Home, a space's view or a tag's page shows: the scope chosen in the filter or the chips, and the sections.
    `scope_key` is a label name, a group page key, or None for Home (everything)."""
    today = clock.today()
    now_hm = clock.local_now().strftime("%H:%M")
    filter_options = _filter_options(conn)
    if space:  # the chips narrow to one of the space's own tags
        members = {n.lower() for n in db.group_member_names(conn, space)}
        filter_options = [o for o in filter_options if o["value"].lower() in members]
    chosen = (parse_qs(request.scope.get("query_string", b"").decode()).get("scope") or [""])[0].strip()
    if chosen and chosen in {o["value"] for o in filter_options}:
        scope_key = chosen
    else:
        chosen = ""
    config = {"label_name": scope_key}
    scope = dashboard_router._scope_child_names(conn, scope_key)
    # A plugin that is off leaves Home too (PL-1, L1.1): its sections are built from nothing.
    tasks = dashboard_router._agenda_with_grace(conn, config, lambda t: True) if plugins.is_on("tasks") else []
    if view == "agenda":
        events = dashboard_router._filtered_events_expanded(conn, config, today, today + timedelta(days=secretariat.AGENDA_DAYS)) if plugins.is_on("calendar") else []
        return {"filter_options": filter_options, "chosen": chosen, "page": None,
                "agenda_sections": secretariat.build_agenda(today, tasks, events, _scope_deadlines(conn, scope, today))}
    reach = dashboard_router._filtered_events_expanded(conn, config, today, today + timedelta(days=secretariat.COMING_REACH)) if plugins.is_on("calendar") else []
    events = [e for e in reach if (e.get("start_at") or "")[:10] <= (today + timedelta(days=secretariat.UPCOMING_EVENT_DAYS)).isoformat()]
    habits = [h for h in (habit_view.habit_items(conn) if plugins.is_on("habits") else [])
              if h["due_today"] and not h["is_avoid"] and dashboard_router._passes_scope(h["tags"], scope)]
    notes = []
    if modules.is_enabled("notebook"):
        notes = [n for n in db.list_notebook_documents(conn) if dashboard_router._passes_scope(n.get("tags"), scope)]
        note_looks = db.notebook_note_type_looks(conn)
        for n in notes:
            look = note_looks.get(n.get("note_type") or "", db.NOTEBOOK_TYPE_LOOK_FALLBACK)
            n["type_icon"], n["type_color"] = look["icon"], look["color"]
    people = []
    if space and plugins.is_on("contacts"):  # a space's own people; Home has Contacts for everyone
        people = [c for c in db.list_contacts(conn) if dashboard_router._passes_scope(c.get("tags"), scope)]
    page = secretariat.build(today, tasks, events, habits, notes, _recent_uids(conn, notes, bool(space)),
                             secretariat.SPACE_NOTES if space else secretariat.MAX_RECENT_NOTES,
                             now_hm=now_hm, ahead=_ahead(conn, scope, today, reach), people=people, later_events=reach)
    if space and page["thin"] and plugins.is_on("purse"):  # a space with little in it shows the latest transactions; Purse off, none
        from ..plugins.purse import pages as finance_pages

        money, own = finance_pages.latest_for_home(conn, scope)
        page = secretariat.with_money(page, money if own or not page["empty"] else [])  # an empty space keeps its one quiet line
    moment = None
    if scope_key is None:  # Home only: a space or a tag page is about its things, not about the hour
        yesterday = today - timedelta(days=1)
        days = db.day_allocations(conn, [yesterday, today])
        moment = secretariat.moment(now_hm, days.get(today.isoformat(), []), page, days.get(yesterday.isoformat(), []))
    return {"filter_options": filter_options, "chosen": chosen, "page": page, "agenda_sections": None, "moment": moment}


def render(conn, request: Request, *, scope_key: str | None, title: str, icon_name: str, icon_color: str | None,
           banner_ctx: dict, page_url: str, label: dict | None = None, header_edit_url: str | None = None,
           view: str = "overview", space: str = ""):
    """`scope_key` is a label name, a group page key, or None for Home (everything). `space` names the space when the page is one of
    Home's views: Home's own layout, with the space's tags as a row of chips that narrow it (in place of the scope filter)."""
    today = clock.today()
    is_home = scope_key is None
    data = page_data(conn, request, scope_key, space, view)
    filter_options, chosen = data["filter_options"], data["chosen"]
    display_name = db.get_app_meta(conn, dashboard_router.DISPLAY_NAME_KEY)
    ctx = {
        "request": request,
        "active_tab": "dashboard" if is_home else "group" if space else "label",
        "page": data["page"],
        "moment": data.get("moment"),
        "agenda_sections": data["agenda_sections"],
        "players": {"book": plugins.is_on("curoread"), "film": plugins.is_on("curofinn"), "notes": plugins.is_on("curonotes") and modules.is_enabled("notebook")},
        "scope_choice": chosen,
        "scope_options": [{"value": "", "name": "Everything"}] + filter_options,
        "today": today.isoformat(),
        "notebook_on": modules.is_enabled("notebook"),
        "journal_week": db.week_key(today),
        "greeting": secretariat.greeting(clock.local_hour()),
        "display_name": display_name,
        "profile_photo": db.get_profile_photo(conn),
        "page_title": title,
        "page_icon": icon_name,
        "page_icon_color": icon_color,
        "page_url": page_url,
        "label": label,
        "edit_mode": db.get_app_meta(conn, EDIT_MODE_KEY) == "1",
        "header_edit_url": header_edit_url,
        "scope_view": view,
        "space": space,
        "space_tags": [{**db.effective_label_config(conn, o["value"]), "name": o["value"]} for o in filter_options] if space else [],
    }
    ctx.update(banner_ctx)
    return templates.TemplateResponse("secretariat.html", ctx)
