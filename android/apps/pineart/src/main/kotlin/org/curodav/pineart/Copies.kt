package org.curodav.pineart

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.curodav.design.KeptPictures
import org.curodav.pineart.art.PINNED_SIZE
import org.curodav.pineart.data.Logic
import org.curodav.sdk.ConnectionStore
import org.curodav.sdk.CurodavClient
import org.curodav.sdk.api.api
import org.curodav.sdk.pictureUrl
import java.util.concurrent.TimeUnit

/**
 * Copies the grid picture of everything saved to the phone, on Wi-Fi and with the battery not low, so the walls and the widgets
 * show without the server also for pictures never looked at here. A small batch a run, the next after a rest. Sensitive pictures
 * are never asked for and never written down.
 */
object Copies {
    private const val DAILY = "copies"
    private const val NOW = "copies-now"
    const val BATCH = 100
    private val quiet = Constraints.Builder().setRequiredNetworkType(NetworkType.UNMETERED).setRequiresBatteryNotLow(true).build()

    fun start(context: Context) {
        val work = WorkManager.getInstance(context)
        work.enqueueUniquePeriodicWork(DAILY, ExistingPeriodicWorkPolicy.KEEP, PeriodicWorkRequestBuilder<CopiesWorker>(12, TimeUnit.HOURS)
            .setConstraints(quiet).setBackoffCriteria(BackoffPolicy.LINEAR, 1, TimeUnit.MINUTES).build())
    }

    /** What the app's own refresh left over. */
    fun rest(context: Context) {
        WorkManager.getInstance(context).enqueueUniqueWork(NOW, ExistingWorkPolicy.KEEP, OneTimeWorkRequestBuilder<CopiesWorker>()
            .setConstraints(quiet).setBackoffCriteria(BackoffPolicy.LINEAR, 1, TimeUnit.MINUTES).build())
    }

    fun stop(context: Context) = WorkManager.getInstance(context).run { cancelUniqueWork(DAILY); cancelUniqueWork(NOW); Unit }
}

class CopiesWorker(context: Context, parameters: WorkerParameters) : CoroutineWorker(context, parameters) {
    override suspend fun doWork(): Result {
        val connection = ConnectionStore(applicationContext).load() ?: return Result.success()
        val client = CurodavClient(connection)
        return try {
            val pictures = Logic.keepable(client.api.artCollection(sensitive = false)).items
            val store = KeptPictures(applicationContext, "covers")
            val missing = withContext(Dispatchers.IO) { pictures.map { client.pictureUrl(it, PINNED_SIZE) }.filter { !store.isKept(it) } }
            var copied = 0; var failed = 0
            for (url in missing.take(Copies.BATCH)) {
                // Signed out meanwhile: nothing more is written.
                if (isStopped || ConnectionStore(applicationContext).load() != connection) return Result.success()
                if (store.keep(url, client.authorization)) copied++ else if (++failed == 5) break
            }
            if (copied > 0) refreshWidgets(applicationContext)
            // More to copy: again after the rest. A few that cannot be copied wait for the next half day.
            if (copied > 0 && missing.size > copied + failed || failed == 5 && runAttemptCount < 5) Result.retry() else Result.success()
        } catch (e: Exception) {
            if (e is CancellationException) throw e
            if (runAttemptCount < 5) Result.retry() else Result.success()
        } finally { client.close() }
    }
}
