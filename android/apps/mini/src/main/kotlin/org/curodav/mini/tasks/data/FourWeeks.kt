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

    /** A line under days `from`..`to` (0-6) of `row`, in lane 0 or 1 (the second sits lower). */
    data class Bar(val uid: String, val row: Int, val from: Int, val to: Int, val lane: Int)

    /** Lines for all-day events, broken at each row's end; at most two lanes a row, the longest first. */
    fun bars(events: List<EventItem>, days: List<LocalDate>): List<Bar> {
        val out = mutableListOf<Bar>()
        val whole = events.filter { it.all_day }
        for (row in 0 until days.size / 7) {
            val week = days.subList(row * 7, row * 7 + 7)
            val pieces = whole.mapNotNull { e ->
                val span = Agenda.span(e) ?: return@mapNotNull null
                val hit = week.indices.filter { week[it] in span }
                if (hit.isEmpty()) null else Triple(e.uid, hit.first(), hit.last())
            }.sortedWith(compareBy({ -(it.third - it.second) }, { it.second }))
            val lanes = mutableListOf<MutableList<IntRange>>()
            for ((uid, from, to) in pieces) {
                val lane = lanes.indexOfFirst { taken -> taken.none { it.first <= to && from <= it.last } }.takeIf { it >= 0 }
                    ?: if (lanes.size < 2) lanes.size.also { lanes.add(mutableListOf()) } else continue
                lanes[lane].add(from..to)
                out.add(Bar(uid, row, from, to, lane))
            }
        }
        return out
    }

    /** The colour name of an event: its first coloured tag's, else the space colour of a tag, as the web colours the calendar;
     *  null (grey) without one. */
    fun colourOf(tags: List<String>, spaces: List<Pair<List<String>, String?>>, tagColors: Map<String, String> = emptyMap()): String? =
        tags.firstNotNullOfOrNull { tag -> tagColors.entries.firstOrNull { it.key.equals(tag, ignoreCase = true) }?.value?.takeIf { it != "gray" } }
            ?: tags.firstNotNullOfOrNull { tag -> spaces.firstOrNull { (named, _) -> named.any { it.equals(tag, ignoreCase = true) } }?.second }
}
