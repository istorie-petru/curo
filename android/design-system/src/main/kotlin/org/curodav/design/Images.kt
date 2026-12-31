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
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import okhttp3.Dispatcher
import okhttp3.OkHttpClient
import okhttp3.Request

/**
 * The picture loader every app uses for covers and pictures from its server: the token goes with requests to [server] only (never to a
 * redirect elsewhere), and pictures are kept in [cache] on the phone so walls show without a connection. Every picture of the server
 * that was shown is also kept once in [KeptPictures] whatever size it was asked at, so a cover seen small in a list still shows in
 * the player while the server is away, and the covers of saved things ([KeptPictures.keep]) are never trimmed.
 *
 * One loader per server and cache for the whole app (2026-12-31): before, every window made its own, and Sound's widget one at each
 * redraw, so several disk caches wrote the same folder at once (Coil allows one), each with its memory cache empty, and covers
 * came again from the server instead of from the phone.
 */
fun curodavImageLoader(context: Context, server: String, authorization: () -> String, cache: String = "covers", maxBytes: Long = 256L * 1024 * 1024,
                       disk: Boolean = true): ImageLoader {
    // `disk = false` keeps pictures in memory only, for those that must leave no trace on the phone (Pineart's NSFW mode): never shared.
    if (!disk) return makeLoader(context, server, Token(authorization), cache, maxBytes, false)
    val key = "$server|$cache|$maxBytes"
    synchronized(loaders) {
        loaders[key]?.let { (loader, token) -> token.get = authorization; return loader }
        val token = Token(authorization)
        return makeLoader(context, server, token, cache, maxBytes, true).also { loaders[key] = it to token }
    }
}

/** The token a shared loader sends: the newest one an app gave, so a phone paired again goes on with its new token. */
private class Token(@Volatile var get: () -> String)

private val loaders = HashMap<String, Pair<ImageLoader, Token>>()

private fun makeLoader(context: Context, server: String, token: Token, cache: String, maxBytes: Long, disk: Boolean): ImageLoader {
    // OkHttp asks at most 5 things of one server at a time by default, so a wall of 40 covers came five by five; the server makes
    // covers on threads of their own and the tunnel carries many at once.
    val dispatcher = Dispatcher().apply { maxRequests = 48; maxRequestsPerHost = 16 }
    val http = OkHttpClient.Builder().dispatcher(dispatcher).addInterceptor { chain ->
        val request = chain.request()
        val own = request.url.toString().startsWith("$server/")
        chain.proceed(if (own) request.newBuilder().header("Authorization", token.get()).build() else request)
    }.followRedirects(false).build()
    val kept = if (disk) KeptPictures(context, cache, maxBytes / 2) else null
    var loader: ImageLoader? = null
    return ImageLoader.Builder(context.applicationContext)
        .components {
            add(OkHttpNetworkFetcherFactory(callFactory = { http }))
            if (kept != null) add(KeptFirst(kept, server) { loader?.diskCache })
        }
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

    /**
     * The size of picture the server really sends for [size] at [url]: a music cover asked at 120 is the 300 one, so a cover kept from
     * a list stands for an album tile too, and the copies kept before the phone asked those sizes still count for what they hold.
     */
    fun made(url: String, size: Int): Int = if ("/media/music/tracks/" in url) org.curodav.sdk.coverStep(size) else size
}

/**
 * Pictures of the server kept in the app's own files (not its cache, which Android may empty): `seen` holds what was shown, trimmed to
 * [maxSeen] by last use, `kept` what belongs to something saved on the phone (a kept song, a downloaded book, a saved picture), which
 * stays until the app is signed out or the item is removed. Every KeptPictures of one folder shares one list of what is there
 * ([Shelf]): before (2026-12-31) the loader, the downloads and the player each listed the folders once and kept their own list, so a
 * cover moved to `kept` by a download was missing from the loader's list and the phone asked the server for it again, or showed
 * nothing while it was away.
 */
class KeptPictures(context: Context, cache: String, private val maxSeen: Long = 128L * 1024 * 1024) {
    private val root = File(context.applicationContext.filesDir, "pictures/$cache")
    private val seen = File(root, "seen")
    private val kept = File(root, "kept")
    private val shelf: Shelf = synchronized(shelves) { shelves.getOrPut(root.path) { Shelf() } }

    /** Which copies are here, by picture: the two folders are listed once for the whole app, then kept up to date in memory. */
    private class Shelf {
        var index: HashMap<String, MutableSet<File>>? = null
        var added = 0
    }

    private fun hash(text: String) = MessageDigest.getInstance("SHA-1").digest(text.toByteArray()).joinToString("") { "%02x".format(it) }
    private fun name(url: String, size: Int) = hash(PictureKeys.identity(url)) + "-" + size

    private fun known(): HashMap<String, MutableSet<File>> = synchronized(shelf) {
        shelf.index ?: HashMap<String, MutableSet<File>>().also { made ->
            for (dir in listOf(kept, seen)) dir.listFiles()?.forEach { f -> if (!f.name.endsWith(".part")) made.getOrPut(f.name.substringBeforeLast('-')) { HashSet() }.add(f) }
            shelf.index = made
        }
    }

    private fun noted(file: File) = synchronized(shelf) { known().getOrPut(file.name.substringBeforeLast('-')) { HashSet() }.add(file) }

    private fun dropped(file: File) = synchronized(shelf) { known()[file.name.substringBeforeLast('-')]?.remove(file) }

    private fun copies(url: String): List<File> = synchronized(shelf) { known()[hash(PictureKeys.identity(url))]?.toList().orEmpty() }

    private fun sizeOf(url: String, file: File) = PictureKeys.made(url, file.name.substringAfterLast('-').toIntOrNull() ?: 0)

    /** The copy to show for [url], or null; [strict] takes only one at least as big as asked. */
    fun find(url: String, strict: Boolean): File? {
        val all = copies(url).filter { it.exists() }
        val wanted = PictureKeys.made(url, PictureKeys.size(url))
        val size = PictureKeys.pick(all.map { sizeOf(url, it) }, wanted) ?: return null
        if (strict && !PictureKeys.enough(size, wanted)) return null
        return all.firstOrNull { sizeOf(url, it) == size }?.also { touch(it) }
    }

    /** Marks a copy as used, for the trim; once an hour at most, so a list scrolled up and down writes nothing to the disk. */
    private fun touch(file: File) {
        val now = System.currentTimeMillis()
        if (file.parentFile == seen && now - file.lastModified() > 3_600_000L) file.setLastModified(now)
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

    private fun trim() {
        synchronized(shelf) { if (shelf.added++ % 40 != 0) return }
        val files = seen.listFiles()?.filter { !it.name.endsWith(".part") } ?: return
        var total = files.sumOf { it.length() }
        for (f in files.sortedBy { it.lastModified() }) { if (total <= maxSeen) break; total -= f.length(); if (f.delete()) dropped(f) }
    }

    /**
     * Keeps the picture at [url] for good, for something saved on the phone: from what was seen when it can, else fetched with the
     * token. Returns whether the phone now has it; a server that is away leaves it for the next try.
     */
    suspend fun keep(url: String, authorization: String): Boolean = withContext(Dispatchers.IO) {
        if (isKept(url)) return@withContext true
        val wanted = PictureKeys.size(url)
        kept.mkdirs()
        val target = File(kept, name(url, wanted))
        // A copy seen at least as big moves over as it is.
        copies(url).filter { it.parentFile == seen && it.exists() && PictureKeys.enough(sizeOf(url, it), PictureKeys.made(url, wanted)) }
            .minByOrNull { sizeOf(url, it).let { s -> if (s == 0) Int.MAX_VALUE else s } }
            ?.let { from -> val to = File(kept, from.name); if (from.renameTo(to)) { dropped(from); noted(to); return@withContext true } }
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

    /**
     * Keeps many pictures for good, [atOnce] at a time instead of one after another (2026-12-31: Art's hundreds of saved pictures
     * came one by one). Stops once [carryOn] says no or after [maxFailures] that could not be fetched (the server is away). Returns
     * how many arrived and how many failed.
     */
    suspend fun keepAll(urls: List<String>, authorization: String, atOnce: Int = 4, maxFailures: Int = 5, carryOn: () -> Boolean = { true }): Pair<Int, Int> {
        val copied = java.util.concurrent.atomic.AtomicInteger()
        val failed = java.util.concurrent.atomic.AtomicInteger()
        val turns = kotlinx.coroutines.sync.Semaphore(atOnce)
        kotlinx.coroutines.coroutineScope {
            urls.forEach { url ->
                launch {
                    turns.acquire()
                    try {
                        if (failed.get() < maxFailures && carryOn()) { if (keep(url, authorization)) copied.incrementAndGet() else failed.incrementAndGet() }
                    } finally { turns.release() }
                }
            }
        }
        return copied.get() to failed.get()
    }

    /** Whether [url] is kept for good at its size or bigger (looked up in memory): for checking many saved things at once. */
    fun isKept(url: String): Boolean {
        val wanted = PictureKeys.made(url, PictureKeys.size(url))
        return copies(url).any { it.parentFile == kept && PictureKeys.enough(sizeOf(url, it), wanted) && it.exists() }
    }

    /** Lets go of the kept copy of [url] (the saved thing was removed); it may still stay among the seen ones a while. */
    fun release(url: String) {
        copies(url).filter { it.parentFile == kept }.forEach { f -> seen.mkdirs(); moveToSeen(f) }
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

    fun clear() = synchronized(shelf) { root.deleteRecursively(); shelf.index = null }

    private companion object {
        /** One [Shelf] per folder, for the whole app. */
        val shelves = HashMap<String, Shelf>()

        /** Kept pictures are fetched only from the app's own server, with no redirects anywhere else. */
        val keepClient: OkHttpClient by lazy { OkHttpClient.Builder().followRedirects(false).build() }
    }
}

/**
 * Shows a kept copy first when it is big enough (a picture's address changes when the picture does, so a copy never goes stale), and
 * any kept size of the same picture when the server cannot give it; every picture fetched from the server is kept once. When only a
 * smaller copy is here, the server gets [WAIT] to send the bigger one, and the smaller one shows if it is slow (2026-12-31: on a bad
 * connection a cover stayed a grey square until the server's answer timed out, though the phone had it).
 */
private class KeptFirst(private val kept: KeptPictures, private val server: String, private val disk: () -> DiskCache?) : Interceptor {
    override suspend fun intercept(chain: Interceptor.Chain): ImageResult {
        val url = chain.request.data as? String ?: return chain.proceed()
        if (!url.startsWith("$server/")) return chain.proceed()
        fun from(file: File) = chain.withRequest(chain.request.newBuilder().data(file).build())
        withContext(Dispatchers.IO) { kept.find(url, strict = true) }?.let { file ->
            val shown = from(file).proceed()
            if (shown is SuccessResult) return shown
        }
        val smaller = withContext(Dispatchers.IO) { kept.find(url, strict = false) }
        val result = (if (smaller != null) withTimeoutOrNull(WAIT) { chain.proceed() } else chain.proceed())
            ?: return from(smaller!!).proceed()
        if (result is SuccessResult && result.dataSource == DataSource.NETWORK) {
            val key = result.diskCacheKey ?: url
            withContext(Dispatchers.IO) { disk()?.openSnapshot(key)?.use { snap -> kept.saw(url, snap.data.toFile()) } }
        }
        if (result is ErrorResult && smaller != null) return from(smaller).proceed()
        return result
    }

    private companion object { const val WAIT = 2_500L }
}
