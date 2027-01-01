package org.curodav.feeds

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import org.curodav.design.TestWords
import org.curodav.feeds.data.Block
import org.curodav.feeds.data.Blocks
import org.curodav.feeds.data.Kind
import org.curodav.feeds.data.Kinds
import org.curodav.feeds.data.Opens
import org.curodav.feeds.data.Pictures
import org.curodav.feeds.data.Span
import org.curodav.sdk.api.FeedCollection
import org.curodav.sdk.api.FeedItem
import org.curodav.sdk.api.FeedSource
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Each kind of feed its own way on the phone, as on the web (István 2026-12-31): what opens what, pins, collections, the whole text. */
class KindsTest {
    init { TestWords.speak(R.string::class.java) }

    @Test fun eachKindOpensItsOwnWay() {
        assertEquals(Opens.Site, Kinds.opens(FeedItem("v", shape = "videos", pictures = 1)))
        assertEquals(Opens.Pictures, Kinds.opens(FeedItem("p", shape = "pictures", pictures = 3)))
        assertEquals("a picture feed's article without pictures is read", Opens.Reader, Kinds.opens(FeedItem("p", shape = "pictures")))
        assertEquals(Opens.Pages, Kinds.opens(FeedItem("e", shape = "episodes", pictures = 12)))
        assertEquals("a text episode is read in the reader", Opens.Reader, Kinds.opens(FeedItem("e", shape = "episodes")))
        assertEquals(Opens.Reader, Kinds.opens(FeedItem("a", shape = "articles", pictures = 2)))
        assertEquals(Opens.Reader, Kinds.opens(FeedItem("x", shape = "posts")))
        assertEquals("an older server sends no shape: an article", Kind.Articles, Kinds.of(FeedItem("old")))
    }

    @Test fun pinnedFeedsComeFirstAndPodcastsStayOnTheWeb() {
        val sources = listOf(FeedSource("b", title = "beta"), FeedSource("a", title = "Alpha"), FeedSource("z", title = "Zed", pinned = true),
            FeedSource("p", title = "A podcast", shape = "podcast"), FeedSource("t", title = "Toon", shape = "episodes"))
        assertEquals(listOf("z", "a", "b", "t"), Kinds.ordered(sources).map { it.uid })
        assertEquals(listOf(Kind.Articles, Kind.Episodes), Kinds.present(sources))
    }

    @Test fun aCollectionGathersPickedAndKeywordFeedsAndIsListedOnlyWithOneShown() {
        val sources = listOf(FeedSource("a"), FeedSource("p", shape = "podcast"))
        val both = FeedCollection("c1", sources = listOf("a"), by_keyword = listOf("p"))
        val podcasts = FeedCollection("c2", by_keyword = listOf("p"))
        assertEquals(setOf("a", "p"), Kinds.members(both))
        assertEquals(listOf("c1"), Kinds.collections(listOf(both, podcasts), sources).map { it.uid })
    }

    @Test fun episodesKnowTheirNeighboursInTheirFeed() {
        val items = listOf(FeedItem("e2", source = "t", published = "2026-12-05T10:00:00"), FeedItem("e1", source = "t", published = "2026-12-04T10:00:00"),
            FeedItem("x", source = "other", published = "2026-12-04T12:00:00"), FeedItem("e3", source = "t", published = "2026-12-06T10:00:00"))
        val (before, after) = Kinds.neighbours(items, items[0])
        assertEquals("e1", before?.uid)
        assertEquals("e3", after?.uid)
        assertNull(Kinds.neighbours(items, items[3]).second)
    }

    @Test fun theScrollReaderKeepsItsPlaceAsAShare() {
        assertEquals(0.5, Kinds.place(5, 0f, 10), 1e-9)
        assertEquals(0.55, Kinds.place(5, 0.5f, 10), 1e-6)
        assertEquals(0.0, Kinds.place(3, 0f, 0), 1e-9)
        assertEquals(5 to 0.5f, Kinds.startAt(0.55, 10).let { it.first to (Math.round(it.second * 10) / 10f) })
        assertEquals("the end opens the last page", 9, Kinds.startAt(1.0, 10).first)
        assertEquals(0 to 0f, Kinds.startAt(0.0, 10))
    }

    @Test fun zoomStepsGoFromHalfToThreeTimes() {
        assertEquals(1.25f, Kinds.zoomStep(1f, 1))
        assertEquals(0.75f, Kinds.zoomStep(1f, -1))
        assertEquals("a pinch between steps goes to the next one", 1.5f, Kinds.zoomStep(1.3f, 1))
        assertEquals(1.25f, Kinds.zoomStep(1.3f, -1))
        assertEquals(3f, Kinds.zoomStep(3f, 1))
        assertEquals(0.5f, Kinds.zoomStep(0.5f, -1))
    }

    @Test fun picturesComeThroughCuro() {
        assertEquals("https://curo.example/api/v1/feeds/items/a%20b/pictures/2", Pictures.url("https://curo.example/", "a b", 2))
        assertEquals("https://curo.example/api/v1/feeds/f1/picture", Pictures.url("https://curo.example", "f1", -1))
        assertEquals("png", Pictures.extension(byteArrayOf(0x89.toByte(), 0x50, 0x4E, 0x47)))
        assertEquals("jpg", Pictures.extension(byteArrayOf(0xFF.toByte(), 0xD8.toByte(), 0xFF.toByte(), 0xE0.toByte())))
    }

    private fun tree(text: String) = (Json.parseToJsonElement(text) as JsonArray).toList()

    @Test fun theWholeTextBecomesBlocksAndNeverMarkup() {
        val blocks = Blocks.read(tree("""[["h2",{},["On archives"]],["p",{},["Archives keep ",["strong",{},["more"]]," than ",["a",{"href":"https://a.example"},["they show"]],"."]],
            ["p",{},[["img",{"n":0,"alt":"A box"},[]]]],["blockquote",{},[["p",{},["Quoted"]]]],["ul",{},[["li",{},["one"]],["li",{},["two"]]]],
            ["pre",{},[["code",{},["x = 1\n"]]]],["hr",{},[]],"loose <b>text</b>",["a",{"href":"javascript:steal()"},["no"]],["script",{},["steal()"]]]"""))
        assertEquals(Block.Heading(2, listOf(Span("On archives"))), blocks[0])
        assertEquals(listOf(Span("Archives keep "), Span("more", strong = true), Span(" than "), Span("they show", link = "https://a.example"), Span(".")), (blocks[1] as Block.Para).text)
        assertEquals(Block.Picture(0, "A box"), blocks[2])
        assertEquals(Block.Quote(listOf(Block.Para(listOf(Span("Quoted"))))), blocks[3])
        assertEquals(2, (blocks[4] as Block.Items).items.size)
        assertEquals(Block.Code("x = 1"), blocks[5])
        assertEquals(Block.Rule, blocks[6])
        val loose = blocks[7] as Block.Para
        assertEquals("markup in text stays text", "loose <b>text</b>", loose.text.first().text)
        assertTrue("a link that is not http(s) is plain text", loose.text.none { it.link.startsWith("javascript") })
        assertEquals("loose <b>text</b> no steal()", Blocks.plain(tree("""["loose <b>text</b>",["a",{"href":"javascript:steal()"},["no"]],["script",{},["steal()"]]]""")))
    }

    @Test fun aParagraphKeepsItsPicturesAfterItsText() {
        val blocks = Blocks.read(tree("""[["p",{},["Episode two.",["img",{"n":3},[]]]],["table",{},[["tr",{},[["th",{},["A"]],["td",{},["B"]]]]]]]"""))
        assertEquals(listOf(Block.Para(listOf(Span("Episode two."))), Block.Picture(3, "")), blocks.take(2))
        assertEquals(listOf(listOf(listOf(Span("A", strong = true)), listOf(Span("B")))), (blocks[2] as Block.Table).rows)
    }

    @Test fun eachKindAndPaceHasItsWords() {
        assertEquals("Pictures", kindName(Kind.Pictures))
        assertEquals("Every hour", paceName(60))
        assertEquals("By itself", paceName(0))
        assertEquals(Kinds.paces.size, Kinds.paces.map { paceName(it) }.distinct().size)
    }
}
