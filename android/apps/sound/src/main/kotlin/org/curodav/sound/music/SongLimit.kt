package org.curodav.sound.music

import org.curodav.design.tr
import org.curodav.sound.R

/** The pure rule of the song limit for playlist downloads. */
object SongLimit {
    /** The choices under Settings, Downloads and storage; 0 is no limit. */
    val choices = listOf(250, 500, 1000, 2000, 0)

    fun name(limit: Int) = if (limit == 0) tr(R.string.no_limit) else tr(R.string.songs, limit)

    /**
     * Of the songs [wanted] (not on the phone), those to queue now and how many are left out because [limit] would be passed, with
     * [onPhone] songs already kept or queued. Songs already queued ([queued]) go on and are not counted twice.
     */
    fun <T> split(wanted: List<T>, limit: Int, onPhone: Int, queued: (T) -> Boolean): Pair<List<T>, Int> {
        val fresh = wanted.filterNot(queued)
        if (limit <= 0) return fresh to 0
        val room = (limit - onPhone).coerceAtLeast(0)
        return fresh.take(room) to (fresh.size - room).coerceAtLeast(0)
    }
}
