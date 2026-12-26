package org.curodav.plack

import androidx.compose.material.icons.automirrored.filled.LibraryBooks
import org.curodav.design.CurodavPage
import org.curodav.design.CurodavSheet
import org.curodav.design.CurodavChoices
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.ui.Alignment
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.horizontalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.FilterList
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.ElevatedCard
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import org.curodav.design.CurodavMoreOptions
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavTabTopBar
import org.curodav.design.tr
import org.curodav.design.trn
import org.curodav.sdk.MediaItem

private val CoverWidth = 108.dp

/** Where a tile leads: a series to its album page, a show with episodes to its own, anything else to its entry. */
fun open(model: MediaViewModel, state: MediaState, item: MediaItem) =
    model.show(if (Part.watches && item.type != "film" && state.withVideos?.contains(item.uid) == true) Screen.Show(item.uid) else Screen.Item(item.uid))

/**
 * Browse (D21): only what has a file, a book to read or a film or show with videos on the server. The kinds as chips, a
 * series as one cover with its count, sort and narrowing in the sheet. Finding new things is Curotrack's Browse.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LibraryTab(state: MediaState, model: MediaViewModel) {
    var searching by rememberSaveable { mutableStateOf(false) }
    var query by rememberSaveable { mutableStateOf("") }
    var sort by rememberSaveable { mutableStateOf(Catalogue.Sort.Added) }
    var status by rememberSaveable { mutableStateOf<String?>(null) }
    var kind by rememberSaveable { mutableStateOf("") }
    var filters by remember { mutableStateOf(false) }
    var tag by rememberSaveable { mutableStateOf("") }
    var author by rememberSaveable { mutableStateOf("") }
    var series by rememberSaveable { mutableStateOf("") }
    val narrow = Catalogue.Narrow(tag, author, series)
    val here = remember(state.shown, state.withVideos) { state.shown.filter { Part.hasFile(it, state.withVideos) } }
    val kinds = remember(here) { Part.kinds().filter { (k, _) -> here.any { Part.kindOf(it) == k } } }
    Column(Modifier.fillMaxSize()) {
            if (searching) SearchRow(query, { query = it }, tr(R.string.search_the_library)) { searching = false; query = "" }
            else TopRow(tr(R.string.search_the_library), (listOf("" to tr(R.string.everything)) + kinds.map { (k, w) -> k to tr(w) }).takeIf { kinds.size > 1 } ?: emptyList(), kind, { kind = it }, { searching = true }) {
                IconButton(onClick = { filters = true }) { Icon(Icons.Filled.FilterList, tr(R.string.sort_and_filter), tint = if (status != null || narrow.any) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface) }
                IconButton(onClick = { model.show(Screen.Add) }) { Icon(Icons.Filled.Add, tr(R.string.add_to_the_library)) }
            }
            val shown = remember(here, query, sort, status, kind, narrow) {
                Part.tiles(Catalogue.sorted(here.filter { item -> (status == null || item.status == status) && (kind.isEmpty() || Part.kindOf(item) == kind) &&
                    narrow.keeps(item) && Catalogue.matches(item, query) }, sort))
            }
            CurodavPage(state.page, model::refresh, tr(R.string.your_library)) {
            LazyVerticalGrid(GridCells.Adaptive(CoverWidth), Modifier.fillMaxSize(), contentPadding = PaddingValues(Side),
                horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Lg)) {
                if (shown.isEmpty()) item(span = { GridItemSpan(maxLineSpan) }) {
                    if (query.isNotBlank() || status != null || narrow.any || kind.isNotEmpty()) CurodavEmpty(tr(R.string.nothing_matches), Modifier.fillMaxWidth())
                    else if (state.partOff) CurodavEmpty(Icons.AutoMirrored.Filled.LibraryBooks, tr(R.string.curofinn_is_off))
                    else CurodavEmpty(Icons.AutoMirrored.Filled.LibraryBooks, tr(if (Part.watches) R.string.films_and_shows_with_videos_show_here else R.string.books_with_a_file_show_here), action = tr(R.string.add_the_first)) { model.show(Screen.Add) }
                } else item(span = { GridItemSpan(maxLineSpan) }) { Text(if (shown.size == 1) tr(R.string.n_1_entry) else tr(R.string.entries, shown.size), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                items(shown, key = { it.key }) { tile -> Tile(tile, state, model) }
            }
            }
    }
    if (filters) CurodavSheet(tr(R.string.sort_and_filter), { filters = false }) {
        CurodavChoices(tr(R.string.sort_by), Catalogue.Sort.entries.map { it to it.label }, sort) { sort = it }
        CurodavChoices(tr(R.string.status), listOf(null to tr(R.string.any), "planned" to tr(R.string.planned), "current" to tr(R.string.in_progress), "finished" to tr(R.string.finished), "paused" to tr(R.string.on_hold), "dropped" to tr(R.string.dropped)), status) { status = it }
        // Each list offers what the wall in view holds.
        CurodavMoreOptions(tr(R.string.tag_author_and_series), open = tag.isNotEmpty() || author.isNotEmpty() || series.isNotEmpty()) {
            listOf(Triple(tr(R.string.tag), Catalogue.frequent(here.flatMap { it.tags }), tag), Triple(tr(R.string.author), Catalogue.frequent(here.flatMap { it.authors }), author),
                Triple(tr(R.string.series), Catalogue.frequent(here.map { it.series }), series)).forEach { (name, values, chosen) ->
                val offered = (listOf(chosen) + values).filter { it.isNotEmpty() }.distinct()
                if (offered.isNotEmpty()) CurodavChoices(name, listOf("" to tr(R.string.any)) + offered.map { it to it }, chosen) { when (name) { tr(R.string.tag) -> tag = it; tr(R.string.author) -> author = it; else -> series = it } }
            }
        }
    }
}


/** A cover in a grid: one entry, or a series with its count on the corner, opening like an album. */
@Composable
fun Tile(tile: Part.Tile, state: MediaState, model: MediaViewModel) {
    when (tile) {
        is Part.Tile.One -> Cover(tile.item) { open(model, state, tile.item) }
        is Part.Tile.Run -> Box {
            Cover(tile.first.copy(title = tile.name, authors = tile.first.authors), subtitle = trn(R.plurals.n_volumes, tile.items.size)) { model.show(Screen.Series(tile.name)) }
            androidx.compose.material3.Surface(Modifier.align(Alignment.TopEnd).padding(6.dp), shape = androidx.compose.foundation.shape.CircleShape, color = MaterialTheme.colorScheme.surfaceContainerHighest) {
                Text(tile.items.size.toString(), Modifier.padding(horizontal = 8.dp, vertical = 2.dp), style = MaterialTheme.typography.labelMedium)
            }
        }
    }
}
