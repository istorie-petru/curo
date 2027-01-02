/** Twice a day at most: the articles of the important feeds as one quiet notification. */
package org.curodav.feeds

import android.app.Notification
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.time.LocalDateTime
import java.time.ZoneOffset
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.CancellationException
import org.curodav.design.CurodavChannel
import org.curodav.design.CurodavNotify
import org.curodav.design.tr
import org.curodav.feeds.data.Digests
import org.curodav.feeds.data.FeedsStore

private const val CHANNEL = "digest"
private const val GROUP = "org.curodav.feeds.digest"

class DigestWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val app = applicationContext
        val plan = Settings.get(app).flow.value.plan
        val told = app.getSharedPreferences("told", Context.MODE_PRIVATE)
        val now = LocalDateTime.now()
        val slot = Digests.due(plan, now, told.getStringSet("slots", emptySet()).orEmpty()) ?: return Result.success()
        val store = FeedsStore.get(app)
        FeedsStore.client(app)?.let { client ->
            try { store.sync(client) } catch (e: Exception) { if (e is CancellationException) throw e } finally { client.close() }
        }
        // Only what came after the last digest; the first one looks back twelve hours.
        val since = told.getString("since", null) ?: now.minusHours(12).toString().take(19)
        val picked = Digests.pick(store.state.value.items, plan, since, "Feeds")
        told.edit().putString("since", now.toString().take(19)).putStringSet("slots", (told.getStringSet("slots", emptySet()).orEmpty().filter { it.take(10) == now.toLocalDate().toString() } + Digests.slotKey(now.toLocalDate(), slot)).toSet()).apply()
        if (picked == null) return Result.success()
        val (digest, more) = picked
        CurodavNotify.channels(app, listOf(CurodavChannel(CHANNEL, tr(R.string.digest), tr(R.string.one_quiet_notification_in_the_morning_and))))
        val open = PendingIntent.getActivity(app, 0, Intent(app, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE)
        val lines = digest.lines + if (more > 0) listOf(tr(R.string.and_more, more)) else emptyList()
        val style = Notification.InboxStyle().also { s -> lines.forEach(s::addLine) }
        val builder = CurodavNotify.builder(app, CHANNEL, R.drawable.ic_notification, GROUP).setContentIntent(open).setContentTitle(digest.title)
            .setContentText(digest.lines.firstOrNull().orEmpty()).setStyle(style).setOnlyAlertOnce(true).setCategory(Notification.CATEGORY_RECOMMENDATION)
        CurodavNotify.show(app, slot.hashCode(), builder.build(), GROUP, R.drawable.ic_notification, tr(R.string.feeds))
        return Result.success()
    }

    companion object {
        // Only with a network (QA-4): offline it would wake the phone for nothing new. UPDATE gives work planned before the rule.
        fun start(context: Context) = WorkManager.getInstance(context).enqueueUniquePeriodicWork("digest", ExistingPeriodicWorkPolicy.UPDATE,
            PeriodicWorkRequestBuilder<DigestWorker>(30, TimeUnit.MINUTES)
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()).build())
        fun stop(context: Context) { WorkManager.getInstance(context).cancelUniqueWork("digest") }
    }
}
