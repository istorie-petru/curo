package org.curodav.sdk

import io.ktor.client.call.body
import io.ktor.client.request.HttpRequestBuilder
import io.ktor.client.request.delete
import io.ktor.client.request.header
import io.ktor.client.request.parameter
import io.ktor.client.request.patch
import io.ktor.client.request.post
import io.ktor.client.request.setBody
import io.ktor.http.ContentType
import io.ktor.http.HttpHeaders
import io.ktor.http.contentType
import kotlinx.serialization.DeserializationStrategy
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import org.curodav.sdk.api.api

/*
 * Changes that name the copy they were made from: `seen` is a task's or an event's `updated_at`, a file's `modified`. The server
 * refuses one made from an older copy (409) and its answer holds the thing as it is now. A server whose features leave out
 * OLDER_COPIES ignores `seen`. The calls without it stay as they are.
 */

/** The server feature behind these calls, as [serverFeatures] names it. */
const val OLDER_COPIES = "changes.if_match"

private val tolerant = Json { ignoreUnknownKeys = true }

private fun HttpRequestBuilder.from(client: CurodavClient, seen: String) { client.authorize(this); header(HttpHeaders.IfMatch, "\"$seen\"") }
private fun HttpRequestBuilder.sends(fields: JsonObject) { contentType(ContentType.Application.Json); setBody(fields.toString()) }

/** The generated client's If-Match takes the header's value, which is the copy's time in quotes. */
private fun quoted(seen: String) = "\"$seen\""

suspend fun CurodavClient.changeTaskSeen(uid: String, fields: JsonObject, seen: String): TaskItem =
    api.changeTask(uid, contract(fields, org.curodav.sdk.api.TaskBody.serializer()), if_match = quoted(seen)).kept()

suspend fun CurodavClient.changeEventSeen(uid: String, fields: JsonObject, seen: String): EventItem =
    api.changeEvent(uid, contract(fields, org.curodav.sdk.api.EventBody.serializer()), if_match = quoted(seen)).kept()

suspend fun CurodavClient.deleteTaskSeen(uid: String, seen: String) { api.deleteTask(uid, if_match = quoted(seen)) }

suspend fun CurodavClient.deleteEventSeen(uid: String, seen: String) { api.deleteEvent(uid, if_match = quoted(seen)) }

suspend fun CurodavClient.renameSeen(path: String, name: String, seen: String): FileItem =
    api.renameFile(org.curodav.sdk.api.FileNameBody(path, name), if_match = quoted(seen)).kept()

suspend fun CurodavClient.moveSeen(path: String, to: String, seen: String): FileItem =
    api.moveFile(org.curodav.sdk.api.FileMoveBody(path, to), if_match = quoted(seen)).kept()

suspend fun CurodavClient.deleteSeen(path: String, seen: String) { api.deleteFile(path, if_match = quoted(seen)) }

/** What the thing is now, from the refusal of a change made from an older copy; null for any other refusal. */
fun ApiException.currentTask(): TaskItem? = current(TaskItem.serializer())
fun ApiException.currentEvent(): EventItem? = current(EventItem.serializer())
fun ApiException.currentFile(): FileItem? = current(FileItem.serializer())

private fun <T> ApiException.current(kind: DeserializationStrategy<T>): T? = if (status != 409) null else runCatching {
    val detail = tolerant.parseToJsonElement(message.orEmpty()).jsonObject.getValue("detail").jsonObject
    if (detail["error"]?.jsonPrimitive?.contentOrNull != "conflict") null else tolerant.decodeFromJsonElement(kind, detail.getValue("current"))
}.getOrNull()
