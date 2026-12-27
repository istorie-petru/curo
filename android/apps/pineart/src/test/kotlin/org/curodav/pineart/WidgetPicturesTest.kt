package org.curodav.pineart

import org.curodav.design.TestWords
import org.curodav.sdk.api.ArtCollection
import org.curodav.sdk.api.ArtBoard as Board
import org.curodav.sdk.api.ArtKeyword as Keyword
import org.curodav.sdk.api.ArtItem as Picture
import org.junit.Assert.assertEquals
import org.junit.Test

class WidgetPicturesTest {
    init { TestWords.speak(R.string::class.java, R.plurals::class.java) }

    private val art = ArtCollection(
        items = listOf(Picture("a", tags = listOf("sea")), Picture("b", tags = listOf("sea", "private")), Picture("c")),
        keywords = listOf(Keyword("sea"), Keyword("private", sensitive = true)),
        boards = listOf(Board("x", "Sea", items = listOf("b", "a"))),
    )

    @Test fun `a widget never shows a sensitive picture`() {
        assertEquals(listOf("a", "c"), widgetPictures(art, "").map { it.uid })
        assertEquals(listOf("a"), widgetPictures(art, "x").map { it.uid })
    }

    @Test fun `without the server the next picture on the phone takes its place`() {
        val order = listOf("a", "b", "c", "d")
        assertEquals("d", nextOnPhone(order, 1) { it == "a" || it == "d" })
        assertEquals("a", nextOnPhone(order, 2) { it == "a" })
        assertEquals(null, nextOnPhone(order, 2) { false })
        assertEquals(null, nextOnPhone(emptyList<String>(), 0) { true })
    }

    @Test fun `a board that is gone falls back to everything`() = assertEquals(listOf("a", "c"), widgetPictures(art, "gone").map { it.uid })
}
