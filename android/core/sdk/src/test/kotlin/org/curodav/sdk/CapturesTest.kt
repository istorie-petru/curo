package org.curodav.sdk

import io.ktor.client.engine.mock.MockEngine
import io.ktor.client.engine.mock.respond
import io.ktor.client.engine.mock.toByteArray
import io.ktor.http.HttpHeaders
import io.ktor.http.HttpStatusCode
import io.ktor.http.headersOf
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

class CapturesTest {
    private val json = headersOf(HttpHeaders.ContentType, "application/json")

    @Test
    fun aPhoneSignsInWithItsOwnAccountAndNoToken() = runTest {
        var sent = ""; var auth: String? = "x"
        val signed = captureSignIn("http://s", "ana", "secret", device = "Pixel 8", engine = MockEngine { request ->
            sent = String(request.body.toByteArray()); auth = request.headers[HttpHeaders.Authorization]
            respond("""{"token":"cdvd_abc","account":{"id":2,"username":"ana","name":"Ana"}}""", headers = json)
        })
        assertEquals("cdvd_abc", signed.token); assertEquals("Ana", signed.account.name)
        assertTrue(sent.contains("\"device\":\"Pixel 8\"")); assertEquals(null, auth)
    }

    @Test
    fun theTwoStepCodeIsAskedForAndAWrongPasswordIsNot() = runTest {
        suspend fun answer(error: String, status: HttpStatusCode = HttpStatusCode.Unauthorized) =
            runCatching { captureSignIn("http://s", "ana", "p", engine = MockEngine { respond("""{"detail":{"error":"$error"}}""", status, json) }) }.exceptionOrNull()
        assertEquals(false, (answer("code_needed") as CaptureCodeNeeded).wrong)
        assertEquals(true, (answer("wrong_code") as CaptureCodeNeeded).wrong)
        assertEquals(401, (answer("wrong") as ApiException).status)
        assertEquals(429, (answer("rate_limited", HttpStatusCode.TooManyRequests) as ApiException).status)
    }

    @Test
    fun sharedAlbumsAndPeopleSuggestionsRead() = runTest {
        val client = CurodavClient(Connection("http://s", "cdvd_x"), MockEngine { request ->
            when (request.url.encodedPath) {
                "/api/v1/captures/albums" -> respond("""{"albums":[{"uid":"a","name":"Wedding","role":"contributor","owner_name":"Ana","count":3}]}""", headers = json)
                "/api/v1/captures/suggest" -> respond("""{"groups":[{"kind":"person","title":"People","entries":[{"label":"Ion","filter":{"person":7},"count":2,"face":11}]}]}""", headers = json)
                else -> { fail(request.url.encodedPath); respond("") }
            }
        })
        val album = client.captureAlbums().single()
        assertTrue(album.fillable && !album.mine); assertEquals("Ana", album.owner_name)
        val entry = client.captureSuggest("io").single().entries.single()
        assertEquals(mapOf("person" to "7"), entry.filter); assertEquals(11, entry.face)
    }
}
