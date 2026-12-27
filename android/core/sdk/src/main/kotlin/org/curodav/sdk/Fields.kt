package org.curodav.sdk

/** Text, numbers, switches and lists as the server takes them, for the calls that still send their own JSON (Mini notes, contacts and calendar). */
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
