package org.curodav.mini.files

import android.content.Context
import android.net.ConnectivityManager
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.io.File
import java.io.IOException
import java.util.UUID
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import org.curodav.design.tr
import org.curodav.mini.R
import org.curodav.sdk.ApiException
import org.curodav.sdk.ConnectionStore
import org.curodav.sdk.Conflict
import org.curodav.sdk.CurodavClient
import org.curodav.mini.tasks.refusesOlder
import org.curodav.sdk.FileItem
import org.curodav.sdk.currentFile
import org.curodav.sdk.deleteSeen
import org.curodav.sdk.moveSeen
import org.curodav.sdk.renameSeen

/**
 * A file change made on the phone that the server does not have yet. [path] is what it works on (the parent folder for a new
 * folder or an upload), [arg] the name or the destination, [staged] the copy of an uploaded file kept in the app until it is sent.
 * [modified] and [size] are what the phone last knew of the file, empty for one only the phone knows. [problem] says why a change
 * is held; [why] is CLASH when the user has to choose, GONE when there is nothing left to send it to, KEPT for a dropped deletion.
 */
@Serializable
data class FileOp(val id: String, val kind: String, val path: String, val arg: String = "", val staged: String = "", val mime: String = "", val size: Long = 0, val problem: String = "", val itemType: String = "",
    val modified: String = "", val why: String = "", val force: Boolean = false) {
    companion object { const val MKDIR = "mkdir"; const val UPLOAD = "upload"; const val RENAME = "rename"; const val MOVE = "move"; const val DELETE = "delete"; const val WRITE = "write"
        const val CLASH = "clash"; const val GONE = "gone"; const val KEPT = "kept" }

    /** What the Changes waiting list shows. */
    val title get() = when (kind) {
        MKDIR -> tr(R.string.new_folder, arg); UPLOAD -> tr(R.string.upload, arg); RENAME -> tr(R.string.rename_to, path.substringAfterLast('/'), arg)
        MOVE -> tr(R.string.move_to, path.substringAfterLast('/'), arg.substringAfterLast('/')); WRITE -> tr(R.string.changes_to, path.substringAfterLast('/')); else -> tr(R.string.delete_3, path.substringAfterLast('/'))
    }
}

/** What to do with a waiting change once the server has been looked at. */
sealed interface Verdict {
    data class Send(val op: FileOp) : Verdict
    /** The server already holds it, as after a reply that never arrived. */
    data object Done : Verdict
    data class Hold(val problem: String, val why: String = "") : Verdict
}

/** The pure rules: how waiting changes show over a folder listing read from the server, and what happens when both sides changed. */
object FileOps {
    fun parent(path: String) = path.substringBeforeLast('/', "Home")
    private fun join(folder: String, name: String) = "$folder/$name"

    /** A free name next to a taken one: "plan (phone).txt", then "plan (phone 2).txt". */
    fun phoneName(name: String, taken: Set<String>): String {
        if (name !in taken) return name
        val dot = name.lastIndexOf('.').takeIf { it > 0 } ?: name.length
        return generateSequence(1) { it + 1 }.map { n -> name.take(dot) + (if (n == 1) " (phone)" else " (phone $n)") + name.drop(dot) }.first { it !in taken }
    }

    /** Where the thing a change works on is once it has been sent; null for a deletion. */
    fun result(op: FileOp): String? = when (op.kind) {
        FileOp.MKDIR, FileOp.UPLOAD -> join(op.path, op.arg)
        FileOp.RENAME -> join(parent(op.path), op.arg)
        FileOp.MOVE -> join(op.arg, op.path.substringAfterLast('/'))
        else -> null
    }

    private fun under(path: String, top: String) = path == top || path.startsWith("$top/")

    /** Whether [later] works on what [earlier] makes, renames or moves. A file of the server with an upload's name is not that upload. */
    private fun builds(later: FileOp, earlier: FileOp): Boolean {
        val made = result(earlier) ?: return false
        if (earlier.kind == FileOp.UPLOAD && later.modified.isNotEmpty()) return false
        return under(later.path, made) || later.kind == FileOp.MOVE && under(later.arg, made)
    }

    /** The changes that may go now, in order: not the [held] ones, nor any that builds on one of those. */
    fun ready(ops: List<FileOp>, held: (FileOp) -> Boolean): List<FileOp> {
        val waiting = mutableListOf<FileOp>()
        return ops.filter { op -> (!held(op) && waiting.none { builds(op, it) }).also { if (!it) waiting += op } }
    }

    /** Adds a change. Deleting what only the phone knows takes back what made it instead, unless it is being sent right now. */
    fun add(ops: List<FileOp>, op: FileOp, sending: String? = null): List<FileOp> {
        if (op.kind == FileOp.WRITE) {
            // A newer edit of a file still waiting replaces the older one and keeps the time the file was first read at.
            val older = ops.lastOrNull { it.kind == FileOp.WRITE && it.path == op.path && it.id != sending && it.problem.isEmpty() }
            return if (older == null) ops + op else ops.map { if (it.id == older.id) op.copy(id = older.id, modified = older.modified, size = older.size) else it }
        }
        if (op.kind != FileOp.DELETE || op.modified.isNotEmpty()) return ops + op
        val at = ops.indexOfLast { (it.kind == FileOp.UPLOAD || it.kind == FileOp.MKDIR) && result(it) == op.path }
        if (at < 0 || ops[at].id == sending) return ops + op
        val gone = mutableListOf(ops[at])
        ops.drop(at + 1).forEach { o -> if (gone.any { builds(o, it) }) gone += o }
        // A file of the server that was moved into the new folder has to be deleted there.
        return if (gone.drop(1).any { it.id == sending || it.kind == FileOp.MOVE || it.kind == FileOp.RENAME }) ops + op else ops - gone.toSet()
    }

    /** Takes a change back; what was built on it works on the thing where it still is. An upload into a folder that is not made stays. */
    fun discard(ops: List<FileOp>, id: String): List<FileOp> {
        val at = ops.indexOfFirst { it.id == id }
        if (at < 0) return ops
        val op = ops[at]
        val later = ops.drop(at + 1)
        val made = result(op)
        val rest = when (op.kind) {
            FileOp.UPLOAD -> { val gone = mutableListOf(op); later.filter { o -> gone.none { builds(o, it) }.also { if (!it) gone += o } } }
            FileOp.RENAME, FileOp.MOVE -> {
                val moved = mutableListOf(made!! to op.path)
                fun back(path: String) = moved.lastOrNull { under(path, it.first) }?.let { it.second + path.removePrefix(it.first) } ?: path
                later.map { o ->
                    val next = o.copy(path = back(o.path), arg = if (o.kind == FileOp.MOVE) back(o.arg) else o.arg)
                    val was = result(o); val now = result(next)
                    if (was != null && now != null && was != now) moved += was to now
                    next
                }
            }
            else -> later
        }
        return ops.take(at) + rest
    }

    /** An upload that got another name than it was given: what was done to it on the phone follows. */
    fun follow(ops: List<FileOp>, from: String, to: String): List<FileOp> =
        if (from == to) ops else ops.map { if (it.path == from && it.modified.isEmpty() && it.kind != FileOp.UPLOAD && it.kind != FileOp.MKDIR) it.copy(path = to) else it }

    /** Changed on the server since the phone read it; for one the phone made, only its size is known. */
    private fun changed(now: FileItem, op: FileOp) =
        op.modified.isNotEmpty() && now.modified != op.modified || !now.isFolder && now.size != op.size

    /**
     * What to do with [op], seeing what is in its folder now ([here]) and, for a move, in the folder it goes to ([there]); null is a
     * folder that is gone. Nothing on the server is ever overwritten, and what was changed there stays until the user chooses.
     */
    fun check(op: FileOp, here: List<FileItem>?, there: List<FileItem>? = here): Verdict {
        val gone = Verdict.Hold(tr(R.string.no_longer_on_the_server), FileOp.GONE)
        val now = here?.firstOrNull { it.path == op.path }
        return when (op.kind) {
            FileOp.UPLOAD -> if (here == null) gone else Verdict.Send(op.copy(arg = phoneName(op.arg, here.mapTo(HashSet()) { it.name })))
            FileOp.MKDIR -> when (here?.firstOrNull { it.name == op.arg }?.isFolder) {
                true -> Verdict.Done
                false -> Verdict.Hold(tr(R.string.that_name_is_taken_on_the_server))
                null -> if (here == null) gone else Verdict.Send(op)
            }
            FileOp.WRITE -> if (now == null) gone
                else if (changed(now, op) && !op.force) Verdict.Hold(tr(R.string.changed_in_two_places), FileOp.CLASH) else Verdict.Send(op)
            FileOp.DELETE -> if (now == null) Verdict.Done
                else if (changed(now, op)) Verdict.Hold(tr(R.string.changed_on_the_web_so_not_deleted), FileOp.KEPT) else Verdict.Send(op)
            else -> {
                val name = result(op)!!.substringAfterLast('/')
                val taken = there?.firstOrNull { it.name == name }
                when {
                    there == null && op.kind == FileOp.MOVE -> gone
                    now == null && taken != null && op.modified.isNotEmpty() && !changed(taken, op) -> Verdict.Done
                    now == null && !op.force -> Verdict.Hold(tr(R.string.changed_in_two_places), FileOp.CLASH)
                    taken != null -> Verdict.Hold(tr(R.string.that_name_is_taken_on_the_server))
                    else -> Verdict.Send(op)
                }
            }
        }
    }

    /** What to do with [op] once the server refused it as made from an older copy: [now] is the thing as it is there. */
    fun refused(op: FileOp, now: FileItem): Verdict = when {
        op.kind == FileOp.DELETE -> Verdict.Hold(tr(R.string.changed_on_the_web_so_not_deleted), FileOp.KEPT)
        // Only what is in it changed, which a rename or a move carries along.
        now.path == op.path -> Verdict.Send(op.copy(modified = now.modified))
        now.path == result(op) -> Verdict.Done
        else -> Verdict.Hold(tr(R.string.changed_in_two_places), FileOp.CLASH)
    }

    /** The folders whose own time a change moves. */
    fun touches(op: FileOp): Set<String> = when (op.kind) {
        FileOp.MKDIR, FileOp.UPLOAD -> setOf(op.path); FileOp.MOVE -> setOf(parent(op.path), op.arg); else -> setOf(parent(op.path))
    }

    private fun retarget(item: FileItem, path: String) = item.copy(path = path, name = path.substringAfterLast('/'))

    /** The listing of [folder] as it will look once the waiting changes have been sent. */
    fun overlay(folder: String, items: List<FileItem>, ops: List<FileOp>): List<FileItem> {
        val live = ready(ops) { it.problem.isNotEmpty() }
        if (live.isEmpty()) return items
        val here = LinkedHashMap<String, FileItem>().also { m -> items.forEach { m[it.path] = it } }
        live.forEach { op ->
            when (op.kind) {
                FileOp.MKDIR -> if (op.path == folder && join(folder, op.arg) !in here) here[join(folder, op.arg)] = FileItem(op.arg, join(folder, op.arg), "folder", can_change = true)
                FileOp.UPLOAD -> if (op.path == folder) { val name = phoneName(op.arg, here.values.mapTo(HashSet()) { it.name })
                    here[join(folder, name)] = FileItem(name, join(folder, name), "file", op.size, can_change = true) }
                FileOp.DELETE -> here.remove(op.path)
                FileOp.WRITE -> here[op.path]?.let { here[op.path] = it.copy(size = op.arg.toLongOrNull() ?: it.size) }
                FileOp.RENAME -> here.remove(op.path)?.let { val to = join(parent(op.path), op.arg); here[to] = retarget(it, to) }
                FileOp.MOVE -> {
                    val moved = here.remove(op.path)
                    if (op.arg == folder) {
                        // Moved here from another folder: the listing of this one does not hold it, so it is built from what the change recorded.
                        val name = op.path.substringAfterLast('/')
                        val item = moved ?: items.firstOrNull { it.path == op.path } ?: FileItem(name, op.path, op.itemType.ifEmpty { "file" }, op.size, op.modified, can_change = true)
                        here[join(folder, name)] = retarget(item, join(folder, name))
                    }
                }
            }
        }
        return here.values.toList()
    }
}

/** What the queue needs of the server. */
interface FileServer {
    /** What is in a folder now; null when it is gone. */
    suspend fun list(folder: String): List<FileItem>?
    suspend fun newFolder(parent: String, name: String)
    /** Whether the server itself refuses a change made from an older copy; then `seen`, the `modified` last known, is sent with it. */
    suspend fun refusesOlder(): Boolean
    suspend fun rename(path: String, name: String, seen: String? = null)
    suspend fun move(path: String, to: String, seen: String? = null)
    suspend fun delete(path: String, seen: String? = null)
    suspend fun write(path: String, text: String)
    suspend fun upload(folder: String, name: String, bytes: ByteArray, mime: String)
}

fun CurodavClient.asFileServer() = object : FileServer {
    override suspend fun list(folder: String) = try { this@asFileServer.listFiles(folder).items } catch (e: ApiException) { if (e.status == 404) null else throw e }
    override suspend fun newFolder(parent: String, name: String) { this@asFileServer.newFolder(parent, name) }
    private var refuses: Boolean? = null
    override suspend fun refusesOlder() = refuses ?: this@asFileServer.refusesOlder().also { refuses = it }
    override suspend fun rename(path: String, name: String, seen: String?) { if (seen == null) this@asFileServer.rename(path, name) else renameSeen(path, name, seen) }
    override suspend fun move(path: String, to: String, seen: String?) { if (seen == null) this@asFileServer.move(path, to) else moveSeen(path, to, seen) }
    override suspend fun write(path: String, text: String) { saveText(path, text) }
    override suspend fun delete(path: String, seen: String?) { if (seen == null) this@asFileServer.delete(path) else deleteSeen(path, seen) }
    override suspend fun upload(folder: String, name: String, bytes: ByteArray, mime: String) { this@asFileServer.upload(folder, name, bytes, mime, Conflict.KeepBoth) }
}

/** The file queue of the phone, in `dir`, with the copies of waiting uploads in `dir/staged`. */
class FileQueue(private val dir: File) {
    private val json = Json { ignoreUnknownKeys = true }
    private val serializer = ListSerializer(FileOp.serializer())
    private val file = File(dir, "ops.json")
    private val staging = File(dir, "staged")
    private val state = MutableStateFlow(runCatching { json.decodeFromString(serializer, file.readText()) }.getOrDefault(emptyList()))
    val ops = state.asStateFlow()
    private val lock = Mutex()
    private var sending: String? = null

    @Synchronized private fun change(edit: (List<FileOp>) -> List<FileOp>) {
        val next = edit(state.value)
        dir.mkdirs()
        val part = File(file.path + ".part")
        part.writeText(json.encodeToString(serializer, next))
        part.renameTo(file)
        // The copy of an upload goes with the change that held it.
        val kept = next.mapTo(HashSet()) { it.staged }
        state.value.forEach { if (it.staged.isNotEmpty() && it.staged !in kept) File(staging, it.staged).delete() }
        state.value = next
    }

    fun id() = UUID.randomUUID().toString()

    @Synchronized fun add(op: FileOp) = change { FileOps.add(it, op, sending) }

    /** Keeps a copy of an upload in the app until it is sent. */
    fun addUpload(folder: String, name: String, bytes: ByteArray, mime: String) {
        staging.mkdirs()
        val staged = id()
        File(staging, staged).writeBytes(bytes)
        add(FileOp(id(), FileOp.UPLOAD, folder, name, staged, mime, bytes.size.toLong()))
    }

    /** Keeps the edited text of a file in the app until it is sent; [item] is the file as it was when opened. */
    fun addWrite(item: FileItem, text: String) {
        staging.mkdirs()
        val staged = id()
        val bytes = text.toByteArray()
        File(staging, staged).writeBytes(bytes)
        add(FileOp(id(), FileOp.WRITE, item.path, bytes.size.toString(), staged, "text/plain", item.size, itemType = item.type, modified = item.modified))
    }

    /** The text waiting to be sent for [path], so the file opens as the phone left it. */
    fun waitingText(path: String): String? = state.value.lastOrNull { it.kind == FileOp.WRITE && it.path == path }?.let { runCatching { File(staging, it.staged).readText() }.getOrNull() }

    @Synchronized fun discard(id: String) = change { FileOps.discard(it, id) }

    /** Sends a held change once more; with [force] over what the server holds now. */
    @Synchronized fun retry(id: String, force: Boolean = false) = change { list -> list.map { if (it.id == id) it.copy(problem = "", why = "", force = force) else it } }

    @Synchronized fun clear() { change { emptyList() }; staging.deleteRecursively() }

    @Synchronized private fun next(uploads: Boolean) =
        FileOps.ready(state.value) { it.problem.isNotEmpty() || !uploads && it.kind == FileOp.UPLOAD }.firstOrNull().also { sending = it?.id }
    @Synchronized private fun done(op: FileOp, sent: FileOp = op) { sending = null; change { list ->
        val later = list.filter { it.id != op.id }
        if (op.kind == FileOp.UPLOAD) FileOps.follow(later, FileOps.result(op)!!, FileOps.result(sent)!!) else later
    } }
    @Synchronized private fun refused(op: FileOp, problem: String, why: String = "") { sending = null
        change { list -> list.map { if (it.id == op.id) it.copy(problem = problem, why = why) else it } } }

    /**
     * Sends what waits, oldest first. The server refuses what was made from an older copy; an older server, and a new file or folder, is looked at first. An upload that finds its name taken is kept next to
     * the other, a file changed on the server is not deleted, and a rename or a move of something moved or deleted there waits for the
     * user to choose. No network or a server error ends the run with the rest waiting. Uploads wait for [uploads] to say yes (Wi-Fi),
     * the other changes are sent at once. Returns how many were sent.
     */
    suspend fun send(server: FileServer, uploads: () -> Boolean = { true }): Int = lock.withLock {
        var sent = 0
        try {
            while (true) {
                val op = next(uploads()) ?: break
                try {
                    val direct = if (op.kind == FileOp.MKDIR || op.kind == FileOp.UPLOAD || op.kind == FileOp.WRITE || op.modified.isEmpty() || op.force || !server.refusesOlder()) null else sendSeen(server, op)
                    if (direct is Verdict.Hold) { refused(op, direct.problem, direct.why); continue }
                    if (direct != null) { done(op); sent++; continue }
                    val here = server.list(if (op.kind == FileOp.MKDIR || op.kind == FileOp.UPLOAD) op.path else FileOps.parent(op.path))
                    when (val verdict = FileOps.check(op, here, if (op.kind == FileOp.MOVE) server.list(op.arg) else here)) {
                        is Verdict.Hold -> refused(op, verdict.problem, verdict.why)
                        Verdict.Done -> { done(op); sent++ }
                        is Verdict.Send -> {
                            keepingFolderTimes(server, op) { act(server, verdict.op) }; done(op, verdict.op); sent++
                            // Later changes of a file just written were made from the phone's own copy, not an older one.
                            if (op.kind == FileOp.WRITE) server.list(FileOps.parent(op.path))?.firstOrNull { it.path == op.path }?.let { now -> written(op.path, now) }
                        }
                    }
                } catch (e: ApiException) {
                    // A forced change the server can no longer find a file for may come back as any refusal.
                    if (e.status == 401 || e.status >= 500 && !(op.force && e.status == 500)) throw e
                    if (e.status == 404 || op.force && e.status in setOf(403, 500)) refused(op, tr(R.string.no_longer_on_the_server), FileOp.GONE)
                    else refused(op, if (e.status == 409) tr(R.string.that_name_is_taken_on_the_server) else tr(R.string.the_server_refused_the_change))
                } catch (e: java.io.FileNotFoundException) {
                    refused(op, tr(R.string.the_copy_of_the_file_is_gone_from_this_phone), FileOp.GONE)
                }
            }
        } finally { synchronized(this) { sending = null } }
        sent
    }

    /**
     * Sends a change with the time of the copy it was made from, so that nothing can slip in between looking and sending. Null when the
     * server refused it for another reason than an older copy: then its folder is read, which says what is in the way.
     */
    private suspend fun sendSeen(server: FileServer, op: FileOp): Verdict? {
        var now = op
        repeat(3) {
            try {
                keepingFolderTimes(server, op) {
                    when (op.kind) {
                        FileOp.RENAME -> server.rename(op.path, op.arg, now.modified)
                        FileOp.MOVE -> server.move(op.path, op.arg, now.modified)
                        else -> server.delete(op.path, now.modified)
                    }
                }
                return Verdict.Done
            } catch (e: ApiException) {
                if (e.status == 401 || e.status >= 500) throw e
                when (val verdict = FileOps.refused(op, e.currentFile() ?: return null)) { is Verdict.Send -> now = verdict.op; else -> return verdict }
            }
        }
        return null
    }

    private suspend fun act(server: FileServer, op: FileOp) {
        when (op.kind) {
            FileOp.MKDIR -> server.newFolder(op.path, op.arg)
            FileOp.RENAME -> server.rename(op.path, op.arg)
            FileOp.MOVE -> server.move(op.path, op.arg)
            FileOp.DELETE -> try { server.delete(op.path) } catch (e: ApiException) { if (e.status != 404) throw e }  // gone meanwhile
            FileOp.UPLOAD -> server.upload(op.path, op.arg, File(staging, op.staged).readBytes(), op.mime.ifEmpty { "application/octet-stream" })
            FileOp.WRITE -> server.write(op.path, File(staging, op.staged).readText())
        }
    }

    /** A folder's own time moves with every change in it, so the phone's own change must not look like someone else's to a deletion of that folder still waiting. */
    private suspend fun keepingFolderTimes(server: FileServer, op: FileOp, run: suspend () -> Unit) {
        suspend fun time(path: String) = server.list(FileOps.parent(path))?.firstOrNull { it.path == path }?.modified
        val folders = FileOps.touches(op)
        val same = ops.value.filter { it.id != op.id && it.kind == FileOp.DELETE && it.modified.isNotEmpty() && it.path in folders && time(it.path) == it.modified }
        run()
        same.forEach { waiting -> time(waiting.path)?.let { now -> setTime(waiting.id, now) } }
    }

    @Synchronized private fun written(path: String, now: FileItem) =
        change { list -> list.map { if (it.path == path && it.modified.isNotEmpty() && it.kind != FileOp.WRITE) it.copy(modified = now.modified, size = now.size) else it } }

    @Synchronized private fun setTime(id: String, modified: String) = change { list -> list.map { if (it.id == id) it.copy(modified = modified) else it } }
}

/** The one queue of the app. */
object FilePending {
    @Volatile private var kept: FileQueue? = null
    fun queue(context: Context) = kept ?: synchronized(this) { kept ?: FileQueue(File(context.applicationContext.filesDir, "files-queue")).also { kept = it } }
    fun metered(context: Context) = (context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager).isActiveNetworkMetered
}

/** Sends the waiting file changes once there is a connection, also with the app closed; uploads wait for Wi-Fi unless the setting says otherwise. */
class SendFilesWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val connection = ConnectionStore(applicationContext).load() ?: return Result.success()
        val client = CurodavClient(connection)
        val queue = FilePending.queue(applicationContext)
        return try {
            val onMobile = SettingsStore(applicationContext).flow.value.uploadOnMobile
            queue.send(client.asFileServer(), uploads = { onMobile || !FilePending.metered(applicationContext) })
            if (queue.ops.value.any { it.problem.isEmpty() }) Result.retry() else Result.success()
        } catch (e: kotlinx.coroutines.CancellationException) {
            throw e
        } catch (e: Exception) {
            if (e is IOException || e is ApiException) Result.retry() else Result.failure()
        } finally {
            client.close()
        }
    }

    companion object {
        fun schedule(context: Context) {
            val work = OneTimeWorkRequestBuilder<SendFilesWorker>().setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()).build()
            WorkManager.getInstance(context).enqueueUniqueWork("send-files", ExistingWorkPolicy.APPEND_OR_REPLACE, work)
        }
    }
}
