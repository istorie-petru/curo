package org.curodav.pineart.art

import android.app.Application
import android.content.ContentValues
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import java.io.File
import java.io.IOException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import org.curodav.design.tr
import org.curodav.pineart.R
import org.curodav.pineart.data.Logic
import org.curodav.pineart.data.Search
import org.curodav.sdk.ApiException
import org.curodav.sdk.pictureUrl
import org.curodav.sdk.api.ArtCollection
import org.curodav.sdk.ConnectionStore
import org.curodav.sdk.CurodavClient
import org.curodav.sdk.api.ApiFile
import org.curodav.sdk.api.ArtBoardBody
import org.curodav.sdk.api.ArtBoardItemsBody
import org.curodav.sdk.api.ArtBulkBody
import org.curodav.sdk.api.ArtCategoryBody
import org.curodav.sdk.api.ArtCropBody
import org.curodav.sdk.api.ArtItemBody
import org.curodav.sdk.api.ArtKeywordBody
import org.curodav.sdk.api.ArtMergeBody
import org.curodav.sdk.api.ArtProfileBody
import org.curodav.sdk.api.ArtRuleBody
import org.curodav.sdk.api.ArtShownBody
import org.curodav.sdk.api.CurodavApi
import org.curodav.sdk.api.api
import org.curodav.sdk.api.ArtItem as Picture
import org.curodav.sdk.serverFeatures

/** The size every saved picture is kept at on the phone: the grid's, so the walls show whole without the server. */
const val PINNED_SIZE = 480

data class ArtState(
    val art: ArtCollection = ArtCollection(),
    val nsfw: Boolean = false,
    /** NSFW mode asks for the screen lock and does not outlast a longer absence. */
    val locked: Boolean = true,
    val search: Search = Search(seed = (System.currentTimeMillis() / 1000).toInt()),
    /** Pictures another app shared, waiting to be saved. */
    val incoming: List<Uri> = emptyList(),
    val busy: Boolean = false,
    val offline: Boolean = false,
    /** The collection was read since the app opened, what was kept from before counts by itself. */
    val read: Boolean = false,
    val refreshing: Boolean = false,
    /** What the server refused at the last read. */
    val problem: String? = null,
    val message: String? = null,
    val lookAlikes: List<List<String>>? = null,
    /** A file ready to be handed to another app. */
    val share: File? = null,
    /** Pictures just moved to the bin, which can be brought back. */
    val binned: List<String> = emptyList(),
) {
    val page get() = org.curodav.design.CurodavPageData(read || art.items.isNotEmpty() || art.boards.isNotEmpty(), refreshing, offline, problem)
}

class ArtViewModel(app: Application) : AndroidViewModel(app) {
    private val connections = ConnectionStore(app)
    private val prefs = app.getSharedPreferences("art", Application.MODE_PRIVATE)
    private val cache = File(app.filesDir, "art.json")
    private val json = Json { ignoreUnknownKeys = true }
    private var client: CurodavClient? = null
    private var address: String? = null
    private val _state = MutableStateFlow(ArtState(ArtCollection(), prefs.getBoolean("nsfw", false) && !prefs.getBoolean("lock", true), locked = prefs.getBoolean("lock", true)))
    val state = _state.asStateFlow()

    init {
        // The saved copy is read away from the screen's thread; a server answer that came first wins.
        viewModelScope.launch(Dispatchers.IO) {
            val kept = runCatching { Logic.keepable(Logic.read(json, cache.readText())) }.getOrNull() ?: return@launch
            _state.update { if (it.read || it.art.items.isNotEmpty() || it.art.boards.isNotEmpty()) it else it.copy(art = kept) }
        }
        // Before 2026-12-16 pictures seen in NSFW mode were kept in the picture cache like any other; it is emptied once.
        if (!prefs.getBoolean("nsfw_cache_emptied", false)) {
            viewModelScope.launch(Dispatchers.IO) { File(app.cacheDir, "covers").deleteRecursively(); prefs.edit().putBoolean("nsfw_cache_emptied", true).apply() }
        }
    }

    override fun onCleared() { client?.close() }

    fun connected() {
        val connection = connections.load() ?: return
        if (address == connection.baseUrl + connection.token) return
        address = connection.baseUrl + connection.token
        client?.close(); client = CurodavClient(connection); readsChanges = null
        org.curodav.pineart.Copies.start(getApplication())
        refresh()
    }

    fun signedOut() {
        org.curodav.pineart.Copies.stop(getApplication())
        cache.delete(); prefs.edit().clear().apply(); client?.close(); client = null; address = null
        org.curodav.design.KeptPictures(getApplication(), "covers").clear()
        org.curodav.pineart.refreshWidgets(getApplication())
        _state.update { ArtState(incoming = it.incoming) }
    }

    private var readAt = 0L
    private var readsChanges: Boolean? = null

    /**
     * The collection, asking only for what changed since the last read when the server can say it. NSFW mode always reads
     * whole, as the copy on the phone holds no sensitive pictures to lay the changes over.
     */
    private suspend fun collection(c: CurodavClient): ArtCollection {
        val nsfw = _state.value.nsfw
        val since = prefs.getString("cursor", "").orEmpty()
        val kept = Logic.keepable(_state.value.art)
        val can = readsChanges ?: runCatching { org.curodav.sdk.CHANGES_SINCE in c.serverFeatures() }.getOrDefault(false).also { readsChanges = it }
        if (nsfw || !can || since.isEmpty() || kept.items.isEmpty()) return c.api.artCollection(sensitive = nsfw)
        val answer = c.api.artCollection(sensitive = false, since = since)
        return if (!answer.partial) answer else answer.copy(items = org.curodav.sdk.Deltas.merge(kept.items, answer.items, answer.removed, Picture::uid), partial = false, removed = emptyList())
    }

    private suspend fun read(c: CurodavClient) {
        // A large collection is unpacked away from the screen, and written down only when it differs. Sensitive pictures are asked
        // for only in NSFW mode, and never written down: the phone's storage holds none of them.
        val found = withContext(Dispatchers.Default) { collection(c) }
        val changed = withContext(Dispatchers.Default) { found != _state.value.art }
        if (changed) withContext(Dispatchers.IO) { cache.writeText(json.encodeToString(ArtCollection.serializer(), Logic.keepable(found))); org.curodav.pineart.refreshWidgets(getApplication()) }
        if (!_state.value.nsfw) prefs.edit().putString("cursor", found.cursor).apply()
        val away = org.curodav.sdk.ServerReach.unreachable.value
        if (!away) readAt = System.currentTimeMillis()
        _state.update { it.copy(art = if (changed) found else it.art, offline = away, read = true, problem = null) }
        if (!away) withContext(Dispatchers.IO) { runCatching { pin(c, Logic.keepable(found).items) } }
    }

    /**
     * Every saved picture keeps its grid picture on the phone for good, like a kept song's cover: new ones a few hundred at a time
     * while the server answers, and pictures removed elsewhere let go. Sensitive pictures are never written down.
     */
    private suspend fun pin(c: CurodavClient, pictures: List<org.curodav.sdk.api.ArtItem>) {
        val store = org.curodav.design.KeptPictures(getApplication(), "covers")
        val urls = pictures.map { c.pictureUrl(it, PINNED_SIZE) }
        store.retain(urls)
        val missing = urls.filter { !store.isKept(it) }
        if (missing.isNotEmpty()) org.curodav.pineart.Copies.rest(getApplication())
        missing.take(300).forEach { if (!store.keep(it, c.authorization)) return }
    }

    /** Reads again only when what is shown is a few minutes old, so moving between pages costs nothing. */
    fun refreshIfOld() { if (System.currentTimeMillis() - readAt > 3 * 60_000L) refresh() }

    fun refresh() {
        val c = client ?: return
        viewModelScope.launch {
            _state.update { it.copy(refreshing = true) }
            try { read(c) } catch (e: Exception) {
                if (e is CancellationException) throw e
                // A server out of reach is the strip's to say; what it refused is the page's before the first read, a message after.
                val said = if (e is IOException) null else explain(e)
                _state.update { it.copy(offline = e is IOException, problem = said, message = if (it.page.has) said ?: it.message else it.message) }
            } finally {
                _state.update { it.copy(refreshing = false) }
            }
        }
    }

    /** Turning NSFW mode off forgets the sensitive pictures at once; either way the collection is read again for the mode. */
    fun nsfw(on: Boolean) {
        prefs.edit().putBoolean("nsfw", on).apply()
        _state.update { it.copy(nsfw = on, art = if (on) it.art else Logic.keepable(it.art)) }
        readAt = 0L; refresh()
    }
    fun lock(on: Boolean) { prefs.edit().putBoolean("lock", on).apply(); _state.update { it.copy(locked = on) } }

    private var leftAt = 0L
    fun left() { leftAt = android.os.SystemClock.elapsedRealtime() }
    /** A minute away is enough for share sheets and the picker; after longer, a locked NSFW mode is off again. */
    fun came() { if (leftAt > 0 && _state.value.locked && _state.value.nsfw && android.os.SystemClock.elapsedRealtime() - leftAt > 60_000) nsfw(false); leftAt = 0 }
    fun search(change: (Search) -> Search) = _state.update { it.copy(search = change(it.search)) }
    fun reshuffle() { search { it.copy(seed = it.seed + 1) }; refresh() }
    fun say(message: String) = _state.update { it.copy(message = message) }
    fun clearMessage() = _state.update { it.copy(message = null) }

    private fun explain(e: Exception): String = when {
        e is IOException -> tr(R.string.this_needs_a_connection_to_the_server)
        e is ApiException && e.status == 403 -> tr(R.string.the_token_may_not_change_media_pair_the)
        e is ApiException && e.status == 404 -> tr(R.string.not_found_on_the_server_it_may_be_older)
        e is ApiException -> Regex("\"message\"\\s*:\\s*\"([^\"]+)\"").find(e.message.orEmpty())?.groupValues?.get(1) ?: tr(R.string.the_server_refused_the_change)
        else -> org.curodav.design.calmWords(e)
    }

    /** One change on the server, after which the collection is read again. */
    fun act(done: String? = null, then: () -> Unit = {}, call: suspend (CurodavClient) -> Unit) {
        val c = client ?: return
        viewModelScope.launch {
            _state.update { it.copy(busy = true) }
            try {
                call(c)
                _state.update { it.copy(message = done) }
                then()
                runCatching { read(c) }.onFailure { if (it is CancellationException) throw it }
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                _state.update { it.copy(message = explain(e)) }
            } finally {
                _state.update { it.copy(busy = false) }
            }
        }
    }

    private fun change(done: String? = null, then: () -> Unit = {}, call: suspend (CurodavApi) -> Unit) = act(done, then) { call(it.api) }

    // ---- pictures ----

    fun edit(uid: String, title: String, description: String, source: String, keywords: List<String>) =
        change(tr(R.string.saved)) { it.artChangeItem(uid, ArtItemBody(title = title, description = description, source_url = source, tags = keywords)) }

    fun addKeyword(uids: List<String>, keyword: String) = change(tr(R.string.keyword_added)) { it.artBulk(ArtBulkBody(uids = uids, add = listOf(keyword))) }
    fun addToBoard(uids: List<String>, board: String) = change(tr(R.string.added_to_the_board)) { it.artBoardItems(board, ArtBoardItemsBody(add = uids)) }
    fun removeFromBoard(uids: List<String>, board: String) = change(tr(R.string.removed_from_the_board)) { it.artBoardItems(board, ArtBoardItemsBody(remove = uids)) }
    fun order(board: String, uids: List<String>) = change { it.artBoardItems(board, ArtBoardItemsBody(order = uids)) }
    fun bin(uids: List<String>) = change(then = { _state.update { it.copy(binned = uids) } }) { it.artBulk(ArtBulkBody(uids = uids, delete = true)) }
    fun undoBin() { val uids = _state.value.binned; _state.update { it.copy(binned = emptyList()) }; act { c -> uids.forEach { c.api.artRestoreItem(it) } } }
    fun forgetBinned() = _state.update { it.copy(binned = emptyList()) }
    fun restore(uid: String) = change(tr(R.string.restored)) { it.artRestoreItem(uid) }
    fun purge(uids: List<String>) = act(tr(R.string.deleted_for_good)) { c -> uids.forEach { c.api.artDeleteItem(it, forever = true) } }

    fun showVersion(uid: String, version: String) = change { it.artShowVersion(uid, ArtShownBody(version = version)) }
    fun detach(uid: String, version: String) = change(tr(R.string.now_a_picture_of_its_own)) { it.artDetachVersion(uid, version) }
    fun addVersion(uid: String, picked: Uri, label: String) = act(tr(R.string.version_added)) { it.api.artAddVersion(uid, picture(bytes(picked)), label) }
    fun crop(uid: String, box: List<Float>, target: String, board: String, then: () -> Unit) =
        change(tr(R.string.cropped), then) { it.artCrop(uid, ArtCropBody(box = box.map(Float::toDouble), target = target, board = board)) }

    fun share(picture: Picture) = act { c ->
        val data = c.api.artImage(picture.uid)
        val file = withContext(Dispatchers.IO) {
            val folder = File(getApplication<Application>().cacheDir, "share").apply { deleteRecursively(); mkdirs() }
            File(folder, name(picture, data)).apply { writeBytes(data) }
        }
        _state.update { it.copy(share = file) }
    }

    fun shared() = _state.update { it.copy(share = null) }

    private fun name(picture: Picture, data: ByteArray): String {
        val ext = when { data.size > 3 && data[0] == 0x89.toByte() -> "png"; data.size > 3 && data[0] == 0x47.toByte() -> "gif"; data.size > 12 && data[8] == 0x57.toByte() -> "webp"; else -> "jpg" }
        return picture.title.filter { it.isLetterOrDigit() || it == ' ' || it == '-' }.trim().take(60).ifEmpty { "picture-" + picture.uid.take(8) } + ".$ext"
    }

    /** Keeps the original in the phone's Pictures, where the gallery shows it. */
    fun download(picture: Picture) = act(tr(R.string.saved_to_pictures_pineart)) { c ->
        val data = c.api.artImage(picture.uid)
        withContext(Dispatchers.IO) {
            val app = getApplication<Application>()
            val name = name(picture, data)
            if (Build.VERSION.SDK_INT >= 29) {
                val values = ContentValues().apply {
                    put(MediaStore.Images.Media.DISPLAY_NAME, name); put(MediaStore.Images.Media.MIME_TYPE, "image/" + name.substringAfterLast('.').replace("jpg", "jpeg"))
                    put(MediaStore.Images.Media.RELATIVE_PATH, Environment.DIRECTORY_PICTURES + "/Pineart")
                }
                val target = app.contentResolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values) ?: throw IllegalStateException(tr(R.string.the_picture_could_not_be_saved))
                app.contentResolver.openOutputStream(target)?.use { it.write(data) } ?: throw IllegalStateException(tr(R.string.the_picture_could_not_be_saved))
            } else File(app.getExternalFilesDir(Environment.DIRECTORY_PICTURES), name).writeBytes(data)
        }
    }

    /** A picture as the server takes it: the server tells the type from the bytes. */
    private fun picture(data: ByteArray) = ApiFile("picture", data, "image/*")

    private suspend fun bytes(uri: Uri): ByteArray = withContext(Dispatchers.IO) {
        // Only content another app hands over is read, never a path into this app.
        require(uri.scheme == "content") { tr(R.string.this_picture_cannot_be_read) }
        getApplication<Application>().contentResolver.openInputStream(uri)?.use { it.readBytes() } ?: error("This picture cannot be read")
    }

    // ---- keywords, categories, rules ----

    fun saveKeyword(name: String, newName: String, category: String, sensitive: Boolean, link: String) =
        change(tr(R.string.saved)) { it.artSaveKeyword(name, ArtKeywordBody(name = newName, category = category, sensitive = sensitive, link_url = link)) }
    fun mergeKeyword(name: String, into: String) = change(tr(R.string.joined_with, into)) { it.artMergeKeyword(name, ArtMergeBody(into)) }
    fun deleteKeywords(names: List<String>) = act(tr(R.string.deleted)) { c -> names.forEach { c.api.artDeleteKeyword(it) } }
    fun saveCategory(name: String, newName: String, links: Boolean) = change(tr(R.string.saved)) { it.artSaveCategory(name, ArtCategoryBody(name = newName, links_enabled = links)) }
    fun deleteCategory(name: String) = change(tr(R.string.deleted)) { it.artDeleteCategory(name) }
    fun addRule(name: String, from: String, to: String, via: String) = change(tr(R.string.rule_added)) { it.artAddRule(ArtRuleBody(from_category = from, to_category = to, via_category = via, name = name)) }
    fun deleteRule(uid: String) = change(tr(R.string.deleted)) { it.artDeleteRule(uid) }
    fun findLookAlikes() = act { c -> val found = c.api.artNearDuplicates().pairs; _state.update { it.copy(lookAlikes = found) } }

    // ---- boards, links, profile ----

    fun saveBoard(uid: String, name: String, description: String, dynamic: Boolean, all: Boolean, query: List<String>, tabs: List<String>, add: List<String> = emptyList()) {
        val body = ArtBoardBody(name = name, description = description, dynamic = dynamic, match_mode = if (all) "all" else "any", query = query, sub_tags = tabs)
        act(tr(R.string.saved)) { c ->
            val made = if (uid.isEmpty()) c.api.artAddBoard(body) else c.api.artChangeBoard(uid, body)
            if (add.isNotEmpty()) c.api.artBoardItems(made.uid, ArtBoardItemsBody(add = add))
        }
    }

    fun deleteBoard(uid: String, then: () -> Unit) = change(tr(R.string.board_deleted), then) { it.artDeleteBoard(uid) }

    /** Writes Curodav's own profile, the one every app shows. */
    fun profile(name: String, description: String) = change(tr(R.string.saved)) { it.artProfile(ArtProfileBody(display_name = name, description = description)) }

    // ---- saving shared pictures ----

    fun receive(pictures: List<Uri>) = _state.update { it.copy(incoming = pictures.take(50)) }
    fun dismissIncoming() = _state.update { it.copy(incoming = emptyList()) }

    fun save(title: String, keywords: String, board: String) {
        val c = client ?: return say(tr(R.string.connect_to_your_server_first))
        val pictures = _state.value.incoming
        if (pictures.isEmpty() || _state.value.busy) return
        _state.update { it.copy(busy = true) }
        viewModelScope.launch {
            var done = 0
            try {
                for (uri in pictures) { c.api.artSave(picture(bytes(uri)), title = if (pictures.size == 1) title else "", tags = keywords, board = board, source_url = ""); done++ }
                _state.update { it.copy(busy = false, incoming = emptyList(), message = if (done == 1) tr(R.string.picture_saved) else tr(R.string.pictures_saved, done)) }
                refresh()
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                // What was saved leaves the list, so trying again sends only the rest.
                _state.update { it.copy(busy = false, incoming = pictures.drop(done), message = tr(R.string.not_saved, explain(e))) }
            }
        }
    }
}
