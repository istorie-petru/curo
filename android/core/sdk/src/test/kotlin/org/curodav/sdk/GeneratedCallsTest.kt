package org.curodav.sdk

import io.ktor.client.engine.mock.MockEngine
import io.ktor.client.engine.mock.respond
import io.ktor.client.request.HttpRequestData
import io.ktor.http.HttpHeaders
import io.ktor.http.HttpStatusCode
import io.ktor.http.headersOf
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** The calls that left their hand-written requests for the generated client (MG-5) ask the same and keep what the apps read. */
class GeneratedCallsTest {
    private val json = headersOf(HttpHeaders.ContentType, "application/json")
    private val asked = mutableListOf<HttpRequestData>()

    private fun client(answer: String) = CurodavClient(Connection("https://example.org/", "cdv_x"), MockEngine { request ->
        asked += request
        respond(answer, HttpStatusCode.OK, json)
    })

    @Test
    fun aSavedNoteThatWasNotMergedSaysSo() = runTest {
        val saved = client("""{"uid":"n1","revision":"r2","blocks":[{"type":"paragraph","data":{"text":"a"},"id":"b1"}],"merged_into":""}""")
            .saveNote("n1", buildJsonObject { put("title", "T") })
        assertNull(saved.merged_into)
        assertEquals("b1", saved.blocks.single().let { (it as kotlinx.serialization.json.JsonObject)["id"].toString().trim('"') })
        assertEquals("PUT", asked.single().method.value)
        assertEquals("""{"title":"T"}""", String((asked.single().body as io.ktor.http.content.TextContent).bytes()))
    }

    @Test
    fun aJournalWeekMergedIntoAnotherNoteNamesIt() = runTest {
        assertEquals("n0", client("""{"uid":"n1","merged_into":"n0"}""").saveNote("n1", buildJsonObject { put("title", "T") }).merged_into)
    }

    @Test
    fun picturesAskWithTheirVersionSoACacheKeepsThem() = runTest {
        client("").contactPhoto("c1", "7")
        client("").profilePicture("avatar", "3")
        assertEquals(listOf("/api/v1/contacts/c1/photo?v=7", "/api/v1/profile/avatar?v=3"), asked.map { it.url.encodedPathAndQuery })
    }

    @Test
    fun aNotePictureKnowsWhatItIsFromItsBytes() {
        assertEquals("image/png", pictureType(byteArrayOf(0x89.toByte(), 0x50, 0x4e, 0x47, 0x0d)))
        assertEquals("image/gif", pictureType("GIF89a".toByteArray()))
        assertEquals("image/webp", pictureType("RIFF0000WEBPVP8 ".toByteArray()))
        assertEquals("image/jpeg", pictureType(byteArrayOf(0xff.toByte(), 0xd8.toByte(), 0xff.toByte())))
    }

    @Test
    fun songsAndVideosAreNamedByTheirUid() {
        val track = Track(4, "a.mp3", uid = "t-4", version = 2)
        val c = CurodavClient(Connection("https://example.org/", "cdv_x"))
        assertEquals("https://example.org/api/v1/media/music/tracks/t-4/stream?v=2", c.streamUrl(track))
        assertEquals("4", Track(4, "a.mp3").ref) // a copy kept before the uid came
        assertEquals("https://example.org/api/v1/media/videos/v-9/file", c.videoUrl(VideoFile(9, uid = "v-9").ref, original = false))
    }
}
