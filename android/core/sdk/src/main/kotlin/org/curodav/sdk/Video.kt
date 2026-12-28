package org.curodav.sdk

import io.ktor.client.call.body
import io.ktor.client.request.get
import io.ktor.client.request.parameter
import io.ktor.client.request.post
import io.ktor.client.request.put
import io.ktor.client.request.setBody
import io.ktor.http.ContentType
import io.ktor.http.contentType
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/** A subtitle beside a video (`file-0`) or inside it (`track-2`). */
@Serializable
data class VideoSubtitle(val id: String, val label: String = "")

/**
 * One film or episode in the server's Videos folder (`/api/v1/media/videos`). `entry` is the uid of the Library entry it
 * belongs to, or "". `play`: direct, repack (the server can repackage it once) or unsupported. Times are seconds.
 */
@Serializable
data class VideoFile(
    val id: Int = 0, val kind: String = "film", val title: String = "", val show: String = "", val season: Int = 0, val episode: Int = 0,
    val year: String = "", val duration: Double = 0.0, val position: Double = 0.0, val watched: Boolean = false, val play: String = "direct",
    val entry: String = "", val version: Long = 0, val subtitles: List<VideoSubtitle> = emptyList(), val state: String = "", val uid: String = "",
) {
    /** What calls and addresses name it by: its uid (`id` is only in a copy kept before 6.1; the server sends none since MG-4). */
    val ref: String get() = uid
}

/** Where the file streams from (Range requests work); [original] sends it as it is, for players that open MKV. Needs [authorization]. */
fun CurodavClient.videoUrl(ref: String, original: Boolean): String = url("media/videos/$ref/file") + if (original) "?original=true" else ""

fun CurodavClient.videoSubtitleUrl(ref: String, which: String): String = url("media/videos/$ref/subtitles/$which")

fun CurodavClient.videoPosterUrl(ref: String): String = url("media/videos/$ref/poster")

/*
 * The calls are the generated client's (`client.api.videoList()`, `videoItem`, `videoPrepare`, `videoPlace`); Plack keeps
 * [VideoFile], so `kept()` turns an answer into it. A video's `state` (ready, running, none, or why preparing failed) comes
 * with `videoItem` only.
 */
fun org.curodav.sdk.api.Video.kept() = reshape(this, org.curodav.sdk.api.Video.serializer(), VideoFile.serializer())
fun org.curodav.sdk.api.VideoDetail.kept() = reshape(this, org.curodav.sdk.api.VideoDetail.serializer(), VideoFile.serializer())

