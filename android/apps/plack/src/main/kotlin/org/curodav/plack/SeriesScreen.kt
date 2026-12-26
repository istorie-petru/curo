package org.curodav.plack

import org.curodav.design.trn
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavTopBar
import org.curodav.design.tr

/** One series: where to go on, keeping the next volumes on the phone, and every volume with the gaps between them. */
@Composable
fun SeriesScreen(name: String, state: MediaState, model: MediaViewModel) {
    val volumes = remember(state.items, name) { Series.volumes(state.items, name) }
    Scaffold(topBar = { CurodavTopBar(tr(R.string.series), onBack = model::back) }) { pad ->
        if (volumes.isEmpty()) { CurodavEmpty(tr(R.string.this_series_is_no_longer_in_the_library), Modifier.padding(pad).fillMaxSize()); return@Scaffold }
        val next = remember(volumes) { Series.goOn(volumes) }
        val toKeep = remember(volumes, state.downloads, state.queued) {
            Series.toKeep(volumes, { v -> model.isDownloaded(v) || v.readableFile()?.let { downloadKey(v.uid, it) in state.queued } == true })
        }
        LazyColumn(Modifier.padding(pad).fillMaxSize().navigationBarsPadding(), contentPadding = PaddingValues(bottom = CurodavSpacing.Xl)) {
            item {
                Column(Modifier.fillMaxWidth().padding(CurodavSpacing.Lg), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                    Text(name, style = MaterialTheme.typography.headlineSmall)
                    val authors = volumes.firstOrNull { it.authors.isNotEmpty() }?.authors?.joinToString(", ").orEmpty()
                    val count = tr(R.string.volumes_read, trn(R.plurals.n_volumes, volumes.size), volumes.count(Series::isRead))
                    Text(listOf(authors, count).filter { it.isNotBlank() }.joinToString(" · "), color = MaterialTheme.colorScheme.onSurfaceVariant)
                    next?.let { v ->
                        val verb = if ((v.read_fraction ?: 0.0) > 0) tr(R.string.continue_text) else tr(R.string.read)
                        CurodavButton(Series.number(v)?.let { tr(R.string.volume_2, verb, Series.label(it)) } ?: verb, { model.open(v) }, Modifier.fillMaxWidth(), enabled = state.opening == null)
                    }
                    if (toKeep.isNotEmpty()) androidx.compose.material3.OutlinedButton({ toKeep.forEach { v -> v.readableFile()?.let { model.download(v, it) } } }, Modifier.fillMaxWidth()) {
                        Text(if (toKeep.size == 1) tr(R.string.download_the_next_volume) else tr(R.string.download_the_next, toKeep.size))
                    }
                }
            }
            items(Series.rows(volumes), key = { it.item?.uid ?: tr(R.string.gap, it.number) }) { row ->
                val v = row.item
                if (v == null) {
                    Text(tr(R.string.volume_not_in_your_library, Series.label(row.number!!)), Modifier.padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Md),
                        style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                } else {
                    val kept = remember(v, state.downloads) { model.isDownloaded(v) }
                    val read = when {
                        Series.isRead(v) -> tr(R.string.read)
                        (v.read_fraction ?: 0.0) > 0 -> tr(R.string.read_3, ((v.read_fraction ?: 0.0) * 100).toInt())
                        v.readableFile() == null -> tr(R.string.no_file_to_read)
                        else -> tr(R.string.not_read)
                    }
                    Row(Modifier.fillMaxWidth().clickable { model.show(Screen.Item(v.uid)) }.padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Sm),
                        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md)) {
                        Cover(v, Modifier.width(48.dp), subtitle = "", size = 200, caption = false) { model.show(Screen.Item(v.uid)) }
                        Column(Modifier.weight(1f)) {
                            Text(Series.number(v)?.let { tr(R.string.volume, Series.label(it)) } ?: v.title)
                            Text(if (kept) tr(R.string.on_this_device_2, read) else read, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                }
            }
        }
    }
}
