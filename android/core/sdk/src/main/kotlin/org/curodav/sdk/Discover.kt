/** Finding something new to add to the library: browse lists, search and adding, over `/api/v1/media`. */
package org.curodav.sdk

import kotlinx.serialization.Serializable
import org.curodav.sdk.api.api

@Serializable
data class Person(val family: String = "", val given: String = "") {
    val name get() = listOf(given, family).filter { it.isNotBlank() }.joinToString(" ")
}

/** A result from a lookup source. `in_library` is the uid of the entry already held, if any. */
@Serializable
data class Found(
    val provider: String = "", val id: String = "", val type: String = "", val title: String = "", val authors: List<Person> = emptyList(),
    val year: String = "", val publisher: String = "", val isbn: String = "", val url: String = "", val total: Int = 0, val summary: String = "",
    val cover_url: String = "", val genres: List<String> = emptyList(), val in_library: String = "",
)

@Serializable
data class FoundList(val key: String, val title: String, val items: List<Found> = emptyList())

@Serializable
data class Browse(val sections: List<FoundList> = emptyList(), val note: String = "", val genres: List<String> = emptyList())

@Serializable
data class FoundResults(val items: List<Found> = emptyList(), val note: String = "")

suspend fun CurodavClient.browse(kind: String, genre: String = "", year: Int = 0): Browse =
    reshape(api.mediaBrowse(kind, genre, year.toLong()), org.curodav.sdk.api.BrowseLists.serializer(), Browse.serializer())

suspend fun CurodavClient.findNew(kind: String, words: String): FoundResults =
    reshape(api.mediaSearch(kind, words), org.curodav.sdk.api.MediaFoundList.serializer(), FoundResults.serializer())

/** A result's picture, fetched through the server. */
fun CurodavClient.foundCoverUrl(item: Found) = url("media/browse/cover") + "?u=" + java.net.URLEncoder.encode(item.cover_url, "UTF-8")

/** Adds a result to the library with its status and rating (one to five stars); answers the new entry's uid. */
suspend fun CurodavClient.addFound(item: Found, status: String, stars: Int): String = api.mediaAdd(org.curodav.sdk.api.MediaNewBody(
    title = item.title, type = item.type, provider = item.provider, id = item.id, authors = item.authors.map { org.curodav.sdk.api.AuthorBody(it.family, it.given) },
    year = item.year.toLongOrNull(), publisher = item.publisher, isbn = item.isbn, url = item.url, summary = item.summary, genres = item.genres,
    total = item.total.toLong(), cover_url = item.cover_url, status = status, stars = stars.takeIf { it > 0 }?.toDouble(),
)).uid
