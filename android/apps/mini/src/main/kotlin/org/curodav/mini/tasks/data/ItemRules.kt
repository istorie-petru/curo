/** The pure rules of a task's or an event's repeat and reminder, as the server writes them: an RRULE and minutes before. */
package org.curodav.mini.tasks.data

import java.time.DayOfWeek
import java.time.LocalDate
import java.time.format.TextStyle
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonPrimitive
import org.curodav.design.CurodavWords
import org.curodav.design.tr
import org.curodav.mini.R

/** How often a task or an event comes back. */
sealed interface ItemRepeat {
    data object None : ItemRepeat
    data object Daily : ItemRepeat
    /** Every week on these days; none chosen yet means the start's own day. */
    data class Weekly(val days: Set<DayOfWeek>) : ItemRepeat
    data object Monthly : ItemRepeat
    data object Yearly : ItemRepeat
    /** A rule made on the web that the phone cannot set (every two weeks, an end date): shown in words and left alone. */
    data class Other(val rule: String) : ItemRepeat
}

/** When the phone reminds, in minutes before; null is no reminder. */
enum class Remind(val minutes: Int?) { None(null), AtTime(0), Ten(10), Hour(60), Day(24 * 60) }

object ItemRules {
    private fun code(day: DayOfWeek) = day.name.take(2)

    /** The repeat behind an RRULE; only the plain ones the phone offers are read, the rest stay [ItemRepeat.Other]. */
    fun parse(rule: String?): ItemRepeat {
        val text = rule.orEmpty().trim().removePrefix("RRULE:")
        if (text.isEmpty()) return ItemRepeat.None
        val parts = text.split(";").filter { it.isNotBlank() }.associate { it.substringBefore("=").uppercase() to it.substringAfter("=", "") }
        if (parts.keys.any { it !in setOf("FREQ", "BYDAY", "INTERVAL", "WKST") } || (parts["INTERVAL"] ?: "1") != "1") return ItemRepeat.Other(text)
        val byDay = parts["BYDAY"]?.split(",")?.map { c -> DayOfWeek.entries.firstOrNull { code(it) == c.trim().uppercase() } }
        if (byDay != null && (byDay.any { it == null } || parts["FREQ"] != "WEEKLY")) return ItemRepeat.Other(text)
        return when (parts["FREQ"]) {
            "DAILY" -> ItemRepeat.Daily
            "WEEKLY" -> ItemRepeat.Weekly(byDay.orEmpty().filterNotNull().toSet())
            "MONTHLY" -> ItemRepeat.Monthly
            "YEARLY" -> ItemRepeat.Yearly
            else -> ItemRepeat.Other(text)
        }
    }

    /** The RRULE to send: "" takes the repeat away, null leaves a web rule alone. Weekly with no day chosen is [start]'s day. */
    fun rule(repeat: ItemRepeat, start: LocalDate): String? = when (repeat) {
        ItemRepeat.None -> ""
        ItemRepeat.Daily -> "FREQ=DAILY"
        is ItemRepeat.Weekly -> {
            val days = repeat.days.ifEmpty { setOf(start.dayOfWeek) }
            if (days.size == 7) "FREQ=DAILY" else "FREQ=WEEKLY;BYDAY=" + days.sorted().joinToString(",", transform = ::code)
        }
        ItemRepeat.Monthly -> "FREQ=MONTHLY"
        ItemRepeat.Yearly -> "FREQ=YEARLY"
        is ItemRepeat.Other -> null
    }

    /** The repeat in the apps' language, for the row that shows it. */
    fun words(repeat: ItemRepeat, start: LocalDate): String = when (repeat) {
        ItemRepeat.None -> tr(R.string.does_not_repeat)
        ItemRepeat.Daily -> tr(R.string.every_day)
        is ItemRepeat.Weekly -> {
            val days = repeat.days.ifEmpty { setOf(start.dayOfWeek) }
            if (days.size == 7) tr(R.string.every_day) else tr(R.string.every_week_on, days.sorted().joinToString(", ") { CurodavWords.day(it, TextStyle.SHORT) })
        }
        ItemRepeat.Monthly -> tr(R.string.every_month_on, start.dayOfMonth)
        ItemRepeat.Yearly -> tr(R.string.every_year)
        is ItemRepeat.Other -> tr(R.string.set_on_the_web)
    }

    /** The one reminder the form shows: the first of several made on the web, or none. A time not offered reads as the nearest. */
    fun remind(minutes: List<Int>): Remind {
        val first = minutes.minOrNull() ?: return Remind.None
        return Remind.entries.filter { it.minutes != null }.minBy { kotlin.math.abs(it.minutes!! - first) }
    }

    /** What the server takes for [remind]: a list of minutes, empty for none. */
    fun reminders(remind: Remind): JsonElement = JsonArray(listOfNotNull(remind.minutes).map { JsonPrimitive(it) })

    fun words(remind: Remind): String = when (remind) {
        Remind.None -> tr(R.string.no_reminder)
        Remind.AtTime -> tr(R.string.at_the_time)
        Remind.Ten -> tr(R.string.ten_minutes_before)
        Remind.Hour -> tr(R.string.one_hour_before)
        Remind.Day -> tr(R.string.one_day_before)
    }
}
