package org.curodav.plack

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavTopBar
import org.curodav.design.tr
import org.curodav.sdk.MediaItem
import org.curodav.sdk.VideoFile

/**
 * The album-like head shared by a book series and a show (István 2026-12-26: "series should feel and work like albums in
 * Sound"): the cover beside the title and one line, a round button for the next one.
 */
@Composable
fun AlbumHead(cover: MediaItem, title: String, line: String, next: String?, go: (() -> Unit)?) {
    Row(Modifier.fillMaxWidth().padding(CurodavSpacing.Lg), horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Lg), verticalAlignment = Alignment.Bottom) {
        Cover(cover, Modifier.width(128.dp), subtitle = "", size = 600, caption = false) {}
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Xs)) {
            Text(title, style = MaterialTheme.typography.headlineSmall, maxLines = 3, overflow = TextOverflow.Ellipsis)
            if (line.isNotBlank()) Text(line, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (go != null && next != null) Row(Modifier.padding(top = CurodavSpacing.Sm), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                FilledIconButton(go, Modifier.size(48.dp)) { Icon(Icons.Filled.PlayArrow, next) }
                Text(next, style = MaterialTheme.typography.labelLarge)
            }
        }
    }
}

/** A numbered row like a song on an album: number, title, a quiet second line, done or a thin bar of how far it got. */
@Composable
fun AlbumRow(number: String, title: String, note: String, done: Boolean, fraction: Float?, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = CurodavSpacing.Lg, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md)) {
        Text(number, Modifier.width(28.dp), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(title, maxLines = 1, overflow = TextOverflow.Ellipsis, color = if (done) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.onSurface)
            if (note.isNotBlank()) Text(note, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (fraction != null && fraction > 0f && !done) LinearProgressIndicator({ fraction }, Modifier.fillMaxWidth().padding(top = 2.dp))
        }
        if (done) Icon(Icons.Filled.CheckCircle, tr(if (Part.watches) R.string.watched else R.string.read), Modifier.size(18.dp), tint = MaterialTheme.colorScheme.primary)
    }
}

/** The next episode: the one stopped in, else the first not watched after the last watched, else the first. */
fun nextEpisode(videos: List<VideoFile>): VideoFile? = videos.firstOrNull { it.position > 0 && !it.watched }
    ?: videos.indexOfLast { it.watched }.let { last -> videos.drop(last + 1).firstOrNull { !it.watched } } ?: videos.firstOrNull { !it.watched }

/** A series or anime with episodes on the server, as an album: season headings, numbered episodes, the next one to play. */
@Composable
fun ShowScreen(uid: String, state: MediaState, model: MediaViewModel) {
    val item = state.items.firstOrNull { it.uid == uid }
    val context = LocalContext.current
    LaunchedEffect(uid) { model.loadVideos(uid) }
    val watch = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { model.afterWatching(uid) }
    Scaffold(topBar = { CurodavTopBar("", onBack = model::back) { IconButton({ model.show(Screen.Item(uid)) }) { Icon(Icons.Outlined.Info, tr(R.string.details)) } } }) { pad ->
        if (item == null) { CurodavEmpty(tr(R.string.this_entry_is_no_longer_in_the_library), Modifier.padding(pad).fillMaxSize()); return@Scaffold }
        val videos = state.videos?.takeIf { it.first == uid }?.second.orEmpty().sortedWith(compareBy({ it.season }, { it.episode }))
        val next = nextEpisode(videos)
        val play = { v: VideoFile -> watch.launch(VideoActivity.intent(context, v.ref, "${item.title} · S${v.season} E${v.episode}")) }
        LazyColumn(Modifier.padding(pad).fillMaxSize().navigationBarsPadding(), contentPadding = PaddingValues(bottom = CurodavSpacing.Xl)) {
            item {
                val seen = videos.count { it.watched }
                val line = listOf(item.year, if (videos.isNotEmpty()) tr(R.string.episodes_watched, seen, videos.size) else "").filter { it.isNotBlank() }.joinToString(" · ")
                AlbumHead(item, item.title, line, next?.let { tr(if (it.position > 0) R.string.continue_episode else R.string.play_episode, "S${it.season} E${it.episode}") }, next?.let { { play(it) } })
            }
            videos.groupBy { it.season }.forEach { (season, episodes) ->
                if (videos.map { it.season }.distinct().size > 1) item(key = "s$season") { Heading(if (season > 0) tr(R.string.season, season) else tr(R.string.episodes)) }
                items(episodes, key = { it.ref }) { v ->
                    val note = when { v.position > 0 && !v.watched -> tr(R.string.stopped_at, minutes(v.position)); v.duration > 0 -> minutes(v.duration); else -> "" }
                    AlbumRow(v.episode.takeIf { it > 0 }?.toString() ?: "·", v.title.ifBlank { tr(R.string.episode, v.episode) }, note, v.watched,
                        if (v.duration > 0) (v.position / v.duration).toFloat() else null) { play(v) }
                }
            }
        }
    }
}
