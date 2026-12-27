/** The pure rules of making and changing a habit: how often it is due, and what a change looks like before the server has it. */
package org.curodav.mini.tasks.data

import java.time.DayOfWeek
import java.time.LocalDate
import java.time.format.TextStyle
import java.time.temporal.TemporalAdjusters
import java.util.Locale
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import org.curodav.design.CurodavWords
import org.curodav.design.tr
import org.curodav.mini.R
import org.curodav.sdk.Habit
import org.curodav.sdk.HabitWeekDay

/** How often a habit is due. The server speaks of it as `{"every": …}` when writing and as words ("Mon, Fri", "3x a week") when reading. */
sealed interface Repeat {
    data object Daily : Repeat
    data class Days(val days: Set<DayOfWeek>) : Repeat
    data class Week(val times: Int) : Repeat
    /** A rule the phone cannot set (monthly, every two days): shown in words and left alone. */
    data class Other(val label: String) : Repeat
}

object HabitRules {
    const val MAX_TIMES = 7

    private fun short(day: DayOfWeek) = day.getDisplayName(TextStyle.SHORT, Locale.ENGLISH)
    private fun code(day: DayOfWeek) = day.name.take(2)

    /** The rule behind the server's words. */
    fun parse(label: String?): Repeat {
        val text = label.orEmpty().trim()
        if (text == "Daily") return Repeat.Daily
        if (text == "Weekly") return Repeat.Week(1)
        Regex("""(\d+)x a week""").matchEntire(text)?.let { return Repeat.Week(it.groupValues[1].toInt()) }
        val days = text.split(",").map { part -> DayOfWeek.entries.firstOrNull { short(it) == part.trim() } }
        return if (days.any { it == null }) Repeat.Other(text) else Repeat.Days(days.filterNotNull().toSet())
    }

    /** The same words the server uses, so a change made offline reads as it will after sending. */
    fun label(repeat: Repeat): String = when (repeat) {
        Repeat.Daily -> "Daily"
        is Repeat.Days -> if (repeat.days.size == 7) "Daily" else repeat.days.sorted().joinToString(", ", transform = ::short)
        is Repeat.Week -> if (repeat.times == 1) "Weekly" else "${repeat.times}x a week"
        is Repeat.Other -> repeat.label
    }

    /** The server's words for a rule, in the apps' language. */
    fun words(label: String?): String = when (val repeat = parse(label)) {
        Repeat.Daily -> tr(R.string.rule_daily)
        is Repeat.Days -> repeat.days.sorted().joinToString(", ") { CurodavWords.day(it, TextStyle.SHORT) }
        is Repeat.Week -> if (repeat.times == 1) tr(R.string.rule_weekly) else tr(R.string.rule_times_a_week, repeat.times)
        is Repeat.Other -> repeat.label
    }

    /** What the server takes, or null when there is nothing to send: a rule left alone, or no day chosen yet. */
    fun json(repeat: Repeat): JsonObject? = when (repeat) {
        Repeat.Daily -> every("day")
        is Repeat.Days -> when (repeat.days.size) {
            0 -> null
            7 -> every("day")
            else -> JsonObject(every("days") + ("days" to JsonArray(repeat.days.sorted().map { JsonPrimitive(code(it)) })))
        }
        is Repeat.Week -> JsonObject(every("week") + ("times" to JsonPrimitive(repeat.times.coerceIn(1, MAX_TIMES))))
        is Repeat.Other -> null
    }

    private fun every(what: String) = JsonObject(mapOf("every" to JsonPrimitive(what)))

    private fun read(json: JsonObject): Repeat = when (json["every"].text()) {
        "days" -> Repeat.Days((json["days"] as? JsonArray).orEmpty().mapNotNull { d -> DayOfWeek.entries.firstOrNull { code(it) == d.text() } }.toSet())
        "week" -> Repeat.Week((json["times"] as? JsonPrimitive)?.intOrNull ?: 1)
        else -> Repeat.Daily
    }

    private fun JsonElement?.text() = (this as? JsonPrimitive)?.contentOrNull

    /** A habit with the server's field names applied to it. Streaks and strength stay the server's to work out. */
    fun apply(habit: Habit, fields: JsonObject): Habit {
        val repeat = (fields["repeat"] as? JsonObject)?.let(::read)
        return habit.copy(
            title = fields["title"].text() ?: habit.title,
            tags = (fields["tags"] as? JsonArray)?.mapNotNull { it.text() } ?: habit.tags,
            reminder_time = if ("reminder_time" in fields) fields["reminder_time"].text()?.ifEmpty { null } else habit.reminder_time,
            color = if ("color" in fields) fields["color"].text()?.ifEmpty { null } else habit.color,
            recurrence_label = repeat?.let(::label) ?: habit.recurrence_label,
            is_period = if (repeat != null) repeat is Repeat.Week else habit.is_period,
            period_target = if (repeat != null) (repeat as? Repeat.Week)?.times ?: 1 else habit.period_target,
            streak_unit = if (repeat != null) (if (repeat is Repeat.Week) "week" else "day") else habit.streak_unit,
        )
    }

    /** A habit only the phone knows yet, so it can be ticked before it is sent. */
    fun fresh(uid: String, fields: JsonObject, today: LocalDate): Habit {
        val habit = apply(Habit(uid, today = today.toString(), due_today = true), fields)
        val days = (parse(habit.recurrence_label) as? Repeat.Days)?.days
        val monday = today.with(TemporalAdjusters.previousOrSame(DayOfWeek.MONDAY))
        return habit.copy(due_today = days == null || today.dayOfWeek in days, week = (0L..6L).map { monday.plusDays(it) }.map {
            HabitWeekDay(it.toString(), off_day = days != null && it.dayOfWeek !in days, future = it > today)
        })
    }
}
