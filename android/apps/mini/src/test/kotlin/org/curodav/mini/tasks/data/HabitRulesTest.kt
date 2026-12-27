package org.curodav.mini.tasks.data

import java.time.DayOfWeek.FRIDAY
import java.time.DayOfWeek.MONDAY
import java.time.DayOfWeek
import java.time.LocalDate
import org.curodav.design.TestWords
import org.curodav.mini.R
import org.curodav.sdk.Habit
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class HabitRulesTest {
    init { TestWords.speak(R.string::class.java, R.plurals::class.java) }

    @Test fun theServersWordsBecomeARuleAndBack() {
        // The words are habit_view.cadence_label's on the server.
        mapOf("Daily" to Repeat.Daily, "Weekly" to Repeat.Week(1), "3x a week" to Repeat.Week(3), "Mon, Fri" to Repeat.Days(setOf(MONDAY, FRIDAY)),
            "Every 2 days" to Repeat.Other("Every 2 days"), "Monthly" to Repeat.Other("Monthly"), "2x a month" to Repeat.Other("2x a month"),
            "3x every 2 weeks" to Repeat.Other("3x every 2 weeks"), "Avoid" to Repeat.Other("Avoid"), "" to Repeat.Other("")).forEach { (label, repeat) ->
            assertEquals(label, repeat, HabitRules.parse(label))
            assertEquals(label, HabitRules.label(repeat))
        }
    }

    @Test fun aRuleIsWrittenAsTheServerTakesIt() {
        assertEquals("""{"every":"day"}""", HabitRules.json(Repeat.Daily).toString())
        assertEquals("""{"every":"days","days":["MO","FR"]}""", HabitRules.json(Repeat.Days(setOf(FRIDAY, MONDAY))).toString())
        assertEquals("""{"every":"week","times":3}""", HabitRules.json(Repeat.Week(3)).toString())
        assertEquals("""{"every":"day"}""", HabitRules.json(Repeat.Days(DayOfWeek.entries.toSet())).toString())
        assertNull(HabitRules.json(Repeat.Days(emptySet())))
        assertNull(HabitRules.json(Repeat.Other("Monthly")))
    }

    @Test fun aNewHabitOnChosenDaysIsOnlyDueOnThem() {
        val fields = kotlinx.serialization.json.JsonObject(mapOf("repeat" to HabitRules.json(Repeat.Days(setOf(MONDAY)))!!))
        val monday = LocalDate.of(2026, 12, 21)
        assertTrue(HabitRules.fresh("x", fields, monday).due_today)
        assertFalse(HabitRules.fresh("x", fields, monday.plusDays(1)).due_today)
    }

    @Test fun todayLeavesOutPausedAndAvoidedHabits() {
        val habits = listOf(Habit("due", due_today = true), Habit("done", done_today = true), Habit("rest"), Habit("paused", due_today = true, paused_today = true), Habit("avoid", is_avoid = true, due_today = true))
        assertEquals(listOf("due", "done"), Agenda.habitsToday(habits).map { it.uid })
    }
}
