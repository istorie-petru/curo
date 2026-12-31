package org.curodav.plack

import android.content.Context
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import androidx.work.workDataOf
import java.io.File
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.sync.withPermit
import kotlinx.serialization.json.Json
import org.curodav.design.tr
import org.curodav.sdk.ApiException
import org.curodav.sdk.api.api
import org.curodav.sdk.kept
import org.curodav.sdk.coverUrl
import org.curodav.sdk.BookFile
import org.curodav.sdk.Citation
import org.curodav.sdk.ConnectionStore
import org.curodav.sdk.CurodavClient
import org.curodav.sdk.downloadBook

/** Where a book is kept on the phone; a CBR or CB7 arrives from the server as a CBZ. */
fun bookTarget(context: Context, uid: String, file: BookFile): Pair<File, String> {
    val format = if (file.format in listOf("CBR", "CB7")) "CBZ" else file.format
    val name = (uid + "-" + file.edition).filter { it.isLetterOrDigit() || it == '-' }
    // Books live in the place chosen under Settings, Downloads and storage (phone or SD card).
    return File(org.curodav.design.CurodavStorage.dir(context, "books"), "$name.${format.lowercase()}") to format
}

fun citationTarget(context: Context, uid: String, edition: String) =
    File(File(context.filesDir, "citations"), (uid + "-" + edition).filter { it.isLetterOrDigit() || it == '-' } + ".json")

const val DOWNLOADS = "download"

fun downloadKey(uid: String, file: BookFile) = "$uid|${file.edition}|${file.format}"

/** Downloads that go on when the app is left, and wait for a network when there is none. */
object Downloads {
    fun queue(context: Context, uid: String, file: BookFile, title: String = "", cover: String = "") {
        val key = downloadKey(uid, file)
        val work = OneTimeWorkRequestBuilder<DownloadWorker>()
            .setConstraints(Constraints.Builder().setRequiredNetworkType(
                if (org.curodav.design.CurodavSettingsStore.get(context).wifiOnly) NetworkType.UNMETERED else NetworkType.CONNECTED).build())
            .setInputData(workDataOf("uid" to uid, "edition" to file.edition, "format" to file.format, "title" to title, "cover" to cover))
            .addTag(DOWNLOADS).addTag("key:$key").build()
        WorkManager.getInstance(context).enqueueUniqueWork(key, ExistingWorkPolicy.KEEP, work)
    }

    fun cancel(context: Context, key: String) = WorkManager.getInstance(context).cancelUniqueWork(key)
    fun cancelAll(context: Context) = WorkManager.getInstance(context).cancelAllWorkByTag(DOWNLOADS)
}

/** The size a downloaded book's cover is kept at: the largest Plack shows, so it stands for every smaller one. */
const val KEPT_COVER = 800

/**
 * One book, film or episode's download. They take turns, [AT_ONCE] at a time in the order asked (2026-12-31: keeping a whole series
 * started every volume or episode at once, so on a slow connection none arrived for a long time).
 */
class DownloadWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result = turns.withPermit { download() }

    companion object {
        const val AT_ONCE = 2
        /** Fair: what has waited longest goes next. */
        private val turns = kotlinx.coroutines.sync.Semaphore(AT_ONCE)
    }

    private suspend fun download(): Result {
        val uid = inputData.getString("uid") ?: return Result.failure()
        val file = BookFile(inputData.getString("edition").orEmpty(), inputData.getString("format") ?: return Result.failure())
        val connection = ConnectionStore(applicationContext).load() ?: return Result.failure()
        val client = CurodavClient(connection)
        return try {
            val target = bookTarget(applicationContext, uid, file).first
            // Keeps the free room asked for under Settings, Downloads and storage.
            if (!target.exists() && !org.curodav.design.CurodavStorage.hasRoom(applicationContext, 0L)) return Result.failure().also { told(uid, false) }
            if (!target.exists()) client.downloadBook(uid, file, target)
            runCatching { client.api.mediaCitation(uid, file.edition).kept() }.onSuccess {
                citationTarget(applicationContext, uid, file.edition).apply { parentFile?.mkdirs() }.writeText(Json.encodeToString(Citation.serializer(), it))
            }.onFailure { if (it is CancellationException) throw it }
            // A book on the phone keeps its cover for good, at the largest size the app shows (the book's own page).
            inputData.getString("cover")?.takeIf { it.isNotEmpty() }?.let { version ->
                org.curodav.design.KeptPictures(applicationContext, "covers").keep(client.coverUrl(uid, version, KEPT_COVER), client.authorization)
            }
            told(uid, true)
            Result.success()
        } catch (e: ApiException) {
            if (e.status >= 500 && runAttemptCount < 3) Result.retry() else Result.failure().also { told(uid, false) }
        } catch (e: java.io.IOException) {
            if (runAttemptCount < 5) Result.retry() else Result.failure().also { told(uid, false) }
        } finally {
            client.close()
        }
    }

    /** Says when a book has arrived, with Read, or that it could not be fetched. */
    private fun told(uid: String, ok: Boolean) {
        val context = applicationContext
        val title = inputData.getString("title").orEmpty().ifBlank { tr(R.string.the_book) }
        org.curodav.design.CurodavNotify.channels(context, listOf(org.curodav.design.CurodavChannel("downloads", tr(R.string.downloads), tr(R.string.when_a_book_has_arrived_on_the_phone))))
        val open = android.app.PendingIntent.getActivity(context, uid.hashCode(), android.content.Intent(context, MainActivity::class.java)
            .setAction(android.content.Intent.ACTION_VIEW).setData(android.net.Uri.parse("curo-plack://read/$uid")).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK),
            android.app.PendingIntent.FLAG_IMMUTABLE or android.app.PendingIntent.FLAG_UPDATE_CURRENT)
        val builder = org.curodav.design.CurodavNotify.builder(context, "downloads", R.drawable.ic_notification, "org.curodav.plack.downloads")
            .setContentTitle(if (ok) tr(R.string.is_on_the_phone, title) else tr(R.string.could_not_be_downloaded, title))
            .setContentText(if (ok) tr(R.string.it_can_be_read_offline_now) else tr(R.string.try_again_from_the_books_page_when_there_is))
        if (ok) builder.setContentIntent(open).addAction(android.app.Notification.Action.Builder(null, tr(R.string.read), open).build())
        org.curodav.design.CurodavNotify.show(context, ("download$uid").hashCode(), builder.build(), "org.curodav.plack.downloads", R.drawable.ic_notification, tr(R.string.downloads))
    }
}
