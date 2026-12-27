"""Curo items as iCalendar (VEVENT, VTODO) and vCard 3.0, and back. Only the fields both sides know are mapped; anything else
Curo has (spaces, time allocations, series rules) stays on the server untouched, and an edit made in GNOME changes only the
mapped fields. `digest` fingerprints the mapped fields so the bridge can tell which side changed an item."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any

PRODID = "-//Curo//Curo for GNOME//EN"
UID_SUFFIX = "@curodav"
EVENT_FIELDS = ("title", "description", "location", "start_at", "end_at", "all_day", "status")
TASK_FIELDS = ("title", "description", "due_at", "status")
CONTACT_FIELDS = ("full_name", "org", "title", "role", "birthday", "notes", "phones", "emails")
TASK_STATUS = {"active": "NEEDS-ACTION", "in_progress": "IN-PROCESS", "waiting": "NEEDS-ACTION", "done": "COMPLETED", "archived": "CANCELLED"}
TASK_STATUS_BACK = {"NEEDS-ACTION": "active", "IN-PROCESS": "in_progress", "COMPLETED": "done", "CANCELLED": "archived"}


def digest(kind: str, item: dict[str, Any]) -> str:
    fields = {"events": EVENT_FIELDS, "tasks": TASK_FIELDS, "contacts": CONTACT_FIELDS}[kind]
    norm = {k: _norm(k, item.get(k)) for k in fields}
    return hashlib.sha1(json.dumps(norm, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _norm(key: str, value: Any) -> Any:
    if key in ("phones", "emails"):
        return sorted((str(v.get("value", "")).strip() for v in value or [] if isinstance(v, dict)))
    if key in ("start_at", "end_at", "due_at"):
        moment = (value or "")[:16]
        # a task due on a day goes to GNOME as that day at midnight (to_vtodo) and comes back so: no change, no edit sent
        # (an exam's deadline was refused every round, 2026-12-27)
        return moment[:10] if key == "due_at" and moment.endswith("T00:00") else moment
    if key == "all_day":
        return bool(value)
    if key == "status" and value in TASK_STATUS:
        return TASK_STATUS_BACK.get(TASK_STATUS[value], value)  # waiting and active look the same in iCalendar
    return (value or "").strip() if isinstance(value, str) or value is None else value


def _esc(text: str) -> str:
    return (text or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _unesc(text: str) -> str:
    return re.sub(r"\\([\\;,nN])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), text)


def _fold(line: str) -> str:
    out, raw = [], line.encode()
    while len(raw) > 75:
        cut = 75
        while cut and (raw[cut] & 0xC0) == 0x80:  # never split a UTF-8 character
            cut -= 1
        out.append(raw[:cut].decode())
        raw = b" " + raw[cut:]
    out.append(raw.decode())
    return "\r\n".join(out)


def _dt(value: str, all_day: bool = False) -> tuple[str, str]:
    """(params, value) for a DTSTART/DUE: floating local time, as Curo stores it."""
    if all_day:
        return ";VALUE=DATE", value[:10].replace("-", "")
    v = value[:19] if len(value) >= 19 else (value[:16] + ":00" if len(value) >= 16 else value[:10] + "T00:00:00")
    return "", v.replace("-", "").replace(":", "")


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def to_vevent(e: dict[str, Any]) -> str:
    all_day = bool(e.get("all_day"))
    sp, sv = _dt(e.get("start_at") or "", all_day)
    end = e.get("end_at") or e.get("start_at") or ""
    if all_day:  # iCalendar's all-day end is the day after
        end = (datetime.fromisoformat(end[:10]) + timedelta(days=1)).date().isoformat()
    ep, ev = _dt(end, all_day)
    lines = ["BEGIN:VEVENT", f"UID:{e['uid']}{UID_SUFFIX}", f"DTSTAMP:{_stamp()}", f"DTSTART{sp}:{sv}", f"DTEND{ep}:{ev}",
             f"SUMMARY:{_esc(e.get('title') or '')}"]
    if e.get("description"):
        lines.append(f"DESCRIPTION:{_esc(e['description'])}")
    if e.get("location"):
        lines.append(f"LOCATION:{_esc(e['location'])}")
    if e.get("status") in ("CONFIRMED", "TENTATIVE", "CANCELLED"):
        lines.append(f"STATUS:{e['status']}")
    for minutes in e.get("reminders") or []:
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_esc(e.get('title') or '')}", f"TRIGGER:-PT{int(minutes)}M", "END:VALARM"]
    lines.append("END:VEVENT")
    return "\r\n".join(_fold(x) for x in lines)


def to_vtodo(t: dict[str, Any]) -> str:
    lines = ["BEGIN:VTODO", f"UID:{t['uid']}{UID_SUFFIX}", f"DTSTAMP:{_stamp()}", f"SUMMARY:{_esc(t.get('title') or '')}",
             f"STATUS:{TASK_STATUS.get(t.get('status') or 'active', 'NEEDS-ACTION')}"]
    if t.get("due_at"):
        p, v = _dt(t["due_at"])
        lines.append(f"DUE{p}:{v}")
    if t.get("description"):
        lines.append(f"DESCRIPTION:{_esc(t['description'])}")
    if t.get("status") == "done":
        lines += ["PERCENT-COMPLETE:100", f"COMPLETED:{_stamp()}"]
    lines.append("END:VTODO")
    return "\r\n".join(_fold(x) for x in lines)


def to_vcard(c: dict[str, Any]) -> str:
    name = c.get("full_name") or ""
    parts = name.rsplit(" ", 1)
    family, given = (parts[1], parts[0]) if len(parts) == 2 else (name, "")
    lines = ["BEGIN:VCARD", "VERSION:3.0", f"UID:{c['uid']}{UID_SUFFIX}", f"FN:{_esc(name)}", f"N:{_esc(family)};{_esc(given)};;;"]
    if c.get("org"):
        lines.append(f"ORG:{_esc(c['org'])}")
    if c.get("title"):
        lines.append(f"TITLE:{_esc(c['title'])}")
    if c.get("role"):
        lines.append(f"ROLE:{_esc(c['role'])}")
    if c.get("birthday"):
        lines.append(f"BDAY:{c['birthday']}")
    for p in c.get("phones") or []:
        lines.append(f"TEL;TYPE={(p.get('type') or 'cell').upper()}:{p.get('value', '')}")
    for e in c.get("emails") or []:
        lines.append(f"EMAIL;TYPE={(e.get('type') or 'home').upper()}:{e.get('value', '')}")
    if c.get("notes"):
        lines.append(f"NOTE:{_esc(c['notes'])}")
    lines.append("END:VCARD")
    return "\r\n".join(_fold(x) for x in lines)


# reading back -------------------------------------------------------------------------------------------------------
def _unfold(text: str) -> list[str]:
    return re.sub(r"\r?\n[ \t]", "", text).splitlines()


def _props(text: str, block: str) -> list[tuple[str, dict[str, str], str]]:
    out, depth, inside = [], 0, False
    for line in _unfold(text):
        if line.upper() == f"BEGIN:{block}":
            inside, depth = True, 0
            continue
        if line.upper() == f"END:{block}":
            break
        if not inside or ":" not in line:
            continue
        if line.upper().startswith("BEGIN:"):
            depth += 1
        elif line.upper().startswith("END:"):
            depth -= 1
        elif depth == 0:
            head, value = line.split(":", 1)
            name, *params = head.split(";")
            out.append((name.upper(), {k.upper(): v for k, _, v in (p.partition("=") for p in params)}, value))
    return out


def _from_dt(value: str, params: dict[str, str]) -> tuple[str, bool]:
    v = value.rstrip("Z")
    if params.get("VALUE") == "DATE" or len(v) == 8:
        return f"{v[:4]}-{v[4:6]}-{v[6:8]}", True
    moment = f"{v[:4]}-{v[4:6]}-{v[6:8]}T{v[9:11]}:{v[11:13]}:{v[13:15] or '00'}"
    if value.endswith("Z"):  # GNOME may write UTC: Curo keeps local floating times
        moment = datetime.fromisoformat(moment).replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None).isoformat(timespec="seconds")
    return moment, False


def uid_of(text: str) -> str:
    m = re.search(r"^UID:(.*)$", "\n".join(_unfold(text)), re.M)
    return m.group(1).strip() if m else ""


def curodav_uid(ical_uid: str) -> str:
    return ical_uid[: -len(UID_SUFFIX)] if ical_uid.endswith(UID_SUFFIX) else ""


def from_vevent(text: str) -> dict[str, Any]:
    out: dict[str, Any] = {"title": "", "description": "", "location": ""}
    for name, params, value in _props(text, "VEVENT"):
        if name == "SUMMARY":
            out["title"] = _unesc(value)
        elif name == "DESCRIPTION":
            out["description"] = _unesc(value)
        elif name == "LOCATION":
            out["location"] = _unesc(value)
        elif name == "STATUS":
            out["status"] = value.upper()
        elif name == "DTSTART":
            out["start_at"], out["all_day"] = _from_dt(value, params)
        elif name == "DTEND":
            out["end_at"], _ = _from_dt(value, params)
    if out.get("all_day") and out.get("end_at"):
        day = (datetime.fromisoformat(out["end_at"][:10]) - timedelta(days=1)).date().isoformat()
        out["end_at"] = max(day, out["start_at"][:10])
    out.setdefault("end_at", out.get("start_at", ""))
    out.setdefault("all_day", False)
    if out.get("all_day"):  # Curo's own shape for all-day events
        out["start_at"] = out["start_at"][:10] + "T00:00:00"
        out["end_at"] = out["end_at"][:10] + "T23:59:00"
    return out


def from_vtodo(text: str) -> dict[str, Any]:
    out: dict[str, Any] = {"title": "", "description": "", "due_at": None, "status": "active"}
    for name, params, value in _props(text, "VTODO"):
        if name == "SUMMARY":
            out["title"] = _unesc(value)
        elif name == "DESCRIPTION":
            out["description"] = _unesc(value)
        elif name == "STATUS":
            out["status"] = TASK_STATUS_BACK.get(value.upper(), "active")
        elif name == "DUE":
            moment, all_day = _from_dt(value, params)
            out["due_at"] = moment + "T09:00:00" if all_day else moment
    return out


def from_vcard(text: str) -> dict[str, Any]:
    out: dict[str, Any] = {"full_name": "", "org": "", "title": "", "role": "", "birthday": "", "notes": "", "phones": [], "emails": []}
    for name, params, value in _props(text, "VCARD"):
        kind = (params.get("TYPE") or "").split(",")[0].lower()
        if name == "FN":
            out["full_name"] = _unesc(value)
        elif name == "ORG":
            out["org"] = _unesc(value.split(";")[0])
        elif name == "TITLE":
            out["title"] = _unesc(value)
        elif name == "ROLE":
            out["role"] = _unesc(value)
        elif name == "BDAY":
            out["birthday"] = value[:10]
        elif name == "NOTE":
            out["notes"] = _unesc(value)
        elif name == "TEL":
            out["phones"].append({"type": kind if kind in ("cell", "home", "work") else "cell", "value": value})
        elif name == "EMAIL":
            out["emails"].append({"type": kind if kind in ("home", "work") else "home", "value": value})
    return out
