package org.curodav.mini.tasks.data

import java.io.File
import java.io.IOException
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.curodav.design.TestWords
import org.curodav.mini.R
import org.curodav.sdk.ApiException
import org.curodav.sdk.EventItem
import org.curodav.sdk.Habit
import org.curodav.sdk.TaskItem
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class OfflineTest {
    init { TestWords.speak(R.string::class.java, R.plurals::class.java) }

    private fun fields(vararg pairs: Pair<String, String>) = JsonObject(pairs.associate { it.first to JsonPrimitive(it.second) })

    private class Fake : TaskServer {
        val tasks = mutableMapOf<String, TaskItem>()
        val days = mutableListOf<Pair<String, Double?>>()
        var down = false
        var stamp = 0
        private fun up() { if (down) throw IOException("down") }
        override suspend fun task(uid: String): TaskItem { up(); reads++; return tasks[uid] ?: throw ApiException(404, "gone") }
        override suspend fun create(fields: JsonObject): TaskItem { up(); val t = Queue.apply(TaskItem("s${++stamp}", updated_at = "v$stamp"), fields); tasks[t.uid] = t; return t }
        /** A server of 5.9.0, which refuses a change made from an older copy. */
        var refuses = false
        var reads = 0
        private fun still(uid: String, now: String?, title: String?, seen: String?) {
            if (seen != null && now != null && now != seen) throw ApiException(409, """{"detail":{"error":"conflict","message":"changed","current":{"uid":"$uid","title":"$title","updated_at":"$now"}}}""")
        }
        override suspend fun refusesOlder() = refuses
        override suspend fun change(uid: String, fields: JsonObject, seen: String?): TaskItem { up(); tasks[uid].let { still(uid, it?.updated_at, it?.title, seen) }; val t = Queue.apply(tasks[uid] ?: throw ApiException(404, "gone"), fields).copy(updated_at = "v${++stamp}"); tasks[uid] = t; return t }
        override suspend fun day(uid: String, date: String, value: Double?, note: String?): Habit { up(); days += date to value; return Habit(uid) }
        val events = mutableMapOf<String, EventItem>()
        override suspend fun event(uid: String): EventItem { up(); reads++; return events[uid] ?: throw ApiException(404, "gone") }
        override suspend fun createEvent(fields: JsonObject): EventItem { up(); val e = Queue.apply(EventItem("e${++stamp}", updated_at = "v$stamp"), fields); events[e.uid] = e; return e }
        override suspend fun changeEvent(uid: String, fields: JsonObject, seen: String?): EventItem {
            up(); events[uid].let { still(uid, it?.updated_at, it?.title, seen) }; val old = events[uid] ?: throw ApiException(404, "gone"); val e = Queue.apply(old, fields).copy(updated_at = "v${++stamp}"); events[uid] = e; return e
        }
        val habits = mutableMapOf<String, Habit>()
        val calls = mutableListOf<String>()
        private fun habit(uid: String) = habits[uid] ?: throw ApiException(404, "gone")
        override suspend fun createHabit(fields: JsonObject): Habit { up(); calls += "new"; val h = HabitRules.apply(Habit("h${++stamp}"), fields); habits[h.uid] = h; return h }
        override suspend fun changeHabit(uid: String, fields: JsonObject): Habit? {
            up(); calls += "change $uid"
            if (fields["archived"] == JsonPrimitive(true)) { habits.remove(uid); return null }
            return HabitRules.apply(habit(uid), fields).also { habits[uid] = it }
        }
        override suspend fun pauseHabit(uid: String, fields: JsonObject): Habit { up(); calls += "pause $uid"; return habit(uid).copy(paused_today = true) }
        override suspend fun resumeHabit(uid: String): Habit { up(); calls += "resume $uid"; return habit(uid).copy(paused_today = false) }
        override suspend fun deleteEvent(uid: String, seen: String?) { up(); events[uid].let { still(uid, it?.updated_at, it?.title, seen) }; events.remove(uid) ?: throw ApiException(404, "gone") }
    }

    private fun box() = Outbox(File.createTempFile("pending", ".json").also { it.delete() })

    @Test fun waitingChangesShowAndJoin() {
        val box = box()
        val task = TaskItem("a", "Old", updated_at = "v0")
        box.add(Op("1", Op.CHANGE, "a", fields = fields("title" to "New"), base = "v0"))
        box.add(Op("2", Op.CHANGE, "a", fields = fields("status" to "done"), base = "v9"))
        assertEquals(1, box.ops.value.size)
        assertEquals("v0", box.ops.value.single().base)
        val shown = Queue.tasks(listOf(task), box.ops.value).single()
        assertEquals("New" to "done", shown.title to shown.status)
    }

    @Test fun nothingIsLostWithoutANetwork() = runTest {
        val box = box(); val server = Fake().apply { down = true }
        box.add(Op("1", Op.NEW, "local-1", fields = fields("title" to "Call")))
        runCatching { box.send(server) }
        assertEquals(1, box.ops.value.size)
        server.down = false
        box.send(server)
        assertTrue(box.ops.value.isEmpty())
        assertEquals("Call", server.tasks.values.single().title)
        assertEquals("s1", box.resolve("local-1"))
    }

    @Test fun aTaskMadeAndTickedOfflineIsMadeOnce() = runTest {
        val box = box(); val server = Fake()
        box.add(Op("1", Op.NEW, "local-1", fields = fields("title" to "Call")))
        box.add(Op("2", Op.CHANGE, "local-1", fields = fields("status" to "done")))
        box.send(server)
        assertEquals("done", server.tasks.values.single().status)
        assertTrue(box.ops.value.isEmpty())
    }

    @Test fun aChangeOnTheServerWinsUntilTheUserSaysOtherwise() = runTest {
        val box = box(); val server = Fake()
        server.tasks["a"] = TaskItem("a", "Web title", updated_at = "v5")
        box.add(Op("1", Op.CHANGE, "a", fields = fields("title" to "Phone title"), base = "v1"))
        box.send(server)
        assertEquals("Web title", server.tasks.getValue("a").title)
        assertTrue(box.ops.value.single().problem.isNotEmpty())
        assertEquals("Web title", Queue.tasks(server.tasks.values.toList(), box.ops.value).single().title)
        box.force("1"); box.send(server)
        assertEquals("Phone title", server.tasks.getValue("a").title)
    }

    @Test fun aLostReplyIsNotAConflict() = runTest {
        val box = box(); val server = Fake()
        server.tasks["a"] = TaskItem("a", "T", status = "done", updated_at = "v5")
        box.add(Op("1", Op.CHANGE, "a", fields = fields("status" to "done"), base = "v1"))
        box.send(server)
        assertTrue(box.ops.value.isEmpty())
    }

    @Test fun habitDaysReplaceEachOtherAndShowToday() = runTest {
        val box = box(); val server = Fake()
        val habit = Habit("h", today = "2026-12-01")
        box.add(Op("1", Op.DAY, "h", date = "2026-12-01", value = 1.0))
        box.add(Op("2", Op.DAY, "h", date = "2026-12-01", value = 0.0))
        box.add(Op("3", Op.DAY, "h", date = "2026-11-30", value = 1.0))
        assertEquals(false, Queue.habit(habit, box.ops.value).done_today)
        box.send(server)
        assertEquals(listOf("2026-12-01" to 0.0, "2026-11-30" to 1.0), server.days)
    }

    @Test fun anEventMadeAndChangedOfflineIsSentOnceAndShownMeanwhile() = runTest {
        val box = box()
        val local = Op.LOCAL + "1"
        box.add(Op("1", Op.EVENT_NEW, local, "Trip", fields("title" to "Trip", "start_at" to "2026-12-05T09:00")))
        box.add(Op("2", Op.EVENT_CHANGE, local, fields = fields("location" to "Cluj")))
        assertEquals(1, box.ops.value.size)
        val shown = Queue.events(emptyList(), box.ops.value).single()
        assertEquals(Triple("Trip", "2026-12-05T09:00", "Cluj"), Triple(shown.title, shown.start_at, shown.location))
        val server = Fake()
        box.send(server)
        assertTrue(box.ops.value.isEmpty())
        assertEquals("Cluj", server.events.values.single().location)
    }

    private val trip = EventItem("x", "Trip", start_at = "2026-03-05T09:00", location = "Cluj", updated_at = "v1")

    @Test fun anEventChangedOnlyOnThePhoneIsSent() = runTest {
        val box = box(); val server = Fake().apply { events["x"] = trip }
        box.add(Op("1", Op.EVENT_CHANGE, "x", fields = fields("title" to "Phone title"), base = "v1"))
        assertEquals(setOf("x"), Queue.waitingEvents(box.ops.value))
        box.send(server)
        assertTrue(box.ops.value.isEmpty())
        assertEquals("Phone title" to "Cluj", server.events.getValue("x").let { it.title to it.location })
    }

    @Test fun anEventChangedInTwoPlacesKeepsTheServersUntilTheUserChooses() = runTest {
        val box = box(); val server = Fake().apply { events["x"] = trip.copy(location = "Iasi", updated_at = "v5") }
        box.add(Op("1", Op.EVENT_CHANGE, "x", fields = fields("title" to "Phone title"), base = "v1"))
        box.send(server)
        val held = box.ops.value.single()
        assertEquals(Op.CLASH, held.why)
        assertEquals("Trip", server.events.getValue("x").title)
        assertEquals("Trip", Queue.events(server.events.values.toList(), box.ops.value).single().title)
        assertTrue(Queue.waitingEvents(box.ops.value).isEmpty())
        val (phone, web) = Queue.sides(held)!!
        assertTrue(phone.startsWith("Phone title · ") && phone.endsWith(" · Iasi"))
        assertTrue(web.startsWith("Trip · "))
        // Sending again changes nothing on its own.
        box.send(server)
        assertEquals("Trip", server.events.getValue("x").title)
        box.force("1"); box.send(server)
        assertEquals("Phone title" to "Iasi", server.events.getValue("x").let { it.title to it.location })
        assertTrue(box.ops.value.isEmpty())
    }

    @Test fun keepingTheWebsEventForgetsThePhones() = runTest {
        val box = box(); val server = Fake().apply { events["x"] = trip.copy(updated_at = "v5") }
        box.add(Op("1", Op.EVENT_CHANGE, "x", fields = fields("title" to "Phone title"), base = "v1"))
        box.send(server); box.discard("1"); box.send(server)
        assertEquals("Trip", server.events.getValue("x").title)
        assertTrue(box.ops.value.isEmpty())
    }

    @Test fun anEventChangedTheSameWayInBothPlacesIsNoClash() = runTest {
        val box = box(); val server = Fake().apply { events["x"] = trip.copy(title = "New", updated_at = "v5") }
        box.add(Op("1", Op.EVENT_CHANGE, "x", fields = fields("title" to "New"), base = "v1"))
        box.send(server)
        assertTrue(box.ops.value.isEmpty())
    }

    @Test fun anEventChangedOnTheWebIsNotDeletedUntilTheUserSaysSo() = runTest {
        val box = box(); val server = Fake().apply { events["x"] = trip.copy(title = "Moved", updated_at = "v5") }
        box.add(Op("1", Op.EVENT_DELETE, "x", "Trip", base = "v1"))
        box.send(server)
        assertEquals(Op.CLASH, box.ops.value.single().why)
        assertEquals("Deleted", Queue.sides(box.ops.value.single())!!.first)
        assertEquals(1, Queue.events(server.events.values.toList(), box.ops.value).size)
        box.force("1"); box.send(server)
        assertTrue(server.events.isEmpty() && box.ops.value.isEmpty())
    }

    @Test fun aChangeToAnEventDeletedOnTheWebIsHeld() = runTest {
        val box = box()
        box.add(Op("1", Op.EVENT_CHANGE, "x", fields = fields("title" to "Phone title"), base = "v1"))
        box.send(Fake())
        assertEquals(Op.GONE, box.ops.value.single().why)
    }

    @Test fun deletingAnEventOfflineWaitsAndAnEventOnlyThePhoneKnowsIsForgotten() = runTest {
        val box = box()
        val local = Op.LOCAL + "9"
        box.add(Op("1", Op.EVENT_NEW, local, "Draft", fields("title" to "Draft")))
        box.add(Op("2", Op.EVENT_DELETE, local, "Draft"))
        assertTrue(box.ops.value.isEmpty())
        box.add(Op("3", Op.EVENT_CHANGE, "x", fields = fields("title" to "Edited")))
        box.add(Op("4", Op.EVENT_DELETE, "x", "Edited"))
        assertEquals(listOf(Op.EVENT_DELETE), box.ops.value.map { it.kind })
        assertTrue(Queue.events(listOf(EventItem("x", "Edited")), box.ops.value).isEmpty())
        val server = Fake().apply { events["x"] = EventItem("x") }
        box.send(server)
        assertTrue(box.ops.value.isEmpty() && server.events.isEmpty())
    }

    @Test fun deletingAnEventAlreadyGoneFromTheServerIsDone() = runTest {
        val box = box()
        box.add(Op("1", Op.EVENT_DELETE, "x", "Gone"))
        box.send(Fake())
        assertTrue(box.ops.value.isEmpty())
    }

    @Test fun aHabitMadeAndTickedOfflineIsMadeOnceAndItsDaysFollow() = runTest {
        val box = box(); val server = Fake(); val local = Op.LOCAL + "1"
        val today = java.time.LocalDate.of(2026, 12, 21)
        box.add(Op("1", Op.HABIT_NEW, local, fields = JsonObject(mapOf("title" to JsonPrimitive("Read"), "repeat" to HabitRules.json(Repeat.Week(3))!!))))
        box.add(Op("2", Op.DAY, local, date = "2026-12-21", value = 1.0))
        box.add(Op("3", Op.HABIT_CHANGE, local, fields = fields("title" to "Read a book")))
        val shown = Queue.habits(emptyList(), box.ops.value, today).single()
        assertEquals("Read a book" to "3x a week", shown.title to shown.recurrence_label)
        assertTrue(shown.done_today && shown.week.size == 7)
        assertEquals(1 to listOf("2026-12-21"), shown.period_done to shown.days.map { it.date })
        box.send(server)
        assertEquals("Read a book", server.habits.getValue("h1").title)
        assertEquals(listOf("2026-12-21" to 1.0), server.days)
        assertTrue(box.ops.value.isEmpty())
        assertEquals("h1", box.resolve(local))
    }

    @Test fun anArchivedHabitLeavesAtOnceAndUndoBringsItBack() = runTest {
        val box = box(); val server = Fake().apply { habits["h"] = Habit("h", "Run") }
        val archived = { on: Boolean -> JsonObject(mapOf("archived" to JsonPrimitive(on))) }
        box.add(Op("1", Op.HABIT_CHANGE, "h", fields = archived(true)))
        assertTrue(Queue.habits(server.habits.values.toList(), box.ops.value).isEmpty())
        box.add(Op("2", Op.HABIT_CHANGE, "h", fields = archived(false)))
        assertEquals(1, Queue.habits(server.habits.values.toList(), box.ops.value).size)
        box.add(Op("3", Op.HABIT_CHANGE, "h", fields = archived(true)))
        val gone = mutableListOf<String>()
        box.send(server, gone = { gone += it })
        assertEquals(listOf("h"), gone)
        assertTrue(box.ops.value.isEmpty())
    }

    @Test fun theLastPauseOrResumeWinsAndDoesNotJoinAChange() = runTest {
        val box = box(); val server = Fake().apply { habits["h"] = Habit("h", "Run") }
        box.add(Op("1", Op.HABIT_PAUSE, "h", fields = fields("end" to "2026-12-24")))
        box.add(Op("2", Op.HABIT_CHANGE, "h", fields = fields("title" to "Jog")))
        assertEquals("2026-12-24", Queue.habits(listOf(Habit("h", "Run")), box.ops.value).single().paused_until)
        box.add(Op("3", Op.HABIT_RESUME, "h"))
        assertEquals(false, Queue.habits(listOf(Habit("h", "Run")), box.ops.value).single().paused_today)
        box.add(Op("4", Op.HABIT_PAUSE, "h", fields = fields("end" to "2026-12-30")))
        assertEquals("2026-12-30", Queue.habits(listOf(Habit("h", "Run")), box.ops.value).single().paused_until)
        box.send(server)
        assertEquals(listOf("change h", "resume h", "pause h"), server.calls)
    }

    @Test fun aServerThatRefusesOlderCopiesIsNotReadFirst() = runTest {
        val box = box(); val server = Fake().apply { refuses = true; events["x"] = trip; tasks["a"] = TaskItem("a", "Old", updated_at = "v0") }
        box.add(Op("1", Op.EVENT_CHANGE, "x", fields = fields("title" to "Phone"), base = trip.updated_at))
        box.add(Op("2", Op.CHANGE, "a", fields = fields("title" to "New"), base = "v0"))
        box.send(server)
        assertEquals("Phone" to "New", server.events.getValue("x").title to server.tasks.getValue("a").title)
        assertTrue(box.ops.value.isEmpty()); assertEquals(0, server.reads)
    }

    @Test fun itsRefusalIsTheClashAndUseMineOnlyGoesOverWhatWasShown() = runTest {
        val box = box(); val server = Fake().apply { refuses = true; events["x"] = trip.copy(title = "Web", updated_at = "v5") }
        box.add(Op("1", Op.EVENT_CHANGE, "x", fields = fields("title" to "Phone"), base = "v1"))
        box.send(server)
        assertEquals(Op.CLASH to "Web", box.ops.value.single().let { it.why to it.web?.title })
        // Changed on the web once more after the two versions were shown: asked again, with the newest.
        server.events["x"] = trip.copy(title = "Web again", updated_at = "v6")
        box.force("1"); box.send(server)
        assertEquals("Web again", box.ops.value.single().web?.title)
        box.force("1"); box.send(server)
        assertEquals("Phone", server.events.getValue("x").title)
        assertTrue(box.ops.value.isEmpty())
    }

    @Test fun itsRefusalOfAChangeItAlreadyHoldsIsNoClash() = runTest {
        val box = box(); val server = Fake().apply { refuses = true; events["x"] = trip.copy(title = "New", updated_at = "v5"); tasks["a"] = TaskItem("a", "Server", updated_at = "v7") }
        box.add(Op("1", Op.EVENT_CHANGE, "x", fields = fields("title" to "New"), base = "v1"))
        box.add(Op("2", Op.CHANGE, "a", fields = fields("title" to "Phone"), base = "v0"))
        box.send(server)
        assertEquals(listOf("2" to Op.CLASH), box.ops.value.map { it.id to it.why })
        box.force("2"); box.send(server)
        assertEquals("Phone", server.tasks.getValue("a").title)
    }
}
