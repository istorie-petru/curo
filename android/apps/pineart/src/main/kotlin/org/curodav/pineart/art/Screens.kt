package org.curodav.pineart.art

import androidx.compose.material.icons.filled.Palette
import org.curodav.design.CurodavPage
import org.curodav.design.CurodavSheet
import androidx.compose.material.icons.filled.Link
import androidx.compose.material.icons.filled.Person
import android.content.Intent
import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Dashboard
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Label
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Remove
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.VerticalAlignTop
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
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
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import coil3.compose.AsyncImage
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavConfirmDialog
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavSwitchRow
import org.curodav.design.tr
import org.curodav.pineart.LocalCovers
import org.curodav.pineart.R
import org.curodav.pineart.data.Logic
import org.curodav.pineart.data.Search
import org.curodav.pineart.data.Sort
import org.curodav.sdk.api.ArtLink
import org.curodav.sdk.api.ArtBoard as Board
import org.curodav.sdk.api.ArtItem as Picture

/** The bar over a wall while several pictures are picked. */
@Composable
fun Selection(selected: Set<String>, clear: () -> Unit, state: ArtState, model: ArtViewModel, board: Board? = null) {
    var sheet by remember { mutableStateOf<String?>(null) }
    BackHandler(onBack = clear)
    PageTitle(tr(R.string.selected_2, selected.size)) {
        IconButton({ sheet = "keyword" }) { Icon(Icons.Filled.Label, tr(R.string.add_a_keyword)) }
        IconButton({ sheet = "board" }) { Icon(Icons.Filled.Dashboard, tr(R.string.save_to_a_board)) }
        if (board?.by_hand == true) {
            IconButton({ model.order(board.uid, board.items.filter { it in selected } + board.items.filter { it !in selected }); clear() }) { Icon(Icons.Filled.VerticalAlignTop, tr(R.string.move_to_the_front)) }
            IconButton({ model.removeFromBoard(selected.toList(), board.uid); clear() }) { Icon(Icons.Filled.Remove, tr(R.string.take_off_this_board)) }
        }
        IconButton({ model.bin(selected.toList()); clear() }) { Icon(Icons.Filled.Delete, tr(R.string.delete)) }
        IconButton(clear) { Icon(Icons.Filled.Close, tr(R.string.clear_selection)) }
    }
    if (sheet == "board") SaveToBoard(selected.toList(), state, model) { sheet = null; clear() }
    if (sheet == "keyword") CurodavSheet(tr(R.string.add_a_keyword), { sheet = null }) {
        KeywordPicker(state.art, emptyList()) { picked -> picked.lastOrNull()?.let { model.addKeyword(selected.toList(), it); sheet = null; clear() } }
    }
}

/** The collection, shuffled, with the search and its filters over it. */
@Composable
fun FeedPage(state: ArtState, model: ArtViewModel, add: () -> Unit, settings: () -> Unit, open: (List<String>, Int) -> Unit) {
    var selected by remember { mutableStateOf(emptySet<String>()) }
    val found = remember(state.art, state.nsfw, state.search) { Logic.find(state.art, state.nsfw, state.search) }
    // While pictures are being picked, a sideways swipe must not turn the page and drop them.
    val hold = if (selected.isEmpty()) Modifier else Modifier.pointerInput(Unit) { detectHorizontalDragGestures { change, _ -> change.consume() } }
    Column(Modifier.fillMaxSize().then(hold)) {
        if (selected.isNotEmpty()) Selection(selected, { selected = emptySet() }, state, model)
        // The one line at the top: search with its filters, then adding and settings. It stays while the wall scrolls.
        else SearchBar(state.search, state.art, searchHint(state), model::search, Modifier.statusBarsPadding().padding(top = CurodavSpacing.Sm)) {
            IconButton(add) { Icon(Icons.Filled.Add, tr(R.string.add_pictures)) }
            org.curodav.design.CurodavHeaderEnd()
        }
        if (state.busy) LinearProgressIndicator(Modifier.fillMaxWidth())
        CurodavPage(state.page, model::refresh, tr(R.string.your_pictures)) {
            Wall(found, open, selected = selected, select = { selected = if (it in selected) selected - it else selected + it },
                empty = {
                    if (state.art.items.isEmpty()) CurodavEmpty(Icons.Filled.Palette, tr(R.string.art_you_add_or_share_to_this_app_shows_here), action = tr(R.string.add_pictures), onAction = add)
                    else CurodavEmpty(tr(R.string.nothing_matches), Modifier.fillMaxWidth())
                })
        }
    }
}

private data class Entry(val uid: String, val name: String, val pictures: List<Picture>, val cover: String)

/** The shared header (its search is the feed's), the profile, then the boards as collages. */
@Composable
fun BoardsPage(state: ArtState, model: ArtViewModel, search: () -> Unit, open: (String) -> Unit) {
    var making by remember { mutableStateOf(false) }
    val visible = remember(state.art, state.nsfw) { Logic.visible(state.art.items, state.art.keywords, state.nsfw) }
    val byUid = remember(visible) { visible.associateBy { it.uid } }
    val entries = remember(state.art, byUid) {
        state.art.boards.filter { !it.automatic || it.uid == "auto:on-this-day" }.map { b -> Entry(b.uid, b.name, b.items.mapNotNull { byUid[it] }, b.cover) } +
            listOfNotNull(visible.filter { it.tags.isEmpty() }.takeIf { it.isNotEmpty() }?.let { Entry("auto:untagged", tr(R.string.without_keywords), it, "") })
    }
    val profile = state.art.profile
    Column(Modifier.fillMaxSize()) {
    org.curodav.design.CurodavHeader(searchHint(state), search, actions = { IconButton({ making = true }) { Icon(Icons.Filled.Add, tr(R.string.new_board)) } })
    CurodavPage(state.page, model::refresh, tr(R.string.your_boards)) {
    LazyVerticalGrid(GridCells.Adaptive(150.dp), Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = CurodavSpacing.Xl * 2),
        horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Lg)) {
        item(span = { GridItemSpan(maxLineSpan) }) {
            Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
                Box(Modifier.fillMaxWidth().height(164.dp)) {
                    if (profile.banner.isEmpty()) Box(Modifier.fillMaxWidth().height(120.dp).background(MaterialTheme.colorScheme.primaryContainer))
                    else Thumb(profile.banner, "", Modifier.fillMaxWidth().height(120.dp))
                    Box(Modifier.align(Alignment.BottomCenter).size(88.dp).clip(CircleShape).background(MaterialTheme.colorScheme.surfaceContainerHigh).border(4.dp, MaterialTheme.colorScheme.background, CircleShape),
                        contentAlignment = Alignment.Center) {
                        if (profile.avatar.isEmpty()) Icon(Icons.Filled.Person, null, Modifier.size(40.dp), tint = MaterialTheme.colorScheme.onSurfaceVariant)
                        else Thumb(profile.avatar, "", Modifier.fillMaxSize().clip(CircleShape))
                    }
                }
                Text(profile.display_name.ifBlank { tr(R.string.my_collection) }, Modifier.padding(top = CurodavSpacing.Sm), style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                if (!profile.description.isBlank()) Text(profile.description, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text(tr(R.string.boards), Modifier.fillMaxWidth().padding(start = CurodavSpacing.Lg, end = CurodavSpacing.Lg, top = CurodavSpacing.Lg), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
            }
        }
        if (entries.isEmpty()) item(span = { GridItemSpan(maxLineSpan) }) { CurodavEmpty(Icons.Filled.Dashboard, tr(R.string.boards_gather_pictures_by_hand_or_by_keyword), action = tr(R.string.new_board)) { making = true } }
        items(entries.size, key = { entries[it].uid }) { i ->
            val e = entries[i]
            Column(Modifier.padding(start = if (i % 2 == 0) CurodavSpacing.Md else 0.dp, end = if (i % 2 == 1) CurodavSpacing.Md else 0.dp).clickable { open(e.uid) }) {
                val cover = byUid[e.cover]
                if (e.pictures.isEmpty() && e.cover.isEmpty()) Box(Modifier.fillMaxWidth().aspectRatio(1.35f).clip(RoundedCornerShape(16.dp)).background(MaterialTheme.colorScheme.surfaceContainerHigh),
                    contentAlignment = Alignment.Center) { Text(tr(R.string.no_pictures_yet), style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                else {
                val first = cover ?: e.pictures.getOrNull(0)
                val rest = e.pictures.filter { it.uid != first?.uid }.take(2)
                Row(Modifier.fillMaxWidth().aspectRatio(1.35f).clip(RoundedCornerShape(16.dp)), horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                    // A chosen cover may be a crop that is no picture of its own.
                    Thumb(first?.uid ?: e.cover, first?.version.orEmpty(), Modifier.weight(2f).fillMaxHeight(), first?.color.orEmpty())
                    Column(Modifier.weight(1f).fillMaxHeight(), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        (0..1).forEach { n -> Thumb(rest.getOrNull(n)?.uid.orEmpty(), rest.getOrNull(n)?.version.orEmpty(), Modifier.weight(1f).fillMaxWidth(), rest.getOrNull(n)?.color.orEmpty()) }
                    }
                }
                }
                Text(e.name, Modifier.padding(top = 6.dp), style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(if (e.pictures.size == 1) tr(R.string.n_1_picture) else tr(R.string.pictures, e.pictures.size), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
    }
    }
    if (making) BoardSheet(null, state, model) { making = false }
}

/** The feed's search, which every main page's header opens. */
fun searchHint(state: ArtState) = if (state.nsfw) tr(R.string.search_nsfw) else tr(R.string.search)

@Composable
fun BoardSheet(board: Board?, state: ArtState, model: ArtViewModel, close: () -> Unit) {
    var name by remember { mutableStateOf(board?.name.orEmpty()) }
    var description by remember { mutableStateOf(board?.description.orEmpty()) }
    var dynamic by remember { mutableStateOf(board != null && !board.by_hand) }
    var all by remember { mutableStateOf(board?.match_mode == "all") }
    var query by remember { mutableStateOf(board?.query.orEmpty()) }
    var tabs by remember { mutableStateOf(board?.sub_tags.orEmpty()) }
    CurodavSheet(if (board == null) tr(R.string.new_board) else tr(R.string.edit_board), close) {
        OutlinedTextField(name, { name = it }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.name)) }, singleLine = true)
        OutlinedTextField(description, { description = it }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.description)) }, maxLines = 4)
        if (board == null) Choice(tr(R.string.filled), listOf(false to tr(R.string.by_hand), true to tr(R.string.by_a_saved_search)), dynamic) { dynamic = it }
        if (dynamic) {
            KeywordPicker(state.art, query, tr(R.string.pictures_with_these_keywords), create = false) { query = it }
            CurodavSwitchRow(tr(R.string.need_all_of_them), all, { all = it })
        }
        KeywordPicker(state.art, tabs, tr(R.string.tabs_on_the_board), create = false) { tabs = it }
        CurodavButton(tr(R.string.save), { model.saveBoard(board?.uid.orEmpty(), name.trim(), description.trim(), dynamic, all, query, tabs); close() }, Modifier.fillMaxWidth(),
            enabled = name.isNotBlank() && (!dynamic || query.isNotEmpty()))
    }
}

@Composable
fun BoardPage(uid: String, state: ArtState, model: ArtViewModel, back: () -> Unit, open: (List<String>, Int) -> Unit) {
    val board = state.art.boards.firstOrNull { it.uid == uid }
    var tab by rememberSaveable { mutableStateOf("") }
    var search by rememberSaveable(stateSaver = SearchSaver) { mutableStateOf(Search(sort = Sort.Random)) }
    var selected by remember { mutableStateOf(emptySet<String>()) }
    var editing by remember { mutableStateOf(false) }
    var deleting by remember { mutableStateOf(false) }
    val among = remember(state.art, board) {
        val byUid = state.art.items.associateBy { it.uid }
        if (uid == "auto:untagged") state.art.items.filter { it.tags.isEmpty() } else board?.items.orEmpty().mapNotNull { byUid[it] }
    }
    // A board filled by hand keeps its arrangement until another order is asked for.
    var arranged by rememberSaveable { mutableStateOf(true) }
    val found = remember(among, state.art, state.nsfw, search, tab, arranged) {
        val shown = Logic.find(state.art, state.nsfw, search, among.filter { p -> tab.isEmpty() || p.tags.any { it.equals(tab, true) } })
        if (board?.by_hand == true && arranged) { val place = among.withIndex().associate { it.value.uid to it.index }; shown.sortedBy { place[it.uid] } } else shown
    }
    Column(Modifier.fillMaxSize()) {
        if (selected.isNotEmpty()) Selection(selected, { selected = emptySet() }, state, model, board)
        else PageTitle(if (uid == "auto:untagged") tr(R.string.without_keywords) else board?.name ?: tr(R.string.board), back) {
            if (board != null && !board.automatic) Box {
                var menu by remember { mutableStateOf(false) }
                IconButton({ menu = true }) { Icon(Icons.Filled.MoreVert, tr(R.string.more)) }
                DropdownMenu(menu, { menu = false }) {
                    DropdownMenuItem({ Text(tr(R.string.edit_2)) }, { menu = false; editing = true })
                    DropdownMenuItem({ Text(tr(R.string.delete), color = MaterialTheme.colorScheme.error) }, { menu = false; deleting = true })
                }
            }
        }
        Wall(found, open, selected = selected, select = { selected = if (it in selected) selected - it else selected + it }, empty = { CurodavEmpty(Icons.Filled.Palette, tr(R.string.no_pictures_here)) }, header = {
            Column {
                if (!board?.description.isNullOrBlank()) Text(board?.description.orEmpty(), Modifier.padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Xs), color = MaterialTheme.colorScheme.onSurfaceVariant)
                if (board != null && board.sub_tags.isNotEmpty()) Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = CurodavSpacing.Md), horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                    FilterChip(tab.isEmpty(), { tab = "" }, { Text(tr(R.string.all)) }, shape = CircleShape)
                    board.sub_tags.forEach { t -> FilterChip(tab == t, { tab = if (tab == t) "" else t }, { Text(t) }, shape = CircleShape) }
                }
                if (board?.by_hand == true) Row(Modifier.padding(horizontal = CurodavSpacing.Md)) { FilterChip(arranged, { arranged = !arranged }, { Text(tr(R.string.my_order)) }, shape = CircleShape) }
                SearchBar(search, state.art, tr(R.string.search_this_board), { change -> search = change(search); arranged = false }, Modifier.padding(top = CurodavSpacing.Xs))
            }
        })
    }
    if (editing && board != null) BoardSheet(board, state, model) { editing = false }
    if (deleting && board != null) CurodavConfirmDialog(tr(R.string.delete_2, board.name), tr(R.string.the_pictures_stay_in_the_collection), tr(R.string.delete), danger = true,
        onConfirm = { deleting = false; model.deleteBoard(board.uid, back) }, onDismiss = { deleting = false })
}

/** Links to shops, profiles and portfolios, grouped, each with a preview picture. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun SaveSheet(state: ArtState, model: ArtViewModel) {
    var title by remember { mutableStateOf("") }
    var keywords by remember { mutableStateOf(emptyList<String>()) }
    var board by remember { mutableStateOf("") }
    val covers = LocalCovers.current
    CurodavSheet(if (state.incoming.size == 1) tr(R.string.save_picture) else tr(R.string.save_pictures, state.incoming.size), model::dismissIncoming) {
        if (covers != null) AsyncImage(state.incoming.first(), tr(R.string.the_picture_to_save), covers.loader, Modifier.fillMaxWidth().height(200.dp), contentScale = ContentScale.Fit)
        if (state.incoming.size == 1) OutlinedTextField(title, { title = it }, label = { Text(tr(R.string.title)) }, singleLine = true, modifier = Modifier.fillMaxWidth())
        KeywordPicker(state.art, keywords) { keywords = it }
        val byHand = state.art.boards.filter { it.by_hand }
        if (byHand.isNotEmpty()) Choice(tr(R.string.board), listOf("" to tr(R.string.none)) + byHand.map { it.uid to it.name }, board) { board = it }
        if (state.busy) LinearProgressIndicator(Modifier.fillMaxWidth())
        CurodavButton(tr(R.string.save), { model.save(title, keywords.joinToString(","), board) }, Modifier.fillMaxWidth(), enabled = !state.busy)
    }
}
