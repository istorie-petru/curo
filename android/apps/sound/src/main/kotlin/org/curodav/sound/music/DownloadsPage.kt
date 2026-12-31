package org.curodav.sound.music

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Download
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.media3.common.util.UnstableApi
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSpacing
import org.curodav.design.tr
import org.curodav.sdk.Track
import org.curodav.sound.R
import org.curodav.sound.music.QueuedSong.Status

private fun songs(n: Int) = if (n == 1) tr(R.string.n_1_song) else tr(R.string.songs, n)

/** The Settings row's value: how many songs are on their way, or that none are. */
fun queueSummary(state: MusicState): String {
    val running = state.queue.count { it.status == Status.Downloading }
    val waiting = state.queue.size - running
    val parts = listOfNotNull(running.takeIf { it > 0 }?.let { tr(R.string.downloading, it) }, waiting.takeIf { it > 0 }?.let { tr(R.string.waiting, it) },
        state.failed.size.takeIf { it > 0 }?.let { tr(R.string.could_not_download, it) })
    return parts.joinToString(", ").ifEmpty { tr(R.string.empty) }
}

@UnstableApi
@Composable
fun DownloadsPage(state: MusicState, model: MusicViewModel, back: () -> Unit) {
    val byPath = state.tracks.associateBy { it.path }
    val running = state.queue.count { it.status == Status.Downloading }
    val wifi = state.queue.filter { it.status == Status.WaitingForWifi }
    Column(Modifier.fillMaxSize()) {
        PageTitle(tr(R.string.download_queue), back)
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PageEnd) {
            if (state.queue.isEmpty() && state.failed.isEmpty()) item {
                CurodavEmpty(Icons.Filled.Download, tr(R.string.songs_on_their_way_to_this_phone_show_here))
            }
            if (state.queue.isNotEmpty()) {
                item {
                    Column(Modifier.padding(horizontal = CurodavSpacing.Lg).padding(bottom = CurodavSpacing.Sm), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                        Text(tr(R.string.waiting_downloading, songs(state.queue.size - running), running), color = MaterialTheme.colorScheme.onSurfaceVariant)
                        Row(horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                            if (wifi.isNotEmpty()) Button({ model.downloadNow(wifi.map { it.path }) }) { Text(tr(R.string.download_all_now)) }
                            OutlinedButton(model::cancelQueue) { Text(tr(R.string.cancel_all)) }
                        }
                    }
                }
                items(state.queue, key = { "q:" + it.path }) { song ->
                    QueueRow(byPath[song.path], song) {
                        if (song.status == Status.WaitingForWifi) IconButton({ model.downloadNow(listOf(song.path)) }) { Icon(Icons.Filled.Download, tr(R.string.download_now)) }
                        IconButton({ model.cancelQueued(song.path) }) { Icon(Icons.Filled.Close, tr(R.string.cancel)) }
                    }
                }
            }
            if (state.failed.isNotEmpty()) {
                item { CurodavSectionHeader(tr(R.string.could_not_download_2)) }
                items(state.failed, key = { "f:" + it.path }) { song ->
                    QueueRow(byPath[song.path], song) { TextButton({ model.downloadNow(listOf(song.path)) }) { Text(tr(R.string.try_again)) } }
                }
            }
        }
    }
}

@Composable
private fun QueueRow(track: Track?, song: QueuedSong, actions: @Composable () -> Unit) {
    Row(Modifier.fillMaxWidth().padding(start = CurodavSpacing.Lg, end = CurodavSpacing.Xs, top = 6.dp, bottom = 6.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md)) {
        Art(track, Modifier.size(48.dp), 120, MaterialTheme.shapes.small)
        Column(Modifier.weight(1f)) {
            Text(track?.title?.ifBlank { null } ?: song.path.substringAfterLast('/'), maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (!track?.artist.isNullOrBlank()) Text(track!!.artist, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(when (song.status) {
                Status.Downloading -> tr(R.string.downloading_2)
                Status.InLine -> tr(R.string.in_line)
                Status.WaitingForWifi -> tr(R.string.waiting_for_wi_fi)
                Status.WaitingForConnection -> tr(R.string.waiting_for_a_connection)
                Status.Failed -> tr(R.string.could_not_download_2)
            }, style = MaterialTheme.typography.labelSmall, color = when (song.status) {
                Status.Downloading -> MaterialTheme.colorScheme.primary
                Status.Failed -> MaterialTheme.colorScheme.error
                else -> MaterialTheme.colorScheme.onSurfaceVariant
            })
        }
        Row { actions() }
    }
}
