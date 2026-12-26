package org.curodav.mini.tasks.data

import java.io.File
import java.time.LocalDate
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.booleanOrNull
import org.curodav.design.tr
import org.curodav.mini.R
import org.curodav.sdk.ApiException
import org.curodav.sdk.EventItem
import org.curodav.sdk.Habit
import org.curodav.sdk.HabitDay
import org.curodav.sdk.TaskItem
import org.curodav.sdk.currentEvent
import org.curodav.sdk.currentTask

/**
 * A change to a task or a habit day that has not reached the server. `base` is the task's `updated_at` when it was
 * changed here; `problem` says why the server did not take it, and such an op waits for the user. `why` is CLASH when it
 * was changed in two places (`web` is then the server's event) and GONE when there is nothing left to send it to.
 */
@Serializable
data class Op(
    val id: String, val kind: String, val uid: String, val title: String = "", val fields: JsonObject = JsonObject(emptyMap()),
    val base: String? = null, val date: String = "", val value: Double? = null, val note: String? = null,
    val problem: String = "", val force: Boolean = false, val why: String = "", val web: EventItem? = null,
) {
    companion object { const val NEW = "new"; const val CHANGE = "change"; const val DAY = "day"; const val LOCAL = "local-"
        const val CLASH = "clash"; const val GONE = "gone"
        const val EVENT_NEW = "event-new"; const val EVENT_CHANGE = "event-change"; const val EVENT_DELETE = "event-delete"
        const val HABIT_NEW = "habit-new"; const val HABIT_CHANGE = "habit-change"; const val HABIT_PAUSE = "habit-pause"; const val HABIT_RESUME = "habit-resume"
        fun isEvent(kind: String) = kind.startsWith("event-")
        /** Kinds that make something, so later changes of it wait for the server's name. */
        fun makes(kind: String) = kind == NEW || kind == EVENT_NEW || kind == HABIT_NEW }
}

/** The pure rules of the queue: how changes join, and how they show over what was read from the server. */
object Queue {
    /** Adds a change, joining it with a waiting one of the same thing unless that one is being sent right now. */
    fun add(ops: List<Op>, op: Op, sending: String? = null): List<Op> {
        if (op.kind == Op.EVENT_DELETE) {
            // What waited for an event goes with it; an event only the phone knows is simply forgotten.
            val rest = ops.filter { it.uid != op.uid || it.id == sending }
            return if (op.uid.startsWith(Op.LOCAL)) rest else rest + op
        }
        // A pause waiting to be sent gives way to a newer pause or to Resume, which end up last.
        if (op.kind == Op.HABIT_PAUSE || op.kind == Op.HABIT_RESUME)
            return ops.filter { it.uid != op.uid || it.kind != Op.HABIT_PAUSE || it.id == sending || it.problem.isNotEmpty() } + op
        val same = ops.indexOfLast { it.id != sending && it.problem.isEmpty() && it.uid == op.uid && if (op.kind == Op.DAY) it.kind == Op.DAY && it.date == op.date
            else it.kind != Op.DAY && it.kind != Op.HABIT_PAUSE && it.kind != Op.HABIT_RESUME }
        if (same < 0 || Op.makes(op.kind)) return ops + op
        val old = ops[same]
        val joined = if (op.kind == Op.DAY) old.copy(value = op.value ?: old.value, note = op.note ?: old.note)
        else old.copy(fields = JsonObject(old.fields + op.fields), title = op.title.ifEmpty { old.title })
        return ops.toMutableList().also { it[same] = joined }
    }

    private fun JsonElement?.text() = (this as? JsonPrimitive)?.contentOrNull

    private fun minutes(fields: JsonObject) = (fields["reminders"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull?.toIntOrNull() }

    /** A task with the server's field names applied to it. */
    fun apply(task: TaskItem, fields: JsonObject): TaskItem {
        fun value(name: String, old: String?) = if (name in fields) fields[name].text()?.ifEmpty { null } else old
        return task.copy(
            title = fields["title"].text() ?: task.title, description = fields["description"].text() ?: task.description,
            status = fields["status"].text() ?: task.status, due_at = value("due_at", task.due_at), start_at = value("start_at", task.start_at),
            tags = (fields["tags"] as? JsonArray)?.mapNotNull { it.text() } ?: task.tags,
            recurrence = value("recurrence", task.recurrence), recurring = if ("recurrence" in fields) !fields["recurrence"].text().isNullOrEmpty() else task.recurring,
            reminders = minutes(fields) ?: task.reminders,
        )
    }

    /** An event with the server's field names applied to it. */
    fun apply(event: EventItem, fields: JsonObject): EventItem {
        fun value(name: String, old: String?) = if (name in fields) fields[name].text()?.ifEmpty { null } else old
        return event.copy(
            title = fields["title"].text() ?: event.title, description = fields["description"].text() ?: event.description,
            start_at = value("start_at", event.start_at), end_at = value("end_at", event.end_at),
            all_day = (fields["all_day"] as? JsonPrimitive)?.booleanOrNull ?: event.all_day, location = fields["location"].text() ?: event.location,
            tags = (fields["tags"] as? JsonArray)?.mapNotNull { it.text() } ?: event.tags,
            recurrence = value("recurrence", event.recurrence), reminders = minutes(fields) ?: event.reminders,
        )
    }

    fun events(server: List<EventItem>, ops: List<Op>): List<EventItem> {
        val all = LinkedHashMap<String, EventItem>()
        server.forEach { all[it.uid] = it }
        ops.filter { it.problem.isEmpty() }.forEach { op ->
            when (op.kind) {
                Op.EVENT_NEW -> all[op.uid] = apply(EventItem(op.uid), op.fields)
                Op.EVENT_CHANGE -> all[op.uid]?.let { all[op.uid] = apply(it, op.fields) }
                Op.EVENT_DELETE -> all.remove(op.uid)
            }
        }
        return all.values.toList()
    }

    fun apply(habit: Habit, op: Op): Habit {
        val old = habit.days.firstOrNull { it.date == op.date }
        val value = op.value ?: old?.value ?: if (op.date == habit.today) habit.today_value else 0.0
        val done = if (habit.is_quantity) value >= habit.target else value > 0
        var next = habit
        if (op.date == habit.today && op.value != null) next = next.copy(today_value = value, done_today = done && !habit.is_avoid, partial_today = habit.is_quantity && value > 0 && !done,
            relapsed_today = habit.is_avoid && value > 0)
        if (op.value != null) next = next.copy(week = next.week.map { if (it.date == op.date) it.copy(value = value, done = done, partial = habit.is_quantity && value > 0 && !done) else it })
        // "2 of 3 this week" counts along until the server answers.
        val was = habit.week.firstOrNull { it.date == op.date }
        if (op.value != null && was != null && habit.is_period && habit.streak_unit == "week" && was.done != done) next = next.copy(period_done = (habit.period_done + if (done) 1 else -1).coerceAtLeast(0))
        // A habit only the phone knows has no days but these.
        if (habit.days.isNotEmpty() || habit.uid.startsWith(Op.LOCAL)) next = next.copy(days = habit.days.filter { it.date != op.date } + HabitDay(op.date, value, op.note ?: old?.note.orEmpty()))
        return next
    }

    fun tasks(server: List<TaskItem>, ops: List<Op>): List<TaskItem> {
        val all = LinkedHashMap<String, TaskItem>()
        server.forEach { all[it.uid] = it }
        ops.filter { it.problem.isEmpty() }.forEach { op ->
            when (op.kind) {
                Op.NEW -> all[op.uid] = apply(TaskItem(op.uid), op.fields)
                Op.CHANGE -> all[op.uid]?.let { all[op.uid] = apply(it, op.fields) }
            }
        }
        return all.values.toList()
    }

    private fun change(habit: Habit, op: Op): Habit = when (op.kind) {
        Op.DAY -> apply(habit, op)
        Op.HABIT_CHANGE -> HabitRules.apply(habit, op.fields)
        Op.HABIT_PAUSE -> habit.copy(paused_today = true, paused_until = op.fields["end"].text())
        Op.HABIT_RESUME -> habit.copy(paused_today = false, paused_until = null)
        else -> habit
    }

    fun habit(server: Habit, ops: List<Op>): Habit = ops.filter { it.uid == server.uid && it.problem.isEmpty() }.fold(server, ::change)

    private fun archived(op: Op) = op.kind == Op.HABIT_CHANGE && (op.fields["archived"] as? JsonPrimitive)?.booleanOrNull == true

    /** The habits with what waits shown over them: a new one at the end, an archived one gone. */
    fun habits(server: List<Habit>, ops: List<Op>, today: LocalDate = LocalDate.now()): List<Habit> {
        val waiting = ops.filter { it.problem.isEmpty() }
        val made = waiting.filter { it.kind == Op.HABIT_NEW }.map { HabitRules.fresh(it.uid, it.fields, today) }
        val gone = waiting.filter(::archived).map { it.uid }.toSet()
        return (server + made).filter { it.uid !in gone }.map { habit(it, waiting) }
    }

    fun overlay(data: Data, ops: List<Op>): Data =
        if (ops.isEmpty()) data else data.copy(tasks = tasks(data.tasks, ops), events = events(data.events, ops), habits = habits(data.habits, ops))

    /** Whether the server already holds what a change asks for, as after a reply that never arrived. */
    fun holds(task: TaskItem, fields: JsonObject) = apply(task, fields) == task
    fun holds(event: EventItem, fields: JsonObject) = apply(event, fields) == event

    /** The events with a change still on its way, which the lists mark. */
    fun waitingEvents(ops: List<Op>): Set<String> = ops.filter { it.problem.isEmpty() && Op.isEvent(it.kind) }.mapTo(HashSet()) { it.uid }

    /** The two versions of an event changed in two places, in words: the phone's, then the web's. */
    fun sides(op: Op): Pair<String, String>? {
        val web = op.web ?: return null
        val phone = apply(web, op.fields)
        return (if (op.kind == Op.EVENT_DELETE) tr(R.string.deleted) else describe(phone, web)) to describe(web, phone)
    }

    /** Title, time and place always; the notes and the tags only where the two differ. */
    private fun describe(event: EventItem, other: EventItem): String = listOf(
        event.title,
        if (event.all_day) Dates.date(event.start_at)?.let { Dates.day(it) }.orEmpty() else listOf(Dates.moment(event.start_at), Dates.moment(event.end_at)).filter { it.isNotEmpty() }.joinToString(" – "),
        event.location,
        event.description.takeIf { it != other.description }.orEmpty().lineSequence().joinToString(" ").take(120),
        event.tags.takeIf { it != other.tags }.orEmpty().joinToString(" ") { "#$it" },
    ).filter { it.isNotBlank() }.joinToString(" · ")
}

/** What the queue needs of the server. */
interface TaskServer {
    /** Whether the server itself refuses a change made from an older copy; then `seen` is sent with it instead of reading first. */
    suspend fun refusesOlder(): Boolean
    suspend fun task(uid: String): TaskItem
    suspend fun create(fields: JsonObject): TaskItem
    suspend fun change(uid: String, fields: JsonObject, seen: String? = null): TaskItem
    suspend fun day(uid: String, date: String, value: Double?, note: String?): Habit
    suspend fun event(uid: String): EventItem
    suspend fun createEvent(fields: JsonObject): EventItem
    suspend fun changeEvent(uid: String, fields: JsonObject, seen: String? = null): EventItem
    suspend fun deleteEvent(uid: String, seen: String? = null)
    suspend fun createHabit(fields: JsonObject): Habit
    /** Null once the habit is archived. */
    suspend fun changeHabit(uid: String, fields: JsonObject): Habit?
    suspend fun pauseHabit(uid: String, fields: JsonObject): Habit
    suspend fun resumeHabit(uid: String): Habit
}

/** The queue on the phone, shared by the screens, the widgets, the reminder buttons and the background send. */
class Outbox(private val file: File) {
    private val json = Json { ignoreUnknownKeys = true }
    private val serializer = ListSerializer(Op.serializer())
    private val state = MutableStateFlow(runCatching { json.decodeFromString(serializer, file.readText()) }.getOrDefault(emptyList()))
    val ops = state.asStateFlow()
    private val sendingLock = Mutex()
    private var sending: String? = null
    /** A new task's name on the phone, and the one the server gave it. */
    private val names = mutableMapOf<String, String>()

    @Synchronized fun resolve(uid: String) = names[uid] ?: uid

    @Synchronized private fun change(edit: (List<Op>) -> List<Op>) {
        val next = edit(state.value)
        file.parentFile?.mkdirs()
        val part = File(file.path + ".part")
        part.writeText(json.encodeToString(serializer, next))
        part.renameTo(file)
        state.value = next
    }

    @Synchronized fun add(op: Op) = change { Queue.add(it, op.copy(uid = names[op.uid] ?: op.uid), sending) }
    @Synchronized fun discard(id: String) = change { list ->
        val gone = list.firstOrNull { it.id == id }
        // What was changed on something that is never made goes with it.
        list.filter { it.id != id && !(gone != null && Op.makes(gone.kind) && it.uid == gone.uid) }
    }
    @Synchronized fun drop(uid: String) = change { list -> list.filter { it.uid != uid && it.uid != names[uid] } }
    /** The phone's version after all: over the one the user was shown, so a still newer one asks again; over any when none was kept. */
    @Synchronized fun force(id: String) = change { list -> list.map { if (it.id == id) it.copy(problem = "", force = it.web?.updated_at == null, base = it.web?.updated_at ?: it.base, why = "", web = null) else it } }
    @Synchronized fun clear() { change { emptyList() }; names.clear() }
    fun waiting(uid: String) = ops.value.any { it.uid == resolve(uid) && it.problem.isEmpty() }

    @Synchronized private fun take(): Op? = state.value.firstOrNull { it.problem.isEmpty() }.also { sending = it?.id }

    @Synchronized private fun finished(op: Op, saved: TaskItem?) = finished(op, saved?.uid, saved?.updated_at)

    @Synchronized private fun finished(op: Op, uid: String?, base: String?) {
        sending = null
        if (uid != null && op.uid != uid) names[op.uid] = uid
        change { list ->
            list.filter { it.id != op.id }.map {
                // Later changes of the same thing now build on what the server answered.
                if (uid == null || it.uid != op.uid) it else if (it.kind == Op.CHANGE || it.kind == Op.EVENT_CHANGE || it.kind == Op.EVENT_DELETE) it.copy(uid = uid, base = base) else it.copy(uid = uid)
            }
        }
    }

    @Synchronized private fun refused(op: Op, problem: String, why: String = "", web: EventItem? = null) { sending = null; change { list -> list.map { if (it.id == op.id) it.copy(problem = problem, why = why, web = web) else it } } }

    /**
     * Sends what waits, oldest first. A task or an event changed on the server meanwhile keeps the server's version, and the
     * op waits for the user to choose: the server refuses such a change itself, and an older server is read first. Anything but a refusal (no network) ends the run and leaves the rest waiting.
     */
    suspend fun send(server: TaskServer, saved: (TaskItem) -> Unit = {}, habit: (Habit) -> Unit = {}, event: (EventItem) -> Unit = {}, gone: (String) -> Unit = {}) = sendingLock.withLock {
        while (true) {
            val op = take() ?: break
            try {
                when (op.kind) {
                    Op.NEW -> server.create(op.fields).let { saved(it); finished(op, it) }
                    Op.DAY -> server.day(op.uid, op.date, op.value, op.note).let { habit(it); finished(op, null) }
                    Op.EVENT_NEW -> server.createEvent(op.fields).let { event(it); finished(op, it.uid, it.updated_at) }
                    Op.EVENT_CHANGE, Op.EVENT_DELETE -> {
                        val change = op.kind == Op.EVENT_CHANGE
                        var now: EventItem? = null
                        if (!op.force && !op.base.isNullOrEmpty() && server.refusesOlder()) try {
                            if (change) server.changeEvent(op.uid, op.fields, op.base).let { event(it); finished(op, it.uid, it.updated_at) }
                            else { server.deleteEvent(op.uid, op.base); gone(op.uid); finished(op, null, null) }
                            continue
                        } catch (e: ApiException) { now = e.currentEvent() ?: throw e }
                        if (now == null) now = server.event(op.uid)
                        when {
                            change && Queue.holds(now, op.fields) -> { event(now); finished(op, now.uid, now.updated_at) }
                            !op.force && now.updated_at != op.base -> { event(now); refused(op, tr(R.string.changed_in_two_places), Op.CLASH, now) }
                            change -> server.changeEvent(op.uid, op.fields).let { event(it); finished(op, it.uid, it.updated_at) }
                            else -> { server.deleteEvent(op.uid); gone(op.uid); finished(op, null, null) }
                        }
                    }
                    // Habits: the phone's last change wins.
                    Op.HABIT_NEW -> server.createHabit(op.fields).let { habit(it); finished(op, it.uid, null) }
                    Op.HABIT_CHANGE -> { server.changeHabit(op.uid, op.fields)?.let(habit) ?: gone(op.uid); finished(op, null, null) }
                    Op.HABIT_PAUSE -> { habit(server.pauseHabit(op.uid, op.fields)); finished(op, null, null) }
                    Op.HABIT_RESUME -> { habit(server.resumeHabit(op.uid)); finished(op, null, null) }
                    else -> {
                        var now: TaskItem? = null
                        if (!op.force && !op.base.isNullOrEmpty() && server.refusesOlder()) try {
                            server.change(op.uid, op.fields, op.base).let { saved(it); finished(op, it) }
                            continue
                        } catch (e: ApiException) { now = e.currentTask() ?: throw e }
                        if (now == null) now = server.task(op.uid)
                        when {
                            Queue.holds(now, op.fields) -> { saved(now); finished(op, now) }
                            !op.force && now.updated_at != op.base -> { saved(now); refused(op, tr(R.string.changed_on_the_server_meanwhile_the_servers), Op.CLASH) }
                            else -> server.change(op.uid, op.fields).let { saved(it); finished(op, it) }
                        }
                    }
                }
            } catch (e: ApiException) {
                if (e.status == 401 || e.status >= 500) { synchronized(this) { sending = null }; throw e }
                if (e.status == 404 && op.kind == Op.EVENT_DELETE) { gone(op.uid); finished(op, null, null) }  // already gone
                else if (e.status == 404) refused(op, tr(R.string.no_longer_on_the_server), Op.GONE) else refused(op, tr(R.string.the_server_refused_the_change))
            } catch (e: Throwable) {
                synchronized(this) { sending = null }
                throw e
            }
        }
    }
}
