package org.curodav.sdk

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/**
 * What an app kept on the phone with its older, hand-written types left out every field equal to that type's default (an
 * expense's "type", a feed's "importance"). The generated types default those to "" or 0, so before reading such a copy the
 * old defaults are put back where a field is missing. A copy written since has every field it needs, so this changes nothing.
 */
object KeptDefaults {
    /** One rule: at [path] (object keys, "*" for every element of a list), each of [defaults] that is missing is set. */
    class Rule(val path: List<String>, val defaults: Map<String, JsonElement>) {
        constructor(path: String, vararg defaults: Pair<String, Any>) : this(path.split('/').filter { it.isNotEmpty() },
            defaults.associate { (k, v) -> k to when (v) { is Number -> JsonPrimitive(v); is Boolean -> JsonPrimitive(v); else -> JsonPrimitive(v.toString()) } })
    }

    fun fill(root: JsonElement, rules: List<Rule>): JsonElement = rules.fold(root) { element, rule -> fill(element, rule.path, rule.defaults) }

    private fun fill(element: JsonElement, path: List<String>, defaults: Map<String, JsonElement>): JsonElement {
        if (path.isEmpty()) return if (element is JsonObject) JsonObject(defaults.filterKeys { it !in element } + element) else element
        val head = path.first()
        val rest = path.drop(1)
        return when {
            head == "*" && element is JsonArray -> JsonArray(element.map { fill(it, rest, defaults) })
            element is JsonObject && head in element -> JsonObject(element + (head to fill(element.getValue(head), rest, defaults)))
            else -> element
        }
    }
}

private val reshaping = kotlinx.serialization.json.Json { ignoreUnknownKeys = true; coerceInputValues = true; encodeDefaults = true }

/**
 * A generated answer as one of the types an app keeps on the phone, when both read the same fields of the same server JSON:
 * written out whole and read back. Only for types whose nullable fields are nullable in both.
 */
internal fun <A, B> reshape(value: A, from: kotlinx.serialization.KSerializer<A>, to: kotlinx.serialization.KSerializer<B>): B =
    reshaping.decodeFromJsonElement(to, reshaping.encodeToJsonElement(from, value))
