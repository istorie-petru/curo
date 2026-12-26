"""Renders the Secretariat page type for Home, a group or a label.

Feature notes: curodav-notes/documentation/features/home-and-secretariat.md.
"""

from __future__ import annotations
from .. import i18n

from datetime import timedelta
from urllib.parse import parse_qs

from fastapi import Request

from .. import clock, db, habit_view, modules, secretariat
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


def render(conn, request: Request, *, scope_key: str | None, title: str, icon_name: str, icon_color: str | None,
           banner_ctx: dict, page_url: str, label: dict | None = None, header_edit_url: str | None = None,
           view: str = "overview", space: str = ""):
    """`scope_key` is a label name, a group page key, or None for Home (everything). `space` names the space when the page is one of
    Home's views: Home's own layout, with the space's tags as a row of chips that narrow it (in place of the scope filter)."""
    today = clock.today()
    is_home = scope_key is None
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
    tasks = dashboard_router._agenda_with_grace(conn, config, lambda t: True)
    agenda = view == "agenda"
    events = dashboard_router._filtered_events_expanded(
        conn, config, today, today + timedelta(days=secretariat.AGENDA_DAYS if agenda else secretariat.UPCOMING_EVENT_DAYS)
    )
    habits = [
        h for h in habit_view.habit_items(conn)
        if h["due_today"] and not h["is_avoid"] and dashboard_router._passes_scope(h["tags"], scope)
    ]
    notes = [n for n in db.list_notebook_documents(conn) if dashboard_router._passes_scope(n.get("tags"), scope)]
    note_looks = db.notebook_note_type_looks(conn)
    for n in notes:
        look = note_looks.get(n.get("note_type") or "", db.NOTEBOOK_TYPE_LOOK_FALLBACK)
        n["type_icon"], n["type_color"] = look["icon"], look["color"]
    display_name = db.get_app_meta(conn, dashboard_router.DISPLAY_NAME_KEY)
    agenda_sections = None
    if agenda:
        agenda_sections = secretariat.build_agenda(today, tasks, events, _scope_deadlines(conn, scope, today))
    ctx = {
        "request": request,
        "active_tab": "dashboard" if is_home else "group" if space else "label",
        "page": secretariat.build(today, tasks, events, habits, notes, _recent_uids(conn, notes, bool(space)),
                                  secretariat.SPACE_NOTES if space else secretariat.MAX_RECENT_NOTES),
        "agenda_sections": agenda_sections,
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
