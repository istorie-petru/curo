package org.curodav.sdk.api

import io.ktor.client.engine.mock.MockEngine
import io.ktor.client.engine.mock.respond
import io.ktor.client.engine.mock.toByteArray
import io.ktor.http.HttpHeaders
import io.ktor.http.HttpStatusCode
import io.ktor.http.headersOf
import kotlinx.coroutines.test.runTest
import org.curodav.sdk.ApiException
import org.curodav.sdk.Connection
import org.curodav.sdk.CurodavClient
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ApiCallsTest {
    private val asked = mutableListOf<String>()
    private var sent = ""
    private var match: String? = null

    private fun client(answer: String, status: HttpStatusCode = HttpStatusCode.OK) = CurodavClient(Connection("https://home.example", "cdv_x"), MockEngine { request ->
        asked += "${request.method.value} ${request.url.encodedPathAndQuery} ${request.headers[HttpHeaders.Authorization]}"
        match = request.headers[HttpHeaders.IfMatch]
        sent = String(request.body.toByteArray())
        respond(answer, status, headersOf(HttpHeaders.ContentType, "application/json"))
    }).api

    @Test
    fun aCallIsTypedAndForgivesWhatItDoesNotKnow() = runTest {
        val got = client("""{"tracks":[{"id":3,"uid":"00ff","title":null,"duration":61,"new_field":[1]}]}""").musicLibrary()
        assertEquals("GET /api/v1/media/music/library Bearer cdv_x", asked.single())
        assertEquals("00ff", got.tracks.single().uid)
        assertEquals("", got.tracks.single().title)
        assertEquals(61.0, got.tracks.single().duration, 0.0)
        assertTrue(got.tracks.single().artists.isEmpty())
    }

    @Test
    fun addressesAreWrittenSafely() = runTest {
        client("{}").financeDeleteLimit("food/out & more", currency = "EUR")
        assertEquals("DELETE /api/v1/finance/limits/food%2Fout%20&%20more?currency=EUR Bearer cdv_x", asked.single())
    }

    @Test
    fun aBodySendsWhatIsSetAndLeavesTheRestOut() = runTest {
        client("{}").financeSetLimit(MoneyLimitBody(tag = "food", amount = 5))
        assertEquals("""{"tag":"food","amount":5}""", sent)
        client("{}").changeTask("t", TaskBody(status = "done", tags = emptyList()))
        assertEquals("""{"status":"done","tags":[]}""", sent)
        client("{}").musicSetGenreList(MusicGenresBody(genres = null))
        assertEquals("""{"genres":null}""", sent)
    }

    @Test
    fun aChangeCanSayWhichCopyItWasMadeFrom() = runTest {
        client("{}").deleteTask("t", if_match = "2026-12-21T10:00:00+02:00")
        assertEquals("2026-12-21T10:00:00+02:00", match)
        client("{}").deleteTask("t")
        assertEquals(null, match)
        client("{}").renameFile(FileNameBody(path = "a", name = "b", expected_updated = "2026-12-21T10:00:00+02:00"))
        assertEquals("""{"path":"a","name":"b","expected_updated":"2026-12-21T10:00:00+02:00"}""", sent)
    }

    @Test
    fun aFileIsSentAsAForm() = runTest {
        client("""{"uid":"p"}""").imagesUpload(ApiFile("a.png", byteArrayOf(1, 2), "image/png"), title = "Cat")
        assertTrue(sent.contains("filename=\"a.png\"") && sent.contains("Cat"))
    }

    @Test
    fun bytesComeAsTheyAre() = runTest {
        assertArrayEquals("abc".toByteArray(), client("abc").musicCover("00ff", size = 80))
        assertEquals("GET /api/v1/media/music/tracks/00ff/cover?size=80 Bearer cdv_x", asked.single())
    }

    @Test
    fun aRefusalIsTheClientsOwnFailure() = runTest {
        val failure = runCatching { client("""{"detail":{}}""", HttpStatusCode.NotFound).getTask("nope") }.exceptionOrNull()
        assertEquals(404, (failure as ApiException).status)
    }
}
