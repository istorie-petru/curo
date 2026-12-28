package org.curodav.plack

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.curodav.sdk.Highlight
import org.curodav.sdk.api.Catalogue
import org.curodav.sdk.api.HighlightBody
import org.curodav.sdk.api.MediaTrackingBody
import org.curodav.sdk.api.VideoDetail
import org.curodav.sdk.body
import org.curodav.sdk.kept
import org.curodav.sdk.ratingBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** The generated client's answers become what Plack keeps, and its bodies send what the hand-written calls sent. */
class GeneratedClientTest {
    private val json = Json { ignoreUnknownKeys = true; coerceInputValues = true }

    @Test fun `an emptied highlight note is sent as cleared`() {
        val body = json.parseToJsonElement(json.encodeToString(HighlightBody.serializer(), Highlight("h", 2, "epubcfi(/6/4)", "Words", "", "green").body())).jsonObject
        assertEquals("\"\"", body["note"].toString())
        assertEquals("\"h\"", body["uid"].toString())
    }

    @Test fun `a rating and its criteria go as the server reads them, left out when not given`() {
        val body = json.parseToJsonElement(json.encodeToString(MediaTrackingBody.serializer(), ratingBody(4.5, mapOf("Plot" to 3.0)))).jsonObject
        assertEquals("4.5", body["rating"].toString())
        assertEquals("{\"Plot\":3.0}", body["criteria"].toString())
        assertEquals(emptySet<String>(), json.parseToJsonElement(json.encodeToString(MediaTrackingBody.serializer(), ratingBody(null, emptyMap()))).jsonObject.keys)
    }

    @Test fun `the catalogue and a video become what Plack keeps`() {
        val catalogue = json.decodeFromString(Catalogue.serializer(), """{"items":[{"uid":"b","type":"book","title":"T","verb":"read","unit":"pages","progress":40,
            "progress_total":300,"score":null,"files":[{"edition":"e","format":"epub"}],"read_fraction":0.25,"read_at":null}],"cursor":"c","partial":true,"removed":["x"]}""").kept()
        val item = catalogue.items.single()
        assertEquals(40, item.progress)
        assertNull(item.score)
        assertNull(item.read_at)
        assertEquals(0.25, item.read_fraction!!, 0.0)
        assertEquals("epub", item.files.single().format)
        assertEquals(listOf("x"), catalogue.removed)
        val video = json.decodeFromString(VideoDetail.serializer(), """{"id":12,"uid":"v-12","kind":"episode","season":2,"episode":3,"play":"repack","subtitles":[{"id":"file-0","label":"English"}],"state":"running"}""").kept()
        assertEquals(12, video.id)
        assertEquals("v-12", video.ref)
        assertEquals("running", video.state)
        assertEquals("English", video.subtitles.single().label)
    }
}
