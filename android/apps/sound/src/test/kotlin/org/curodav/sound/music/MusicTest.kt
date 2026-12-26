package org.curodav.sound.music

import org.curodav.design.TestWords
import org.curodav.sound.R
import org.curodav.sdk.Track
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class MusicTest {
    init { TestWords.speak(R.string::class.java, R.plurals::class.java) }

    @Test
    fun albumsKeepDiscAndTrackOrderAndPathsKeepTheirOrder() {
        val tracks = listOf(Track(1, "a/2.mp3", "Two", "B", album = "R", track = 2, disc = 1), Track(2, "a/1.mp3", "One", "B", album = "R", track = 1, disc = 1))
        val album = Music.albums(tracks).single()
        assertEquals(listOf("One", "Two"), album.tracks.map { it.title })
        assertEquals(album.key, Music.group(tracks, album.key)?.key)
        assertEquals(listOf("a"), Music.folders(tracks).map { it.title })
        assertEquals(listOf(2, 1), Music.named(tracks, listOf("a/1.mp3", "gone", "a/2.mp3")).map { it.id })
    }

    @Test
    fun anArtistHasOneFaceWhicheverListAsks() {
        val tracks = listOf(Track(1, "m/a.mp3", "A", "Mara", album = "Long", has_cover = true, plays = 2, added_at = "2026-01-01"),
            Track(2, "m/b.mp3", "B", "Mara", album = "Short", has_cover = true, plays = 7, added_at = "2025-01-01"),
            Track(3, "m/c.mp3", "C", "Mara", album = "Short", has_cover = false, plays = 30),
            Track(4, "m/d.mp3", "D", "Mara", album = "Late", has_cover = true, plays = 7, added_at = "2026-06-01"))
        assertEquals("m/d.mp3", Music.face(tracks)?.path)  // most played with a cover; the tie goes to the newest added
        assertEquals("m/d.mp3", Music.face(tracks.reversed())?.path)
        assertEquals("m/d.mp3", Music.face(Music.artists(tracks).single().tracks)?.path)
        assertEquals(null, Music.face(tracks.filter { !it.has_cover }))
    }

    @Test
    fun anArtistsPlayStartsWithTheMostPlayed() {
        val tracks = listOf(Track(1, "m/1.mp3", "One", plays = 2), Track(2, "m/2.mp3", "Two", plays = 9),
            Track(3, "m/3.mp3", "Three", plays = 2, last_played = "2026-12-01"), Track(4, "m/4.mp3", "Four"),
            Track(5, "m/5.mp3", "Five", added_at = "2026-12-20"), Track(6, "m/6.mp3", "Six"))
        // Most played; even plays go to the one heard last, then to the newest added; the rest keep their album order.
        assertEquals(listOf(2, 3, 1, 5, 4, 6), Music.popular(tracks).map { it.id })
        assertEquals(6, Music.popular(tracks).size)
    }

    @Test
    fun aPageKnowsWhenWhatPlaysCameFromIt() {
        val page = listOf("a", "b", "c")
        assertTrue(Music.playsFrom(listOf("c", "a", "b"), "a", page))  // its songs in another order (popular, shuffled) still count
        assertTrue(Music.playsFrom(listOf("a", "b"), "b", page))  // songs that could not play were left out of the queue
        assertEquals(false, Music.playsFrom(listOf("a", "z"), "a", page))  // a queue from elsewhere that holds one of its songs
        assertEquals(false, Music.playsFrom(listOf("a", "b"), null, page))
        assertEquals(false, Music.playsFrom(emptyList(), "a", page))
    }

    @Test
    fun artistsHaveAlbumsAndSinglesAndSearchAndFoldersNest() {
        val tracks = (1..5).map { Track(it, "m/long/$it.mp3", "Song $it", "Mara", album = "Long", track = it, date = "2024", last_played = if (it == 1) "2026-11-01" else null) } +
            Track(9, "m/one.mp3", "North Light", "Mara", album = "North Light", date = "2026")
        val (albums, singles) = Music.releases(tracks, "Mara")
        assertEquals(listOf("Long"), albums.map { it.title })
        assertEquals(listOf("North Light"), singles.map { it.title })
        assertEquals(listOf("Long"), Music.heard(tracks).map { it.title })
        assertEquals(5, Music.heard(tracks).single().tracks.size)
        val found = Music.search(tracks, "north")
        assertTrue(found.artists.isEmpty() && found.albums.size == 1 && found.songs.size == 1)
        val (folders, songs) = Music.inFolder(tracks, "m")
        assertEquals(listOf("long"), folders.map { it.title })
        assertEquals(listOf("North Light"), songs.map { it.title })
        assertEquals(listOf("m"), Music.inFolder(tracks, "").first.map { it.title })
    }

    @Test
    fun aPlayCountsAtHalfOrFourMinutes() {
        assertTrue(!Music.counts(99_000, 200_000))
        assertTrue(Music.counts(100_000, 200_000))
        assertTrue(Music.counts(240_000, 1_000_000))
        assertTrue(!Music.counts(10_000, 0))
        assertEquals("1:05", Music.clock(65_400))
    }

    @Test
    fun lyricsWithLineAndWordTimes() {
        val lines = Lrc.parse("[ar:x]\n[offset:500]\n[00:10.00][00:20.5]chorus\n[00:05.000]<00:05.00>first <00:06.00>words")
        assertEquals(listOf(4500L, 9500L, 20000L), lines.map { it.at })
        assertEquals("first words", lines[0].text)
        assertEquals(listOf(4500L, 5500L), lines[0].words.map { it.at })
        assertEquals(1, Lrc.current(lines, 12000))
        val ttml = Lrc.parse("""<tt><body><div><p begin="1.5s" end="3s"><span begin="1.5s">Hi</span> <span begin="2s">there</span></p></div></body></tt>""")
        assertEquals("Hi there" to listOf(1500L, 2000L), ttml.single().text to ttml.single().words.map { it.at })
    }

    @Test
    fun aFlatFilterChangesNothing() {
        val c = Bands.peaking(1000.0, 44100, 0f)
        assertEquals(c[1], c[3], 1e-12)
        assertEquals(1.0, c[0], 1e-12)
        assertEquals(c[2], c[4], 1e-12)
    }

    @Test
    @androidx.annotation.OptIn(androidx.media3.common.util.UnstableApi::class)
    fun theEqualizerPassesFlatSoundUnchangedAndTakesEmptyBuffers() {
        val processor = EqualizerProcessor()
        processor.configure(androidx.media3.common.audio.AudioProcessor.AudioFormat(44100, 2, androidx.media3.common.C.ENCODING_PCM_16BIT))
        processor.flush()
        processor.queueInput(androidx.media3.common.audio.AudioProcessor.EMPTY_BUFFER)
        val sound = java.nio.ByteBuffer.allocateDirect(400).order(java.nio.ByteOrder.nativeOrder())
        repeat(200) { sound.putShort((it * 50 - 5000).toShort()) }
        sound.flip()
        val before = ByteArray(400).also { sound.duplicate().get(it) }
        processor.queueInput(sound)
        val flat = processor.output.let { o -> ByteArray(o.remaining()).also { o.get(it) } }
        org.junit.Assert.assertArrayEquals(before, flat)
        processor.set(List(10) { if (it == 5) 9f else 0f })
        sound.rewind()
        processor.queueInput(sound)
        val boosted = processor.output.let { o -> ByteArray(o.remaining()).also { o.get(it) } }
        assertEquals(400, boosted.size)
        assertTrue(!boosted.contentEquals(before))
    }
}
