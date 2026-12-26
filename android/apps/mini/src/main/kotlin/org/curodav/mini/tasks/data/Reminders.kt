package org.curodav.mini.tasks.data

import org.curodav.sdk.ReminderSettings
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import org.curodav.design.tr
import org.curodav.design.trn
import org.curodav.mini.R

/** What a reminder is about; each kind is its own notification channel on the phone. */
enum class ReminderKind { Event, Task, Digest, Habit, Overdue, Block }

/** One reminder to show at `at`. The key is stable, so planning again never shows the same one twice. */
data class Planned(val key: String, val at: LocalDateTime, val kind: ReminderKind, val title: String, val body: String, val uid: String = "",
                   val lines: List<String> = emptyList(), val place: String = "")

/**
 * The phone's own reminders, worked out from the data it keeps offline and the web's reminder settings: events at
 * their reminder offsets (or `lead` minutes before), timed tasks when due, a morning digest, habits at their own
 * time, one evening line about overdue tasks, and the start of sleep and leisure time. Nothing falls in the quiet hours.
 */
object Reminders {
    const val OVERDUE_HOUR = 19

    /**
     * [itemReminders]: the server keeps each item's own reminders (it lists calendar.repeats), and an item with none rings
     * never (István, 2026-12-22). With an older server an event with none rings [lead] minutes before and a task when due.
     */
    fun plan(data: Data, settings: ReminderSettings, now: LocalDateTime, lead: Int = 10, hours: Long = 48, itemReminders: Boolean = false): List<Planned> {
        val until = now.plusHours(hours)
        val on = settings.types.toSet()
        val out = mutableListOf<Planned>()
        val today = now.toLocalDate()
        val openTasks = data.tasks.filter { !it.finished }
        if ("events" in on) data.events.filter { !it.all_day }.forEach { e ->
            val day = Dates.date(e.start_at) ?: return@forEach
            val time = Dates.time(e.start_at) ?: return@forEach
            val start = day.atTime(time)
            val end = Dates.time(e.end_at)
            (e.reminders.filter { it in 0..7 * 24 * 60 }.ifEmpty { if (itemReminders) emptyList() else listOf(lead) }).forEach { minutes ->
                val at = start.minusMinutes(minutes.toLong())
                val body = buildString {
                    append(if (minutes == 0) tr(R.string.now_2) else if (minutes < 60) tr(R.string.in_min_at, minutes, Dates.clock(time)) else tr(R.string.at_2, Dates.clock(time), Dates.day(day, at.toLocalDate())))
                    if (end != null && minutes == 0) append(tr(R.string.until_2, Dates.clock(end)))
                    if (e.location.isNotBlank()) append(" · ${e.location}")
                }
                out += Planned("event:${e.uid}:$start:$minutes", at, ReminderKind.Event, e.title.ifBlank { tr(R.string.event) }, body, e.uid, place = e.location)
            }
        }
        if ("tasks" in on) openTasks.forEach { t ->
            val day = Dates.date(t.due_at) ?: return@forEach
            val time = Dates.time(t.due_at) ?: return@forEach
            // At the due time, or at the task's own reminders before it (set on the web or in Mini).
            (t.reminders.filter { it in 0..7 * 24 * 60 }.ifEmpty { if (itemReminders) emptyList() else listOf(0) }).forEach { minutes ->
                out += Planned("task:${t.uid}:${t.due_at}" + (if (minutes == 0) "" else ":$minutes"), day.atTime(time).minusMinutes(minutes.toLong()), ReminderKind.Task,
                    t.title.ifBlank { tr(R.string.task) }, tr(R.string.due_at, Dates.clock(time)), t.uid)
            }
        }
        if ("tasks" in on || "habits" in on) {
            val digest = Dates.time("2000-01-01T" + settings.digest_time.take(5)) ?: LocalTime.of(8, 0)
            listOf(today, today.plusDays(1)).forEach { day ->
                val events = Agenda.eventsOn(data.events, day)
                val tasks = if ("tasks" in on) Agenda.tasksOn(openTasks, day) else emptyList()
                val habits = if ("habits" in on && day == today) data.habits.filter { it.due_today && !it.done_today && !it.paused_today && !it.is_avoid } else emptyList()
                val parts = listOfNotNull(events.size.takeIf { it > 0 }?.let { trn(R.plurals.n_events, it) }, tasks.size.takeIf { it > 0 }?.let { trn(R.plurals.n_tasks, it) },
                    habits.size.takeIf { it > 0 }?.let { trn(R.plurals.n_habits, it) })
                if (parts.isNotEmpty()) out += Planned("digest:$day", day.atTime(digest), ReminderKind.Digest, tr(R.string.today_2) + parts.joinToString(", "), tr(R.string.tap_to_open_the_agenda),
                    lines = events.map { e -> (Dates.time(e.start_at)?.let { Dates.clock(it) + "  " } ?: "") + e.title } + tasks.map { "☐  " + it.title } + habits.map { "↻  " + it.title })
            }
        }
        if ("habits" in on) data.habits.filter { it.due_today && !it.done_today && !it.paused_today && !it.is_avoid }.forEach { h ->
            val time = Dates.time("2000-01-01T" + (h.reminder_time ?: return@forEach).take(5)) ?: return@forEach
            val day = Dates.date(h.today) ?: today
            out += Planned("habit:${h.uid}:$day", day.atTime(time), ReminderKind.Habit, h.title.ifBlank { tr(R.string.habit_2) },
                if (h.is_quantity) tr(R.string.today_of, fmt(h.today_value), fmt(h.target), h.unit).trim() else tr(R.string.not_done_yet_today), h.uid)
        }
        if ("tasks" in on) {
            val late = Agenda.overdue(openTasks, today)
            if (late.isNotEmpty()) out += Planned("overdue:$today", today.atTime(OVERDUE_HOUR, 0), ReminderKind.Overdue,
                trn(R.plurals.n_overdue_tasks, late.size), late.take(3).joinToString(", ") { it.title }, lines = late.map { it.title })
        }
        if ("blocks" in on) listOf(today, today.plusDays(1)).forEach { day ->
            val weekday = day.dayOfWeek.getDisplayName(java.time.format.TextStyle.FULL, java.util.Locale.ENGLISH)
            data.blocks.filter { weekday in it.days && it.start_time.isNotBlank() && it.start_time != "00:00" }.forEach { b ->
                val start = Dates.time("2000-01-01T" + b.start_time.take(5)) ?: return@forEach
                val sleep = b.kind == "sleep"
                out += Planned("block:${b.uid}:$day", day.atTime(start), ReminderKind.Block, b.label.trim().ifBlank { if (sleep) tr(R.string.wind_down_time) else tr(R.string.leisure_time) },
                    (if (sleep) tr(R.string.sleep_time_starts_now_rest_well) else tr(R.string.your_leisure_time_starts_now_enjoy_it)) +
                        (Dates.time("2000-01-01T" + b.end_time.take(5))?.let { tr(R.string.until_3, Dates.clock(it)) } ?: ""), b.uid)
            }
        }
        return out.filter { it.at > now && it.at <= until && !quiet(it.at.toLocalTime(), settings) }.sortedBy { it.at }
    }

    fun quiet(time: LocalTime, settings: ReminderSettings): Boolean {
        val start = Dates.time("2000-01-01T" + settings.quiet_start.take(5)) ?: return false
        val end = Dates.time("2000-01-01T" + settings.quiet_end.take(5)) ?: return false
        if (start == end) return false
        return if (start < end) time >= start && time < end else time >= start || time < end
    }

    private fun fmt(v: Double) = if (v % 1.0 == 0.0) v.toLong().toString() else "%.1f".format(v)

    /** The types this app makes, as told to the server so phone browsers stop getting them. */
    fun handled(settings: ReminderSettings) = settings.types.filter { it in setOf("events", "tasks", "habits", "blocks") }
}
