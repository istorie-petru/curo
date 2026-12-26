package org.curodav.design

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** AN-11: a cover seen at one size shows at every size while the server is away; the strip asks again calmly. */
class OfflineTest {
    @Test
    fun aPictureIsOnePictureAtEverySize() {
        val base = "https://c.example/api/v1/media/music/tracks/5/cover"
        assertEquals("$base?v=12", PictureKeys.identity("$base?size=400&v=12"))
        assertEquals("$base?v=12", PictureKeys.identity("$base?size=120&v=12"))
        assertEquals("$base?v=12", PictureKeys.identity("$base?v=12&size=700"))
        assertEquals(400, PictureKeys.size("$base?size=400&v=12"))
        // Captures asks by width.
        assertEquals("https://c.example/api/v1/captures/u/rendition?v=3", PictureKeys.identity("https://c.example/api/v1/captures/u/rendition?w=160&v=3"))
        assertEquals(0, PictureKeys.size("$base?v=12"))
        // A new version is a new picture.
        assertTrue(PictureKeys.identity("$base?size=400&v=12") != PictureKeys.identity("$base?size=400&v=13"))
    }

    @Test
    fun theCopyShownIsTheSmallestBigEnough() {
        assertEquals(400, PictureKeys.pick(listOf(120, 400, 700), 300))
        assertEquals(700, PictureKeys.pick(listOf(120, 700), 900))
        assertEquals(0, PictureKeys.pick(listOf(120, 0), 900))
        assertNull(PictureKeys.pick(emptyList(), 300))
        assertTrue(PictureKeys.enough(0, 700))
        assertFalse(PictureKeys.enough(120, 400))
    }

    @Test
    fun retriesGrowCalmlyToEveryFiveMinutes() {
        assertEquals(listOf(15_000L, 30_000L, 60_000L, 120_000L, 300_000L, 300_000L), Backoff.waits().take(6).toList())
    }
}
