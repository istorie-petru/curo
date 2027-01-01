/** Following, changing and dropping feeds, and saving links, from the phone. */
package org.curodav.feeds

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavConfirmDialog
import org.curodav.design.CurodavSegments
import org.curodav.design.CurodavMoreOptions
import org.curodav.design.CurodavSwitchRow
import org.curodav.feeds.data.Kinds
import org.curodav.design.CurodavSheet
import org.curodav.design.CurodavSpacing
import org.curodav.design.tr
import org.curodav.feeds.data.Format
import org.curodav.sdk.api.FeedSource
import org.curodav.sdk.api.FeedLink

private val Importance get() = listOf("high" to tr(R.string.high), "medium" to tr(R.string.medium), "low" to tr(R.string.low))

/** A new feed when [source] is null; otherwise its name, keyword and importance, and the way to stop following it. */
@Composable
fun SourceSheet(source: FeedSource?, keywords: List<String>, working: Boolean, kinds: Boolean, pins: Boolean, model: FeedsViewModel, close: () -> Unit) {
    var address by remember { mutableStateOf(source?.url ?: "https://") }
    var title by remember { mutableStateOf(source?.title.orEmpty()) }
    var keyword by remember { mutableStateOf(source?.keyword.orEmpty()) }
    var importance by remember { mutableStateOf(source?.importance ?: "medium") }
    var shape by remember { mutableStateOf(source?.shape_pick.orEmpty()) }
    var every by remember { mutableStateOf(source?.every_pick ?: 0L) }
    var dropping by remember { mutableStateOf(false) }
    val refused = model.shell.collectAsState().value.refused
    DisposableEffect(Unit) { onDispose { model.clearRefused() } }
    CurodavSheet(if (source == null) tr(R.string.follow_a_feed) else tr(R.string.edit_feed), close) {
        if (source == null) OutlinedTextField(address, { address = it }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.address_of_the_feed_or_the_site)) }, singleLine = true,
            supportingText = { Text(tr(R.string.a_sites_own_address_is_enough_when_it)) },
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Next))
        else {
            OutlinedTextField(title, { title = it }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.name)) }, singleLine = true)
            Text(source.url, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            // A pin is its own change, at once, as the web's menu does it.
            if (pins) CurodavSwitchRow(tr(R.string.pin_to_the_top), source.pinned, { model.pin(source.uid, it) })
        }
        OutlinedTextField(keyword, { keyword = it }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.keyword_groups_feeds_together)) }, singleLine = true)
        Choices(keywords, keyword) { keyword = it }
        Text(tr(R.string.importance_2), style = MaterialTheme.typography.labelLarge)
        CurodavSegments(Importance, importance, { importance = it })
        Text(Format.importance(importance), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        if (source != null && kinds) CurodavMoreOptions {
            Text(tr(R.string.shown_as), style = MaterialTheme.typography.labelLarge)
            // The server sends the guess only while nothing is picked; once a kind is picked, "Guessed" stands alone.
            Picks(listOf("" to if (source.shape_pick.isEmpty()) tr(R.string.guessed_as, kindName(Kinds.of(source))) else tr(R.string.guessed)) +
                Kinds.shown.map { Kinds.word(it) to kindName(it) }, shape) { shape = it }
            Text(tr(R.string.look_for_new), style = MaterialTheme.typography.labelLarge)
            Picks(Kinds.paces.map { it to paceName(it) }, every) { every = it }
        }
        if (working) LinearProgressIndicator(Modifier.fillMaxWidth())
        refused?.let { Text(it, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.error) }
        val ready = !working && (source != null || Format.webAddress(address) != null) && (source == null || title.isNotBlank())
        CurodavButton(if (source == null) tr(R.string.follow) else tr(R.string.save), {
            if (source == null) model.addSource(address, keyword, importance, close) else model.changeSource(source.uid, title, keyword, importance, shape.takeIf { it != source.shape_pick }, every.takeIf { it != source.every_pick }, close)
        }, Modifier.fillMaxWidth(), enabled = ready)
        if (source != null) CurodavButton(tr(R.string.stop_following), { dropping = true }, Modifier.fillMaxWidth(), enabled = !working, danger = true)
    }
    if (dropping && source != null) CurodavConfirmDialog(tr(R.string.stop_following_2, source.title), tr(R.string.its_articles_go_too_apart_from_the_saved), tr(R.string.stop_following),
        { dropping = false; model.deleteSource(source.uid, close) }, { dropping = false }, danger = true)
}

/** A new link when [link] is null; otherwise its fields and Delete. */
@Composable
fun LinkSheet(link: FeedLink?, keywords: List<String>, working: Boolean, model: FeedsViewModel, close: () -> Unit) {
    var address by remember { mutableStateOf(link?.url ?: "https://") }
    var title by remember { mutableStateOf(link?.title.orEmpty()) }
    var words by remember { mutableStateOf(link?.keywords?.joinToString(", ").orEmpty()) }
    var note by remember { mutableStateOf(link?.note.orEmpty()) }
    var deleting by remember { mutableStateOf(false) }
    val refused = model.shell.collectAsState().value.refused
    DisposableEffect(Unit) { onDispose { model.clearRefused() } }
    CurodavSheet(if (link == null) tr(R.string.save_a_link) else tr(R.string.edit_link), close) {
        OutlinedTextField(address, { address = it }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.address)) }, singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Next))
        OutlinedTextField(title, { title = it }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.title)) }, singleLine = true,
            supportingText = if (link == null) ({ Text(tr(R.string.left_empty_the_pages_own_title_is_used)) }) else null)
        OutlinedTextField(words, { words = it }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.keywords_separated_by_commas)) }, singleLine = true)
        Choices(keywords, "") { k -> words = Format.addKeyword(words, k) }
        OutlinedTextField(note, { note = it }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.note)) }, minLines = 2)
        if (working) LinearProgressIndicator(Modifier.fillMaxWidth())
        refused?.let { Text(it, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.error) }
        val list = Format.keywords(words)
        CurodavButton(tr(R.string.save), {
            if (link == null) model.addLink(address, title, list, note, close) else model.changeLink(link.uid, address, title, list, note, close)
        }, Modifier.fillMaxWidth(), enabled = !working && Format.webAddress(address) != null)
        if (link != null) CurodavButton(tr(R.string.delete), { deleting = true }, Modifier.fillMaxWidth(), enabled = !working, danger = true)
    }
    if (deleting && link != null) CurodavConfirmDialog(tr(R.string.delete_this_link), link.title.ifBlank { link.url }, tr(R.string.delete),
        { deleting = false; model.deleteLink(link.uid, close) }, { deleting = false }, danger = true)
}

/** How often a feed is fetched, as its Details says it: by itself, or every so often. */
fun paceName(minutes: Long): String = when (minutes) {
    0L -> tr(R.string.by_itself)
    15L -> tr(R.string.every_15_minutes)
    60L -> tr(R.string.every_hour)
    180L -> tr(R.string.every_3_hours)
    720L -> tr(R.string.every_12_hours)
    else -> tr(R.string.once_a_day)
}

/** One choice among a few, in a row that scrolls sideways. */
@Composable
private fun <T> Picks(options: List<Pair<T, String>>, selected: T, pick: (T) -> Unit) {
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
        options.forEach { (value, name) -> FilterChip(value == selected, { pick(value) }, { Text(name) }) }
    }
}

/** The keywords already in use, one tap away. */
@Composable
private fun Choices(keywords: List<String>, selected: String, pick: (String) -> Unit) {
    if (keywords.isEmpty()) return
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
        keywords.forEach { k -> FilterChip(k.equals(selected, ignoreCase = true), { pick(k) }, { Text(k) }) }
    }
}
