package org.curodav.design

import android.content.Context
import coil3.ImageLoader
import coil3.decode.DataSource
import coil3.disk.DiskCache
import coil3.disk.directory
import coil3.intercept.Interceptor
import coil3.network.okhttp.OkHttpNetworkFetcherFactory
import coil3.request.ErrorResult
import coil3.request.ImageResult
import coil3.request.SuccessResult
import coil3.request.crossfade
import java.io.File
import java.security.MessageDigest
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request

/**
 * The picture loader every app uses for covers and pictures from its server: the token goes with requests to [server] only (never to a
 * redirect elsewhere), and pictures are kept in [cache] on the phone so walls show without a connection. Every picture of the server
 * that was shown is also kept once in [KeptPictures] whatever size it was asked at, so a cover seen small in a list still shows in
 * the player while the server is away, and the covers of saved things ([KeptPictures.keep]) are never trimmed.
 */
fun curodavImageLoader(context: Context, server: String, authorization: () -> String, cache: String = "covers", maxBytes: Long = 256L * 1024 * 1024,
                       disk: Boolean = true): ImageLoader {
    val http = OkHttpClient.Builder().addInterceptor { chain ->
        val request = chain.request()
        val own = request.url.toString().startsWith("$server/")
        chain.proceed(if (own) request.newBuilder().header("Authorization", authorization()).build() else request)
    }.followRedirects(false).build()
    val kept = if (disk) KeptPictures(context, cache, maxBytes / 2) else null
    var loader: ImageLoader? = null
    return ImageLoader.Builder(context.applicationContext)
        .components {
            add(OkHttpNetworkFetcherFactory(callFactory = { http }))
            if (kept != null) add(KeptFirst(kept, server) { loader?.diskCache })
        }
        // `disk = false` keeps pictures in memory only, for those that must leave no trace on the phone (Pineart's NSFW mode).
        .diskCache { if (disk) DiskCache.Builder().directory(context.cacheDir.resolve(cache)).maxSizeBytes(maxBytes).build() else null }
        // Covers fade in briefly instead of popping in while a wall scrolls.
        .crossfade(CurodavMotion.Medium)
        .build().also { loader = it }
}

/** The pure rules of [KeptPictures]: a picture is the same picture at every size, and the copy to show is the smallest big enough. */
object PictureKeys {
    private val sizeParam = Regex("([?&])(?:size|w)=(\\d+)&?")

    /** The size asked for in the address, 0 for the picture as it is (the largest). */
    fun size(url: String): Int = sizeParam.find(url)?.groupValues?.get(2)?.toIntOrNull() ?: 0

    /** The address without its size: one picture, whatever size it is shown at. */
    fun identity(url: String): String = sizeParam.replace(url) { m -> if (m.value.endsWith("&")) m.groupValues[1] else "" }.trimEnd('?', '&')

    /** Of the sizes kept, the one to show for [wanted]: the smallest at least as big, else the biggest (0 is the largest of all). */
    fun pick(kept: List<Int>, wanted: Int): Int? {
        fun rank(size: Int) = if (size == 0) Int.MAX_VALUE else size
        if (kept.isEmpty()) return null
        val big = kept.filter { rank(it) >= rank(wanted) }
        return if (big.isNotEmpty()) big.minBy(::rank) else kept.maxBy(::rank)
    }

    /** Whether a kept size can stand for [wanted] while the server is there (anything smaller is fetched again, sharper). */
    fun enough(kept: Int, wanted: Int) = (if (kept == 0) Int.MAX_VALUE else kept) >= (if (wanted == 0) Int.MAX_VALUE else wanted)
}

/**
 * Pictures of the server kept in the app's own files (not its cache, which Android may empty): `seen` holds what was shown, trimmed to
 * [maxSeen] by last use, `kept` what belongs to something saved on the phone (a kept song, a downloaded book, a saved picture), which
 * stays until the app is signed out or the item is removed.
 */
class KeptPictures(context: Context, cache: String, private val maxSeen: Long = 128L * 1024 * 1024) {
    private val root = File(context.filesDir, "pictures/$cache")
    private val seen = File(root, "seen")
    private val kept = File(root, "kept")

    private fun hash(text: String) = MessageDigest.getInstance("SHA-1").digest(text.toByteArray()).joinToString("") { "%02x".format(it) }
    private fun name(url: String, size: Int) = hash(PictureKeys.identity(url)) + "-" + size

    /**
     * Which copies are here, by picture: the two folders are listed once, then kept up to date in memory. Before (2026-12-30),
     * every cover shown listed both folders whole, thousands of files for each row of a long list, so covers came slowly.
     */
    private var index: HashMap<String, MutableSet<File>>? = null

    @Synchronized private fun known(): HashMap<String, MutableSet<File>> = index ?: HashMap<String, MutableSet<File>>().also { made ->
        for (dir in listOf(kept, seen)) dir.listFiles()?.forEach { f -> if (!f.name.endsWith(".part")) made.getOrPut(f.name.substringBeforeLast('-')) { HashSet() }.add(f) }
        index = made
    }

    @Synchronized private fun noted(file: File) { known().getOrPut(file.name.substringBeforeLast('-')) { HashSet() }.add(file) }

    @Synchronized private fun dropped(file: File) { known()[file.name.substringBeforeLast('-')]?.remove(file) }

    @Synchronized private fun copies(url: String): List<File> = known()[hash(PictureKeys.identity(url))]?.toList().orEmpty()

    private fun sizeOf(file: File) = file.name.substringAfterLast('-').toIntOrNull() ?: 0

    /** The copy to show for [url], or null; [strict] takes only one at least as big as asked. */
    fun find(url: String, strict: Boolean): File? {
        val all = copies(url).filter { it.exists() }
        val wanted = PictureKeys.size(url)
        val size = PictureKeys.pick(all.map(::sizeOf), wanted) ?: return null
        if (strict && !PictureKeys.enough(size, wanted)) return null
        return all.firstOrNull { sizeOf(it) == size }?.also { it.setLastModified(System.currentTimeMillis()) }
    }

    /** Keeps the picture just fetched for [url] from [source] (a file of the loader's own cache). */
    fun saw(url: String, source: File) {
        runCatching {
            seen.mkdirs()
            val target = File(seen, name(url, PictureKeys.size(url)))
            if (target.exists() || File(kept, target.name).exists()) return
            if (source.copyTo(File(target.path + ".part"), overwrite = true).renameTo(target)) noted(target)
            trim()
        }
    }

    private var added = 0
    @Synchronized private fun trim() {
        if (added++ % 40 != 0) return
        val files = seen.listFiles()?.toList() ?: return
        var total = files.sumOf { it.length() }
        for (f in files.sortedBy { it.lastModified() }) { if (total <= maxSeen) break; total -= f.length(); if (f.delete()) dropped(f) }
    }

    /**
     * Keeps the picture at [url] for good, for something saved on the phone: from what was seen when it can, else fetched with the
     * token. Returns whether the phone now has it; a server that is away leaves it for the next try.
     */
    suspend fun keep(url: String, authorization: String): Boolean = withContext(Dispatchers.IO) {
        val wanted = PictureKeys.size(url)
        val mine = kept.listFiles { f -> f.name.startsWith(hash(PictureKeys.identity(url)) + "-") }?.toList().orEmpty()
        if (mine.any { PictureKeys.enough(sizeOf(it), wanted) }) return@withContext true
        kept.mkdirs()
        val target = File(kept, name(url, wanted))
        File(seen, target.name).takeIf { it.exists() }?.let { if (it.renameTo(target)) { dropped(it); noted(target); return@withContext true } }
        runCatching {
            keepClient.newCall(Request.Builder().url(url).header("Authorization", authorization).build()).execute().use { response ->
                val type = response.header("Content-Type").orEmpty()
                if (!response.isSuccessful || !type.startsWith("image/")) return@runCatching false
                val part = File(target.path + ".part")
                response.body?.byteStream()?.use { input -> part.outputStream().use { input.copyTo(it) } } ?: return@runCatching false
                part.renameTo(target).also { if (it) noted(target) }
            }
        }.getOrDefault(false)
    }

    /** Whether [url] is kept for good at exactly its size (one look, no listing): for checking many saved things at once. */
    fun isKept(url: String) = File(kept, name(url, PictureKeys.size(url))).exists()

    /** Lets go of the kept copy of [url] (the saved thing was removed); it may still stay among the seen ones a while. */
    fun release(url: String) {
        val prefix = hash(PictureKeys.identity(url)) + "-"
        kept.listFiles { f -> f.name.startsWith(prefix) }?.forEach { f -> seen.mkdirs(); moveToSeen(f) }
    }

    /**
     * Lets go of every picture kept for good except those of [urls] (all that is still saved): what was removed elsewhere stops
     * being pinned and may leave with the seen ones. Returns how many were let go.
     */
    fun retain(urls: Collection<String>): Int {
        val wanted = urls.mapTo(HashSet()) { hash(PictureKeys.identity(it)) }
        var gone = 0
        kept.listFiles()?.forEach { f ->
            if (f.name.endsWith(".part") || f.name.substringBeforeLast('-') in wanted) return@forEach
            seen.mkdirs(); moveToSeen(f); gone++
        }
        return gone
    }

    private fun moveToSeen(f: File) {
        val to = File(seen, f.name)
        dropped(f)
        if (f.renameTo(to)) noted(to) else f.delete()
    }

    @Synchronized fun clear() { root.deleteRecursively(); index = null }

    private companion object {
        /** Kept pictures are fetched only from the app's own server, with no redirects anywhere else. */
        val keepClient: OkHttpClient by lazy { OkHttpClient.Builder().followRedirects(false).build() }
    }
}

/**
 * Shows a kept copy first when it is big enough (a picture's address changes when the picture does, so a copy never goes stale), and
 * any kept size of the same picture when the server cannot give it; every picture fetched from the server is kept once.
 */
private class KeptFirst(private val kept: KeptPictures, private val server: String, private val disk: () -> DiskCache?) : Interceptor {
    override suspend fun intercept(chain: Interceptor.Chain): ImageResult {
        val url = chain.request.data as? String ?: return chain.proceed()
        if (!url.startsWith("$server/")) return chain.proceed()
        withContext(Dispatchers.IO) { kept.find(url, strict = true) }?.let { file ->
            val shown = chain.withRequest(chain.request.newBuilder().data(file).build()).proceed()
            if (shown is SuccessResult) return shown
        }
        val result = chain.proceed()
        if (result is SuccessResult && result.dataSource == DataSource.NETWORK) {
            val key = result.diskCacheKey ?: url
            withContext(Dispatchers.IO) { disk()?.openSnapshot(key)?.use { snap -> kept.saw(url, snap.data.toFile()) } }
        }
        if (result is ErrorResult) {
            withContext(Dispatchers.IO) { kept.find(url, strict = false) }?.let { file ->
                return chain.withRequest(chain.request.newBuilder().data(file).build()).proceed()
            }
        }
        return result
    }
}
