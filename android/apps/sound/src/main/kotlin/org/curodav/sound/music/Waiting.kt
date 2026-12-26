package org.curodav.sound.music

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.decodeFromJsonElement
import kotlinx.serialization.json.encodeToJsonElement
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import org.curodav.sdk.Change
import org.curodav.sdk.CurodavClient
import org.curodav.sdk.api.api
import org.curodav.sdk.api.MusicFavouriteBody
import org.curodav.sdk.api.PlaylistBody
import org.curodav.sdk.body
import org.curodav.sdk.Playlist
import org.curodav.sdk.Playlists
import org.curodav.sdk.Rules
import org.curodav.sdk.Track

/**
 * Likes and playlist changes made while the server is away wait in the shared outbox ([org.curodav.sdk.Outbox]) and show at once:
 * these are the pure rules of how they look over the server's last lists, and how each is sent.
 */
object Waiting {
    const val FAVOURITE = "favourite"
    const val NEW = "playlist-new"
    const val CHANGE = "playlist"
    const val DELETE = "playlist-delete"
    const val RESTORE = "playlist-restore"
    private val json = Json { ignoreUnknownKeys = true }

    fun favourite(on: Boolean) = buildJsonObject { put("on", on) }

    fun playlist(name: String? = null, description: String? = null, tracks: List<String>? = null, rules: Rules? = null) = JsonObject(buildMap {
        name?.let { put("name", JsonPrimitive(it)) }
        description?.let { put("description", JsonPrimitive(it)) }
        tracks?.let { put("tracks", JsonArray(it.map(::JsonPrimitive))) }
        rules?.let { put("rules", json.encodeToJsonElement(Rules.serializer(), it)) }
    })

    private fun JsonObject.text(name: String) = (this[name] as? JsonPrimitive)?.contentOrNull
    private fun JsonObject.paths() = (this["tracks"] as? JsonArray)?.map { it.jsonPrimitive.content }
    private fun JsonObject.rules() = this["rules"]?.let { runCatching { json.decodeFromJsonElement(Rules.serializer(), it) }.getOrNull() }

    fun tracks(server: List<Track>, waiting: List<Change>): List<Track> {
        val likes = waiting.filter { it.kind == FAVOURITE }.associate { it.key to ((it.body["on"] as? JsonPrimitive)?.booleanOrNull ?: false) }
        if (likes.isEmpty()) return server
        return server.map { t -> likes[t.path]?.let { t.copy(favourite = it) } ?: t }
    }

    fun playlists(server: Playlists, waiting: List<Change>): Playlists {
        var items = server.items
        for (c in waiting) {
            items = when (c.kind) {
                NEW -> if (items.any { it.uid == c.key }) items else items + Playlist(c.key, c.body.text("name").orEmpty(), rules = c.body.rules(), tracks = c.body.paths().orEmpty())
                CHANGE -> items.map { p ->
                    if (p.uid != c.key) p else p.copy(name = c.body.text("name") ?: p.name, description = c.body.text("description") ?: p.description,
                        tracks = c.body.paths() ?: p.tracks, rules = c.body.rules() ?: p.rules)
                }
                DELETE -> items.filter { it.uid != c.key }
                RESTORE -> if (items.any { it.uid == c.key }) items else items + listOfNotNull(server.items.firstOrNull { it.uid == c.key })
                else -> items
            }
        }
        return server.copy(items = items)
    }

    /** A waiting change of a playlist as sent: only what it changes, an emptied description as "". */
    fun body(fields: JsonObject) = PlaylistBody(name = fields.text("name"), description = fields.text("description"), rules = fields.rules()?.body(), tracks = fields.paths())

    suspend fun send(client: CurodavClient, change: Change) {
        when (change.kind) {
            FAVOURITE -> client.api.musicFavourite(MusicFavouriteBody(change.key, (change.body["on"] as? JsonPrimitive)?.booleanOrNull ?: false))
            NEW -> {
                client.api.musicNewPlaylist(PlaylistBody(name = change.body.text("name").orEmpty(), rules = change.body.rules()?.body(), uid = change.key))
                change.body.paths()?.let { client.api.musicChangePlaylist(change.key, PlaylistBody(tracks = it)) }
            }
            CHANGE -> client.api.musicChangePlaylist(change.key, body(change.body))
            DELETE -> client.api.musicDeletePlaylist(change.key)
            RESTORE -> client.api.musicRestorePlaylist(change.key)
        }
    }
}
