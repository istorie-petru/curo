package org.curodav.plack

import org.curodav.sdk.BookFile
import org.curodav.sdk.MediaItem
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Curoread and Curofinn from one code (D21): who shows what, Browse only with files, Reading fills itself, series as one tile. */
class PartTest {
    private val book = MediaItem("b", "book", "A book", files = listOf(BookFile("e", "EPUB")))
    private val bare = MediaItem("n", "book", "No file")
    private val manga1 = MediaItem("m1", "manga", "Vol 1", series = "Berserk", volume = "1")
    private val manga2 = MediaItem("m2", "manga", "Vol 2", series = "Berserk", volume = "2")
    private val film = MediaItem("f", "film", "A film", verb = "watch")
    private val show = MediaItem("t", "tv", "A show", verb = "watch")
    private val article = MediaItem("a", "article-journal", "An article")

    @Test fun eachAppKeepsItsOwnKinds() {
        assertEquals(listOf("b", "n", "m1", "m2", "a"), listOf(book, bare, manga1, manga2, film, show, article).filter { Part.keeps(it, "read") }.map { it.uid })
        assertEquals(listOf("f", "t"), listOf(book, manga1, film, show, article).filter { Part.keeps(it, "finn") }.map { it.uid })
        assertEquals("article", Part.kindOf(article))
    }

    @Test fun browseHoldsOnlyWhatHasAFile() {
        assertTrue(Part.hasFile(book, null, "read"))
        assertFalse(Part.hasFile(bare, null, "read"))
        assertTrue("before the server said, every film shows", Part.hasFile(film, null, "finn"))
        assertFalse(Part.hasFile(film, setOf("t"), "finn"))
        assertTrue(Part.hasFile(show, setOf("t"), "finn"))
    }

    @Test fun readingFillsItselfAndNothingIsPlannedByBeingThere() {
        assertTrue(Part.inHand(book.copy(status = "current")))
        assertTrue("opened and not finished", Part.inHand(book.copy(read_fraction = 0.4)))
        assertFalse("planned is Curotrack's", Part.inHand(book.copy(status = "planned")))
        assertFalse("a downloaded book has no status", Part.inHand(book))
        assertFalse(Part.inHand(book.copy(status = "finished", read_fraction = 0.4)))
        assertTrue("an episode watched", Part.inHand(show, setOf("t")))
    }

    @Test fun aSeriesIsOneTile() {
        val tiles = Part.tiles(listOf(manga2, book, manga1))
        assertEquals(listOf("series:Berserk", "b"), tiles.map { it.key })
        assertEquals(listOf("m1", "m2"), (tiles[0] as Part.Tile.Run).items.map { it.uid })
        assertEquals("one volume alone stays an entry", listOf("m1"), Part.tiles(listOf(manga1)).map { it.key })
    }
}
