package org.curodav.sdk

import java.io.File
import java.util.UUID
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject

/**
 * One change made on the phone that the server does not have yet. [kind] says what it is (the app's own word, such as
 * "favourite" or "status"), [key] what it is about (a path, a uid), [body] the fields to send.
 */
@Serializable
data class Change(val id: String, val kind: String, val key: String, val body: JsonObject = JsonObject(emptyMap()), val at: Long = 0)

/** The pure rules of the queue. */
object Changes {
    /**
     * A change of a kind that only sets a value ([replacing]) takes the place of a waiting one of the same kind and key, so ten taps
     * on a heart send one change; any other change is added at the end, and the queue keeps the order they were made in.
     */
    fun add(list: List<Change>, change: Change, replacing: Boolean): List<Change> {
        if (!replacing) return list + change
        val i = list.indexOfFirst { it.kind == change.kind && it.key == change.key }
        return if (i < 0) list + change else list.filterIndexed { n, _ -> n != i } + change
    }
}

/**
 * The shared queue of changes made offline, kept in one JSON file of the app and sent in order when the server answers again. A change
 * the server refuses (an answer from 400 to 499, but not 401 or 403) is dropped and counted in [refused]; a lost connection or a server error stops the
 * round and keeps the rest for the next one. Sending the same change twice must do no harm (the apps send values, not steps).
 */
class Outbox(private val file: File) {
    private val json = Json { ignoreUnknownKeys = true }
    private val serializer = ListSerializer(Change.serializer())
    private val _changes = MutableStateFlow(read())
    val changes: StateFlow<List<Change>> = _changes.asStateFlow()
    private val lock = Mutex()

    private fun read(): List<Change> = runCatching { json.decodeFromString(serializer, file.readText()) }.getOrDefault(emptyList())

    @Synchronized private fun write(next: List<Change>) {
        _changes.value = next
        runCatching {
            file.parentFile?.mkdirs()
            val part = File(file.path + ".part")
            part.writeText(json.encodeToString(serializer, next))
            if (!part.renameTo(file)) { file.delete(); part.renameTo(file) }
        }
    }

    val waiting: Int get() = _changes.value.size

    @Synchronized fun add(kind: String, key: String, body: JsonObject = JsonObject(emptyMap()), replacing: Boolean = true) =
        write(Changes.add(_changes.value, Change(UUID.randomUUID().toString(), kind, key, body, System.currentTimeMillis()), replacing))

    @Synchronized private fun remove(id: String) = write(_changes.value.filter { it.id != id })

    @Synchronized fun clear() = write(emptyList())

    /** The waiting changes of one kind, oldest first, for showing them over what the server last said. */
    fun of(kind: String) = _changes.value.filter { it.kind == kind }

    /** Sends what waits, one at a time; returns how many the server refused. Throws only what [deliver] throws that is not a server answer. */
    suspend fun send(deliver: suspend (Change) -> Unit): Int = lock.withLock {
        var refused = 0
        for (change in _changes.value) {
            try {
                deliver(change)
            } catch (e: ApiException) {
                // A token the server no longer takes is the phone's problem, not the change's: it waits for a new pairing.
                if (e.status !in 400..499 || e.status == 401 || e.status == 403) break
                refused++
            } catch (e: java.io.IOException) {
                break
            }
            remove(change.id)
        }
        refused
    }
}
