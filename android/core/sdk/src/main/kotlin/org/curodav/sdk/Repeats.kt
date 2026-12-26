package org.curodav.sdk

import kotlinx.serialization.json.JsonObject
import org.curodav.sdk.api.api

/*
 * Repeats and reminders of tasks and events. A server listing ITEM_REPEATS takes `recurrence` (an RRULE, "" for none) and
 * `reminders` (minutes before) in a task's or an event's fields, and a `scope` on changing or deleting one date of a
 * repeating event. A server without it would ignore `scope` and change one date only, so the apps ask before offering it.
 */

/** The server feature behind these fields and calls, as [serverFeatures] names it. */
const val ITEM_REPEATS = "calendar.repeats"

/** Which dates of a repeating event a change or a deletion covers. */
enum class Scope(val word: String) { This("this"), Following("following"), All("all") }

/** A change to [scope] of the event's series; [seen] is its `updated_at` as read, when the server should check it. */
suspend fun CurodavClient.changeEventIn(uid: String, fields: JsonObject, scope: Scope, seen: String? = null): EventItem =
    api.changeEvent(uid, contract(fields, org.curodav.sdk.api.EventBody.serializer()), scope = scope.word, if_match = seen?.let { "\"$it\"" }).kept()

suspend fun CurodavClient.deleteEventIn(uid: String, scope: Scope, seen: String? = null) {
    api.deleteEvent(uid, scope = scope.word, if_match = seen?.let { "\"$it\"" })
}
