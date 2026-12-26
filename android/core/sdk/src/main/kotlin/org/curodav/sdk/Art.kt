package org.curodav.sdk

import org.curodav.sdk.api.ArtItem

/*
 * Art's calls and types are the generated client's (`client.api.artCollection()`, org.curodav.sdk.api.ArtItem and the rest).
 * What stays here are the addresses the picture loader fetches, which are no calls.
 */

/** `size` 480 for walls, 1600 for the screen, 0 for the original. `version` keeps a changed file out of the cache. */
fun CurodavClient.artImageUrl(uid: String, version: String, size: Int) = url("media/art/items/$uid/image") + "?size=$size&v=$version"

fun CurodavClient.pictureUrl(picture: ArtItem, size: Int) = artImageUrl(picture.uid, picture.version, size)

/** Text, numbers, switches and lists as the server takes them, for the calls that still send their own JSON (Captures). */
fun fields(vararg pairs: Pair<String, Any?>): kotlinx.serialization.json.JsonObject {
    fun json(value: Any?): kotlinx.serialization.json.JsonElement = when (value) {
        null -> kotlinx.serialization.json.JsonPrimitive("")
        is Boolean -> kotlinx.serialization.json.JsonPrimitive(value)
        is Number -> kotlinx.serialization.json.JsonPrimitive(value)
        is List<*> -> kotlinx.serialization.json.JsonArray(value.map(::json))
        else -> kotlinx.serialization.json.JsonPrimitive(value.toString())
    }
    return kotlinx.serialization.json.JsonObject(pairs.associate { it.first to json(it.second) })
}
