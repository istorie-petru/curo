package org.curodav.sdk

import io.ktor.client.engine.mock.MockEngine
import io.ktor.client.engine.mock.respond
import io.ktor.http.HttpHeaders
import io.ktor.http.HttpStatusCode
import io.ktor.http.headersOf
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.fail
import org.junit.Test

class OlderCopiesTest {
    private val sent = mutableListOf<String>()
    private fun client(answer: String, status: HttpStatusCode = HttpStatusCode.OK) = CurodavClient(Connection("http://s", "t"), MockEngine { r ->
        sent += "${r.method.value} ${r.url.encodedPath} ${r.headers[HttpHeaders.IfMatch]}"
        respond(answer, status, headersOf(HttpHeaders.ContentType, "application/json"))
    })

    @Test fun `a change names the copy it was made from`() = runTest {
        client("""{"uid":"x"}""").changeEventSeen("x", JsonObject(emptyMap()), "2026-12-21T10:00:00")
        client("""{}""").deleteSeen("Home/a.txt", "m1")
        assertEquals(listOf("PATCH /api/v1/events/x \"2026-12-21T10:00:00\"", "DELETE /api/v1/files \"m1\""), sent)
    }

    @Test fun `a refusal holds the thing as it is now`() = runTest {
        val answer = """{"detail":{"error":"conflict","message":"The event changed since it was read","current":{"uid":"x","title":"Web","updated_at":"v5","new_field":1}}}"""
        try { client(answer, HttpStatusCode.Conflict).deleteEventSeen("x", "v1"); fail("not refused") }
        catch (e: ApiException) { assertEquals("Web" to "v5", e.currentEvent()!!.let { it.title to it.updated_at }) }
    }

    @Test fun `any other refusal holds nothing`() {
        assertNull(ApiException(409, """{"detail":{"error":"conflict","message":"Set by University"}}""").currentEvent())
        assertNull(ApiException(409, """{"detail":{"error":"conflict","message":"x","current":null}}""").currentTask())
        assertNull(ApiException(422, """{"detail":{"error":"invalid","message":"That name is taken"}}""").currentFile())
        assertNull(ApiException(409, "<html>").currentFile())
    }
}
