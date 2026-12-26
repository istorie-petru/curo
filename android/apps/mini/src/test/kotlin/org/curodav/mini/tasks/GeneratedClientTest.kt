package org.curodav.mini.tasks

import java.time.DayOfWeek
import java.time.LocalDate
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import org.curodav.mini.contacts.data.ContactQueue
import org.curodav.mini.phone.PhoneCalendar
import org.curodav.mini.tasks.data.HabitRules
import org.curodav.mini.tasks.data.ItemRepeat
import org.curodav.mini.tasks.data.ItemRules
import org.curodav.mini.tasks.data.Remind
import org.curodav.mini.tasks.data.Repeat
import org.curodav.sdk.ContactAddress
import org.curodav.sdk.ContactItem
import org.curodav.sdk.ContactPhone
import org.curodav.sdk.EventItem
import org.curodav.sdk.TaskItem
import org.curodav.sdk.api.ContactBody
import org.curodav.sdk.api.EventBody
import org.curodav.sdk.api.HabitBody
import org.curodav.sdk.api.HabitPauseBody
import org.curodav.sdk.api.TaskBody
import org.curodav.sdk.api.Task
import org.curodav.sdk.contract
import org.curodav.sdk.kept
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Test

/** Every change Mini builds finds its place in the generated bodies, cleared fields included, and answers become what Mini keeps. */
class GeneratedClientTest {
    private val json = Json { ignoreUnknownKeys = true; coerceInputValues = true }
    private fun <T> sent(fields: JsonObject, kind: kotlinx.serialization.KSerializer<T>) = json.parseToJsonElement(json.encodeToString(kind, contract(fields, kind))).jsonObject

    @Test fun `a task's fields go whole, a removed due date as cleared`() {
        val fields = JsonObject(taskFields(TaskItem("t", "Buy milk", "", "active", "2026-12-23", null, tags = listOf("Home"))))
        val body = sent(fields, TaskBody.serializer())
        assertEquals(fields.keys, body.keys)
        assertEquals("\"\"", body["due_at"].toString())
        assertEquals("\"\"", body["description"].toString())
        assertEquals(setOf("due_at"), sent(toTomorrow(TaskItem("t", due_at = "2026-12-23T10:00"), LocalDate.of(2026, 12, 23)), TaskBody.serializer()).keys)
    }

    @Test fun `an event's fields, its repeat and its reminders go whole`() {
        val fields = JsonObject(eventFields(EventItem("e", "Talk", start_at = "2026-12-24T10:00", end_at = "2026-12-24T11:00")) +
            ("recurrence" to JsonPrimitive(ItemRules.rule(ItemRepeat.Weekly(setOf(DayOfWeek.MONDAY)), LocalDate.of(2026, 12, 21))!!)) +
            ("reminders" to ItemRules.reminders(Remind.entries.first { it.minutes != null })))
        val body = sent(fields, EventBody.serializer())
        assertEquals(fields.keys, body.keys)
        assertEquals("\"\"", body["location"].toString())
        assertEquals(PhoneCalendar.fields("A", "", "", "2026-12-24", "2026-12-24", true).keys, sent(PhoneCalendar.fields("A", "", "", "2026-12-24", "2026-12-24", true), EventBody.serializer()).keys)
        assertEquals("[]", sent(JsonObject(mapOf("reminders" to ItemRules.reminders(Remind.None))), EventBody.serializer())["reminders"].toString())
    }

    @Test fun `a habit's repeat, a cleared reminder and a pause go as built`() {
        for (repeat in listOf(Repeat.Daily, Repeat.Days(setOf(DayOfWeek.MONDAY, DayOfWeek.FRIDAY)), Repeat.Week(3))) {
            val fields = JsonObject(mapOf("title" to JsonPrimitive("Read"), "repeat" to HabitRules.json(repeat)!!))
            assertEquals(fields, sent(fields, HabitBody.serializer()))
        }
        assertEquals("\"\"", sent(JsonObject(mapOf("reminder_time" to JsonPrimitive(""))), HabitBody.serializer())["reminder_time"].toString())
        assertEquals(setOf("start", "end"), sent(JsonObject(mapOf("start" to JsonPrimitive("2026-12-23"), "end" to JsonPrimitive("2026-12-30"))), HabitPauseBody.serializer()).keys)
    }

    @Test fun `a contact goes whole, emptied fields as cleared`() {
        val fields = ContactQueue.fields(ContactItem("c", "Ana Pop", phones = listOf(ContactPhone("Mobile", "0700")), addresses = listOf(ContactAddress(city = "Cluj"))))
        val body = sent(fields, ContactBody.serializer())
        assertEquals(fields, body)
        assertEquals("\"\"", body["notes"].toString())
    }

    @Test fun `a field the contract has no place for, or a null, is refused rather than dropped`() {
        assertThrows(IllegalArgumentException::class.java) { contract(JsonObject(mapOf("series" to JsonPrimitive("x"))), TaskBody.serializer()) }
        assertThrows(IllegalArgumentException::class.java) { contract(JsonObject(mapOf("due_at" to JsonNull)), TaskBody.serializer()) }
    }

    @Test fun `a task as the server answers becomes what Mini keeps`() {
        val task = json.decodeFromString(Task.serializer(), """{"uid":"t","title":"A","status":"active","due_at":null,"reminders":[15,60],"recurrence":"FREQ=DAILY","space":"Home"}""").kept()
        assertNull(task.due_at)
        assertEquals(listOf(15, 60), task.reminders)
        assertEquals("FREQ=DAILY", task.recurrence)
    }
}
