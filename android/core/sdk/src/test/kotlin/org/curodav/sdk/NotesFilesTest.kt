package org.curodav.sdk

import io.ktor.client.engine.mock.MockEngine
import io.ktor.client.engine.mock.respond
import io.ktor.http.HttpHeaders
import io.ktor.http.HttpStatusCode
import io.ktor.http.headersOf
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Test

/** The notebook and file calls over the generated client answer as the hand-written ones did. */
class NotesFilesTest {
    private val json = headersOf(HttpHeaders.ContentType, "application/json")
    private val sent = mutableListOf<String>()
    private fun client(status: HttpStatusCode = HttpStatusCode.OK, answer: String) = CurodavClient(Connection("http://s", "t"), MockEngine { r ->
        sent += "${r.method.value} ${r.url.encodedPath} ${r.headers[HttpHeaders.IfMatch].orEmpty()}".trim()
        respond(answer, status, json)
    })

    @Test fun `a space without a colour has none, not an empty one`() = runTest {
        val index = client(answer = """{"notes":[{"uid":"n","title":"A"}],"spaces":[{"name":"Home","tags":["x"],"color":""},{"name":"Work","color":"#f00"}]}""").notebookIndex()
        assertNull(index.spaces[0].color)
        assertEquals("#f00", index.spaces[1].color)
        assertEquals("A", index.notes.single().title)
    }

    @Test fun `a source the library already has is told apart`() = runTest {
        val c = client(HttpStatusCode.Conflict, """{"detail":{"message":"Same Book (2020)"}}""")
        val e = assertThrows(DuplicateSource::class.java) { kotlinx.coroutines.runBlocking { c.saveSource("s", JsonObject(mapOf("title" to JsonPrimitive("Same Book"))), false) } }
        assertEquals("Same Book (2020)", e.existing)
    }

    @Test fun `a file change made from a copy names that copy`() = runTest {
        val c = client(answer = """{"name":"b.txt","path":"Home/b.txt","type":"file"}""")
        assertEquals("Home/b.txt", c.renameSeen("Home/a.txt", "b.txt", "2026-12-23T10:00:00").path)
        assertEquals("POST /api/v1/files/rename \"2026-12-23T10:00:00\"", sent.last())
    }
}
