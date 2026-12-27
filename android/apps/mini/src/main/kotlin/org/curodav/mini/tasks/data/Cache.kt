package org.curodav.mini.tasks.data

import java.io.File
import java.time.LocalDate
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import org.curodav.sdk.EventItem
import org.curodav.sdk.Habit
import org.curodav.sdk.SpaceInfo
import org.curodav.sdk.TaskItem

/** What was last read from the server, kept for reading offline. `from`..`to` is the stretch of events held. */
@Serializable
data class Data(val tasks: List<TaskItem> = emptyList(), val events: List<EventItem> = emptyList(), val habits: List<Habit> = emptyList(),
                val from: String = "", val to: String = "", val read: Long = 0, val spaces: List<SpaceInfo> = emptyList(),
                val blocks: List<org.curodav.sdk.TimeBlock> = emptyList(), val university: org.curodav.sdk.UniversityNext? = null,
                /** Each tag's colour name, for the 4 weeks view's dots and lines (the web colours the calendar by tag). */
                val tagColors: Map<String, String> = emptyMap()) {
    fun covers(day: LocalDate) = from.isNotEmpty() && day.toString() >= from && day.toString() <= to

    /** A habit as the server just answered it; its days stay with the habit's own page. */
    fun withHabit(habit: Habit): Data {
        val kept = habit.copy(days = emptyList())
        return copy(habits = if (habits.any { it.uid == kept.uid }) habits.map { if (it.uid == kept.uid) kept else it } else habits + kept)
    }
}

class Cache(private val file: File) {
    private val json = Json { ignoreUnknownKeys = true }

    fun load(): Data = runCatching { json.decodeFromString(Data.serializer(), file.readText()) }.getOrDefault(Data())

    fun save(data: Data) {
        file.parentFile?.mkdirs()
        val part = File(file.path + ".part")
        part.writeText(json.encodeToString(Data.serializer(), data))
        part.renameTo(file)
    }

    fun clear() { file.delete() }
}
