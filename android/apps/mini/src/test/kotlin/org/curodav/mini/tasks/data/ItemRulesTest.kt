package org.curodav.mini.tasks.data

import java.time.DayOfWeek
import java.time.LocalDate
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import org.curodav.design.TestWords
import org.curodav.mini.R
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ItemRulesTest {
    init { TestWords.speak(R.string::class.java, R.plurals::class.java) }

    private val monday = LocalDate.parse("2026-12-21")

    @Test fun `plain rules are read and written back the same`() {
        listOf("FREQ=DAILY", "FREQ=WEEKLY;BYDAY=MO,WE", "FREQ=MONTHLY", "FREQ=YEARLY").forEach { rule ->
            assertEquals(rule, ItemRules.rule(ItemRules.parse(rule), monday))
        }
        assertEquals(ItemRepeat.Weekly(setOf(DayOfWeek.MONDAY, DayOfWeek.FRIDAY)), ItemRules.parse("RRULE:FREQ=WEEKLY;BYDAY=FR,MO"))
        assertEquals(ItemRepeat.None, ItemRules.parse(null))
        assertEquals(ItemRepeat.None, ItemRules.parse(""))
    }

    @Test fun `a rule the phone cannot set stays as the web made it`() {
        listOf("FREQ=WEEKLY;INTERVAL=2", "FREQ=DAILY;UNTIL=20270101", "FREQ=MONTHLY;BYDAY=1MO", "FREQ=DAILY;COUNT=5").forEach { rule ->
            val repeat = ItemRules.parse(rule)
            assertEquals(ItemRepeat.Other(rule), repeat)
            assertNull("nothing is sent for it", ItemRules.rule(repeat, monday))
        }
    }

    @Test fun `weekly with no day is the start's day, every day of the week is daily, none clears`() {
        assertEquals("FREQ=WEEKLY;BYDAY=MO", ItemRules.rule(ItemRepeat.Weekly(emptySet()), monday))
        assertEquals("FREQ=DAILY", ItemRules.rule(ItemRepeat.Weekly(DayOfWeek.entries.toSet()), monday))
        assertEquals("", ItemRules.rule(ItemRepeat.None, monday))
    }

    @Test fun `reminders map to minutes before, and a web value reads as the nearest choice`() {
        assertEquals(JsonArray(emptyList()), ItemRules.reminders(Remind.None))
        assertEquals(JsonArray(listOf(JsonPrimitive(0))), ItemRules.reminders(Remind.AtTime))
        assertEquals(JsonArray(listOf(JsonPrimitive(1440))), ItemRules.reminders(Remind.Day))
        assertEquals(Remind.None, ItemRules.remind(emptyList()))
        assertEquals(Remind.Hour, ItemRules.remind(listOf(60, 1440)))
        assertEquals(Remind.Ten, ItemRules.remind(listOf(15)))
        assertEquals(Remind.Day, ItemRules.remind(listOf(2000)))
    }
}
