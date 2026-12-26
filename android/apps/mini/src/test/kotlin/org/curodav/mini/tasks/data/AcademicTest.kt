package org.curodav.mini.tasks.data

import java.time.LocalDateTime
import kotlinx.serialization.json.Json
import org.curodav.design.TestWords
import org.curodav.mini.R
import org.curodav.sdk.EventItem
import org.curodav.sdk.NextClass
import org.curodav.sdk.NextDue
import org.curodav.sdk.TaskItem
import org.curodav.sdk.UniversityNext
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class AcademicTest {
    init { TestWords.speak(R.string::class.java, R.plurals::class.java) }

    private val now = LocalDateTime.parse("2026-12-21T09:00")
    private val lesson = NextClass("Ancient history", "Ancient history", "Lecture", "2026-12-21T10:00", "2026-12-21T12:00", "A2", "e1")
    private val essay = NextDue("Essay", "Biology", "homework", "2026-12-22", task_uid = "t1")
    private val next = UniversityNext("Autumn 2026", lesson, essay)

    @Test fun `it says the next class and what is due, and opens only what the phone holds`() {
        assertEquals(listOf(AcademicLine("Ancient history", "Lecture · Today 10:00 to 12:00 · A2", event = "e1"), AcademicLine("Essay", "Homework · Biology · Tomorrow", task = "t1")),
            Academic.lines(next, listOf(EventItem("e1")), listOf(TaskItem("t1")), now))
        assertEquals(listOf("", ""), Academic.lines(next, emptyList(), emptyList(), now).map { it.event + it.task })
    }

    @Test fun `a word the title has is not said again`() {
        val exam = NextDue("Written exam", "Biology", "exam", "2026-12-30", "09:00", "11:00", "Hall 1")
        assertEquals(listOf("Today 10:00 to 12:00 · A2", "Biology · Wed 30 Dec 09:00 to 11:00 · Hall 1"),
            Academic.lines(UniversityNext("Autumn 2026", lesson.copy(title = "Ancient history Lecture"), exam), emptyList(), emptyList(), now).map { it.detail })
    }

    @Test fun `a kept answer drops what is over or ticked, and no semester means no card`() {
        assertEquals(listOf("Ancient history"), Academic.lines(next, emptyList(), listOf(TaskItem("t1", status = "done")), now).map { it.title })
        assertEquals(listOf("Essay"), Academic.lines(next, emptyList(), emptyList(), now.plusHours(3)).map { it.title })
        assertEquals(emptyList<AcademicLine>(), Academic.lines(next, emptyList(), emptyList(), now.plusDays(2)))
        assertEquals(emptyList<AcademicLine>(), Academic.lines(next.copy(semester = null), emptyList(), emptyList(), now))
        assertEquals(emptyList<AcademicLine>(), Academic.lines(null, emptyList(), emptyList(), now))
    }

    @Test fun `a copy kept by an older Mini still reads`() = assertNull(Json.decodeFromString(Data.serializer(), "{}").university)
}
