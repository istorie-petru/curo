package org.curodav.plack

import org.curodav.design.CurodavSheet
import org.curodav.design.CurodavChoices
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.DownloadDone
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.OutlinedTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.text.input.KeyboardType
import org.curodav.design.CurodavValueRow
import org.curodav.sdk.Rating
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavTopBar
import org.curodav.design.HighlightColors
import org.curodav.design.tr

/** One library entry: its cover and details, reading or its status, and its reference. */
@Composable
fun ItemScreen(uid: String, state: MediaState, model: MediaViewModel) {
    val item = state.items.firstOrNull { it.uid == uid }
    val context = LocalContext.current
    LaunchedEffect(uid) { model.loadCitation(uid, item?.readableFile()?.edition.orEmpty()); model.loadRating(uid); if (item?.type in SCREEN_KINDS) model.loadVideos(uid) }
    val watch = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { model.afterWatching(uid) }
    var ratingOpen by remember { mutableStateOf(false) }
    Scaffold(topBar = { CurodavTopBar(item?.kind_name.orEmpty(), onBack = model::back) }) { pad ->
        if (item == null) { CurodavEmpty(tr(R.string.this_entry_is_no_longer_in_the_library), Modifier.padding(pad).fillMaxSize()); return@Scaffold }
        Column(Modifier.padding(pad).fillMaxSize().verticalScroll(rememberScrollState()).navigationBarsPadding()) {
            Column(Modifier.fillMaxWidth().padding(CurodavSpacing.Lg), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                Cover(item, Modifier.width(180.dp), subtitle = "", size = 800, caption = false) {}
                Text(item.title, style = MaterialTheme.typography.headlineSmall)
                val line = listOf(item.authors.joinToString(", "), item.year, listOf(item.series, item.volume).filter { it.isNotBlank() }.joinToString(" ")).filter { it.isNotBlank() }
                Text(line.joinToString(" · "), color = MaterialTheme.colorScheme.onSurfaceVariant)
                item.read_fraction?.takeIf { it > 0 }?.let { Text(tr(R.string.read_3, (it * 100).toInt()), style = MaterialTheme.typography.bodySmall) }
                if (item.progress > 0) Text("${item.progress}${if (item.progress_total > 0) tr(R.string.of_3, item.progress_total) else ""} ${unitName(item.unit)}", style = MaterialTheme.typography.bodySmall)
            }
            if (item.series.isNotBlank()) {
                val count = state.items.count { it.series == item.series }
                CurodavValueRow(tr(R.string.series), "${item.series} · $count ${if (count == 1) "volume" else "volumes"}") { model.show(Screen.Series(item.series)) }
            }
            val wanted = item.readableFile()
            if (wanted != null) {
                CurodavButton(if ((item.read_fraction ?: 0.0) > 0) tr(R.string.continue_reading) else tr(R.string.read), { model.open(item) }, Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg), enabled = state.opening == null)
            }
            val videos = state.videos?.takeIf { it.first == uid }?.second.orEmpty()
            if (item.type == "film") videos.firstOrNull()?.let { film ->
                val label = when { film.watched -> tr(R.string.watch_again); film.position > 0 -> tr(R.string.continue_watching); else -> tr(R.string.play) }
                CurodavButton(label, { watch.launch(VideoActivity.intent(context, film.id, item.title)) }, Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg))
            }
            if (item.type != "film" && videos.isNotEmpty()) {
                CurodavSectionHeader(tr(R.string.episodes))
                videos.forEach { episode ->
                    val name = listOf("S${episode.season} · E${episode.episode}", episode.title).filter { it.isNotBlank() }.joinToString("  ")
                    val note = when { episode.watched -> tr(R.string.watched); episode.position > 0 -> tr(R.string.stopped_at, minutes(episode.position)); else -> "" }
                    CurodavValueRow(name, note) { watch.launch(VideoActivity.intent(context, episode.id, "${item.title} · $name")) }
                }
            }
            if (state.opening == item.uid) LinearProgressIndicator(Modifier.fillMaxWidth().padding(CurodavSpacing.Lg))
            val statuses = listOf("" to tr(R.string.none)) + listOf("planned", "current", "paused", "finished", "dropped").map { it to Catalogue.statusName(it, item.verb) }
            var statusOpen by remember { mutableStateOf(false) }
            CurodavValueRow(tr(R.string.status), statuses.firstOrNull { it.first == item.status }?.second ?: tr(R.string.none)) { statusOpen = true }
            if (statusOpen) org.curodav.design.CurodavChoiceDialog(tr(R.string.status), statuses, item.status, { model.setStatus(item.uid, it) }, { statusOpen = false })
            state.rating?.takeIf { it.first == uid }?.second?.let { rating ->
                val shown = rating.overall
                CurodavValueRow(tr(R.string.rating), if (shown == null) tr(R.string.not_rated) else tr(R.string.of_4, number(shown), number(rating.scale.top))) { ratingOpen = true }
                if (ratingOpen) RatingSheet(rating, { ratingOpen = false }) { value, criteria -> ratingOpen = false; model.rate(uid, value, criteria) }
            }
            if (item.files.isNotEmpty()) {
                CurodavSectionHeader(tr(R.string.files))
                item.files.forEach { file ->
                    val kept = remember(state.downloads, file) { model.isDownloaded(item, file) }
                    val opens = file.format in READABLE
                    val waiting = downloadKey(item.uid, file) in state.queued
                    Row(Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(file.format)
                            Text(when { !opens -> tr(R.string.opens_in_the_web_app); kept -> tr(R.string.on_this_device); waiting -> tr(R.string.downloading_or_waiting_for_the_network); else -> tr(R.string.on_the_server) }, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                        if (opens) {
                            if (item.files.count { it.format in READABLE } > 1) androidx.compose.material3.TextButton(onClick = { model.open(item, file) }) { Text(tr(R.string.read)) }
                            if (kept) IconButton(onClick = { model.removeDownload(item, file) }) { Icon(Icons.Filled.Delete, tr(R.string.remove_from_this_device, file.format)) }
                            else if (waiting) IconButton(onClick = { model.cancelDownload(item, file) }) { Icon(Icons.Filled.Close, tr(R.string.cancel_the_download)) }
                            else IconButton(onClick = { model.download(item, file) }) { Icon(Icons.Filled.Download, tr(R.string.keep_on_this_device, file.format)) }
                            if (kept) Icon(Icons.Filled.DownloadDone, null, tint = MaterialTheme.colorScheme.primary)
                        }
                    }
                }
            }
            state.citation?.takeIf { it.first == uid }?.second?.let { citation ->
                CurodavSectionHeader(tr(R.string.citation))
                listOf(tr(R.string.reference) to Copied(citation.reference, citation.reference_html), tr(R.string.footnote) to Copied(citation.footnote, citation.footnote_html)).forEach { (name, copied) ->
                    Row(Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Xs), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(name, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            Text(copied.text, style = MaterialTheme.typography.bodySmall)
                        }
                        IconButton(onClick = { copy(context, copied); model.say(tr(R.string.copied, name)) }) { Icon(Icons.Filled.ContentCopy, tr(R.string.copy_2, name)) }
                    }
                }
            }
            val highlights = remember(state.downloads, state.open, uid) { model.reading(uid).highlights }
            if (highlights.isNotEmpty()) {
                CurodavSectionHeader(tr(R.string.highlights))
                highlights.forEach { h ->
                    Column(Modifier.padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Xs)) {
                        Text("“${h.quote}”", Modifier.background(HighlightColors.byName[h.color] ?: HighlightColors.byName.getValue("yellow")), style = MaterialTheme.typography.bodySmall)
                        if (h.note.isNotEmpty()) Text(h.note, color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
            if (item.tags.isNotEmpty()) {
                CurodavSectionHeader(tr(R.string.tags))
                Text(item.tags.joinToString(", "), Modifier.padding(horizontal = CurodavSpacing.Lg), style = MaterialTheme.typography.bodySmall)
            }
            Column(Modifier.padding(CurodavSpacing.Xl)) {}
        }
    }
}

private fun number(value: Double) = if (value % 1.0 == 0.0) value.toLong().toString() else value.toString()

/** Rating in the user's scale: picked from its steps, or typed where there are a hundred of them. */
@Composable
private fun RatingSheet(rating: Rating, onDismiss: () -> Unit, onSave: (Double?, Map<String, Double>) -> Unit) {
    val top = rating.scale.top
    val picked = remember { mutableStateMapOf<String, Double>() }
    @Composable fun choose(key: String, label: String, before: Double?) {
        val value = picked[key] ?: before ?: 0.0
        if (top <= 10) {
            val steps = generateSequence(rating.scale.step) { it + rating.scale.step }.takeWhile { it <= top + 0.001 }.toList()
            CurodavChoices(label, listOf(0.0 to tr(R.string.none)) + steps.map { it to number(it) }, value) { picked[key] = it }
        } else {
            var typed by remember { mutableStateOf(if (before == null) "" else number(before)) }
            OutlinedTextField(typed, { typed = it; (if (it.isBlank()) 0.0 else it.replace(',', '.').toDoubleOrNull())?.let { v -> picked[key] = v.coerceIn(0.0, top) } },
                label = { Text(tr(R.string.of_5, label, number(top))) }, singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal), modifier = Modifier.fillMaxWidth())
        }
    }
    CurodavSheet(tr(R.string.rating), onDismiss) {
        choose("", if (rating.criteria.isEmpty()) tr(R.string.rating) else tr(R.string.overall_when_no_criterion_is_rated), rating.rating)
        rating.criteria.forEach { choose(it.name, it.name, it.value) }
        CurodavButton(tr(R.string.save), { if (picked.isEmpty()) onDismiss() else onSave(picked[""], picked.filterKeys { it.isNotEmpty() }) })
    }
}

private val SCREEN_KINDS = setOf("film", "tv", "anime")

private fun minutes(seconds: Double): String = (seconds / 60).toInt().let { if (it >= 60) tr(R.string.h_min, it / 60, it % 60) else tr(R.string.min, it) }

/** What progress is counted in, from the server's own ids. */
private fun unitName(unit: String) = when (unit) {
    "pages" -> tr(R.string.unit_pages); "chapters" -> tr(R.string.unit_chapters); "volumes" -> tr(R.string.unit_volumes)
    "episodes" -> tr(R.string.unit_episodes); "hours" -> tr(R.string.unit_hours); "none" -> ""; else -> unit
}
