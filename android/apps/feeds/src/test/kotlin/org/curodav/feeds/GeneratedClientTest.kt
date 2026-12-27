package org.curodav.feeds

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.curodav.feeds.data.Kept
import org.curodav.feeds.data.Links
import org.curodav.sdk.api.FeedBody
import org.curodav.sdk.api.LinkBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Test

/** The generated client's bodies send what the hand-written calls sent, and a copy kept by the older version still reads. */
class GeneratedClientTest {
    // As the generated client encodes its bodies.
    private val json = Json { ignoreUnknownKeys = true; coerceInputValues = true }
    private fun sent(body: LinkBody): JsonObject = json.parseToJsonElement(json.encodeToString(LinkBody.serializer(), body)).jsonObject

    @Test fun `an emptied title, note or keyword list is sent as cleared`() {
        val body = sent(Links.body("https://a.example", "", emptyList(), ""))
        assertEquals("\"\"", body["title"].toString())
        assertEquals("\"\"", body["note"].toString())
        assertEquals("[]", body["keywords"].toString())
    }

    @Test fun `a new link without a title leaves it out, so the server takes the page's`() {
        val body = sent(Links.body("https://a.example", "", listOf("Tech", "News"), "", new = true))
        assertFalse("title" in body)
        assertEquals("[\"Tech\",\"News\"]", body["keywords"].toString())
    }

    @Test fun `a field not changed is left out`() {
        val body = json.parseToJsonElement(json.encodeToString(FeedBody.serializer(), FeedBody(keyword = ""))).jsonObject
        assertEquals(setOf("keyword"), body.keys)
    }

    @Test fun `what the older version left out as its default reads as that default`() {
        val kept = Kept.read(json, """{"sources":[{"uid":"s1","title":"A"}],"items":[{"uid":"i1","source":"s1"}]}""")
        assertEquals("medium", kept.sources.single().importance)
        assertEquals(200L, kept.sources.single().keep_limit)
        assertEquals("medium", kept.items.single().importance)
    }

    @Test fun `a copy kept by the older version still reads`() {
        val old = """{"sources":[{"uid":"s1","url":"https://a.example/feed","title":"A","keyword":"Tech","importance":"high","keep_limit":200,"failures":3,"unread":4}],
            "items":[{"uid":"i1","source":"s1","title":"Hello","read":false,"starred":true}],
            "links":[{"uid":"l1","url":"https://b.example","keywords":["Read"],"note":"later"}],
            "marks":[{"uid":"i1","read":true}],"read":1766400000000,"sharedLinks":["https://c.example"]}"""
        val kept = Kept.read(json, old)
        assertEquals("high", kept.sources.single().importance)
        assertEquals(3L, kept.sources.single().failures)
        assertEquals(true, kept.items.single().starred)
        assertEquals(listOf("Read"), kept.links.single().keywords)
        assertEquals(listOf("https://c.example"), kept.sharedLinks)
    }
}
