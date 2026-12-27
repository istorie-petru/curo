package org.curodav.plack

import org.curodav.sdk.MediaItem

/**
 * Which app this is (István 2026-12-26, decisions D21): Curoread reads books, comics, manga and articles; Curofinn plays films,
 * series and anime. One code, two builds (the `read` and `finn` flavours). No Android here, so it is easily tested.
 */
object Part {
    val key: String get() = BuildConfig.PART
    val watches: Boolean get() = key == "finn"
    /** The app's own colours (brand.json "apps"): Curofinn its blue, Curoread Plack's. */
    val app get() = if (watches) org.curodav.design.CurodavApp.Finn else org.curodav.design.CurodavApp.Plack
    private val screen = setOf("film", "tv", "anime")
    private val articles = setOf("article-journal", "article-magazine", "article-newspaper", "webpage", "post", "post-weblog")

    /** The kinds this app shows, for the chips over Browse: key and name. */
    fun kinds(part: String = key): List<Pair<String, Int>> = if (part == "finn") listOf("film" to R.string.films, "tv" to R.string.series_kind, "anime" to R.string.anime)
        else listOf("book" to R.string.books, "comic" to R.string.comics, "manga" to R.string.manga, "article" to R.string.articles)

    /** The kind an entry counts as among [kinds]. */
    fun kindOf(item: MediaItem): String = when {
        item.type in screen -> item.type
        item.type in articles -> "article"
        item.type == "comic" || item.type == "manga" -> item.type
        else -> "book"
    }

    fun keeps(item: MediaItem, part: String = key): Boolean = if (part == "finn") item.type in screen || item.verb == "watch"
        else item.verb == "read" && item.type !in screen

    /**
     * Browse holds only what has a file: a book with a file to read, a film or show with videos on the server. Before the
     * server said which entries have videos, every film and show shows.
     */
    fun hasFile(item: MediaItem, videos: Set<String>?, part: String = key): Boolean = if (part == "finn") videos == null || item.uid in videos
        else item.files.isNotEmpty()

    /**
     * Reading (Watching) fills itself: what was set In progress, or opened and not finished. A downloaded book gets no status,
     * so nothing is "planned" by being on the server; Planned stays Curotrack's.
     */
    fun inHand(item: MediaItem, watched: Set<String> = emptySet()): Boolean = when (item.status) {
        "current" -> true
        "finished", "dropped" -> false
        else -> (item.read_fraction ?: 0.0).let { it > 0.0 && it < 0.995 } || item.uid in watched
    }

    /** One tile per series: two or more entries of one kind with the same series name; the rest stay single. */
    sealed interface Tile { val key: String
        data class One(val item: MediaItem) : Tile { override val key get() = item.uid }
        data class Run(val name: String, val items: List<MediaItem>) : Tile { override val key get() = "series:$name"; val first get() = items.first() }
    }

    fun tiles(items: List<MediaItem>): List<Tile> {
        val runs = items.filter { it.series.isNotBlank() }.groupBy { kindOf(it) to it.series }.filterValues { it.size > 1 }
        val placed = mutableSetOf<Pair<String, String>>()
        return items.mapNotNull { item ->
            val run = kindOf(item) to item.series
            when {
                run !in runs -> Tile.One(item)
                placed.add(run) -> Tile.Run(item.series, Series.volumes(runs.getValue(run), item.series))
                else -> null
            }
        }
    }
}
