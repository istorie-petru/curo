package org.curodav.mini

import org.curodav.sdk.ContactEmail
import org.curodav.sdk.ContactItem
import org.curodav.sdk.EventItem
import org.curodav.sdk.TaskItem
import org.junit.Assert.assertEquals
import org.junit.Test

class EverywhereTest {
    private val today = "2026-12-22"

    @Test fun `a title that starts with the words comes first, then a word, then anything`() {
        val tasks = listOf(TaskItem("3", "Ask about orthodentistry"), TaskItem("1", "Dentist on Friday"), TaskItem("2", "Call the dentist"), TaskItem("4", "Pay", description = "dentist bill"))
        assertEquals(listOf("1", "2", "3", "4"), Everywhere.find("dentist", tasks, emptyList(), emptyList(), today).map { it.uid })
    }

    @Test fun `open tasks before done ones, coming events before past ones`() {
        val tasks = listOf(TaskItem("done", "Essay", status = "done"), TaskItem("open", "Essay"))
        val events = listOf(EventItem("past", "Exam", start_at = "2026-12-01T10:00"), EventItem("soon", "Exam", start_at = "2026-12-23T10:00"), EventItem("later", "Exam", start_at = "2027-01-10T10:00"))
        val hits = Everywhere.find("exam", emptyList(), events, emptyList(), today) + Everywhere.find("essay", tasks, emptyList(), emptyList(), today)
        assertEquals(listOf("soon", "later", "past", "open", "done"), hits.map { it.uid })
    }

    @Test fun `contacts are found by name, firm or email, archived ones never`() {
        val people = listOf(ContactItem("a", "Ana Pop", org = "Uni"), ContactItem("b", "Dan", emails = listOf(ContactEmail(value = "ana@x.ro"))), ContactItem("c", "Ana Old", archived = true))
        assertEquals(listOf("a", "b"), Everywhere.find("ana", emptyList(), emptyList(), people, today).map { it.uid })
        assertEquals(Hit.Kind.Contact, Everywhere.find("uni", emptyList(), emptyList(), people, today).single().kind)
    }

    @Test fun `one letter finds nothing and each kind is capped`() {
        assertEquals(0, Everywhere.find("a", listOf(TaskItem("1", "a")), emptyList(), emptyList(), today).size)
        assertEquals(Everywhere.EACH, Everywhere.find("task", (1..9).map { TaskItem("$it", "Task $it") }, emptyList(), emptyList(), today).size)
    }
}
