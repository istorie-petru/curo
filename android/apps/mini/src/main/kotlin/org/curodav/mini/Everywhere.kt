package org.curodav.mini

import org.curodav.sdk.ContactItem
import org.curodav.sdk.EventItem
import org.curodav.sdk.TaskItem

/** One thing found by the search at the top of Files, from the copy on the phone. */
data class Hit(val kind: Kind, val uid: String, val title: String, val line: String) {
    enum class Kind { Task, Event, Contact }
}

/**
 * The search over what Mini keeps on the phone: tasks, events and contacts, found at once and also offline, before the
 * server's files arrive. A title that starts with the words ranks first, then a word that does, then anything holding them.
 */
object Everywhere {
    const val EACH = 5

    private fun score(query: String, title: String, rest: List<String>): Int? {
        val q = query.trim().lowercase()
        if (q.length < 2) return null
        val t = title.lowercase()
        return when {
            t.startsWith(q) -> 0
            t.split(' ', '-', '_', '.', ',').any { it.startsWith(q) } -> 1
            q in t -> 2
            rest.any { q in it.lowercase() } -> 3
            else -> null
        }
    }

    private fun <T> best(items: List<T>, query: String, title: (T) -> String, rest: (T) -> List<String>, order: (T) -> String): List<T> =
        items.mapNotNull { item -> score(query, title(item), rest(item))?.let { it to item } }
            .sortedWith(compareBy<Pair<Int, T>> { it.first }.thenBy { order(it.second) }).take(EACH).map { it.second }

    /** At most [EACH] of each kind. Open tasks before finished ones; events from [today] on before earlier ones, nearest first. */
    fun find(query: String, tasks: List<TaskItem>, events: List<EventItem>, contacts: List<ContactItem>, today: String): List<Hit> {
        val t = best(tasks, query, { it.title }, { listOf(it.description) + it.tags }, { (if (it.finished) "1" else "0") + (it.due_at ?: "9") })
            .map { Hit(Hit.Kind.Task, it.uid, it.title, it.due_at?.take(10).orEmpty()) }
        val e = best(events, query, { it.title }, { listOf(it.description, it.location) + it.tags }, { s ->
            val day = s.start_at.orEmpty()
            if (day >= today) "0$day" else "1" + (Long.MAX_VALUE - day.filter(Char::isDigit).take(12).padEnd(12, '0').toLong()).toString().padStart(19, '0')
        }).map { Hit(Hit.Kind.Event, it.uid, it.title, listOf(it.start_at?.take(16)?.replace('T', ' ').orEmpty(), it.location).filter(String::isNotBlank).joinToString(" · ")) }
        val c = best(contacts.filter { !it.archived }, query, { it.full_name.ifBlank { it.pseudonym } }, { listOf(it.pseudonym, it.org, it.role, it.notes) + it.emails.map { m -> m.value } }, { it.full_name })
            .map { Hit(Hit.Kind.Contact, it.uid, it.full_name.ifBlank { it.pseudonym }, it.org) }
        return t + e + c
    }
}
