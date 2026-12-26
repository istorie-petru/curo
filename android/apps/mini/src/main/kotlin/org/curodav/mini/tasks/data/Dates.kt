package org.curodav.mini.tasks.data

import java.time.LocalDate
import java.time.LocalTime
import org.curodav.design.CurodavWords
import org.curodav.design.tr
import org.curodav.mini.R

/** The server's date and time text, read and written, and said the way people say it. */
object Dates {
    fun date(text: String?): LocalDate? = text?.takeIf { it.length >= 10 }?.let { runCatching { LocalDate.parse(it.substring(0, 10)) }.getOrNull() }

    fun time(text: String?): LocalTime? = text?.takeIf { it.length >= 16 }?.let { runCatching { LocalTime.parse(it.substring(11, 16)) }.getOrNull() }

    fun write(date: LocalDate, time: LocalTime?): String = if (time == null) date.toString() else "%sT%02d:%02d".format(date, time.hour, time.minute)

    fun clock(time: LocalTime): String = "%02d:%02d".format(time.hour, time.minute)

    fun day(date: LocalDate, today: LocalDate = LocalDate.now()): String = when (date) {
        today -> tr(R.string.today)
        today.plusDays(1) -> tr(R.string.tomorrow)
        today.minusDays(1) -> tr(R.string.yesterday)
        else -> CurodavWords.date(date, if (date.year == today.year) "EEE d MMM" else "EEE d MMM yyyy")
    }

    fun moment(text: String?, today: LocalDate = LocalDate.now()): String {
        val date = date(text) ?: return ""
        return day(date, today) + time(text)?.let { " " + clock(it) }.orEmpty()
    }
}
