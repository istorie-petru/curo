package org.curodav.sound.music

import androidx.work.WorkInfo

/** A song in the download queue, or one that could not be downloaded. */
data class QueuedSong(val path: String, val status: Status) {
    enum class Status { Downloading, InLine, WaitingForWifi, WaitingForConnection, Failed }
}

/** The queue page's rows, read from the song download work WorkManager keeps. */
object DownloadQueue {
    /** [turn]: false while a running song still waits for its turn behind the songs downloading. */
    data class Work(val path: String, val state: WorkInfo.State, val wifi: Boolean, val turn: Boolean = true)

    /** Songs still to come (downloading first), and songs whose last try failed with nothing newer on its way. */
    fun rows(works: List<Work>): Pair<List<QueuedSong>, List<QueuedSong>> {
        val open = works.filter { !it.state.isFinished }.distinctBy { it.path }.map { work ->
            QueuedSong(work.path, when {
                work.state == WorkInfo.State.RUNNING && work.turn -> QueuedSong.Status.Downloading
                work.state == WorkInfo.State.RUNNING -> QueuedSong.Status.InLine
                work.wifi -> QueuedSong.Status.WaitingForWifi
                else -> QueuedSong.Status.WaitingForConnection
            })
        }.sortedBy { it.status.ordinal }
        val settled = open.map { it.path }.toSet() + works.filter { it.state == WorkInfo.State.SUCCEEDED }.map { it.path }
        val failed = works.filter { it.state == WorkInfo.State.FAILED && it.path !in settled }.distinctBy { it.path }.map { QueuedSong(it.path, QueuedSong.Status.Failed) }
        return open to failed
    }
}
