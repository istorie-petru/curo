package org.curodav.plack

import org.curodav.design.tr
import org.curodav.sdk.MediaItem

/** How the catalogue is split into the Library's walls and Home's rows. No Android here, so it is easily tested. */
object Catalogue {
    private val screen = setOf("film", "tv", "anime")

    enum class Wall(private val words: Int) { All(R.string.all), Books(R.string.books), Movies(R.string.films_and_series);
        val label get() = tr(words)
    }

    enum class Sort(private val words: Int) { Added(R.string.recently_added), Title(R.string.title), Author(R.string.author), Year(R.string.year), Read(R.string.recently_read);
        val label get() = tr(words)
    }

    fun inWall(item: MediaItem, wall: Wall) = when (wall) {
        Wall.All -> true
        Wall.Books -> item.verb == "read" && item.type !in setOf("article-journal", "webpage")
        Wall.Movies -> item.type in screen || item.verb == "watch"
    }

    private val accents = Regex("\\p{Mn}+")
    private fun plain(text: String) = java.text.Normalizer.normalize(text.lowercase(), java.text.Normalizer.Form.NFD).replace(accents, "")

    /** Every word of the query must be in the title, the authors, the series or the tags; accents and case do not matter. */
    fun matches(item: MediaItem, query: String): Boolean {
        val words = plain(query).split(' ').filter { it.isNotBlank() }
        if (words.isEmpty()) return true
        val text = plain(listOf(item.title, item.authors.joinToString(" "), item.series, item.tags.joinToString(" ")).joinToString(" "))
        return words.all { it in text }
    }

    fun sorted(items: List<MediaItem>, sort: Sort): List<MediaItem> {
        val title = compareBy<MediaItem> { plain(it.series.ifBlank { it.title }) }.thenBy { it.volume.toDoubleOrNull() ?: 0.0 }.thenBy { plain(it.title) }
        return items.sortedWith(when (sort) {
            Sort.Added -> compareByDescending<MediaItem> { it.added_at }.then(title)
            Sort.Title -> title
            Sort.Author -> compareBy<MediaItem> { plain(it.authors.firstOrNull()?.substringAfterLast(' ') ?: "￿") }.then(title)
            Sort.Year -> compareByDescending<MediaItem> { it.year }.then(title)
            Sort.Read -> compareByDescending<MediaItem> { it.read_at ?: "" }.then(title)
        })
    }

    /** What narrows a wall, beside the search and the status. */
    data class Narrow(val tag: String = "", val author: String = "", val series: String = "") {
        fun keeps(item: MediaItem) = (tag.isEmpty() || tag in item.tags) && (author.isEmpty() || author in item.authors) && (series.isEmpty() || item.series == series)
        val any get() = tag.isNotEmpty() || author.isNotEmpty() || series.isNotEmpty()
    }

    /** The values found most often, then by name. */
    fun frequent(values: List<String>, count: Int = 40): List<String> =
        values.filter { it.isNotBlank() }.groupingBy { it }.eachCount().entries.sortedWith(compareByDescending<Map.Entry<String, Int>> { it.value }.thenBy { plain(it.key) }).take(count).map { it.key }

    /** Books started and not finished, the last read first. */
    fun continuing(items: List<MediaItem>) = items.filter { val f = it.read_fraction; f != null && f > 0.0 && f < 0.995 && it.status != "finished" && it.status != "dropped" }
        .sortedByDescending { it.read_at ?: "" }

    /** What to watch next: what is being watched, then the films on the list, each the last touched first. */
    fun upNext(items: List<MediaItem>): List<MediaItem> = items.filter { it.verb == "watch" }.let { w -> withStatus(w, "current") + withStatus(w, "planned").filter { it.type == "film" } }

    /** "Watching, 3 of 12", "Watching" or "To watch". */
    fun watchNote(item: MediaItem): String = statusName(item.status, item.verb) + if (item.status == "current" && item.progress > 0 && item.progress_total > 1) tr(R.string.of_2, item.progress, item.progress_total) else ""

    fun withStatus(items: List<MediaItem>, status: String) = items.filter { it.status == status }.sortedByDescending { it.updated_at }

    fun recent(items: List<MediaItem>, count: Int = 20) = items.sortedByDescending { it.added_at }.take(count)

    fun statusName(status: String, verb: String) = when (status) {
        "planned" -> when (verb) { "watch" -> tr(R.string.to_watch); "play" -> tr(R.string.to_play); "listen" -> tr(R.string.to_listen); else -> tr(R.string.to_read) }
        "current" -> when (verb) { "watch" -> tr(R.string.watching); "play" -> tr(R.string.playing); "listen" -> tr(R.string.listening); else -> tr(R.string.reading) }
        "finished" -> when (verb) { "watch" -> tr(R.string.watched); "play" -> tr(R.string.played); "listen" -> tr(R.string.listened); else -> tr(R.string.read) }
        "paused" -> tr(R.string.on_hold)
        "dropped" -> tr(R.string.dropped)
        else -> tr(R.string.no_status)
    }
}
