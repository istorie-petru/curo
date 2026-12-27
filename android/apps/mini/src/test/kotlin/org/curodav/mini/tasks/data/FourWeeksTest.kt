package org.curodav.mini.tasks.data

import java.time.LocalDate
import org.curodav.sdk.EventItem
import org.junit.Assert.assertEquals
import org.junit.Test

class FourWeeksTest {
    private val sunday = LocalDate.of(2026, 12, 27)

    @Test fun theWindowStartsOnTheWeekStartAndHoldsFourWeeks() {
        val days = FourWeeks.window(sunday, 1)
        assertEquals(LocalDate.of(2026, 12, 21), days.first())
        assertEquals(LocalDate.of(2027, 1, 17), days.last())
        assertEquals(LocalDate.of(2026, 12, 27), FourWeeks.window(sunday, 7).first())
    }

    @Test fun todayIsPickedWhenShownElseTheFirstDay() {
        val days = FourWeeks.window(sunday, 1)
        assertEquals(sunday, FourWeeks.opening(days, sunday))
        assertEquals(days.first(), FourWeeks.opening(days, sunday.plusMonths(2)))
    }

    @Test fun aLongAllDayEventBreaksAtTheRowEndAndAThirdOverlapWaits() {
        val days = FourWeeks.window(sunday, 1)
        fun e(uid: String, from: String, to: String) = EventItem(uid = uid, title = uid, start_at = from, end_at = to, all_day = true)
        val bars = FourWeeks.bars(listOf(e("trip", "2027-01-01", "2027-01-05"), e("a", "2027-01-01", "2027-01-01"), e("b", "2027-01-01", "2027-01-02")), days)
        val trip = bars.filter { it.uid == "trip" }
        assertEquals(listOf(1 to (4..6), 2 to (0..1)), trip.map { it.row to (it.from..it.to) })
        assertEquals(2, bars.count { it.row == 1 })  // two lanes a row: the third overlapping line is left out
    }

    @Test fun anEventTakesItsFirstTagsSpaceColour() {
        val spaces = listOf(listOf("Work", "Meetings") to "blue", listOf("Gym") to "red")
        assertEquals("blue", FourWeeks.colourOf(listOf("meetings"), spaces))
        assertEquals(null, FourWeeks.colourOf(listOf("Other"), spaces))
        assertEquals("teal", FourWeeks.colourOf(listOf("Gym"), spaces, mapOf("gym" to "teal")))  // a tag's own colour comes first
    }
}
