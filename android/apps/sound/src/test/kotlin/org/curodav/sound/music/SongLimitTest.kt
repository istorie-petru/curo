package org.curodav.sound.music

import org.junit.Assert.assertEquals
import org.junit.Test

/** Playlist songs download up to the song limit and never push anything off the phone. */
class SongLimitTest {
    @Test
    fun stopsAtTheLimitAndCountsWhatIsLeft() {
        val wanted = (1..10).map { "s$it" }
        assertEquals(listOf("s1", "s2", "s3") to 7, SongLimit.split(wanted, 250, 247) { false })
        assertEquals(emptyList<String>() to 10, SongLimit.split(wanted, 250, 400) { false })
        assertEquals(wanted to 0, SongLimit.split(wanted, 0, 99_999) { false })
        // Songs already waiting are not queued again.
        assertEquals(listOf("s2") to 0, SongLimit.split(listOf("s1", "s2"), 1000, 10) { it == "s1" })
    }
}
