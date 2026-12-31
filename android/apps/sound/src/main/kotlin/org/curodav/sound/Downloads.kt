package org.curodav.sound

import android.content.Context
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkInfo
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import androidx.work.workDataOf
import kotlinx.coroutines.sync.withPermit
import org.curodav.design.tr
import org.curodav.sdk.ApiException
import org.curodav.sound.music.MusicStore
import org.curodav.sdk.ConnectionStore
import org.curodav.sdk.CurodavClient
import org.curodav.sdk.api.api
import org.curodav.sdk.kept
import org.curodav.sdk.downloadTrack
import org.curodav.sdk.Track
import org.curodav.sdk.trackCoverUrl

const val MUSIC_DOWNLOADS = "music-download"
const val PATH_TAG = "path:"
const val WIFI_TAG = "wifi"

/** Song downloads that go on when the app is left, and wait for a network when there is none. */
object Downloads {
    /**
     * One piece of work for each track not yet on the phone; asking again for one already under way changes nothing.
     * A song asked for by hand no longer waits for Wi-Fi: one still waiting for it (kept with the playlists) is asked again.
     */
    fun queueTracks(context: Context, tracks: List<Track>, wifi: Boolean = false) {
        // Settings, Downloads and storage can hold every download back for Wi-Fi.
        val wifiOnly = wifi || org.curodav.design.CurodavSettingsStore.get(context).wifiOnly
        val manager = WorkManager.getInstance(context)
        val waiting = tracks.associate { track ->
            track.path to runCatching { manager.getWorkInfosForUniqueWork("track:${track.path}").get().filter { !it.state.isFinished } }.getOrDefault(emptyList())
        }
        TrackProgress.added(context, waiting.values.count { it.isEmpty() })
        tracks.forEach { track ->
            val work = OneTimeWorkRequestBuilder<TrackWorker>()
                .setConstraints(Constraints.Builder().setRequiredNetworkType(if (wifiOnly) NetworkType.UNMETERED else NetworkType.CONNECTED).build())
                .setInputData(workDataOf("path" to track.path))
                .addTag(MUSIC_DOWNLOADS).addTag(PATH_TAG + track.path).apply { if (wifiOnly) addTag(WIFI_TAG) }.build()
            val before = waiting[track.path].orEmpty()
            val queued = before.all { it.state == WorkInfo.State.ENQUEUED || it.state == WorkInfo.State.BLOCKED }
            // Work queued by an older version carries no path, so the queue page could not name it.
            val again = before.isNotEmpty() && queued && (!wifiOnly || before.any { info -> info.tags.none { it.startsWith(PATH_TAG) } })
            manager.enqueueUniqueWork("track:${track.path}", if (again) ExistingWorkPolicy.REPLACE else ExistingWorkPolicy.KEEP, work)
        }
    }

    /** Stops one song's download; the notification's count drops by one. */
    fun cancelTrack(context: Context, path: String) {
        val manager = WorkManager.getInstance(context)
        val open = runCatching { manager.getWorkInfosForUniqueWork("track:$path").get().count { !it.state.isFinished } }.getOrDefault(0)
        manager.cancelUniqueWork("track:$path")
        if (open > 0) TrackProgress.cancelled(context, 1)
    }

    fun cancelTracks(context: Context) {
        WorkManager.getInstance(context).cancelAllWorkByTag(MUSIC_DOWNLOADS)
        context.getSharedPreferences("track-downloads", Context.MODE_PRIVATE).edit().clear().apply()
        org.curodav.design.CurodavNotify.cancel(context, 0x6d75)
    }
}

/**
 * One song's download. Songs take turns, [AT_ONCE] at a time, in the order they were asked (2026-12-31: every song asked downloaded at
 * once, up to twenty, so on a slow connection all of them crawled and none could be played soon); a song waiting its turn says so
 * in its progress ([TURN]), and the queue page shows it as in line.
 */
class TrackWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        setProgress(workDataOf(TURN to false))
        return turns.withPermit {
            setProgress(workDataOf(TURN to true))
            download()
        }
    }

    companion object {
        const val AT_ONCE = 3
        const val TURN = "turn"
        /** Fair: the song that has waited longest goes next. */
        private val turns = kotlinx.coroutines.sync.Semaphore(AT_ONCE)
    }

    private suspend fun download(): Result {
        val path = inputData.getString("path") ?: return Result.failure()
        val store = MusicStore.get(applicationContext)
        // The kept index holds the server's present number for the track.
        val track = store.tracks.firstOrNull { it.path == path } ?: return Result.failure()
        val connection = ConnectionStore(applicationContext).load() ?: return Result.failure()
        val client = CurodavClient(connection)
        return try {
            val target = store.file(track)
            // Keeps the free room asked for under Settings, Downloads and storage.
            if (!target.exists() && !org.curodav.design.CurodavStorage.hasRoom(applicationContext, 0L)) {
                TrackProgress.ended(applicationContext, id, false)
                return Result.failure()
            }
            if (!target.exists()) client.downloadTrack(track, target)
            Extras.fill(applicationContext, client, store, track)
            TrackProgress.ended(applicationContext, id, true)
            Result.success()
        } catch (e: ApiException) {
            if (e.status >= 500 && runAttemptCount < 3) Result.retry() else Result.failure().also { TrackProgress.ended(applicationContext, id, false) }
        } catch (e: java.io.IOException) {
            if (runAttemptCount < 5) Result.retry() else Result.failure().also { TrackProgress.ended(applicationContext, id, false) }
        } finally {
            client.close()
        }
    }
}

/**
 * What a kept song needs besides its sound to be whole without the server: its lyrics (synced and plain, beside the file as
 * `.lyrics`) and its cover, kept for good in the covers store ([KeptPictures]). Filled when the song is downloaded, and for songs
 * kept before this existed the next times the server answers ([backfill]).
 */
object Extras {
    private val json = kotlinx.serialization.json.Json { ignoreUnknownKeys = true }
    /** The size a kept cover is fetched at: the largest the app shows (the year in review), so it stands for every smaller one. */
    const val COVER_SIZE = 700

    fun lyricsFile(store: MusicStore, track: Track) = java.io.File(store.file(track).path + ".lyrics")

    fun pictures(context: Context) = org.curodav.design.KeptPictures(context, "covers", 128L * 1024 * 1024)

    fun readLyrics(store: MusicStore, track: Track): org.curodav.sdk.Lyrics? =
        runCatching { json.decodeFromString(org.curodav.sdk.Lyrics.serializer(), lyricsFile(store, track).readText()) }.getOrNull()

    fun keepLyrics(store: MusicStore, track: Track, lyrics: org.curodav.sdk.Lyrics) {
        val file = lyricsFile(store, track)
        file.parentFile?.mkdirs()
        file.writeText(json.encodeToString(org.curodav.sdk.Lyrics.serializer(), lyrics))
    }

    /** Fills what the song lacks; returns false when the server could not be asked, so a round of [backfill] stops there. */
    suspend fun fill(context: Context, client: CurodavClient, store: MusicStore, track: Track): Boolean {
        if (!lyricsFile(store, track).exists()) {
            try { keepLyrics(store, track, client.api.musicLyrics(track.ref, again = false).kept()) }
            catch (e: java.io.IOException) { return false }
            catch (e: ApiException) { if (e.status != 404) return false }
        }
        if (track.has_cover && !pictures(context).keep(client.trackCoverUrl(track, COVER_SIZE), client.authorization)) return false
        return true
    }

    /** Lets go of what was kept beside a song taken off the phone. */
    fun drop(context: Context, client: CurodavClient?, store: MusicStore, track: Track) {
        lyricsFile(store, track).delete()
        client?.let { pictures(context).release(it.trackCoverUrl(track, COVER_SIZE)) }
    }

    /** The songs on the phone kept before their lyrics and covers came with them; a few at a time, quietly, while the server answers. */
    suspend fun backfill(context: Context, client: CurodavClient, store: MusicStore, tracks: List<Track>, most: Int = 40) {
        val pictures = pictures(context)
        tracks.asSequence().filter { store.kept(it) }
            .filter { !lyricsFile(store, it).exists() || (it.has_cover && !pictures.isKept(client.trackCoverUrl(it, COVER_SIZE))) }
            .take(most).forEach { if (!fill(context, client, store, it)) return }
    }
}

/**
 * One notification for a batch of song downloads: a quiet progress line while songs are still waiting, then one
 * line saying how many arrived (and how many could not be fetched).
 */
object TrackProgress {
    private const val ID = 0x6d75
    private const val GROUP = "org.curodav.sound.downloads"

    /** The batch grows by the songs just asked for; songs already waiting are not counted twice. */
    @Synchronized
    fun added(context: Context, count: Int) {
        val prefs = context.getSharedPreferences("track-downloads", Context.MODE_PRIVATE)
        prefs.edit().putInt("total", prefs.getInt("total", 0) + count).commit()
    }

    @Synchronized
    fun ended(context: Context, @Suppress("UNUSED_PARAMETER") self: java.util.UUID, ok: Boolean) {
        val prefs = context.getSharedPreferences("track-downloads", Context.MODE_PRIVATE)
        show(context, prefs.getInt("total", 0), prefs.getInt("done", 0) + if (ok) 1 else 0, prefs.getInt("failed", 0) + if (ok) 0 else 1)
    }

    /** Songs taken off the queue by hand leave the batch without counting as failed. */
    @Synchronized
    fun cancelled(context: Context, count: Int) {
        val prefs = context.getSharedPreferences("track-downloads", Context.MODE_PRIVATE)
        val total = (prefs.getInt("total", 0) - count).coerceAtLeast(0)
        val done = prefs.getInt("done", 0)
        val failed = prefs.getInt("failed", 0)
        // The notification shows only once a song has ended, so before that there is nothing to redraw.
        if (done + failed > 0) show(context, total, done, failed)
        else if (total == 0) prefs.edit().clear().commit() else prefs.edit().putInt("total", total).commit()
    }

    private fun show(context: Context, total: Int, done: Int, failed: Int) {
        val prefs = context.getSharedPreferences("track-downloads", Context.MODE_PRIVATE)
        // Counted, not asked of WorkManager: songs finishing at the same moment still see each other as running.
        val waiting = (total - done - failed).coerceAtLeast(0)
        org.curodav.design.CurodavNotify.channels(context, listOf(org.curodav.design.CurodavChannel("music-downloads", tr(R.string.song_downloads), tr(R.string.songs_being_kept_on_the_phone))))
        val open = android.app.PendingIntent.getActivity(context, ID, android.content.Intent(context, MainActivity::class.java).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK),
            android.app.PendingIntent.FLAG_IMMUTABLE)
        val builder = org.curodav.design.CurodavNotify.builder(context, "music-downloads", R.drawable.ic_notification, GROUP).setContentIntent(open)
        if (waiting > 0) {
            prefs.edit().putInt("total", total).putInt("done", done).putInt("failed", failed).commit()
            builder.setContentTitle(tr(R.string.downloading_songs)).setContentText(tr(R.string.on_the_phone_to_go, done, waiting)).setProgress(done + failed + waiting, done + failed, false)
                .setOngoing(true).setOnlyAlertOnce(true).setAutoCancel(false)
        } else {
            prefs.edit().clear().commit()
            builder.setContentTitle(if (done == 1) tr(R.string.n_1_song_is_on_the_phone) else tr(R.string.songs_are_on_the_phone, done))
                .setContentText(if (failed == 0) tr(R.string.they_play_without_a_connection) else tr(R.string.could_not_be_downloaded_asking_again_tries, failed))
        }
        org.curodav.design.CurodavNotify.show(context, ID, builder.build(), GROUP, R.drawable.ic_notification, "Music")
    }
}
