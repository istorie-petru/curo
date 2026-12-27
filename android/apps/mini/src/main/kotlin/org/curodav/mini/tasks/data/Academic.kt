package org.curodav.mini.tasks.data

import java.time.LocalDateTime
import org.curodav.design.tr
import org.curodav.mini.R
import org.curodav.sdk.EventItem
import org.curodav.sdk.TaskItem
import org.curodav.sdk.UniversityNext

/** One line of the Academic card. A tap opens the event or the task, when the phone holds it. */
data class AcademicLine(val title: String, val detail: String, val event: String = "", val task: String = "")

object Academic {
    /** The next class and the next thing due. A kept answer grows old without the server, so what is over or already done is left out. */
    fun lines(next: UniversityNext?, events: List<EventItem>, tasks: List<TaskItem>, now: LocalDateTime = LocalDateTime.now()): List<AcademicLine> {
        if (next?.semester == null) return emptyList()
        val today = now.toLocalDate()
        val lesson = next.next_class?.takeIf { c -> val end = c.end.ifEmpty { c.start }; Dates.date(end)?.atTime(Dates.time(end) ?: java.time.LocalTime.MAX)?.isAfter(now) == true }
        val due = next.next_due?.takeIf { d -> Dates.date(d.date)?.let { it >= today } == true && tasks.none { it.uid == d.task_uid && it.finished } }
        return listOfNotNull(
            lesson?.let { c ->
                line(c.title, c.discipline, c.kind, Dates.day(Dates.date(c.start) ?: today, today), Dates.time(c.start)?.let(Dates::clock).orEmpty(), Dates.time(c.end)?.let(Dates::clock).orEmpty(), c.room)
                    .copy(event = known(c.event_uid, events.map { it.uid }))
            },
            due?.let { d ->
                line(d.title, d.discipline, kind(d.kind), Dates.day(Dates.date(d.date)!!, today), d.start, d.end, d.room)
                    .copy(event = known(d.event_uid, events.map { it.uid }), task = known(d.task_uid, tasks.map { it.uid }))
            },
        )
    }

    private fun kind(id: String) = when (id) {
        "exam" -> tr(R.string.kind_exam); "deadline" -> tr(R.string.kind_deadline); "homework" -> tr(R.string.kind_homework)
        else -> id.replaceFirstChar { it.uppercase() }
    }

    private fun known(uid: String, held: List<String>) = uid.takeIf { it in held }.orEmpty()

    private fun line(title: String, discipline: String, kind: String, day: String, start: String, end: String, room: String): AcademicLine {
        val hours = if (start.isEmpty()) "" else if (end.isEmpty()) " $start" else tr(R.string.to_4, start, end)
        // "Biology Seminar" needs neither word again below it.
        val about = listOf(kind, discipline).filter { !title.contains(it, ignoreCase = true) }
        return AcademicLine(title.ifBlank { discipline }, (about + listOf(day + hours, room)).filter { it.isNotBlank() }.joinToString(" · "))
    }
}
