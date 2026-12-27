package org.curodav.mini.files

import org.curodav.mini.notes.data.Paths
import kotlinx.coroutines.withContext
import kotlinx.coroutines.Dispatchers
import android.app.Application
import android.graphics.BitmapFactory
import android.net.Uri
import android.util.LruCache
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import org.curodav.design.CurodavPageData
import org.curodav.sdk.Conflict
import org.curodav.sdk.Connection
import org.curodav.sdk.ConnectionStore
import org.curodav.sdk.CurodavClient
import org.curodav.sdk.FileItem
import org.curodav.sdk.OfflineStore
import org.curodav.sdk.TrashItem
import java.io.File
import org.curodav.design.tr
import org.curodav.design.trn
import org.curodav.mini.R

/** What the open document screen shows. */
sealed interface Doc {
    val item: FileItem
    data class Text(override val item: FileItem, val text: String, val editable: Boolean) : Doc
    data class Image(override val item: FileItem, val bytes: ByteArray) : Doc
}

/** The dashboard and the folder browser (together "Browse"), and what is saved on the phone. */
enum class Tab { Files, Saved }

/** A volume of the Explorer (the web's canon): α, Curo's own (Collections/Notes on the server: the notes and one's own files),
 *  then each folder a device syncs (Volumes/<name>), lettered β, γ... as the web letters them by default. */
data class Volume(val label: String, val path: String) {
    val letter get() = label.substringBefore(' ')
    fun holds(p: String) = p == path || p.startsWith("$path/") || (path == Paths.ROOT && (p == TEMPLATES || p.startsWith("$TEMPLATES/")))
}

/** Templates is kept at the top of the server's tree and shows inside α, as on the web. */
const val TEMPLATES = "Templates"
const val ALPHA = "Alpha"
/** The Greek letters written out, as István reads them (2026-12-27): Alpha, Beta, Gamma... */
private val GREEK = listOf("Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta", "Eta", "Theta", "Iota", "Kappa", "Lambda", "Mu", "Nu", "Xi", "Omicron", "Pi", "Rho", "Sigma", "Tau", "Upsilon", "Phi", "Chi", "Psi", "Omega")

/** The volumes found on the server: α always, then the device folders in the order listed. */
fun volumesOf(shared: List<FileItem>): List<Volume> =
    listOf(Volume(ALPHA, Paths.ROOT)) + shared.filter { it.isFolder }.mapIndexed { i, f -> Volume("${GREEK.getOrElse(i + 1) { "·" }} ${f.name}", f.path) }


/** Full screens pushed over the tabs. */
enum class Screen { Recent }

/** A file waiting to be uploaded. */
class Pending(val name: String, val bytes: ByteArray, val mime: String)

/** An upload that hit a taken name and waits for Keep both / Replace / Skip. */
data class ConflictState(val folder: String, val queue: List<Pending>, val taken: Set<String>, val chosen: Map<String, Conflict> = emptyMap())

data class FilesState(
    val connection: Connection? = null,
    val tab: Tab = Tab.Files,
    val screen: Screen? = null,
    val path: String = Paths.ROOT,
    val items: List<FileItem> = emptyList(),
    val canAdd: Boolean = false,
    val canFolder: Boolean = false,
    /** Changes made on the phone that the server does not have yet. */
    val queued: List<FileOp> = emptyList(),
    val loading: Boolean = false,
    val error: String? = null,
    val message: String? = null,
    val undoIds: List<String> = emptyList(),
    val doc: Doc? = null,
    val offline: Boolean = false,
    /** The top folders were read since the app opened. */
    val read: Boolean = false,
    val query: String = "",
    val searching: Boolean = false,
    val results: List<FileItem>? = null,
    val selected: Set<String> = emptySet(),
    val spaces: List<FileItem> = emptyList(),
    /** The volumes to hop between; α is the default. */
    val volumes: List<Volume> = listOf(Volume(ALPHA, Paths.ROOT)),
    /** The managed folders on the server (Collections: Notes, Books, Music, ...), empty on a server older than files as the truth. */
    val collections: List<FileItem> = emptyList(),
    val recent: List<FileItem> = emptyList(),
    val saved: List<FileItem> = emptyList(),
    val pinned: Set<String> = emptySet(),
    val trash: List<TrashItem> = emptyList(),
    val cacheBytes: Long = 0,
    val external: File? = null,
    val shared: List<Uri> = emptyList(),
    val conflict: ConflictState? = null,
) {
    /** The first page, with the folders and what changed lately. */
    val topPage get() = CurodavPageData(read || collections.isNotEmpty() || spaces.isNotEmpty() || recent.isNotEmpty() || query.isNotBlank(), loading, offline, error)

    /** The open folder: what went wrong takes its place, as nothing listed there can be trusted then. */
    val folderPage get() = CurodavPageData(error == null && (results != null || items.isNotEmpty() || !loading && !offline), loading, offline, error)

    /** What a row needs to know about itself, so a row redraws only when its own marks change. */
    fun marks(item: FileItem) = RowMarks(selected.isNotEmpty(), item.path in selected, item.path in pinned || item.path in savedPaths, item.path in waitingPaths)
    private val waitingPaths: Set<String> by lazy { FileOps.ready(queued) { it.problem.isNotEmpty() }.mapNotNullTo(HashSet(), FileOps::result) }
    private val savedPaths: Set<String> by lazy { saved.mapTo(HashSet()) { it.path } }
}

data class RowMarks(val selecting: Boolean, val selected: Boolean, val saved: Boolean, val waiting: Boolean = false)

class FilesViewModel(app: Application) : AndroidViewModel(app) {
    private val store = ConnectionStore(app)
    private val offline = OfflineStore(app)
    private val cacheDir = app.cacheDir
    private val settingsStore = SettingsStore(app)
    val settings: StateFlow<AppSettings> = settingsStore.flow
    private var client: CurodavClient? = null
    private val _state = MutableStateFlow(FilesState())
    val state: StateFlow<FilesState> = _state.asStateFlow()
    private val thumbs = LruCache<String, ImageBitmap>(80)
    private val queue = FilePending.queue(app)
    /** The folder as the server listed it; the waiting changes are shown over it. */
    private var raw: List<FileItem> = emptyList()

    init {
        store.load()?.let { connect(it, persist = false) }
        viewModelScope.launch { queue.ops.collect { ops -> _state.update { it.copy(queued = ops, items = FileOps.overlay(it.path, raw, ops)) } } }
    }

    private fun shown(folder: String, items: List<FileItem>) = FileOps.overlay(folder, items, queue.ops.value)

    /** Sends the waiting changes first when there is a connection, then runs [then]. */
    private fun sendQueued(then: () -> Unit) {
        val c = client
        if (c == null || queue.ops.value.none { it.problem.isEmpty() }) { then(); return }
        viewModelScope.launch {
            runCatching { withContext(Dispatchers.IO) { queue.send(c.asFileServer(), uploads = { settingsStore.flow.value.uploadOnMobile || !FilePending.metered(getApplication()) }) } }
            then()
        }
    }

    fun discardWaiting(id: String) = queue.discard(id)
    /** Keep the phone's: the change goes over what the server holds now. */
    fun forceWaiting(id: String) { queue.retry(id, force = true); sendQueued { open(_state.value.path) } }
    fun retryWaiting(id: String) { queue.retry(id); sendQueued { open(_state.value.path) } }

    fun updateSettings(change: (AppSettings) -> AppSettings) = settingsStore.update(change)

    fun connect(connection: Connection, persist: Boolean = true) {
        client?.close()
        client = CurodavClient(connection)
        if (persist) store.save(connection)
        _state.update { FilesState(connection = connection) }
        refreshAll()
    }

    fun disconnect() {
        client?.close(); client = null; store.clear(); queue.clear()
        _state.value = FilesState()
    }

    private fun launch(block: suspend (CurodavClient) -> Unit) {
        val c = client ?: return
        viewModelScope.launch {
            runCatching { block(c) }.onFailure { e -> _state.update { it.copy(loading = false, error = org.curodav.design.calmWords(e, tr(R.string.that_could_not_be_done))) } }
        }
    }

    // ---- loading ----

    fun refreshAll() = sendQueued { loadSpaces(); loadRecent(); open(_state.value.path); refreshSaved() }

    /** Explore's cards: Curo's own place α (Collections/Notes on the server: one's notes and own files), Templates and the volumes
     *  of the user's devices; then the collections the apps keep (Books, Music...), to look through. Curo has no Home folder. */
    private fun loadSpaces() = launch { c ->
        val shared = runCatching { c.listFiles("Volumes") }.getOrNull()  // the folders shared by the user's devices (Syncthing volumes)
        if (shared != null) offline.saveListing("Volumes", shared)
        val volumes = (shared ?: offline.loadListing("Volumes"))?.items.orEmpty()
        val kept = runCatching { c.listFiles("Collections") }.getOrNull()
        if (kept != null) offline.saveListing("Collections", kept)
        val order = listOf("Books", "Articles", "Library", "Music", "Pictures", "Photos", "Videos")
        val all = (kept ?: offline.loadListing("Collections"))?.items.orEmpty().filter { it.isFolder }
        val collections = all.filter { it.path != Paths.ROOT }.sortedBy { order.indexOf(it.name).let { i -> if (i < 0) order.size else i } }
        val own = if (all.isEmpty()) emptyList() else listOf(FileItem(ALPHA, Paths.ROOT, "folder"), FileItem("Templates", "Templates", "folder"))
        _state.update { it.copy(spaces = (own + volumes).filter { f -> f.isFolder }, collections = collections, read = it.read || kept != null,
            volumes = volumesOf(volumes)) }
    }

    private fun loadRecent() = launch { c ->
        // The Library's own record files are the server's bookkeeping, not something just worked on.
        val found = runCatching { c.recent(60) }.getOrNull()?.filterNot { it.name.endsWith(".centry") }
        if (found != null) offline.saveListing("Recent", org.curodav.sdk.FolderListing("Recent", items = found))
        val items = found ?: offline.loadListing("Recent")?.items
        _state.update { it.copy(recent = items ?: it.recent) }
    }

    fun refreshSaved() = _state.update { it.copy(saved = offline.pinnedItems(), cacheBytes = offline.sizeBytes()) }

    fun open(path: String) = launch { c ->
        _state.update { it.copy(loading = true, error = null, path = path, selected = emptySet()) }
        val real = path
        var failed: Throwable? = null
        val listing = runCatching { c.listFiles(real) }.onFailure { failed = it }.getOrNull()
        if (listing != null) {
            offline.saveListing(real, listing)
            raw = listing.items
            _state.update { it.copy(loading = false, offline = false, query = "", results = null, items = shown(real, raw), canAdd = listing.can_add, canFolder = listing.canAddFolder, pinned = pinnedIn(listing.items)) }
        } else {
            val cached = offline.loadListing(real)
            if (cached == null) {
                // Nothing kept of this folder: away is said calmly, a refusal in its own words.
                val why = failed
                _state.update { it.copy(loading = false, items = emptyList(), offline = why is java.io.IOException, error = if (why is java.io.IOException) null else org.curodav.design.calmWords(why ?: Exception())) }
                return@launch
            }
            raw = cached.items
            _state.update { it.copy(loading = false, offline = true, query = "", results = null, items = shown(real, raw), canAdd = cached.can_add, canFolder = cached.canAddFolder, pinned = pinnedIn(cached.items)) }
        }
    }

    fun refresh() = refreshAll()

    private fun pinnedIn(items: List<FileItem>) = items.filter { offline.isPinned(it.path) }.map { it.path }.toSet()

    // ---- navigation ----

    fun selectTab(tab: Tab) = _state.update { it.copy(tab = tab, screen = null, doc = null, selected = emptySet()) }

    /** Opens a folder in the Files tab (from an Explore card or a search result). */
    fun openFolder(path: String) {
        _state.update { it.copy(tab = Tab.Files, screen = null, doc = null, searching = false) }
        open(path)
    }

    /** The volume a path is in; α for anything else. */
    fun volumeOf(path: String): Volume = _state.value.volumes.firstOrNull { it.path != Paths.ROOT && it.holds(path) } ?: _state.value.volumes.first()

    /** The Explorer's start: α's own folder. */
    fun home() = openFolder(Paths.ROOT)

    fun startSearch() = _state.update { it.copy(tab = Tab.Files, screen = null, searching = true) }
    fun stopSearch() = _state.update { it.copy(searching = false, query = "", results = null) }

    fun showScreen(screen: Screen?) {
        _state.update { it.copy(screen = screen) }
    }

    /** Back one step; false at the top (the system then leaves the app). */
    fun back(): Boolean {
        val s = _state.value
        when {
            s.selected.isNotEmpty() -> _state.update { it.copy(selected = emptySet()) }
            s.doc != null -> _state.update { it.copy(doc = null) }
            s.screen != null -> _state.update { it.copy(screen = null) }
            s.searching || s.query.isNotBlank() -> stopSearch()
            s.tab == Tab.Saved -> selectTab(Tab.Files)
            // Up one folder; a volume's top is the Explorer's top, where Back leaves for Today.
            s.path != volumeOf(s.path).path -> volumeOf(s.path).let { v -> s.path.substringBeforeLast('/', "").let { up -> open(if (v.holds(up)) up else v.path) } }
            else -> return false
        }
        return true
    }

    // ---- search ----

    fun search(query: String) = _state.update { it.copy(query = query, results = if (query.isBlank()) null else it.results) }

    fun searchServer(query: String) = launch { c ->
        _state.update { it.copy(loading = true, error = null) }
        val found = c.searchFiles(query.trim())
        _state.update { it.copy(loading = false, results = found) }
    }

    // ---- thumbnails ----

    fun cachedThumbnail(item: FileItem): ImageBitmap? = thumbs.get(item.path)

    /** Read and decoded away from the main thread, at about the size shown, so scrolling past pictures stays smooth. */
    suspend fun thumbnail(item: FileItem, size: Int = 256): ImageBitmap? {
        if (item.name.substringAfterLast('.', "").lowercase() !in IMAGES) return null
        thumbs.get(item.path)?.let { return it }
        val bmp = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
            val bytes = offline.pinnedFile(item.path)?.readBytes() ?: runCatching { client?.thumbnail(item.path, size) }.getOrNull() ?: return@withContext null
            decodeSmall(bytes, size)?.asImageBitmap()
        } ?: return null
        thumbs.put(item.path, bmp)
        return bmp
    }

    // ---- opening and editing ----

    fun openFile(item: FileItem) = launch { c ->
        _state.update { it.copy(loading = true, error = null) }
        val ext = item.name.substringAfterLast('.', "").lowercase()
        val doc = when {
            ext in IMAGES && item.size < 24L * 1024 * 1024 -> Doc.Image(item, offline.pinnedFile(item.path)?.readBytes() ?: c.readBytes(item.path))
            ext in TEXTS || item.size < 64 * 1024 && ext.isEmpty() -> Doc.Text(item, queue.waitingText(item.path) ?: offline.pinnedFile(item.path)?.readText() ?: c.readText(item.path), item.can_change)
            else -> { _state.update { it.copy(loading = false) }; openExternally(item); return@launch }
        }
        _state.update { it.copy(loading = false, doc = doc) }
    }

    /**
     * Saves an edited text file. Online it is looked at first, and a file changed on the web since it was opened is not written over;
     * offline, or behind other changes still waiting, the text waits in the queue, which makes the same check before sending.
     */
    fun saveText(item: FileItem, text: String) {
        val c = client
        viewModelScope.launch {
            if (c != null && !_state.value.offline && queue.ops.value.none { it.problem.isEmpty() }) {
                try {
                    val now = c.listFiles(FileOps.parent(item.path)).items.firstOrNull { it.path == item.path }
                    if (now != null && item.modified.isNotEmpty() && (now.modified != item.modified || now.size != item.size)) {
                        _state.update { it.copy(message = tr(R.string.changed_on_the_web_since_you_opened_it)) }
                        return@launch
                    }
                    c.saveText(item.path, text)
                    val saved = c.listFiles(FileOps.parent(item.path)).items.firstOrNull { it.path == item.path } ?: item
                    _state.update { it.copy(message = tr(R.string.saved), doc = (it.doc as? Doc.Text)?.copy(item = saved, text = text)) }
                    return@launch
                } catch (e: java.io.IOException) {
                    _state.update { it.copy(offline = true) }
                } catch (e: Exception) {
                    if (e is kotlinx.coroutines.CancellationException) throw e
                    _state.update { it.copy(error = org.curodav.design.calmWords(e, tr(R.string.that_could_not_be_done))) }
                    return@launch
                }
            }
            withContext(Dispatchers.IO) { queue.addWrite(item, text) }
            SendFilesWorker.schedule(getApplication())
            _state.update { it.copy(message = tr(R.string.kept_on_this_phone_sent_when_the_server_is), doc = (it.doc as? Doc.Text)?.copy(text = text)) }
        }
    }

    fun openExternally(item: FileItem) = launch { c ->
        _state.update { it.copy(loading = true) }
        val file = offline.pinnedFile(item.path) ?: File(cacheDir, "open").apply { mkdirs() }.let { dir ->
            File(dir, item.name).also { c.download(item.path, it) }
        }
        _state.update { it.copy(loading = false, external = file) }
    }

    fun externalHandled() = _state.update { it.copy(external = null) }

    // ---- saved on this device ----

    fun togglePin(item: FileItem) = launch { c ->
        if (offline.isPinned(item.path)) offline.unpin(item.path) else offline.pin(item) { c.download(item.path, it) }
        _state.update { it.copy(pinned = pinnedIn(it.items), saved = offline.pinnedItems(), cacheBytes = offline.sizeBytes(), message = if (offline.isPinned(item.path)) tr(R.string.saved_on_this_device_2) else tr(R.string.removed_from_this_device)) }
    }

    fun pinSelected() = launch { c ->
        val items = _state.value.items.filter { it.path in _state.value.selected && !it.isFolder }
        items.filter { !offline.isPinned(it.path) }.forEach { item -> offline.pin(item) { c.download(item.path, it) } }
        _state.update { it.copy(selected = emptySet(), pinned = pinnedIn(it.items), saved = offline.pinnedItems(), cacheBytes = offline.sizeBytes(), message = trn(R.plurals.n_files_saved, items.size)) }
    }

    fun removeAllSaved() {
        offline.clear()
        _state.update { it.copy(saved = emptyList(), pinned = emptySet(), cacheBytes = offline.sizeBytes(), message = tr(R.string.removed_from_this_device)) }
    }

    // ---- selection ----

    fun toggleSelect(path: String) = _state.update { it.copy(selected = if (path in it.selected) it.selected - path else it.selected + path) }
    fun selectAll() = _state.update { it.copy(selected = (it.results ?: it.items).map { f -> f.path }.toSet()) }
    fun clearSelection() = _state.update { it.copy(selected = emptySet()) }

    // ---- changes ----

    suspend fun folders(path: String): List<FileItem> = client?.listFiles(path)?.items?.filter { it.isFolder } ?: emptyList()

    /**
     * One change to the files. With a connection it is made at once; without one, or behind changes still waiting, it is kept
     * on the phone, shown over the folder and sent when the server can be reached. The phone's last change wins.
     */
    private fun change(done: String, ops: () -> List<FileOp>, online: suspend (CurodavClient, FilesState) -> Unit) {
        val c = client ?: return
        viewModelScope.launch {
            val s = _state.value
            if (!s.offline && queue.ops.value.none { it.problem.isEmpty() }) {
                try {
                    online(c, s)
                    val listing = c.listFiles(s.path)
                    raw = listing.items
                    _state.update { it.copy(items = shown(it.path, raw), selected = emptySet(), message = done) }
                    loadRecent(); loadSpaces()
                    return@launch
                } catch (e: java.io.IOException) {
                    _state.update { it.copy(offline = true) }
                } catch (e: Exception) {
                    if (e is kotlinx.coroutines.CancellationException) throw e
                    _state.update { it.copy(loading = false, error = org.curodav.design.calmWords(e, tr(R.string.that_could_not_be_done))) }
                    return@launch
                }
            }
            ops().forEach { queue.add(it) }
            SendFilesWorker.schedule(getApplication())
            _state.update { it.copy(selected = emptySet(), message = tr(R.string.kept_on_this_phone_sent_when_the_server_is)) }
        }
    }

    fun newFolder(name: String) {
        val parent = _state.value.path.ifEmpty { Paths.ROOT }
        change(tr(R.string.done), { listOf(FileOp(queue.id(), FileOp.MKDIR, parent, name)) }) { c, _ -> c.newFolder(parent, name) }
    }

    fun rename(item: FileItem, name: String) = change(tr(R.string.done), { listOf(FileOp(queue.id(), FileOp.RENAME, item.path, name, size = item.size, itemType = item.type, modified = item.modified)) }) { c, _ -> c.rename(item.path, name) }
    fun move(item: FileItem, to: String) = change(tr(R.string.done), { listOf(FileOp(queue.id(), FileOp.MOVE, item.path, to, size = item.size, itemType = item.type, modified = item.modified)) }) { c, _ -> c.move(item.path, to) }
    fun moveSelected(to: String) {
        val picked = _state.value.items.filter { it.path in _state.value.selected }
        change(tr(R.string.moved), { picked.map { FileOp(queue.id(), FileOp.MOVE, it.path, to, size = it.size, itemType = it.type, modified = it.modified) } }) { c, _ -> picked.forEach { c.move(it.path, to) } }
    }

    /** Deletes to the server trash and offers Undo; without a connection the deletion waits on the phone (no Undo there). */
    fun delete(paths: Collection<String>) {
        val c = client ?: return
        viewModelScope.launch {
            if (!_state.value.offline && queue.ops.value.none { it.problem.isEmpty() }) {
                try {
                    val ids = paths.map { c.delete(it).trash_id }.filter { it.isNotEmpty() }
                    val listing = c.listFiles(_state.value.path)
                    raw = listing.items
                    _state.update { it.copy(items = shown(it.path, raw), selected = emptySet(), undoIds = ids, message = tr(R.string.moved_to_the_trash, paths.size)) }
                    loadRecent(); loadSpaces()
                    return@launch
                } catch (e: java.io.IOException) {
                    _state.update { it.copy(offline = true) }
                } catch (e: Exception) {
                    if (e is kotlinx.coroutines.CancellationException) throw e
                    _state.update { it.copy(loading = false, error = org.curodav.design.calmWords(e, tr(R.string.that_could_not_be_done))) }
                    return@launch
                }
            }
            // What the phone last knew of each goes along, so a file changed on the server since is not deleted.
            val known = _state.value.let { it.items + it.results.orEmpty() + it.recent + it.saved }
            paths.forEach { path ->
                val item = known.firstOrNull { it.path == path }
                queue.add(FileOp(queue.id(), FileOp.DELETE, path, size = item?.size ?: 0, itemType = item?.type.orEmpty(), modified = item?.modified.orEmpty()))
            }
            SendFilesWorker.schedule(getApplication())
            _state.update { it.copy(selected = emptySet(), message = tr(R.string.kept_on_this_phone_sent_when_the_server_is)) }
        }
    }

    fun undoDelete() = launch { c ->
        _state.value.undoIds.forEach { c.restore(it) }
        val listing = c.listFiles(_state.value.path)
        raw = listing.items
        _state.update { it.copy(items = shown(it.path, raw), undoIds = emptyList(), message = tr(R.string.restored)) }
        loadRecent(); loadSpaces()
    }

    fun clearMessage() = _state.update { it.copy(message = null) }
    fun clearUndo() = _state.update { it.copy(undoIds = emptyList()) }
    fun clearError() = _state.update { it.copy(error = null) }

    // ---- trash ----

    fun loadTrash() = launch { c -> _state.update { it.copy(trash = c.trash()) } }

    fun restoreFromTrash(item: TrashItem) = launch { c ->
        c.restore(item.id)
        _state.update { it.copy(trash = c.trash(), message = tr(R.string.restored_2, item.name)) }
        loadRecent(); open(_state.value.path)
    }

    fun purgeFromTrash(item: TrashItem) = launch { c ->
        c.purge(item.id)
        _state.update { it.copy(trash = c.trash(), message = tr(R.string.deleted_for_good)) }
    }

    // ---- uploads with the Keep both / Replace / Skip choice ----

    fun upload(name: String, bytes: ByteArray, mime: String) = startUpload(_state.value.path.ifEmpty { Paths.ROOT }, listOf(Pending(name, bytes, mime)))

    fun startUpload(folder: String, files: List<Pending>) = launch { c ->
        val taken = try { c.listFiles(folder).items.map { it.name }.toSet() } catch (e: java.io.IOException) { keepUploads(folder, files); return@launch }
        val clashes = files.filter { it.name in taken }.map { it.name }.toSet()
        if (clashes.isEmpty()) finishUpload(c, folder, files, emptyMap()) else _state.update { it.copy(conflict = ConflictState(folder, files, clashes)) }
    }

    /** Without a connection the files are copied into the app and sent later (on Wi-Fi unless Settings says otherwise); a taken name is kept next to the other. */
    private suspend fun keepUploads(folder: String, files: List<Pending>) {
        val s = _state.value
        val names = if (s.path == folder) s.items.mapTo(HashSet()) { it.name } else HashSet()
        withContext(Dispatchers.IO) { files.forEach { f -> val name = FileOps.phoneName(f.name, names); names += name; queue.addUpload(folder, name, f.bytes, f.mime) } }
        SendFilesWorker.schedule(getApplication())
        _state.update { it.copy(offline = true, shared = emptyList(), message = tr(R.string.kept_on_this_phone_sent_when_the_server_is)) }
    }

    /** The user chose for the next clashing name (or for all of them). */
    fun resolveConflict(choice: Conflict, applyToAll: Boolean) = launch { c ->
        val cs = _state.value.conflict ?: return@launch
        val next = cs.taken.firstOrNull { it !in cs.chosen } ?: return@launch
        val chosen = if (applyToAll) cs.taken.associateWith { choice } + cs.chosen else cs.chosen + (next to choice)
        if (cs.taken.all { it in chosen }) {
            _state.update { it.copy(conflict = null) }
            finishUpload(c, cs.folder, cs.queue, chosen)
        } else _state.update { it.copy(conflict = cs.copy(chosen = chosen)) }
    }

    fun cancelConflict() = _state.update { it.copy(conflict = null) }

    private suspend fun finishUpload(c: CurodavClient, folder: String, files: List<Pending>, chosen: Map<String, Conflict>) {
        var saved = 0
        try {
            files.forEach { f -> if (c.upload(folder, f.name, f.bytes, f.mime, chosen[f.name] ?: Conflict.KeepBoth)) saved++ }
        } catch (e: Exception) {
            if (e is kotlinx.coroutines.CancellationException) throw e
            transferNotice(tr(R.string.upload_stopped), tr(R.string.of_uploaded_to_the_rest_did_not_reach_the, saved, files.size, folder.substringAfterLast('/')))
            throw e
        }
        transferNotice(if (saved == 1) tr(R.string.uploaded, files.first().name) else trn(R.plurals.n_files_uploaded, saved), tr(R.string.to, folder.substringAfterLast('/')) +
            if (saved < files.size) tr(R.string.skipped, files.size - saved) else "")
        val listing = c.listFiles(_state.value.path)
        raw = listing.items
        _state.update { it.copy(items = shown(it.path, raw), shared = emptyList(), message = if (saved == files.size) trn(R.plurals.n_files_uploaded, saved) else tr(R.string.uploaded_skipped, saved, files.size - saved)) }
        loadRecent()
    }

    fun share(uris: List<Uri>) = _state.update { it.copy(shared = uris) }
    fun cancelShare() = _state.update { it.copy(shared = emptyList()) }

    fun uploadShared(folder: String) {
        val uris = _state.value.shared
        val resolver = getApplication<Application>().contentResolver
        _state.update { it.copy(shared = emptyList()) }
        viewModelScope.launch {
            // The other app may have withdrawn its permission, or the file may be gone.
            val files = withContext(Dispatchers.IO) {
                uris.mapNotNull { uri ->
                    runCatching {
                        val name = resolver.query(uri, null, null, null, null)?.use { q -> if (q.moveToFirst()) q.getString(q.getColumnIndexOrThrow("_display_name")) else null } ?: "shared"
                        val bytes = resolver.openInputStream(uri)!!.use { it.readBytes() }
                        Pending(name, bytes, resolver.getType(uri) ?: "application/octet-stream")
                    }.getOrNull()
                }
            }
            if (files.size < uris.size) _state.update { it.copy(message = if (files.isEmpty()) tr(R.string.the_shared_file_could_not_be_read) else trn(R.plurals.n_shared_unread, uris.size - files.size)) }
            if (files.isNotEmpty()) startUpload(folder, files)
        }
    }

    fun clearDeviceCopies() = removeAllSaved()

    companion object {
        val IMAGES = setOf("jpg", "jpeg", "png", "webp", "gif", "bmp")
        val TEXTS = setOf("txt", "md", "markdown", "json", "csv", "log", "yml", "yaml", "toml", "ini", "xml", "html", "css", "js", "py", "kt", "tex", "bib")
    }
}

/** A picture decoded at no more than about twice [size] on its shorter side. */
fun decodeSmall(bytes: ByteArray, size: Int): android.graphics.Bitmap? {
    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
    var sample = 1
    while (minOf(bounds.outWidth, bounds.outHeight) / (sample * 2) >= size * 2) sample *= 2
    return BitmapFactory.decodeByteArray(bytes, 0, bytes.size, BitmapFactory.Options().apply { inSampleSize = sample })
}

/** Only while the app is not on screen: there the snackbar already says it. */
private fun FilesViewModel.transferNotice(title: String, text: String) {
    val context = getApplication<android.app.Application>()
    val state = android.app.ActivityManager.RunningAppProcessInfo().also { android.app.ActivityManager.getMyMemoryState(it) }
    if (state.importance <= android.app.ActivityManager.RunningAppProcessInfo.IMPORTANCE_FOREGROUND) return
    org.curodav.design.CurodavNotify.channels(context, listOf(org.curodav.design.CurodavChannel("transfers", tr(R.string.transfers), tr(R.string.when_uploads_finish_or_stop))))
    val open = android.app.PendingIntent.getActivity(context, 7, android.content.Intent(context, org.curodav.mini.MainActivity::class.java).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK),
        android.app.PendingIntent.FLAG_IMMUTABLE)
    val notification = org.curodav.design.CurodavNotify.builder(context, "transfers", org.curodav.mini.R.drawable.ic_notification, "org.curodav.mini.files.transfers")
        .setContentTitle(title).setContentText(text).setContentIntent(open).build()
    org.curodav.design.CurodavNotify.show(context, title.hashCode(), notification, "org.curodav.mini.files.transfers", org.curodav.mini.R.drawable.ic_notification, tr(R.string.files))
}
