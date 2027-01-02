"""Pull and push for tasks, events, contacts and habits.

Pull replaces the cached list with the server's (items with an edit waiting keep their local copy). Push sends the outbox in
order: a create gets its server uid back and later edits follow it; a change sends only the fields changed here, so an edit
made elsewhere to another field survives (newest edit wins field by field). Unreachable stops the push and keeps the rest for
later; a refused edit (422, 409, 404) is dropped and said in plain words in the activity log, so it never blocks the queue.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from typing import Any

from .. import activity
from ..api import Api, ApiError, AuthError, Unreachable
from ..cache import LOCAL_PREFIX, Cache, iter_pages

KINDS = ("tasks", "events", "contacts", "habits")
WRITABLE = ("tasks", "events", "contacts")
EVENTS_BACK, EVENTS_AHEAD = 90, 400  # days of events kept on the desktop
NAMES = {"tasks": "task", "events": "event", "contacts": "contact", "habits": "habit", "highlights": "highlight"}


def _calls(api: Api, kind: str):
    return {
        "tasks": (api.create_task, api.change_task, api.delete_task),
        "events": (api.create_event, api.change_event, api.delete_event),
        "contacts": (api.create_contact, api.change_contact, api.delete_contact),
    }[kind]


def push_habit(api: Api, cache: Cache, op: str, uid: str, body: dict[str, Any]) -> None:
    """A habit: a day ticked, made, changed (archived = stop tracking, never a delete), paused or resumed. The make, change,
    pause and resume calls (/api/v1/habits, web 5.9.0) are newer than the generated client, so they go through the transport."""
    t = api.t
    if op == "day":
        api.set_habit_day(uid, body["day"], body={"value": body.get("value", 1)})
    elif op == "create":
        cache.rename("habits", uid, t.request("POST", "/api/v1/habits", {}, body=body))
    elif uid.startswith(LOCAL_PREFIX):
        return  # its make was refused: nothing on the server to change
    elif op == "change":
        item = t.request("PATCH", f"/api/v1/habits/{uid}", {}, body=body)
        if isinstance(item, dict) and item.get("archived"):
            cache.drop("habits", uid)
        elif isinstance(item, dict) and item.get("uid"):
            cache.put("habits", item)
    elif op == "pause":
        cache.put("habits", t.request("POST", f"/api/v1/habits/{uid}/pause", {}, body=body))
    elif op == "resume":
        cache.put("habits", t.request("POST", f"/api/v1/habits/{uid}/resume", {}))


def fetch(api: Api, kind: str) -> list[dict[str, Any]]:
    if kind == "tasks":
        return list(iter_pages(api.list_tasks, limit=100))
    if kind == "events":
        today = date.today()
        return list(iter_pages(api.list_events, start=(today - timedelta(days=EVENTS_BACK)).isoformat(),
                               end=(today + timedelta(days=EVENTS_AHEAD)).isoformat(), limit=100))
    if kind == "contacts":
        return list(api.list_contacts().get("items", []))
    if kind == "habits":
        return list(api.list_habits().get("items", []))
    raise ValueError(kind)


class Held(Exception):
    """The urgency block holds this round (urgency.py): nothing more is sent or applied until the person chooses."""


def pull(api: Api, cache: Cache, kinds=KINDS, cfg=None) -> dict[str, dict[str, int]]:
    from .. import urgency

    out = {}
    for kind in kinds:
        try:
            fresh = fetch(api, kind)
        except ApiError as exc:
            if exc.code != PLUGIN_OFF:
                raise
            continue  # switched off on the server (Settings, Plugins): what this computer holds stays as it is

        if cfg is not None:
            kept = {i["uid"] for i in cache.items(kind) if not i["uid"].startswith(LOCAL_PREFIX)}
            missing = kept - {i["uid"] for i in fresh}
            reason = urgency.check_pull(kind, len(kept), len(kept) - len(missing), cfg)
            if reason:
                urgency.block("records", reason, kind=kind, missing=sorted(missing)[:20000])
                raise Held(reason)
        out[kind] = cache.replace_all(kind, fresh)
    try:  # the server's tags, for the tag picker (GET /api/v1/tags, newer than the generated client)
        tags = api.t.request("GET", "/api/v1/tags", {}).get("items", [])
        cache.set_meta("tags", __import__("json").dumps([t for t in tags if not t.get("archived")], ensure_ascii=False))
    except Exception:  # noqa: BLE001  an older server: the picker falls back to the tags items carry
        pass
    return out


STALE_CHECKED = ("tasks", "events")
PLUGIN_OFF = "plugin_off"  # the server's answer for a part switched off in Settings, Plugins (Curo 7, PL-3)  # the server answers these with 409 and the item as it is now


def _when(text: str) -> datetime:
    """An ISO time from either side as a UTC moment (a time without a zone is the server's UTC)."""
    try:
        t = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def merge(fields: dict[str, Any], base: dict[str, Any], current: dict[str, Any], edited_at: str) -> dict[str, Any]:
    """Another computer changed the item since this edit was made. A field only one side changed keeps that side's value;
    a field both changed keeps the later edit (this one's time against the server's updated_at). Answers what to send."""
    mine_later = _when(edited_at) >= _when(str(current.get("updated_at") or ""))
    out = {}
    for key, mine in fields.items():
        was = (base.get("fields") or {}).get(key)
        now = current.get(key)
        if now == was or now == mine or mine_later:
            out[key] = mine
    return out


def _change(change, kind: str, uid: str, fields: dict[str, Any], base: dict[str, Any], edited_at: str) -> Any:
    if kind not in STALE_CHECKED or not base.get("updated_at"):
        return change(uid, body=fields)
    try:
        return change(uid, body={**fields, "expected_updated": base["updated_at"]})
    except ApiError as exc:
        if exc.status != 409 or not isinstance(exc.current, dict):
            raise
        current = exc.current
    keep = merge(fields, base, current, edited_at)
    lost = sorted(set(fields) - set(keep))
    if lost:
        activity.log(f"{current.get('title') or uid}: a later edit on another device kept its {', '.join(lost)}")
    if not keep:
        return current
    return change(uid, body={**keep, "expected_updated": current.get("updated_at")})


def push(api: Api, cache: Cache) -> dict[str, int]:
    sent = dropped = held = 0
    for entry in cache.outbox():
        kind, op, uid, body = entry["kind"], entry["op"], entry["uid"], entry["body"]
        if uid.startswith(LOCAL_PREFIX) and op != "create":
            uid = cache.meta(f"renamed:{uid}") or uid  # made earlier in this same push: follow its server uid
        try:
            if kind == "habits":
                push_habit(api, cache, op, uid, body)
                cache.done(entry["id"])
                sent += 1
                continue
            if kind == "highlights":  # Curodemic's, made offline: uid is the book, the body carries its own uid
                api.media_add_highlight(uid, body=body)
                from ..curodemic import library

                library.sent(uid, body.get("uid") or "")
                cache.done(entry["id"])
                sent += 1
                continue
            create, change, delete = _calls(api, kind)
            if op == "create":
                item = create(body=body)
                cache.rename(kind, uid, item)
            elif uid.startswith(LOCAL_PREFIX):
                # an edit of something the server never got: its create failed and was dropped
                cache.done(entry["id"])
                continue
            elif op == "change":
                item = _change(change, kind, uid, body, entry.get("base") or {}, entry.get("created_at") or "")
                if isinstance(item, dict) and item.get("uid"):
                    cache.put(kind, item)
            elif op == "delete":
                try:
                    delete(uid)
                except ApiError as exc:
                    if exc.status != 404:  # already gone is fine
                        raise
            cache.done(entry["id"])
            sent += 1
        except (Unreachable, AuthError):
            raise
        except ApiError as exc:
            if exc.code == PLUGIN_OFF:  # its part is off on the server: the edit waits here until it is on again, never dropped
                held += 1
                continue
            cache.done(entry["id"])
            dropped += 1
            title = body.get("title") or body.get("full_name") or uid
            # the same change refused again (something here keeps making it) is told once, not every round
            said = json.dumps([op, {k: v for k, v in body.items() if not k.startswith("_")}, str(exc)], sort_keys=True, ensure_ascii=False, default=str)
            if cache.meta(f"refused:{kind}:{uid}") != said:
                cache.set_meta(f"refused:{kind}:{uid}", said)
                activity.log(f"The server refused a {NAMES[kind]} edit ({title}): {exc}", "warning")
            if op == "create":
                cache.drop(kind, uid)
    return {"sent": sent, "dropped": dropped, **({"held": held} if held else {})}  # held: waiting for a part that is off


def sync(api: Api, cache: Cache, cfg=None) -> dict[str, Any]:
    """Push first (so the pull brings the server's view of our edits back), then pull. Raises Unreachable/AuthError, and
    Held when the urgency block stops the round (only with `cfg`: the command line's and tests' plain sync never holds)."""
    from .. import urgency

    if cfg is not None:
        if (urgency.active() or {}).get("scope") in ("records", "all"):
            raise Held("waiting for your choice")
        reason = urgency.check_outbox(cache.outbox(), cfg)
        if reason:
            urgency.block("records", reason)
            raise Held(reason)
    pushed = push(api, cache)
    pulled = pull(api, cache, cfg=cfg)
    cache.set_meta("last_sync", __import__("datetime").datetime.now().isoformat(timespec="seconds"))
    return {"pushed": pushed, "pulled": pulled}
