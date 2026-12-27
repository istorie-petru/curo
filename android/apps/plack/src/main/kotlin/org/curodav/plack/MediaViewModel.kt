package org.curodav.plack

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import java.io.File
import java.util.UUID
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import org.curodav.design.tr
import org.curodav.plack.reader.Book
import org.curodav.sdk.pluginsOn
import org.curodav.sdk.serverFeatures
import org.curodav.sdk.api.api
import org.curodav.sdk.kept
import org.curodav.sdk.body
import org.curodav.sdk.ratingBody
import org.curodav.sdk.api.MediaTrackingBody
import org.curodav.sdk.api.MediaPositionBody
import org.curodav.sdk.api.MediaTimeBody
import org.curodav.sdk.ApiException
import org.curodav.sdk.Bookmark
import org.curodav.sdk.BookFile
import org.curodav.sdk.Lookup
import org.curodav.sdk.Lookups
import org.curodav.sdk.Rating
import org.curodav.sdk.Citation
import org.curodav.sdk.ReadingStats
import org.curodav.sdk.Connection
import org.curodav.sdk.ConnectionStore
import org.curodav.sdk.CurodavClient
import org.curodav.sdk.Highlight
import org.curodav.sdk.MediaItem
import org.curodav.sdk.ReadingPlace
import org.curodav.sdk.downloadBook
import org.curodav.sdk.VideoFile
import org.curodav.sdk.coverUrl

/** The few parts of the library page the phone needs beside the catalogue: videos per entry and the collections. */
@kotlinx.serialization.Serializable
data class Shelves(val items: List<Entry> = emptyList(), val collections: List<Collection> = emptyList()) {
    @kotlinx.serialization.Serializable data class Entry(val uid: String = "", val screen: Screen? = null)
    @kotlinx.serialization.Serializable data class Screen(val count: Long = 0, val watched: Long = 0)
    @kotlinx.serialization.Serializable data class Collection(val uid: String = "", val name: String = "", val part: String = "", val entries: List<String> = emptyList())
}
private val shelvesJson = Json { ignoreUnknownKeys = true; coerceInputValues = true }

/** The kinds of change Plack keeps in the shared outbox while the server is away. */
private const val STATUS = "status"
private const val RATING = "rating"

/** Formats the native reader opens. A CBR arrives from the server as a CBZ. */
val READABLE = Book.FORMATS + listOf("PDF", "CBZ", "CBR", "CB7")

fun MediaItem.readableFile(): BookFile? = files.filter { it.format in READABLE }.minByOrNull { READABLE.indexOf(it.format) }

data class OpenBook(val item: MediaItem, val file: File, val format: String, val reading: LocalReading, val elsewhere: ReadingPlace? = null, val edition: String = "")

/** A screen over the tabs. */
sealed interface Screen {
    data class Item(val uid: String) : Screen
    data class Series(val name: String) : Screen
    /** A series or anime with episodes, laid out like a Curosound album. */
    data class Show(val uid: String) : Screen
    /** One of this app's collections; an empty uid is Reading (Watching). */
    data class Collection(val uid: String) : Screen
    data object Add : Screen
    data object Statistics : Screen
    data object Review : Screen
    data object Downloads : Screen
    data object Settings : Screen
    data object About : Screen
}

/** Home, Browse (what has a file), Collections (Reading, then this app's own); tracking stays in Curotrack (D21). */
enum class Tab(private val words: Int) { Home(R.string.tab_home), Library(R.string.tab_browse), Tracking(R.string.tab_collections);
    val label get() = tr(words)
}

/** Kinds that belong to Curo's other players: Curoread shows them only while that plugin is on, as the web does. */
private val OTHER_PLAYERS = mapOf("anime" to "curofinn", "tv" to "curofinn", "film" to "curofinn")
/** Games are only tracked, in Curotrack (István 2026-12-27): no player shows them. */
private val TRACKED_ONLY = setOf("game")

data class MediaState(
    val connection: Connection? = null,
    val items: List<MediaItem> = emptyList(),
    /** The server's plugins that are on; null shows every kind (not read yet, or a server that does not say). */
    val plugins: Set<String>? = null,
    val tab: Tab = Tab.Home,
    val screens: List<Screen> = emptyList(),
    /** The device's copies changed; screens that list them read again. */
    val downloads: Int = 0,
    val citation: Pair<String, Citation>? = null,
    val stats: Pair<String, ReadingStats>? = null,
    val loading: Boolean = false,
    val opening: String? = null,
    val open: OpenBook? = null,
    val message: String? = null,
    val offline: Boolean = false,
    /** Downloads waiting or running, by [downloadKey]. */
    val queued: Set<String> = emptySet(),
    val rating: Pair<String, Rating>? = null,
    val lookups: List<Lookup> = emptyList(),
    val review: Pair<String, ReadingStats>? = null,
    /** The server's video files of one film or series entry, by entry uid. */
    val videos: Pair<String, List<VideoFile>>? = null,
    /** Statuses and ratings set while the server was away, waiting to be sent. */
    val waiting: Int = 0,
    /** The library was read since the app opened. */
    val read: Boolean = false,
    /** What the server refused at the last read. */
    val problem: String? = null,
    /** Curofinn: the entries with videos on the server, null before the server said. */
    val withVideos: Set<String>? = null,
    /** Curofinn: the entries with an episode or film watched. */
    val watched: Set<String> = emptySet(),
    /** This app's own collections (made on the web for Curoread or Curofinn). */
    val collections: List<Shelves.Collection> = emptyList(),
) {
    /** What the lists show: the entries of the kinds whose plugin is on. */
    val shown: List<MediaItem> get() = items.filter { it.type !in TRACKED_ONLY && (plugins?.let { on -> OTHER_PLAYERS[it.type]?.let(on::contains) } ?: true) }
    val page get() = org.curodav.design.CurodavPageData(read || items.isNotEmpty(), loading, offline, problem)
    /** Curofinn switched off on the server: its lists stay empty and say why. */
    val partOff: Boolean get() = Part.watches && plugins?.contains("curofinn") == false
}

class MediaViewModel(app: Application) : AndroidViewModel(app) {
    private val connections = ConnectionStore(app)
    private val json = Json { ignoreUnknownKeys = true }
    private val cache = File(app.filesDir, "catalogue.json")
    private val lookupsFile = File(app.filesDir, "lookups.json")
    /** The server's mark of the last read, for asking only what changed since. */
    private val cursorFile = File(app.filesDir, "catalogue.cursor")
    private var readsChanges: Boolean? = null
    private val store = ReadingStore(File(app.filesDir, "reading"))
    val settingsStore = SettingsStore(app)
    private val sending = Mutex()
    /** Statuses and ratings set while the server is away; sent first on every refresh. */
    private val outbox = org.curodav.sdk.Outbox(File(app.filesDir, "plack-outbox.json"))
    private var client: CurodavClient? = null
    /** The whole library as the server sent it, kept and merged; the screens get only this app's part of it ([Part]). */
    private var everything: List<MediaItem> = emptyList()
    private fun mine(all: List<MediaItem>): List<MediaItem> { everything = all; return all.filter { Part.keeps(it) } }
    private val _state = MutableStateFlow(MediaState(connection = connections.load()))
    val state = _state.asStateFlow()

    init {
        _state.value.connection?.let { client = CurodavClient(it) }
        // The saved copies are read away from the screen's thread; a server answer that came first wins.
        viewModelScope.launch(Dispatchers.IO) {
            runCatching { json.decodeFromString(ListSerializer(MediaItem.serializer()), cache.readText()) }.onSuccess { kept -> _state.update { if (it.read || it.items.isNotEmpty()) it else it.copy(items = mine(kept)) } }
            runCatching { json.decodeFromString(Lookups.serializer(), lookupsFile.readText()) }.onSuccess { kept -> _state.update { if (it.lookups.isNotEmpty()) it else it.copy(lookups = kept.items) } }
        }
        watchDownloads()
        viewModelScope.launch { outbox.changes.collect { w -> _state.update { it.copy(waiting = w.size) } } }
        viewModelScope.launch { org.curodav.sdk.ServerReach.unreachable.collect { away -> if (away) _state.update { it.copy(offline = true) } } }
        if (client != null) refresh()
    }

    /** What the library page knows beyond the catalogue: which entries have videos and what was watched, and this app's collections. */
    private fun loadShelves(c: CurodavClient) {
        viewModelScope.launch {
            // Read as plain JSON: the generated client of this tree predates the collections' `part` (D21).
            runCatching { shelvesJson.decodeFromString(Shelves.serializer(), c.get("media/library")) }.onSuccess { lib ->
                val videos = lib.items.filter { (it.screen?.count ?: 0) > 0 }
                _state.update { it.copy(withVideos = videos.map { v -> v.uid }.toSet(), watched = videos.filter { v -> (v.screen?.watched ?: 0) > 0 }.map { v -> v.uid }.toSet(),
                    collections = lib.collections.filter { col -> col.part == Part.key }) }
            }.onFailure { if (it is CancellationException) throw it }
        }
    }

    private fun loadLookups(c: CurodavClient) {
        viewModelScope.launch {
            runCatching { c.api.mediaLookups().kept() }.onSuccess { found ->
                lookupsFile.writeText(json.encodeToString(Lookups.serializer(), Lookups(found)))
                _state.update { it.copy(lookups = found) }
            }.onFailure { if (it is CancellationException) throw it }
        }
    }

    fun loadRating(uid: String) {
        _state.update { if (it.rating?.first != uid) it.copy(rating = null) else it }
        val c = client ?: return
        viewModelScope.launch {
            runCatching { c.api.mediaRating(uid).kept() }.onSuccess { found -> _state.update { it.copy(rating = uid to found) } }.onFailure { if (it is CancellationException) throw it }
        }
    }

    fun rate(uid: String, rating: Double?, criteria: Map<String, Double>) {
        outbox.add(RATING, uid, kotlinx.serialization.json.buildJsonObject {
            rating?.let { put("rating", kotlinx.serialization.json.JsonPrimitive(it)) }
            put("criteria", kotlinx.serialization.json.JsonObject(criteria.mapValues { kotlinx.serialization.json.JsonPrimitive(it.value) }))
        })
        viewModelScope.launch {
            val c = client
            if (c != null && sendWaiting(c)) { loadRating(uid); say(tr(R.string.rating_saved)) } else say(tr(R.string.rating_saved_on_this_phone_sent_when_the))
        }
    }

    /** Sends what was set while the server was away; true when nothing waits any more. */
    private suspend fun sendWaiting(c: CurodavClient): Boolean {
        if (outbox.waiting == 0) return true
        val refused = outbox.send { change ->
            when (change.kind) {
                STATUS -> c.api.mediaTracking(change.key, MediaTrackingBody(status = (change.body["status"] as? kotlinx.serialization.json.JsonPrimitive)?.content.orEmpty()))
                RATING -> c.api.mediaTracking(change.key, ratingBody((change.body["rating"] as? kotlinx.serialization.json.JsonPrimitive)?.content?.toDoubleOrNull(),
                    (change.body["criteria"] as? kotlinx.serialization.json.JsonObject)?.mapValues { (it.value as kotlinx.serialization.json.JsonPrimitive).content.toDouble() }.orEmpty()))
            }
        }
        if (refused > 0) say(tr(R.string.the_server_did_not_take_a_change_made))
        return outbox.waiting == 0
    }

    /** The statuses still waiting, shown over the server's last list. */
    private fun withWaiting(items: List<MediaItem>): List<MediaItem> {
        val statuses = outbox.of(STATUS).associate { it.key to (it.body["status"] as? kotlinx.serialization.json.JsonPrimitive)?.content.orEmpty() }
        return if (statuses.isEmpty()) items else items.map { i -> statuses[i.uid]?.let { i.copy(status = it) } ?: i }
    }

    fun connect(connection: Connection) {
        val next = CurodavClient(connection)
        viewModelScope.launch {
            _state.update { it.copy(loading = true) }
            try {
                val items = next.api.mediaItems().kept().items
                connections.save(connection); client?.close(); client = next
                keep(items)
                _state.update { it.copy(connection = connection, items = mine(items), loading = false, offline = false, read = true, problem = null) }
                loadShelves(next)
                next.pluginsOn()?.let { on -> _state.update { it.copy(plugins = on) } }
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                next.close()
                _state.update { it.copy(loading = false, message = explain(e)) }
            }
        }
    }

    /** The library and the server's mark of this read: only the changes laid over the kept copy when the server can say them. */
    private suspend fun catalogue(c: CurodavClient): Pair<List<MediaItem>, String> {
        val can = readsChanges ?: runCatching { org.curodav.sdk.CHANGES_SINCE in c.serverFeatures() }.getOrDefault(false).also { readsChanges = it }
        if (!can) return c.api.mediaItems().kept().items to ""
        val since = withContext(Dispatchers.IO) { runCatching { cursorFile.readText() }.getOrDefault("") }
        val kept = everything
        if (since.isEmpty() || kept.isEmpty()) return c.api.mediaItems().kept().let { it.items to it.cursor }
        val answer = c.api.mediaItems(since).kept()
        return (if (answer.partial) org.curodav.sdk.Deltas.merge(kept, answer.items, answer.removed, MediaItem::uid) else answer.items) to answer.cursor
    }

    private fun keep(items: List<MediaItem>) {
        cache.writeText(json.encodeToString(ListSerializer(MediaItem.serializer()), items))
        ContinueWidget.refresh(getApplication())
    }

    private var readAt = 0L

    /** On coming back to the app, a library older than five minutes is read again. */
    fun refreshIfOld() { if (!_state.value.loading && System.currentTimeMillis() - readAt > 5 * 60_000L) refresh() }

    fun loadReview(range: String) {
        val c = client ?: return
        viewModelScope.launch {
            runCatching { c.api.mediaStats(range).kept() }.onSuccess { found -> _state.update { it.copy(review = range to found, offline = false) } }
                .onFailure { e -> if (e is CancellationException) throw e; _state.update { it.copy(offline = e is java.io.IOException) } }
        }
    }

    fun refresh() {
        val c = client ?: return
        viewModelScope.launch {
            _state.update { it.copy(loading = true) }
            try {
                sendWaiting(c)
                val (read, next) = catalogue(c)
                val items = withWaiting(read)
                keep(items)
                cursorFile.writeText(next)
                val away = org.curodav.sdk.ServerReach.unreachable.value
                if (!away) readAt = System.currentTimeMillis()
                _state.update { it.copy(items = mine(items), loading = false, offline = away, read = true, problem = null) }
                c.pluginsOn()?.let { on -> _state.update { it.copy(plugins = on) } }
                loadLookups(c)
                loadShelves(c)
                store.pending().forEach { send(it) }
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                _state.update { it.copy(loading = false, offline = e is java.io.IOException, problem = if (e is java.io.IOException) null else explain(e),
                    message = if (it.page.has && e !is java.io.IOException) explain(e) else it.message) }
            }
        }
    }

    val server: CurodavClient? get() = client
    fun tab(tab: Tab) = _state.update { it.copy(tab = tab, screens = emptyList()) }
    fun show(screen: Screen) = _state.update { it.copy(screens = it.screens + screen) }
    fun back() = _state.update { if (it.screens.isNotEmpty()) it.copy(screens = it.screens.dropLast(1)) else it.copy(tab = Tab.Home) }
    fun clearMessage() = _state.update { it.copy(message = null) }
    fun say(message: String) = _state.update { it.copy(message = message) }

    fun disconnect() {
        Downloads.cancelAll(getApplication())
        connections.clear(); client?.close(); client = null; everything = emptyList()
        cache.delete(); lookupsFile.delete(); cursorFile.delete(); readsChanges = null
        _state.value = MediaState()
    }

    /** The films or episodes of an entry on the server; an older server without videos answers none. */
    fun loadVideos(uid: String) {
        val c = client ?: return
        viewModelScope.launch {
            val found = try { c.api.videoList(uid.ifEmpty { null }).items.map { it.kept() } } catch (e: Exception) { if (e is CancellationException) throw e; emptyList() }
            _state.update { it.copy(videos = uid to found) }
        }
    }

    /** Back from the player: where it stopped, and the entry's status and progress, which watching may have moved on. */
    fun afterWatching(uid: String) { loadVideos(uid); refresh() }

    fun setStatus(uid: String, status: String) {
        outbox.add(STATUS, uid, kotlinx.serialization.json.buildJsonObject { put("status", kotlinx.serialization.json.JsonPrimitive(status)) })
        val items = withWaiting(everything.ifEmpty { _state.value.items })
        keep(items)
        _state.update { it.copy(items = mine(items)) }
        client?.let { c -> viewModelScope.launch { sendWaiting(c) } }
    }

    private fun citationFile(uid: String, edition: String) = citationTarget(getApplication(), uid, edition)

    /** The kept citation at once, then the server's, which is kept for copying offline. */
    fun loadCitation(uid: String, edition: String = "") {
        val file = citationFile(uid, edition)
        val kept = runCatching { json.decodeFromString(Citation.serializer(), file.readText()) }.getOrNull()
        _state.update { it.copy(citation = kept?.let { c -> uid to c }) }
        val c = client ?: return
        viewModelScope.launch {
            runCatching { c.api.mediaCitation(uid, edition).kept() }.onSuccess { fresh ->
                file.parentFile?.mkdirs()
                file.writeText(json.encodeToString(Citation.serializer(), fresh))
                _state.update { it.copy(citation = uid to fresh) }
            }.onFailure { if (it is CancellationException) throw it }
        }
    }

    fun loadStats(range: String) {
        val c = client ?: return
        _state.update { it.copy(stats = null) }
        viewModelScope.launch {
            try {
                val found = c.api.mediaStats(range).kept()
                _state.update { it.copy(stats = range to found) }
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                say(explain(e))
            }
        }
    }

    fun readFor(seconds: Int) {
        val uid = _state.value.open?.item?.uid ?: return
        change { it.timed(java.time.LocalDate.now().toString(), seconds) }
        viewModelScope.launch { send(uid) }
    }

    fun reading(uid: String) = store.load(uid)

    private fun local(item: MediaItem, file: BookFile) = bookTarget(getApplication(), item.uid, file)

    fun isDownloaded(item: MediaItem, file: BookFile? = item.readableFile()) = file?.let { local(item, it).first.exists() } == true

    /** The books kept on this phone, each with its size. */
    fun downloaded(): List<Triple<MediaItem, BookFile, Long>> = _state.value.items.flatMap { item ->
        item.files.filter { it.format in READABLE }.mapNotNull { file -> local(item, file).first.takeIf { it.exists() }?.let { Triple(item, file, it.length()) } }
    }

    fun removeDownload(item: MediaItem, file: BookFile) {
        local(item, file).first.delete()
        if (item.files.none { it != file && isDownloaded(item, it) }) client?.let { org.curodav.design.KeptPictures(getApplication(), "covers").release(it.coverUrl(item.uid, item.cover, KEPT_COVER)) }
        _state.update { it.copy(downloads = it.downloads + 1) }
    }

    /** Keeps a book for reading without a connection; it goes on in the background. */
    fun download(item: MediaItem, wanted: BookFile) = Downloads.queue(getApplication(), item.uid, wanted, item.title, item.cover)

    fun cancelDownload(item: MediaItem, file: BookFile) { Downloads.cancel(getApplication(), downloadKey(item.uid, file)) }

    private fun watchDownloads() {
        viewModelScope.launch {
            var done = emptySet<java.util.UUID>()
            var first = true
            androidx.work.WorkManager.getInstance(getApplication<Application>()).getWorkInfosByTagFlow(DOWNLOADS).collect { infos ->
                val waiting = infos.filter { !it.state.isFinished }.mapNotNull { info -> info.tags.firstOrNull { it.startsWith("key:") }?.removePrefix("key:") }.toSet()
                val finished = infos.filter { it.state.isFinished }
                val failed = finished.any { it.state == androidx.work.WorkInfo.State.FAILED && it.id !in done }
                done = finished.map { it.id }.toSet()
                _state.update { it.copy(queued = waiting, downloads = it.downloads + 1, message = if (failed && !first) tr(R.string.a_download_failed) else it.message) }
                first = false
            }
        }
    }

    private suspend fun keepCitation(uid: String, edition: String) {
        val c = client ?: return
        runCatching { c.api.mediaCitation(uid, edition).kept() }.onSuccess { citationFile(uid, edition).apply { parentFile?.mkdirs() }.writeText(json.encodeToString(Citation.serializer(), it)) }
            .onFailure { if (it is CancellationException) throw it }
    }

    /** Opens the kept copy at once, downloading it first when there is none; the server's highlights follow. */
    fun open(item: MediaItem, wanted: BookFile? = item.readableFile()) {
        if (wanted == null) return
        if (_state.value.opening != null) return
        viewModelScope.launch {
            _state.update { it.copy(opening = item.uid) }
            try {
                val (target, format) = local(item, wanted)
                if (!target.exists()) (client ?: return@launch).downloadBook(item.uid, wanted, target)
                // A first opening starts where the web reader left off, so ask before showing the book.
                if (store.load(item.uid).place == null) sync(item.uid)
                _state.update { it.copy(open = OpenBook(item, target, format, store.load(item.uid), edition = wanted.edition), opening = null, downloads = it.downloads + 1) }
                loadCitation(item.uid, wanted.edition)
                sync(item.uid)
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                _state.update { it.copy(opening = null, message = explain(e)) }
            }
        }
    }

    private suspend fun sync(uid: String) {
        val c = client ?: return
        try {
            send(uid)
            val server = c.api.mediaReading(uid).kept()
            val before = store.load(uid)
            val elsewhere = before.elsewhere(server)
            val merged = store.update(uid) { it.merged(server) }
            _state.update { s -> if (s.open?.item?.uid == uid) s.copy(open = s.open.copy(reading = merged, elsewhere = elsewhere), offline = false) else s }
        } catch (e: Exception) {
            if (e is CancellationException) throw e
            _state.update { it.copy(offline = true) }
        }
    }

    private suspend fun send(uid: String) {
        val c = client ?: return
        sending.withLock {
            runCatching {
                store.send(uid, object : ReadingServer {
                    override suspend fun add(uid: String, h: Highlight) { c.api.mediaAddHighlight(uid, h.body()) }
                    override suspend fun remove(uid: String, highlight: String) = c.api.mediaRemoveHighlight(uid, highlight)
                    override suspend fun position(uid: String, place: ReadingPlace) { c.api.mediaPosition(uid, MediaPositionBody(at = place.updated_at, fraction = place.fraction, cfi = place.cfi)) }
                    override suspend fun time(uid: String, day: String, seconds: Int) { c.api.mediaTime(uid, MediaTimeBody(seconds = seconds.toDouble(), day = day)) }
                    override suspend fun mark(uid: String, bookmark: Bookmark) { c.api.mediaAddBookmark(uid, bookmark.body()) }
                    override suspend fun unmark(uid: String, bookmark: String) = c.api.mediaRemoveBookmark(uid, bookmark)
                })
            }.onFailure { if (it is CancellationException) throw it }
        }
    }

    private fun change(change: (LocalReading) -> LocalReading) {
        val uid = _state.value.open?.item?.uid ?: return
        val next = store.update(uid, change)
        _state.update { s -> s.open?.let { s.copy(open = it.copy(reading = next)) } ?: s }
    }

    private var placeJob: kotlinx.coroutines.Job? = null

    fun moved(cfi: String, fraction: Double) {
        val place = _state.value.open?.reading?.place
        if (place != null && place.cfi == cfi && kotlin.math.abs(place.fraction - fraction) < 0.0005) return
        change { it.moved(cfi, fraction) }
        val uid = _state.value.open?.item?.uid ?: return
        placeJob?.cancel()
        placeJob = viewModelScope.launch { kotlinx.coroutines.delay(2000); withContext(NonCancellable) { send(uid) } }
    }

    /** The reader went to the place read elsewhere, so that is now the place here too. */
    fun takePlace(place: ReadingPlace) = change { it.copy(place = place, placeUnsent = false) }

    private fun sendOpen() { _state.value.open?.item?.uid?.let { uid -> viewModelScope.launch { send(uid) } } }

    fun highlight(section: Int, cfi: String, quote: String, color: String, note: String = "") {
        val clean = quote.replace(Regex("\\s+"), " ").trim().take(2000)
        if (clean.isEmpty()) return
        change { it.added(Highlight(UUID.randomUUID().toString(), section, cfi, clean, note, color)) }
        sendOpen()
    }

    fun editHighlight(old: Highlight, color: String, note: String) {
        if (old.color == color && old.note == note) return
        change { it.replaced(old.uid, old.copy(uid = UUID.randomUUID().toString(), color = color, note = note)) }
        sendOpen()
    }

    fun removeHighlight(uid: String) { change { it.removed(uid) }; sendOpen() }

    fun bookmark(section: Int, cfi: String, label: String, fraction: Double) {
        change { it.marked(Bookmark(UUID.randomUUID().toString(), section, cfi, label.take(200), fraction)) }
        sendOpen()
    }

    fun removeBookmark(uid: String) { change { it.unmarked(uid) }; sendOpen() }

    /** The next volume of the open book's series, when the library has one. */
    fun nextInSeries(item: MediaItem): MediaItem? {
        if (item.series.isBlank()) return null
        fun volume(m: MediaItem) = m.volume.trim().toDoubleOrNull()
        val mine = volume(item) ?: return null
        return _state.value.items.filter { it.readableFile() != null }.filter { it.series == item.series && (volume(it) ?: -1.0) > mine }.minByOrNull { volume(it)!! }
    }

    fun dismissElsewhere() = _state.update { s -> s.open?.let { s.copy(open = it.copy(elsewhere = null)) } ?: s }

    fun close() {
        val uid = _state.value.open?.item?.uid
        // The list shows where the book was left, also without a connection.
        val place = _state.value.open?.reading?.place
        val items = _state.value.items.map { if (it.uid == uid && place != null) it.copy(read_fraction = place.fraction, read_at = place.updated_at) else it }
        keep(items)
        _state.update { it.copy(open = null, items = items) }
        if (uid != null) viewModelScope.launch(Dispatchers.Main) { send(uid) }
    }

    private fun explain(e: Exception): String = when {
        e is ApiException && e.status == 401 -> tr(R.string.the_server_did_not_accept_the_token)
        e is ApiException && e.status == 403 -> tr(R.string.the_token_needs_the_media_switches_make_a)
        e is ApiException && e.status == 404 -> tr(R.string.the_server_does_not_have_this_or_is_older)
        e is java.io.IOException -> org.curodav.design.CALM_AWAY
        else -> org.curodav.design.calmWords(e)
    }
}
