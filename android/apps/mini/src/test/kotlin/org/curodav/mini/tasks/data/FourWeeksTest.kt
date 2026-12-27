package org.curodav.mini.tasks.data

import java.time.LocalDate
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

    @Test fun aDayShowsAtMostThreeMarksOneAColour() {
        assertEquals(listOf("blue", "red", "green") to false, FourWeeks.marks(listOf("blue", "blue", "red", "green", "grey"), 0))
        assertEquals(listOf("blue", "red") to true, FourWeeks.marks(listOf("blue", "red", "green"), 4))  // open tasks: one ring, whatever their number
        assertEquals(emptyList<String>() to true, FourWeeks.marks(emptyList<String>(), 1))
    }

    @Test fun anEventTakesItsFirstTagsSpaceColour() {
        val spaces = listOf(listOf("Work", "Meetings") to "blue", listOf("Gym") to "red")
        assertEquals("blue", FourWeeks.colourOf(listOf("meetings"), spaces))
        assertEquals(null, FourWeeks.colourOf(listOf("Other"), spaces))
        assertEquals("teal", FourWeeks.colourOf(listOf("Gym"), spaces, mapOf("gym" to "teal")))  // a tag's own colour comes first
    }
}
