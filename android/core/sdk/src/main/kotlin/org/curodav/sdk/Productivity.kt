package org.curodav.sdk

import kotlinx.serialization.KSerializer
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.curodav.sdk.api.EventBody
import org.curodav.sdk.api.HabitBody
import org.curodav.sdk.api.HabitDayBody
import org.curodav.sdk.api.HabitPauseBody
import org.curodav.sdk.api.ReminderTypesBody
import org.curodav.sdk.api.TaskBody
import org.curodav.sdk.api.api

/** Dates and times are the server's own text: `2026-12-02` or `2026-12-02T10:00`. */
@Serializable
data class TaskItem(
    val uid: String, val title: String = "", val description: String = "", val status: String = "active", val start_at: String? = null,
    val due_at: String? = null, val completed_at: String? = null, val recurring: Boolean = false, val tags: List<String> = emptyList(),
    val updated_at: String? = null,
    /** The repeat rule (RRULE) and reminders in minutes before the due time, from servers with [ITEM_REPEATS]. */
    val recurrence: String? = null, val reminders: List<Int> = emptyList(),
) {
    val finished get() = status == "done" || status == "archived"
}

@Serializable
data class EventItem(
    val uid: String, val title: String = "", val description: String = "", val start_at: String? = null, val end_at: String? = null,
    val all_day: Boolean = false, val location: String = "", val series_uid: String? = null, val tags: List<String> = emptyList(),
    val updated_at: String? = null, val reminders: List<Int> = emptyList(),
    /** The series' repeat rule (RRULE), from servers with [ITEM_REPEATS]; null for an event that does not repeat. */
    val recurrence: String? = null,
    /** A University class or exam (`source` "university"): its dates follow the course sheet, so no new rule and no change to later or all dates. */
    val locked_series: Boolean = false, val source: String? = null,
)

@Serializable
data class HabitWeekDay(val date: String, val value: Double = 0.0, val done: Boolean = false, val partial: Boolean = false, val off_day: Boolean = false, val future: Boolean = false)

@Serializable
data class HabitDay(val date: String, val value: Double = 0.0, val note: String = "")

/** A habit as the server works it out; the app computes no streaks of its own. `days` is filled for one habit only. */
@Serializable
data class Habit(
    val uid: String, val title: String = "", val is_quantity: Boolean = false, val target: Double = 1.0, val unit: String = "", val today: String = "",
    val today_value: Double = 0.0, val done_today: Boolean = false, val partial_today: Boolean = false, val current_streak: Int = 0, val longest_streak: Int = 0,
    val streak_unit: String = "day", val completion_rate: Double? = null, val strength: Int? = null, val due_today: Boolean = false, val period_done: Int = 0,
    val period_target: Int = 1, val is_period: Boolean = false, val is_avoid: Boolean = false, val relapsed_today: Boolean = false,
    val paused_today: Boolean = false, val paused_until: String? = null, val recurrence_label: String? = null, val icon: String? = null,
    val color: String? = null, val tags: List<String> = emptyList(), val week: List<HabitWeekDay> = emptyList(), val days: List<HabitDay> = emptyList(),
    val reminder_time: String? = null,
)

/** Sleep or leisure time on the days it repeats, as set on the web. */
@Serializable
data class TimeBlock(val uid: String, val kind: String = "sleep", val label: String = "", val start_time: String = "", val end_time: String = "", val days: List<String> = emptyList())

/** How the web is set to remind: the phone follows the same types, digest time and quiet hours. */
@Serializable
data class ReminderSettings(val types: List<String> = listOf("events", "tasks", "habits", "blocks"), val digest_time: String = "08:00",
                            val quiet_start: String = "", val quiet_end: String = "", val handover: Boolean = true)

/*
 * The calls go through the generated client (`client.api`). Mini builds its changes as fields, keeps them while the server is
 * away and sends them later, so the calls here take those fields: [contract] turns them into the generated body, refusing a
 * field the contract has no place for rather than leaving it out unseen. An emptied field is "" and goes as "".
 */

private val bodies = Json { ignoreUnknownKeys = false; coerceInputValues = true }

/** [fields] as the generated body [kind]; a field the body has no place for, or a null that would be left out, is an error. */
fun <T> contract(fields: JsonObject, kind: KSerializer<T>): T {
    val names = (0 until kind.descriptor.elementsCount).map { kind.descriptor.getElementName(it) }.toSet()
    val unknown = fields.keys - names
    require(unknown.isEmpty()) { "Not in the server's contract: ${unknown.joinToString()}" }
    val nulls = fields.filterValues { it is JsonNull }.keys
    require(nulls.isEmpty()) { "A null would not be sent: ${nulls.joinToString()}" }
    return bodies.decodeFromJsonElement(kind, fields)
}

private const val PAGES = 100

fun org.curodav.sdk.api.Task.kept() = reshape(this, org.curodav.sdk.api.Task.serializer(), TaskItem.serializer())
fun org.curodav.sdk.api.Event.kept() = reshape(this, org.curodav.sdk.api.Event.serializer(), EventItem.serializer())
fun org.curodav.sdk.api.Habit.kept() = reshape(this, org.curodav.sdk.api.Habit.serializer(), Habit.serializer())
fun org.curodav.sdk.api.HabitDetail.kept() = reshape(this, org.curodav.sdk.api.HabitDetail.serializer(), Habit.serializer())
fun org.curodav.sdk.api.HabitSaved.kept() = reshape(this, org.curodav.sdk.api.HabitSaved.serializer(), Habit.serializer())
fun org.curodav.sdk.api.ReminderSettings.kept() = reshape(this, org.curodav.sdk.api.ReminderSettings.serializer(), ReminderSettings.serializer())

/** The spaces with their tags. A task or an event takes only these tags, all from one space. */
suspend fun CurodavClient.spaces(): List<SpaceInfo> = api.organisation().spaces.map { SpaceInfo(it.name, it.tags) }

/** Every task, read page by page. */
suspend fun CurodavClient.tasks(): List<TaskItem> {
    val all = mutableListOf<TaskItem>()
    var cursor = ""
    for (i in 0 until PAGES) {
        val page = api.listTasks(cursor = cursor.ifEmpty { null }, limit = 100)
        all += page.items.map { it.kept() }
        cursor = page.next
        if (cursor.isEmpty()) break
    }
    return all
}

/** The events touching `from`..`to` (dates). */
suspend fun CurodavClient.events(from: String, to: String): List<EventItem> {
    val all = mutableListOf<EventItem>()
    var cursor = ""
    for (i in 0 until PAGES) {
        val page = api.listEvents(start = from, end = "${to}T23:59", cursor = cursor.ifEmpty { null }, limit = 100)
        all += page.items.map { it.kept() }
        cursor = page.next
        if (cursor.isEmpty()) break
    }
    return all
}

suspend fun CurodavClient.createTask(fields: JsonObject): TaskItem = api.createTask(contract(fields, TaskBody.serializer())).kept()
suspend fun CurodavClient.changeTask(uid: String, fields: JsonObject): TaskItem = api.changeTask(uid, contract(fields, TaskBody.serializer())).kept()
suspend fun CurodavClient.deleteTask(uid: String) { api.deleteTask(uid) }
suspend fun CurodavClient.task(uid: String): TaskItem = api.getTask(uid).kept()

suspend fun CurodavClient.event(uid: String): EventItem = api.getEvent(uid).kept()
suspend fun CurodavClient.createEvent(fields: JsonObject): EventItem = api.createEvent(contract(fields, EventBody.serializer())).kept()
suspend fun CurodavClient.changeEvent(uid: String, fields: JsonObject): EventItem = api.changeEvent(uid, contract(fields, EventBody.serializer())).kept()
suspend fun CurodavClient.deleteEvent(uid: String) { api.deleteEvent(uid) }

suspend fun CurodavClient.habits(): List<Habit> = api.listHabits().items.map { it.kept() }
suspend fun CurodavClient.habit(uid: String): Habit = api.getHabit(uid).kept()

/** Fields as the server names them: title, repeat, reminder_time, tags, color, archived. Needs a server from 5.5.0 on. */
suspend fun CurodavClient.createHabit(fields: JsonObject): Habit = api.habitCreate(contract(fields, HabitBody.serializer())).kept()

/** The changed habit, or null when the change archived it: the server then answers with its uid only. */
suspend fun CurodavClient.changeHabit(uid: String, fields: JsonObject): Habit? {
    val answer = api.habitChange(uid, contract(fields, HabitBody.serializer()))
    return if (fields["archived"] == JsonPrimitive(true)) null else answer.kept()
}

/** Pauses a habit through `end` (a date, included), from `start` or today. */
suspend fun CurodavClient.pauseHabit(uid: String, fields: JsonObject): Habit = api.habitPause(uid, contract(fields, HabitPauseBody.serializer())).kept()
suspend fun CurodavClient.resumeHabit(uid: String): Habit = api.habitResume(uid).kept()

/** Writes one day of a habit; a null value or note stays as it is. */
suspend fun CurodavClient.setHabitDay(uid: String, date: String, value: Double?, note: String? = null): Habit =
    api.setHabitDay(uid, date, HabitDayBody(value, note)).kept()

suspend fun CurodavClient.reminderSettings(): ReminderSettings = api.reminderSettings().kept()

/** Tells the server this phone now makes these reminders itself, so the phone's browser does not get them too. */
suspend fun CurodavClient.checkInReminders(types: List<String>): ReminderSettings = api.phoneCheckin(ReminderTypesBody(types)).kept()

suspend fun CurodavClient.timeBlocks(): List<TimeBlock> = api.timeBlocks().items.map { reshape(it, org.curodav.sdk.api.TimeBlock.serializer(), TimeBlock.serializer()) }
