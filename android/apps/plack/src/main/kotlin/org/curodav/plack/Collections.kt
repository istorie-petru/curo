package org.curodav.plack

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CollectionsBookmark
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavPage
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavTopBar
import org.curodav.design.tr
import org.curodav.design.trn
import org.curodav.sdk.MediaItem

/** "Reading" or "Watching": the built-in collection that fills itself (D21). */
fun readingName() = tr(if (Part.watches) R.string.watching else R.string.reading)

/** What one collection holds: Reading by [Part.inHand], one of this app's own by the server's list of uids. */
fun collectionItems(state: MediaState, uid: String): List<MediaItem> =
    if (uid.isEmpty()) state.items.filter { Part.inHand(it, state.watched) }.sortedByDescending { maxOf(it.read_at ?: "", it.updated_at) }
    else state.collections.firstOrNull { it.uid == uid }?.entries.orEmpty().let { uids -> val by = state.items.associateBy { it.uid }; uids.mapNotNull(by::get) }

/**
 * Collections (D21): Reading (Watching) first, then the collections made for this app on the web. They are reading lists,
 * not tracking groups: no statuses inside, a plain shelf each.
 */
@Composable
fun CollectionsTab(state: MediaState, model: MediaViewModel) {
    val shelves = remember(state.items, state.collections, state.watched) {
        listOf(Triple("", readingName(), collectionItems(state, ""))) + state.collections.map { Triple(it.uid, it.name, collectionItems(state, it.uid)) }
    }
    Column(Modifier.fillMaxSize()) {
        TopRow(tr(R.string.search_the_library), emptyList<Pair<String, String>>(), "", {}, { model.tab(Tab.Library) })
        CurodavPage(state.page, model::refresh, tr(R.string.tab_collections)) {
            LazyVerticalGrid(GridCells.Adaptive(150.dp), Modifier.fillMaxSize(), contentPadding = PaddingValues(Side),
                horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Lg)) {
                items(shelves, key = { it.first.ifEmpty { "reading" } }) { (uid, name, items) ->
                    Column(verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Xs)) {
                        val first = items.firstOrNull()
                        if (first != null) Cover(first, subtitle = "", caption = false) { model.show(Screen.Collection(uid)) }
                        else org.curodav.design.CurodavCover(name, onClick = { model.show(Screen.Collection(uid)) }, caption = false)
                        Text(name, style = MaterialTheme.typography.titleSmall)
                        Text(trn(R.plurals.n_entries, items.size), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
                if (state.collections.isEmpty()) item(span = { GridItemSpan(maxLineSpan) }) {
                    Text(tr(R.string.collections_are_made_on_the_web), Modifier.padding(top = CurodavSpacing.Md), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
    }
}

/** One collection as a plain shelf of covers, series kept together as one tile. */
@Composable
fun CollectionScreen(uid: String, state: MediaState, model: MediaViewModel) {
    val name = if (uid.isEmpty()) readingName() else state.collections.firstOrNull { it.uid == uid }?.name.orEmpty()
    val tiles = remember(state.items, state.collections, state.watched, uid) { Part.tiles(collectionItems(state, uid)) }
    Scaffold(topBar = { CurodavTopBar(name, onBack = model::back) }) { pad ->
        if (tiles.isEmpty()) {
            CurodavEmpty(Icons.Filled.CollectionsBookmark, tr(if (uid.isEmpty()) (if (Part.watches) R.string.what_you_start_watching_shows_here else R.string.what_you_start_reading_shows_here) else R.string.nothing_here_yet),
                Modifier.padding(pad).fillMaxSize())
            return@Scaffold
        }
        LazyVerticalGrid(GridCells.Adaptive(108.dp), Modifier.padding(pad).fillMaxSize(), contentPadding = PaddingValues(Side),
            horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Lg)) {
            item(span = { GridItemSpan(maxLineSpan) }) { Text(trn(R.plurals.n_entries, tiles.size), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
            items(tiles, key = { it.key }) { Tile(it, state, model) }
        }
    }
}
