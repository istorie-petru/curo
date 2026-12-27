package org.curodav.sdk

import io.ktor.client.engine.mock.MockEngine
import io.ktor.client.engine.mock.respond
import io.ktor.client.engine.okhttp.OkHttp
import io.ktor.http.HttpHeaders
import io.ktor.http.HttpStatusCode
import io.ktor.http.headersOf
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import okhttp3.Interceptor
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

/** AN-11: every way of the server being away is one calm state; seen pages stay readable; offline changes wait in order. */
class OfflineTest {
    private val json = headersOf(HttpHeaders.ContentType, "application/json")
    private val page = headersOf(HttpHeaders.ContentType, "text/html; charset=UTF-8")
    private val connection = Connection("https://example.org", "cdv_x")

    private suspend fun failure(engine: MockEngine): Throwable =
        try { CurodavClient(connection, engine).listFiles("Home"); fail("expected a failure"); throw AssertionError() } catch (e: Exception) { e }

    @Test
    fun tunnelAnswersAndWebPagesMeanTheServerCannotBeReached() = runTest {
        for (code in listOf(502, 503, 504, 520, 522, 524, 530)) {
            val e = failure(MockEngine { respond("<html>Cloudflare</html>", HttpStatusCode.fromValue(code), page) })
            assertTrue("$code", e is ServerUnreachable && e is java.io.IOException)
            assertEquals(CALM_UNREACHABLE, calmText(e))
        }
        // A captive portal or tunnel page that says 200 is not the server's JSON either.
        assertTrue(failure(MockEngine { respond("<!doctype html><title>Sign in</title>", HttpStatusCode.OK, page) }) is ServerUnreachable)
        // The server's own refusals keep their status.
        val refused = failure(MockEngine { respond("""{"detail":"not_found"}""", HttpStatusCode.NotFound, json) })
        assertEquals(404, (refused as ApiException).status)
        assertEquals(500, (failure(MockEngine { respond("{}", HttpStatusCode.InternalServerError, json) }) as ApiException).status)
    }

    @Test
    fun aWebPageFileIsStillAFile() = runTest {
        val text = CurodavClient(connection, MockEngine { respond("<html>mine</html>", HttpStatusCode.OK, page) }).readText("Home/page.html")
        assertEquals("<html>mine</html>", text)
    }

    @Test
    fun calmTextNeverShowsCodesOrPages() {
        assertEquals(CALM_UNREACHABLE, calmText(java.net.UnknownHostException("cdv.example: no address")))
        assertEquals(CALM_UNREACHABLE, calmText(java.net.SocketTimeoutException("timeout")))
        assertEquals("Something went wrong", calmText(ApiException(500, "<html><body>Internal Server Error</body></html>")))
        assertEquals("Something went wrong", calmText(ApiException(422, """{"detail":"bad_date"}""")))
        assertEquals("That name is taken already", calmText(ApiException(409, """{"detail":"That name is taken already"}""")))
        assertEquals("Something went wrong", calmText(IllegalStateException("Expected BEGIN_OBJECT at line 1")))
        assertNull(serverSays("<html>\"message\": \"leak me please\"</html>"))
    }

    /** A pretend network behind the cache: answers with [answer], or fails like a dropped connection when it gives null. */
    private fun client(cache: ResponseCache, answer: (okhttp3.Request) -> Response?): CurodavClient {
        val network = Interceptor { chain -> answer(chain.request()) ?: throw java.net.ConnectException("Failed to connect") }
        val http = OkHttpClient.Builder().addInterceptor(cache).addInterceptor(network).build()
        return CurodavClient(connection, OkHttp.create { preconfigured = http })
    }

    private fun reply(request: okhttp3.Request, code: Int, body: String, type: String) = Response.Builder().request(request).protocol(Protocol.HTTP_1_1)
        .code(code).message("x").header("Content-Type", type).body(body.toResponseBody(type.toMediaType())).build()

    @Test
    fun seenPagesOpenWhileTheServerIsAway() = runTest {
        val dir = kotlin.io.path.createTempDirectory().toFile()
        val cache = ResponseCache(dir)
        var mode = "up"
        val c = client(cache) { r ->
            when (mode) {
                "up" -> reply(r, 200, """{"path":"Home","items":[{"name":"a.txt","path":"Home/a.txt","type":"file"}]}""", "application/json")
                "tunnel" -> reply(r, 530, "<html>Error 1033</html>", "text/html")
                else -> null
            }
        }
        assertEquals("a.txt", c.listFiles("Home").items.single().name)
        assertFalse(ServerReach.unreachable.value)
        for (m in listOf("down", "tunnel")) {
            mode = m
            assertEquals(m, "a.txt", c.listFiles("Home").items.single().name)
            assertTrue(m, ServerReach.unreachable.value)
        }
        // Never seen: the calm failure, not a page.
        try { c.listFiles("Elsewhere"); fail() } catch (e: java.io.IOException) { assertEquals(CALM_UNREACHABLE, calmText(e)) }
        mode = "up"
        c.listFiles("Home")
        assertFalse(ServerReach.unreachable.value)
        // Signing out forgets every kept answer.
        cache.clear(); mode = "down"
        try { c.listFiles("Home"); fail() } catch (_: java.io.IOException) {}
        dir.deleteRecursively()
    }

    @Test
    fun onlyGoodJsonReadsAreKept() = runTest {
        val dir = kotlin.io.path.createTempDirectory().toFile()
        // Saving answers the file as JSON, which is no read and is not kept either.
        val c = client(ResponseCache(dir)) { r -> if (r.method == "PUT") reply(r, 200, """{"path":"Home/b.txt"}""", "application/json") else reply(r, 200, "plain bytes", "application/octet-stream") }
        c.readBytes("Home/a.bin")
        c.saveText("Home/b.txt", "x")
        assertEquals(0, dir.listFiles()!!.size)
        dir.deleteRecursively()
    }

    @Test
    fun outboxSendsInOrderKeepsWhatFailsAndDropsRefusals() = runTest {
        val file = java.io.File(kotlin.io.path.createTempDirectory().toFile(), "outbox.json")
        val box = Outbox(file)
        box.add("favourite", "a.flac", buildJsonObject { put("on", true) })
        box.add("playlist", "p1", buildJsonObject { put("name", "Road") }, replacing = false)
        box.add("favourite", "a.flac", buildJsonObject { put("on", false) })
        box.add("status", "bad", buildJsonObject { put("status", "x") })
        // Ten taps on one heart are one change, and it moves to the end: the order is the order things were last done in.
        assertEquals(listOf("playlist", "favourite", "status"), box.changes.value.map { it.kind })
        assertEquals("false", box.of("favourite").single().body["on"].toString())
        // A dropped connection stops the round; nothing is lost and the file keeps it across restarts.
        assertEquals(0, box.send { throw java.net.SocketTimeoutException() })
        assertEquals(3, Outbox(file).waiting)
        val sent = mutableListOf<String>()
        val refused = box.send { ch -> if (ch.key == "bad") throw ApiException(422, "{}"); sent += ch.kind }
        assertEquals(listOf("playlist", "favourite"), sent)
        assertEquals(1, refused)
        assertEquals(0, Outbox(file).waiting)
        // A token the server stopped taking keeps the change for after pairing again.
        box.add("favourite", "b.flac")
        box.send { throw ApiException(401, "{}") }
        assertEquals(1, box.waiting)
        file.parentFile!!.deleteRecursively()
    }
}
