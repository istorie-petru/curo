package org.curodav.sdk

import io.ktor.client.call.body
import io.ktor.client.request.delete
import io.ktor.client.request.parameter
import io.ktor.client.request.post
import io.ktor.client.request.prepareGet
import io.ktor.client.request.put
import io.ktor.client.request.setBody
import io.ktor.client.request.get
import io.ktor.client.request.patch
import io.ktor.client.statement.bodyAsChannel
import io.ktor.http.ContentType
import io.ktor.http.contentType
import io.ktor.utils.io.jvm.javaio.toInputStream
import java.io.File
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

@Serializable
data class BookFile(val edition: String, val format: String)

/** One library entry of any kind, as `/api/v1/media/items` sends it. */
@Serializable
data class MediaItem(
    val uid: String,
    val type: String,
    val title: String,
    val kind_name: String = "",
    val verb: String = "read",
    val unit: String = "none",
    val progress: Int = 0,
    val progress_total: Int = 0,
    val score: Double? = null,
    val added_at: String = "",
    val tags: List<String> = emptyList(),
    val authors: List<String> = emptyList(),
    val year: String = "",
    val series: String = "",
    val volume: String = "",
    val status: String = "",
    val cover: String = "",
    val updated_at: String = "",
    val files: List<BookFile> = emptyList(),
    val read_fraction: Double? = null,
    val read_at: String? = null,
)

@Serializable
data class MediaCatalogue(
    val items: List<MediaItem> = emptyList(),
    /** With CHANGES_SINCE: what to send as `since` next time, whether `items` holds only the changes, and the uids gone. */
    val cursor: String = "", val partial: Boolean = false, val removed: List<String> = emptyList(),
)

@Serializable
data class ReadingPlace(val cfi: String = "", val fraction: Double = 0.0, val updated_at: String = "")

/** A highlight shared with the web reader: `cfi` places it in an EPUB; in a PDF `section` is the page and `quote` finds it. */
@Serializable
data class Highlight(val uid: String, val section: Int = 0, val cfi: String = "", val quote: String = "", val note: String = "", val color: String = "yellow")

@Serializable
data class Bookmark(val uid: String, val section: Int = 0, val cfi: String = "", val label: String = "", val fraction: Double = 0.0)

@Serializable
data class Reading(val position: ReadingPlace? = null, val highlights: List<Highlight> = emptyList(), val bookmarks: List<Bookmark> = emptyList())

@Serializable
data class PositionResult(val saved: Boolean = false, val position: ReadingPlace = ReadingPlace())

/** Streams one book file into `target`; the file appears only when it arrived whole. */
suspend fun CurodavClient.downloadBook(uid: String, file: BookFile, target: File) {
    http.prepareGet(url("media/items/$uid/file")) { authorize(this); parameter("edition", file.edition); parameter("format", file.format) }.execute { response ->
        check(response)
        withContext(Dispatchers.IO) {
            target.parentFile?.mkdirs()
            val part = File(target.path + ".part")
            response.bodyAsChannel().toInputStream().use { input -> part.outputStream().use { input.copyTo(it) } }
            if (!part.renameTo(target)) throw java.io.IOException("Could not keep the book file")
        }
    }
}

/** An entry's reference and footnote in the user's citation style; the templates hold `{page}` and `{locator}`. */
@Serializable
data class Citation(
    val style: String = "", val reference: String = "", val reference_html: String = "", val footnote: String = "", val footnote_html: String = "",
    val page_template: String = "", val page_template_html: String = "", val chapter_template: String = "", val chapter_template_html: String = "",
    val chapter_prefix: String = "chap.",
)

@Serializable
data class DaySeconds(val day: String = "", val seconds: Int = 0)

@Serializable
data class TopBook(val uid: String = "", val title: String = "", val seconds: Int = 0)

@Serializable
data class Finished(val total: Int = 0)

@Serializable
data class Streak(val current: Int = 0, val longest: Int = 0)

@Serializable
data class ReadingStats(
    val seconds: Int = 0, val days_read: Int = 0, val books_read: Int = 0, val started: Int = 0, val finished: Finished = Finished(),
    val top_books: List<TopBook> = emptyList(), val streak: Streak = Streak(),
)

/** Where a cover is read from; the request needs [authorization]. */
fun CurodavClient.coverUrl(uid: String, version: String, size: Int = 400): String =
    url("media/items/$uid/cover") + "?size=$size&v=" + java.net.URLEncoder.encode(version, "UTF-8")

@Serializable
data class RatingScale(val key: String = "", val label: String = "", val top: Double = 5.0, val step: Double = 1.0)

@Serializable
data class Criterion(val name: String, val value: Double? = null)

/** An entry's rating in the user's own scale: `rating` is the one set by hand, `overall` what the criteria make of it. */
@Serializable
data class Rating(val scale: RatingScale = RatingScale(), val rating: Double? = null, val overall: Double? = null, val criteria: List<Criterion> = emptyList())

/** A place a word can be looked up; `%s` in the address takes the word. */
@Serializable
data class Lookup(val name: String, val url: String) {
    fun address(word: String) = url.replace("%s", java.net.URLEncoder.encode(word.trim(), "UTF-8").replace("+", "%20"))
}

@Serializable
data class Lookups(val items: List<Lookup> = emptyList())

@Serializable
data class Meaning(val pos: String = "", val defs: List<String> = emptyList())

@Serializable
data class Definition(val title: String = "", val source: String = "", val url: String = "", val entries: List<Meaning> = emptyList(), val summary: String = "")

/*
 * Plack's calls are the generated client's (`client.api.mediaItems()` and the rest). The types above are what Plack keeps on
 * the phone (the catalogue, reading places, highlights, citations), so they stay: `kept()` turns an answer into them and
 * `body()` turns them into what the server takes.
 */

fun org.curodav.sdk.api.Catalogue.kept() = reshape(this, org.curodav.sdk.api.Catalogue.serializer(), MediaCatalogue.serializer())
fun org.curodav.sdk.api.BookReading.kept() = reshape(this, org.curodav.sdk.api.BookReading.serializer(), Reading.serializer())
fun org.curodav.sdk.api.ReadingPlaceSaved.kept() = reshape(this, org.curodav.sdk.api.ReadingPlaceSaved.serializer(), PositionResult.serializer())
fun org.curodav.sdk.api.CitationForms.kept() = reshape(this, org.curodav.sdk.api.CitationForms.serializer(), Citation.serializer())
fun org.curodav.sdk.api.ReadingStats.kept() = reshape(this, org.curodav.sdk.api.ReadingStats.serializer(), ReadingStats.serializer())
fun org.curodav.sdk.api.MediaRating.kept() = reshape(this, org.curodav.sdk.api.MediaRating.serializer(), Rating.serializer())
fun org.curodav.sdk.api.LookupSources.kept() = items.map { Lookup(it.name, it.url) }
fun org.curodav.sdk.api.WordDefinition.kept() = reshape(this, org.curodav.sdk.api.WordDefinition.serializer(), Definition.serializer())

/** Sending the same highlight twice makes one. */
fun Highlight.body() = org.curodav.sdk.api.HighlightBody(section.toDouble(), quote, note, cfi, color, uid)

/** Sending the same bookmark twice makes one. */
fun Bookmark.body() = org.curodav.sdk.api.BookmarkBody(section.toDouble(), fraction, cfi, label, uid)

/** A rating in the library's own scale, and the criteria given; neither is sent when left out. */
fun ratingBody(rating: Double?, criteria: Map<String, Double>) =
    org.curodav.sdk.api.MediaTrackingBody(rating = rating, criteria = criteria.mapValues<String, Double, Double?> { it.value }.takeIf { it.isNotEmpty() })
