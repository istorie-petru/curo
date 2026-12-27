package org.curodav.mini.tasks.data

import java.time.LocalDate
import org.curodav.sdk.EventItem

/**
 * The "4 weeks" view's rules (István picked design A, 2026-12-27; the web's 4 weeks on a phone): four rows of seven days from
 * the week start of the anchor's week, and the lines under the days for all-day events. No Android here, so it is tested.
 */
object FourWeeks {
    /** The 28 days shown; `first` is the week's first day, 1 for Monday and 7 for Sunday. */
    fun window(anchor: LocalDate, first: Int): List<LocalDate> {
        val start = anchor.minusDays(((anchor.dayOfWeek.value - first + 7) % 7).toLong())
        return (0 until 28).map { start.plusDays(it.toLong()) }
    }

    /** The day picked when the view opens: today when it is shown, else the first day. */
    fun opening(days: List<LocalDate>, today: LocalDate): LocalDate = if (today in days) today else days.first()

    /** A day's marks under its number, kept few so four weeks stay readable (István 2026-12-27): one dot a colour, at most three,
     *  and one ring when open tasks are due; no counts and no lines. The day's card lists everything. */
    fun <C> marks(colours: List<C>, openTasks: Int): Pair<List<C>, Boolean> {
        val ring = openTasks > 0
        return colours.distinct().take(if (ring) 2 else 3) to ring
    }

    /** The colour name of an event: its first coloured tag's, else the space colour of a tag, as the web colours the calendar;
     *  null (grey) without one. */
    fun colourOf(tags: List<String>, spaces: List<Pair<List<String>, String?>>, tagColors: Map<String, String> = emptyMap()): String? =
        tags.firstNotNullOfOrNull { tag -> tagColors.entries.firstOrNull { it.key.equals(tag, ignoreCase = true) }?.value?.takeIf { it != "gray" } }
            ?: tags.firstNotNullOfOrNull { tag -> spaces.firstOrNull { (named, _) -> named.any { it.equals(tag, ignoreCase = true) } }?.second }
}
