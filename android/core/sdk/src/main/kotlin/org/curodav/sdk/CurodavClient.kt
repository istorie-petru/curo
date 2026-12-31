package org.curodav.sdk

import io.ktor.client.HttpClient
import io.ktor.client.call.body
import io.ktor.client.engine.okhttp.OkHttp
import io.ktor.client.plugins.contentnegotiation.ContentNegotiation
import io.ktor.client.request.get
import io.ktor.client.request.prepareGet
import io.ktor.client.statement.bodyAsChannel
import io.ktor.utils.io.jvm.javaio.copyTo
import io.ktor.client.request.header
import io.ktor.client.request.parameter
import io.ktor.client.request.delete
import io.ktor.client.request.forms.formData
import io.ktor.client.request.forms.submitFormWithBinaryData
import io.ktor.client.request.post
import io.ktor.client.request.put
import io.ktor.client.request.setBody
import io.ktor.client.statement.HttpResponse
import io.ktor.client.statement.bodyAsText
import io.ktor.http.ContentType
import io.ktor.http.Headers
import io.ktor.http.HttpHeaders
import io.ktor.http.contentType
import io.ktor.http.isSuccess
import io.ktor.serialization.kotlinx.json.json
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import org.curodav.sdk.api.api

/** Server address plus the Bearer token (`cdv_...`) issued in Settings > Connections. */
data class Connection(val baseUrl: String, val token: String)

/** The connection in a pairing link, `curo://pair?url=...&token=...` as Settings > Connections writes it, or null. */
fun pairingConnection(link: String): Connection? {
    val text = link.trim()
    if (!text.startsWith("curo://pair?")) return null
    val values = text.substringAfter('?').split('&').mapNotNull { part ->
        val value = runCatching { java.net.URLDecoder.decode(part.substringAfter('=', ""), "UTF-8") }.getOrNull() ?: return@mapNotNull null
        part.substringBefore('=') to value
    }.toMap()
    val url = values["url"].orEmpty()
    val token = values["token"].orEmpty()
    return if ((url.startsWith("https://") || url.startsWith("http://")) && token.startsWith("cdv_")) Connection(url, token) else null
}

class ApiException(val status: Int, message: String) : Exception(message)

/** Entry point of the Curodav SDK. Apps talk to the server only through this class. */
class CurodavClient(private val connection: Connection, engine: io.ktor.client.engine.HttpClientEngine = defaultEngine()) {
    companion object {
        /** OkHttp with the app's kept answers ([ResponseCache]) in front, so pages seen once still open while the server is away. */
        fun defaultEngine(): io.ktor.client.engine.HttpClientEngine = OkHttp.create { ResponseCache.shared?.let { addInterceptor(it) } }
    }

    internal val http = HttpClient(engine) {
        install(ContentNegotiation) { json(Json { ignoreUnknownKeys = true }) }
    }

    internal fun url(path: String): String {
        addressProblem(connection.baseUrl)?.let { throw AddressRefused(it) }
        return connection.baseUrl.trimEnd('/') + "/api/v1/" + path.trimStart('/')
    }

    /**
     * Every answer passes here: a tunnel's 502 to 530 or a web page where JSON belongs means the server cannot be reached
     * ([ServerUnreachable], an IOException), any other failure is an [ApiException] with the server's status.
     */
    internal suspend fun check(response: HttpResponse): HttpResponse {
        if (Reach.unreachable(response.status.value, response.headers[HttpHeaders.ContentType], response.call.request.url.encodedPath))
            throw ServerUnreachable(response.status.value)
        if (!response.status.isSuccess()) throw ApiException(response.status.value, response.bodyAsText())
        return response
    }

    /** Raw JSON of GET /api/v1/<path>. */
    suspend fun get(path: String): String = check(http.get(url(path)) { auth() }).bodyAsText()

    /** The header a request for this server's pictures and streams must carry. */
    val authorization get() = "Bearer ${connection.token}"

    internal fun authorize(request: io.ktor.client.request.HttpRequestBuilder) { request.header(HttpHeaders.Authorization, "Bearer ${connection.token}") }

    private fun io.ktor.client.request.HttpRequestBuilder.auth() = authorize(this)

    // Files go through the generated client; an upload and a download keep their own calls (the upload sends the name as
    // given, the download streams to disk).

    suspend fun listFiles(path: String = ""): FolderListing = reshape(api.listFiles(path), org.curodav.sdk.api.FileFolder.serializer(), FolderListing.serializer())

    suspend fun searchFiles(query: String): List<FileItem> = api.searchFiles(query).items.map { it.kept() }

    suspend fun recent(limit: Int = 50): List<FileItem> = api.recentFiles(limit.toLong()).items.map { it.kept() }

    /** A small JPEG or PNG of a picture, at most `size` pixels on the longer side. */
    suspend fun thumbnail(path: String, size: Int = 256): ByteArray = api.fileThumbnail(path, size.toLong())

    suspend fun readText(path: String): String = api.fileContent(path).decodeToString()

    suspend fun saveText(path: String, text: String) { api.saveFile(path, org.curodav.sdk.api.FileTextBody(text)) }

    suspend fun newFolder(parent: String, name: String): FileItem = api.newFolder(org.curodav.sdk.api.FileNameBody(parent, name)).kept()

    suspend fun rename(path: String, name: String): FileItem = api.renameFile(org.curodav.sdk.api.FileNameBody(path, name)).kept()

    suspend fun move(path: String, to: String): FileItem = api.moveFile(org.curodav.sdk.api.FileMoveBody(path, to)).kept()

    /** Moves to the server trash; the returned id restores it. */
    suspend fun delete(path: String): DeleteResult = DeleteResult(api.deleteFile(path).trash_id)

    suspend fun trash(): List<TrashItem> = api.trash().items.map { TrashItem(it.id, it.name, it.type, it.size, it.deleted, it.origin) }

    suspend fun restore(trashId: String): FileItem = api.trashRestore(org.curodav.sdk.api.TrashBody(trashId)).kept()

    suspend fun purge(trashId: String) { api.trashPurge(trashId) }

    /** Uploads one file; returns false when it was skipped because the name was taken and `conflict` is Skip. */
    suspend fun upload(folder: String, name: String, bytes: ByteArray, mime: String = "application/octet-stream", conflict: Conflict = Conflict.KeepBoth): Boolean {
        val text = check(http.submitFormWithBinaryData(url("files/upload"), formData {
            append("path", folder)
            append("conflict", conflict.wire)
            append("file", bytes, Headers.build {
                append(HttpHeaders.ContentType, mime)
                append(HttpHeaders.ContentDisposition, "filename=\"$name\"")
            })
        }) { auth() }).bodyAsText()
        return !text.contains("\"skipped\"")
    }

    /** The file's bytes, for images and small files; anything else goes through [download]. */
    suspend fun readBytes(path: String): ByteArray = api.fileContent(path)

    /** Streams the file to [target] in pieces, so a large file never sits in memory; a broken transfer leaves no file. */
    suspend fun download(path: String, target: java.io.File) {
        val part = java.io.File(target.path + ".part")
        try {
            http.prepareGet(url("files/content")) { auth(); parameter("path", path) }.execute { response ->
                check(response)
                part.outputStream().use { out -> response.bodyAsChannel().copyTo(out) }
            }
            if (!part.renameTo(target)) { target.delete(); part.renameTo(target) }
        } finally { part.delete() }
    }

    /**
     * Streams [address] into [target] through a part file that outlives a broken transfer: the next try asks only for the rest (a
     * Range ask), with the ETag the server gave in If-Range, so a file changed on the server meanwhile comes whole again instead of
     * being glued to the old start (2026-12-31: a film cut off at 90% began again at zero). The file appears only when it is whole.
     */
    internal suspend fun fetchResumable(address: String, target: java.io.File, request: io.ktor.client.request.HttpRequestBuilder.() -> Unit = {}) {
        val part = java.io.File(target.path + ".part")
        val tag = java.io.File(target.path + ".part.etag")
        val have = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
            target.parentFile?.mkdirs()
            if (part.exists() && tag.exists()) part.length() else 0L
        }
        val etag = if (have > 0) kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) { tag.readText() } else ""
        http.prepareGet(address) { auth(); request(); if (have > 0) { header(HttpHeaders.Range, "bytes=$have-"); header(HttpHeaders.IfRange, etag) } }.execute { response ->
            if (have > 0 && response.status.value == 416) {
                kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) { part.delete(); tag.delete() }
                throw java.io.IOException("The kept part no longer fits")
            }
            check(response)
            val append = have > 0 && response.status.value == 206
            kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                // Without an ETag a part could not be told from a changed file, so it is not resumed.
                response.headers[HttpHeaders.ETag]?.let { tag.writeText(it) } ?: tag.delete()
                java.io.FileOutputStream(part, append).use { out -> response.bodyAsChannel().copyTo(out) }
                if (!part.renameTo(target)) throw java.io.IOException("Could not keep the file")
                tag.delete()
            }
        }
    }

    fun close() = http.close()
}
