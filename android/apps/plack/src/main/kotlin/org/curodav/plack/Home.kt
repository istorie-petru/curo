/** Home: the book to go on with, then keywords to browse and what is waiting or new, narrowed by kind. */
package org.curodav.plack

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.LibraryBooks
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.CollectionsBookmark
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavPage
import org.curodav.design.tr
import org.curodav.sdk.MediaItem

/** Kept dark enough for white words in both themes. */
private val Tints = listOf(Color(0xFF9A4B33) to Color(0xFF5E1F22), Color(0xFF6A579C) to Color(0xFF2B2D5C), Color(0xFF2F6F8F) to Color(0xFF173F5C), Color(0xFF5F7A55) to Color(0xFF2F4638))

@OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)
@Composable
fun HomeTab(state: MediaState, model: MediaViewModel) {
    var kind by rememberSaveable { mutableStateOf("") }
    var searching by rememberSaveable { mutableStateOf(false) }
    var query by rememberSaveable { mutableStateOf("") }
    var keyword by rememberSaveable { mutableStateOf("") }
    var allWords by rememberSaveable { mutableStateOf(false) }
    // Only the kinds the library holds are offered.
    val kinds = remember(state.shown) {
        listOf("" to tr(R.string.all)) + Part.kinds().map { (k, w) -> k to tr(w) }.filter { (k, _) -> state.shown.any { Part.kindOf(it) == k } }
    }
    val items = remember(state.shown, kind) { if (kind.isEmpty()) state.shown else state.shown.filter { Part.kindOf(it) == kind } }
    val continuing = remember(items) { Catalogue.continuing(items) }
    val words = remember(items) { Catalogue.frequent(items.flatMap { it.tags }) }
    // Home (D21): the Continue card, then a short Reading (Watching) row; Planned and Recently added are Curotrack's now.
    val current = remember(items, continuing, state.watched) { items.filter { Part.inHand(it, state.watched) && it !in continuing.take(1) }.sortedByDescending { maxOf(it.read_at ?: "", it.updated_at) } }
    fun leave() { searching = false; query = ""; keyword = ""; allWords = false }
    BackHandler(searching || keyword.isNotEmpty() || allWords) { leave() }

    Column(Modifier.fillMaxSize()) {
        if (searching) SearchRow(query, { query = it }, tr(R.string.search_the_library)) { leave() }
        else TopRow(tr(R.string.search_the_library), kinds, kind, { kind = it; keyword = ""; allWords = false }, { searching = true }) {
            IconButton({ model.show(Screen.Add) }) { Icon(Icons.Filled.Add, tr(R.string.add_to_the_library)) }
        }
        if (state.opening != null) LinearProgressIndicator(Modifier.fillMaxWidth().padding(horizontal = Side))
        if (query.isNotBlank() || keyword.isNotEmpty()) {
            val shown = remember(items, query, keyword) { Catalogue.sorted(items.filter { (keyword.isEmpty() || keyword in it.tags) && Catalogue.matches(it, query) }, Catalogue.Sort.Title) }
            if (keyword.isNotEmpty()) Heading(keyword, null)
            if (shown.isEmpty()) CurodavEmpty(tr(R.string.nothing_matches), Modifier.fillMaxWidth())
            else LazyVerticalGrid(GridCells.Adaptive(104.dp), Modifier.fillMaxSize(), contentPadding = PaddingValues(Side),
                horizontalArrangement = Arrangement.spacedBy(16.dp), verticalArrangement = Arrangement.spacedBy(20.dp)) {
                items(shown, key = { it.uid }) { Cover(it) { model.show(Screen.Item(it.uid)) } }
            }
        } else CurodavPage(state.page, model::refresh, tr(R.string.your_library)) { LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 48.dp)) {
            if (items.isEmpty() && state.partOff) item { CurodavEmpty(Icons.AutoMirrored.Filled.LibraryBooks, tr(R.string.curofinn_is_off)) }
            else if (items.isEmpty()) item { CurodavEmpty(Icons.AutoMirrored.Filled.LibraryBooks, tr(if (Part.watches) R.string.films_and_shows_with_videos_show_here else R.string.books_with_a_file_show_here), action = tr(R.string.add_the_first)) { model.show(Screen.Add) } }
            if (allWords) {
                item { Heading(tr(R.string.keywords)) }
                item { Words(Catalogue.frequent(items.flatMap { it.tags }, 200), items) { keyword = it } }
            } else {
                continuing.firstOrNull()?.let { first -> item { ContinueCard(first, model) } }
                if (words.isNotEmpty()) {
                    item { Heading(tr(R.string.browse_by_keyword), if (words.size > 4) ({ allWords = true }) else null) }
                    item { Words(words.take(4), items) { keyword = it } }
                }
                if (current.isNotEmpty()) { item { Heading(readingName(), if (current.size > 12) ({ model.show(Screen.Collection("")) }) else null) }; item { CoverShelf(current.take(12), model) } }
                // A library with nothing begun and no keywords would leave Home blank: say what fills it and open Browse.
                if (items.isNotEmpty() && continuing.isEmpty() && words.isEmpty() && current.isEmpty()) item {
                    CurodavEmpty(Icons.Filled.CollectionsBookmark, tr(if (Part.watches) R.string.what_you_start_watching_shows_here else R.string.what_you_start_reading_shows_here),
                        action = tr(R.string.tab_browse)) { model.tab(Tab.Library) }
                }
            }
        } }
    }
}

@Composable
private fun Words(words: List<String>, items: List<MediaItem>, open: (String) -> Unit) {
    val count = remember(items) { items.flatMap { it.tags }.groupingBy { it }.eachCount() }
    Column(Modifier.padding(horizontal = Side), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        words.chunked(2).forEachIndexed { row, pair ->
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                pair.forEachIndexed { i, word ->
                    val (from, to) = Tints[(row * 2 + i) % Tints.size]
                    Box(Modifier.weight(1f).height(72.dp).clip(MaterialTheme.shapes.large).background(Brush.linearGradient(listOf(from, to))).clickable { open(word) }.padding(14.dp)) {
                        Text(word, Modifier.align(Alignment.BottomStart).padding(end = 28.dp), color = Color.White, style = MaterialTheme.typography.titleSmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        Text("${count[word] ?: 0}", Modifier.align(Alignment.BottomEnd), color = Color.White.copy(alpha = 0.8f), style = MaterialTheme.typography.labelSmall)
                    }
                }
                if (pair.size == 1) Spacer(Modifier.weight(1f))
            }
        }
    }
}

/** The book read last: its cover, name and how far, and one tap to go on. */
@Composable
private fun ContinueCard(item: MediaItem, model: MediaViewModel) {
    val readable = item.readableFile() != null
    fun open() { if (readable) model.open(item) else model.show(Screen.Item(item.uid)) }
    Surface(onClick = { model.show(Screen.Item(item.uid)) }, modifier = Modifier.fillMaxWidth().padding(horizontal = Side, vertical = 8.dp), shape = MaterialTheme.shapes.large,
        color = MaterialTheme.colorScheme.surfaceContainer) {
        Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
            Cover(item, Modifier.width(44.dp), subtitle = "", caption = false) { model.show(Screen.Item(item.uid)) }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text(item.title, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                LinearProgressIndicator({ (item.read_fraction ?: 0.0).toFloat() }, Modifier.fillMaxWidth())
            }
            if (readable) FilledIconButton(::open, Modifier.size(44.dp)) { Icon(Icons.Filled.PlayArrow, tr(R.string.continue_reading_2, item.title)) }
        }
    }
}
