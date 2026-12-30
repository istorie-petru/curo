"""The bridge into GNOME's own calendar, tasks and contacts: Evolution Data Server (EDS), the store GNOME Calendar, Contacts,
the clock menu, Evolution and task apps all read. Curo writes three local sources there, named "Curo" (a calendar, a
task list and an address book), and watches them: an edit made in GNOME goes back to the server through the outbox.

Two steps, around the server sync:
  collect()  GNOME -> outbox: new items made in GNOME, edits, deletes (compared by digest with what was last bridged)
  publish()  cache -> GNOME:  writes what the server has, removes what it no longer has

Needs PyGObject with the ECal 2.0 / EBook 1.2 typelibs (python-gobject + evolution-data-server on Arch). Without them the
bridge says so once and the rest of Curo keeps working.
"""

from __future__ import annotations

import json
import time
from typing import Any

from .. import activity
from ..cache import LOCAL_PREFIX, Cache
from . import ics

SOURCES = {  # kind -> (source uid, display name, EDS extension)
    "events": ("curo-calendar", "Curodesk", "Calendar"),
    "tasks": ("curo-tasks", "Curodesk", "Task List"),
    "contacts": ("curo-contacts", "Curodesk", "Address Book"),
}
_TO = {"events": ics.to_vevent, "tasks": ics.to_vtodo, "contacts": ics.to_vcard}
_FROM = {"events": ics.from_vevent, "tasks": ics.from_vtodo, "contacts": ics.from_vcard}
_FIELDS = {"events": ics.EVENT_FIELDS, "tasks": ics.TASK_FIELDS, "contacts": ics.CONTACT_FIELDS}


class Unavailable(RuntimeError):
    pass


def _gi():
    import os

    if os.environ.get("CURO_HOME") and not os.environ.get("CURO_TEST_EDS"):
        # a throwaway home (tests, previews) never writes into the GNOME calendar and contacts of the person at the desk;
        # scripts/test-eds.sh runs the bridge in its own session with CURO_TEST_EDS
        raise Unavailable("GNOME's calendar and contacts are left alone in a throwaway home")
    try:
        import gi

        gi.require_version("EDataServer", "1.2")
        gi.require_version("ECal", "2.0")
        gi.require_version("EBook", "1.2")
        gi.require_version("EBookContacts", "1.2")
        for version in ("4.0", "3.0"):  # libical 4 (Arch, GNOME 49+) ships ICalGLib 4.0; Debian 12/13 still 3.0
            try:
                gi.require_version("ICalGLib", version)
                break
            except ValueError:
                continue
        from gi.repository import EBook, EBookContacts, ECal, EDataServer, ICalGLib
    except (ImportError, ValueError) as exc:
        raise Unavailable(f"GNOME's calendar store can't be reached from Python ({exc}). Install python-gobject and evolution-data-server.") from None
    return EDataServer, ECal, EBook, EBookContacts, ICalGLib


def _vcard30(EBookContacts, contact) -> str:
    """The contact as vCard 3.0: EDS 3.60+ (EBookContacts.VCardVersion, convert_to_string) and older (VCardFormat)."""
    if hasattr(EBookContacts, "VCardVersion") and hasattr(contact, "convert_to_string"):
        return contact.convert_to_string(getattr(EBookContacts.VCardVersion, "30"))
    return contact.to_string(getattr(EBookContacts.VCardFormat, "30"))


def bridged(kind: str, item: dict[str, Any]) -> bool:
    """Which cached items GNOME shows: no habits or repeating chores among tasks, no archived contacts."""
    if kind == "tasks":
        return not item.get("recurring") and item.get("status") != "archived"
    if kind == "contacts":
        return not item.get("archived")
    return True


class Store:
    """One EDS source (calendar, task list or address book) as plain text items keyed by iCalendar/vCard UID."""

    def __init__(self, kind: str, registry=None):
        self.kind = kind
        EDataServer, ECal, EBook, EBookContacts, ICalGLib = self.mods = _gi()
        uid, name, ext_name = SOURCES[kind]
        self.registry = registry or EDataServer.SourceRegistry.new_sync(None)
        source = self.registry.ref_source(uid)
        if source is None:
            source = EDataServer.Source.new_with_uid(uid, None)
            source.set_display_name(name)
            ext = source.get_extension(ext_name)
            ext.set_backend_name("local")
            if kind != "contacts":
                ext.set_color("#159F51")
            self.registry.commit_source_sync(source, None)
            for _ in range(50):  # the registry announces new sources asynchronously
                source = self.registry.ref_source(uid)
                if source is not None:
                    break
                time.sleep(0.1)
            activity.log(f"Added the Curodesk {ext_name.lower()} to GNOME")
        if kind == "contacts":
            self.client = EBook.BookClient.connect_sync(source, 30, None)
        else:
            what = ECal.ClientSourceType.EVENTS if kind == "events" else ECal.ClientSourceType.TASKS
            self.client = ECal.Client.connect_sync(source, what, 30, None)

    def all(self) -> dict[str, str]:
        EDataServer, ECal, EBook, EBookContacts, ICalGLib = self.mods
        out = {}
        if self.kind == "contacts":
            ok, contacts = self.client.get_contacts_sync(EBookContacts.BookQuery.any_field_contains("").to_string(), None)
            for c in contacts or []:
                out[c.get_property("id")] = _vcard30(EBookContacts, c)
        else:
            ok, comps = self.client.get_object_list_as_comps_sync("#t", None)
            for comp in comps or []:
                out[comp.get_uid()] = comp.get_as_string()
        return out

    def put(self, uid: str, text: str, exists: bool) -> None:
        EDataServer, ECal, EBook, EBookContacts, ICalGLib = self.mods
        if self.kind == "contacts":
            contact = EBookContacts.Contact.new_from_vcard_with_uid(text, uid)
            if exists:
                self.client.modify_contact_sync(contact, EBookContacts.BookOperationFlags.NONE, None)
            else:
                self.client.add_contact_sync(contact, EBookContacts.BookOperationFlags.NONE, None)
            return
        comp = ICalGLib.Component.new_from_string(text)
        if exists:
            self.client.modify_object_sync(comp, ECal.ObjModType.ALL, ECal.OperationFlags.NONE, None)
        else:
            self.client.create_object_sync(comp, ECal.OperationFlags.NONE, None)

    def remove(self, uid: str) -> None:
        EDataServer, ECal, EBook, EBookContacts, ICalGLib = self.mods
        if self.kind == "contacts":
            self.client.remove_contact_by_uid_sync(uid, EBookContacts.BookOperationFlags.NONE, None)
        else:
            self.client.remove_object_sync(uid, None, ECal.ObjModType.ALL, ECal.OperationFlags.NONE, None)


class Bridge:
    def __init__(self, cache: Cache, kinds=("events", "tasks", "contacts"), store=None, tag: str = "", origin: str = "GNOME"):
        """`store` makes the other side for a kind (GNOME's EDS by default; the translator's folder of files), `tag` keeps
        each side's fingerprints and made-here list apart in the cache."""
        self.cache = cache
        self.kinds = kinds
        self.tag, self.origin, self._make = tag, origin, store
        self._stores: dict[str, Store] = {}

    def store(self, kind: str) -> Store:
        if kind not in self._stores:
            self._stores[kind] = (self._make(kind) if self._make else
                                  Store(kind, next((s.registry for s in self._stores.values()), None)))
        return self._stores[kind]

    def collect(self) -> dict[str, int]:
        """GNOME -> outbox."""
        counts = {"new": 0, "changed": 0, "deleted": 0}
        for kind in self.kinds:
            store, state = self.store(kind), self.cache.bridge_digests(self.tag + kind)
            present = store.all()
            fresh = store.fresh() if hasattr(store, "fresh") else set()
            if fresh is not None and not isinstance(fresh, set):  # the whole side waits (grace window, or it is gone)
                continue
            binned = getattr(store, "binned", None)
            seen = set()
            for ical_uid, text in present.items():
                uid = ics.curodav_uid(ical_uid)
                if ical_uid in fresh:  # still being edited: looked at once the grace window is over
                    if uid:
                        seen.add(uid)
                    continue
                fields = _FROM[kind](text)
                if uid and binned and self.cache.get(kind, uid) is None and uid not in state:
                    uid = ""  # dropped back from the Bin: the server no longer has it, so it goes as new
                if not uid:  # made in GNOME: send it; it stays in GNOME until the server has it (publish swaps it then)
                    made = self._made(kind)
                    if ical_uid in made or not (fields.get("title") or fields.get("full_name")):
                        continue
                    item = self.cache.create(kind, {k: v for k, v in fields.items() if v not in (None, "") or k == "title"})
                    made[ical_uid] = item["uid"]
                    self._save_made(kind, made)
                    counts["new"] += 1
                    continue
                seen.add(uid)
                cached = self.cache.get(kind, uid)
                if cached is None or uid not in state:
                    continue
                now_digest = ics.digest(kind, fields)
                if now_digest != state[uid] and ics.digest(kind, cached) == state[uid]:
                    changed = {k: fields[k] for k in _FIELDS[kind] if k in fields and ics._norm(k, fields[k]) != ics._norm(k, cached.get(k))}
                    if kind == "events" and ("start_at" in changed or "end_at" in changed):
                        changed.update(start_at=fields["start_at"], end_at=fields["end_at"], all_day=fields["all_day"])
                    if changed:
                        self.cache.change(kind, uid, changed)
                        counts["changed"] += 1
                    self.cache.set_bridge(self.tag + kind, uid, now_digest)
            for uid in list(state):
                if uid not in seen and self.cache.get(kind, uid) is not None and not uid.startswith(LOCAL_PREFIX):
                    if binned:
                        binned(uid, self.cache.get(kind, uid))
                    self.cache.delete(kind, uid)
                    self.cache.set_bridge(self.tag + kind, uid, None)
                    counts["deleted"] += 1
        if any(counts.values()):
            activity.log(f"From {self.origin}: {counts['new']} new, {counts['changed']} changed, {counts['deleted']} deleted")
        return counts

    def _made(self, kind: str) -> dict[str, str]:
        """Items made in GNOME and sent: their GNOME uid -> the uid Curo gave them here ("refused" when the server said no)."""
        return json.loads(self.cache.meta(f"{self.tag}gnome_made:{kind}", "{}"))

    def _save_made(self, kind: str, made: dict[str, str]) -> None:
        self.cache.set_meta(f"{self.tag}gnome_made:{kind}", json.dumps(made))

    def _swap_made(self, kind: str, store: "Store") -> None:
        """Once the server has an item made in GNOME, GNOME's original gives way to the copy under its Curo uid. One the
        server refused stays in GNOME as it is (and is not sent again), so nothing typed there is ever lost."""
        made = self._made(kind)
        pending = self.cache.pending_uids(kind)
        for ical_uid, local in list(made.items()):
            if local == "refused" or local in pending or self.cache.get(kind, local) is not None:
                continue
            if self.cache.meta(f"renamed:{local}"):
                store.remove(ical_uid)
                del made[ical_uid]
            else:
                made[ical_uid] = "refused"
        self._save_made(kind, made)

    def publish(self) -> dict[str, int]:
        """Cache -> GNOME."""
        counts = {"written": 0, "removed": 0}
        for kind in self.kinds:
            store, state = self.store(kind), self.cache.bridge_digests(self.tag + kind)
            self._swap_made(kind, store)
            present = {ics.curodav_uid(u): u for u in store.all() if ics.curodav_uid(u)}
            held = store.held() if hasattr(store, "held") else set()  # files someone is editing are not written over
            if held is not None and not isinstance(held, set):
                continue
            wanted = {i["uid"]: i for i in self.cache.items(kind) if bridged(kind, i) and not i["uid"].startswith(LOCAL_PREFIX)}
            for uid, item in wanted.items():
                d = ics.digest(kind, item)
                if (uid in present and state.get(uid) == d) or present.get(uid) in held:
                    continue
                store.put(uid + ics.UID_SUFFIX, _TO[kind](item), exists=uid in present)
                self.cache.set_bridge(self.tag + kind, uid, d)
                counts["written"] += 1
            for uid, ical_uid in present.items():
                if uid not in wanted and ical_uid not in held:
                    store.remove(ical_uid)
                    self.cache.set_bridge(self.tag + kind, uid, None)
                    counts["removed"] += 1
        return counts
