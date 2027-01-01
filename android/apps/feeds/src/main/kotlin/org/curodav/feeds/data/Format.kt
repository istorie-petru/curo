package org.curodav.feeds.data

import org.curodav.design.CurodavWords
import java.time.Duration
import java.time.LocalDateTime
import java.time.ZoneId
import java.time.ZoneOffset
import org.curodav.design.tr
import org.curodav.feeds.R
import org.curodav.sdk.api.FeedItem

object Format {
    /** `5 min`, `3 h`, `yesterday`, or the date, from the server's UTC text. */
    fun ago(published: String, now: LocalDateTime = LocalDateTime.now(ZoneOffset.UTC)): String {
        val at = runCatching { LocalDateTime.parse(published.take(19)) }.getOrNull() ?: return ""
        val gap = Duration.between(at, now)
        return when {
            gap.isNegative || gap.toMinutes() < 1 -> tr(R.string.now)
            gap.toMinutes() < 60 -> tr(R.string.min, gap.toMinutes())
            gap.toHours() < 24 -> "${gap.toHours()} h"
            gap.toDays() == 1L -> tr(R.string.yesterday)
            gap.toDays() < 7 -> tr(R.string.days, gap.toDays())
            else -> at.atZone(ZoneOffset.UTC).withZoneSameInstant(ZoneId.systemDefault()).let { CurodavWords.date(it, "d MMM") }
        }
    }

    /** The head of a row: `Tech - Nvidia CEO returns`, as the digest says it. */
    fun head(item: FeedItem) = Digests.line(item)

    /** The articles of the current view, newest first, filtered by state, one feed or one collection, and the words searched. A podcast's
     *  episodes never reach the phone's list (the web plays them). */
    fun visible(items: List<FeedItem>, show: String, source: String, members: Set<String>?, query: String): List<FeedItem> {
        val words = query.lowercase().split(" ").filter { it.isNotBlank() }
        return items.filter { i ->
            (show == "All" || (show == "Unread" && !i.read) || (show == "Saved" && i.starred)) && Kinds.of(i) != Kind.Podcast &&
                (source.isEmpty() || i.source == source) && (members == null || i.source in members) &&
                words.all { w -> i.title.lowercase().contains(w) || i.summary.lowercase().contains(w) || i.keyword.lowercase().contains(w) || i.source_title.lowercase().contains(w) }
        }.sortedByDescending { it.published }
    }

    /** What an importance means for the digests (data/Digest.kt). */
    fun importance(level: String): String = when (level) {
        "high" -> tr(R.string.always_in_the_digests)
        "low" -> tr(R.string.never_in_the_digests_only_in_the_list)
        else -> tr(R.string.in_the_digests_when_no_high_feed_has_news)
    }

    /** A trimmed http or https address with a host, or null. */
    fun webAddress(text: String): String? {
        val t = text.trim()
        if (!Regex("^https?://[^\\s/]+\\S*$", RegexOption.IGNORE_CASE).matches(t)) return null
        return t
    }

    /** Words typed with commas, each once, in the order typed. */
    fun keywords(text: String): List<String> = text.split(",").map { it.trim() }.filter { it.isNotEmpty() }.distinctBy { it.lowercase() }

    /** Adds a keyword to the typed list unless it is there already. */
    fun addKeyword(text: String, word: String): String {
        val now = keywords(text)
        return if (now.any { it.equals(word, ignoreCase = true) }) now.joinToString(", ") else (now + word).joinToString(", ")
    }
}
