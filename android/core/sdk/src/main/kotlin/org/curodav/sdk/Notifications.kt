package org.curodav.sdk

import kotlinx.serialization.Serializable
import org.curodav.sdk.api.api

/** One stored notification: `kind` is "reminder" or "problem"; `url` is a page of the web app. */
@Serializable
data class BellItem(val id: Long, val kind: String = "", val title: String = "", val body: String = "", val url: String = "",
                    val created_at: String = "", val read_at: String? = null)

/** One run of a background job on the server; `state` is running, done or failed, `total` 0 when its size is unknown. */
@Serializable
data class BellProcess(val id: Long, val kind: String = "", val title: String = "", val state: String = "running", val done: Long = 0,
                       val total: Long = 0, val note: String = "", val message: String = "", val started_at: String = "",
                       val finished_at: String? = null)

@Serializable
data class BellSummary(val unread: Int = 0, val running: Int = 0)

/** What the bell shows, the same as the web's: any paired app may read it. */
@Serializable
data class Bell(val summary: BellSummary = BellSummary(), val items: List<BellItem> = emptyList(), val processes: List<BellProcess> = emptyList())

suspend fun CurodavClient.bell(): Bell = reshape(api.notificationsEverything(), org.curodav.sdk.api.Notifications.serializer(), Bell.serializer())

/** All read, or the one with `id`. */
suspend fun CurodavClient.bellRead(id: Long? = null) { api.notificationsRead(org.curodav.sdk.api.NotificationReadBody(id)) }

suspend fun CurodavClient.bellClearRead() { api.notificationsClear() }

suspend fun CurodavClient.bellClearFinished() { api.notificationsClearProcesses() }
