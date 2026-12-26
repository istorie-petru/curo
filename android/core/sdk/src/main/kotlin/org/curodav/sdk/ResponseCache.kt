package org.curodav.sdk

import android.content.ContentProvider
import android.content.ContentValues
import android.database.Cursor
import android.net.Uri
import okhttp3.Interceptor
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import java.io.File
import java.io.IOException
import java.security.MessageDigest

/**
 * The last good JSON answer to every GET the app made, kept on the phone, and read back when the server cannot be reached, so a
 * page seen once opens offline in every app without each keeping its own copy. The server stays canonical: an answer from here
 * carries [CACHED_HEADER], and [ServerReach] says the server is away while it is shown. Nothing is kept for other requests, for
 * files and streams (not JSON), or for answers larger than [MAX_BYTES].
 */
class ResponseCache(private val folder: File, private val maxTotal: Long = 64L * 1024 * 1024) : Interceptor {
    companion object {
        const val CACHED_HEADER = "X-Curodav-Kept"
        const val MAX_BYTES = 8L * 1024 * 1024

        /** The cache of this app, set once at start by [SdkStart]; a client made in a plain JVM test has none. */
        @Volatile var shared: ResponseCache? = null
    }

    private fun key(url: String) = MessageDigest.getInstance("SHA-1").digest(url.toByteArray()).joinToString("") { "%02x".format(it) }
    private fun file(url: String) = File(folder, key(url))

    /** Each kept answer is only this app's, and is dropped with the rest when the phone is signed out. */
    fun clear() { folder.listFiles()?.forEach { it.delete() } }

    override fun intercept(chain: Interceptor.Chain): Response {
        val request = chain.request()
        if (request.method != "GET" || !request.url.encodedPath.contains("/api/v1/")) return chain.proceed(request)
        val url = request.url.toString()
        val response = try {
            chain.proceed(request)
        } catch (e: IOException) {
            // A request given up by the app is not the server being away.
            if (chain.call().isCanceled()) throw e
            ServerReach.lost()
            return kept(request, url) ?: throw e
        }
        val type = response.header("Content-Type")
        if (Reach.unreachable(response.code, type, request.url.encodedPath)) {
            ServerReach.lost()
            val old = kept(request, url) ?: return response
            response.close()
            return old
        }
        ServerReach.answered()
        if (!response.isSuccessful || type?.contains("json") != true || Reach.servesFiles(request.url.encodedPath)) return response
        val length = response.body?.contentLength() ?: -1
        if (length > MAX_BYTES) return response
        val bytes = response.peekBody(MAX_BYTES + 1).bytes()
        if (bytes.size > MAX_BYTES) return response
        runCatching { keep(url, bytes) }
        return response
    }

    private fun keep(url: String, bytes: ByteArray) {
        folder.mkdirs()
        val target = file(url)
        val part = File(target.path + ".part")
        part.writeBytes(bytes)
        if (!part.renameTo(target)) { target.delete(); part.renameTo(target) }
        trim()
    }

    private var written = 0L

    /** Keeps the folder under [maxTotal], dropping the answers read longest ago; looked at once every 50 answers kept, not on each. */
    @Synchronized private fun trim() {
        written++
        if (written % 50 != 1L) return
        val files = folder.listFiles()?.filter { it.isFile } ?: return
        var total = files.sumOf { it.length() }
        if (total <= maxTotal) return
        for (f in files.sortedBy { it.lastModified() }) { if (total <= maxTotal) break; total -= f.length(); f.delete() }
    }

    private fun kept(request: okhttp3.Request, url: String): Response? {
        val f = file(url)
        if (!f.isFile) return null
        val bytes = runCatching { f.readBytes() }.getOrNull() ?: return null
        f.setLastModified(System.currentTimeMillis())
        return Response.Builder().request(request).protocol(Protocol.HTTP_1_1).code(200).message("Kept")
            .header("Content-Type", "application/json").header(CACHED_HEADER, "1")
            .body(bytes.toResponseBody("application/json".toMediaType())).build()
    }
}

/** Starts before each app's own code: gives every client of the app the kept answers in `files/answers`. */
class SdkStart : ContentProvider() {
    override fun onCreate(): Boolean {
        val context = context?.applicationContext ?: return true
        ResponseCache.shared = ResponseCache(File(context.filesDir, "answers"))
        return true
    }
    override fun query(uri: Uri, projection: Array<out String>?, selection: String?, args: Array<out String>?, sort: String?): Cursor? = null
    override fun getType(uri: Uri): String? = null
    override fun insert(uri: Uri, values: ContentValues?): Uri? = null
    override fun delete(uri: Uri, selection: String?, args: Array<out String>?) = 0
    override fun update(uri: Uri, values: ContentValues?, selection: String?, args: Array<out String>?) = 0
}
