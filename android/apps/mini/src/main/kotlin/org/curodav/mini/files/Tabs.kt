package org.curodav.mini.files

import androidx.compose.material.icons.filled.FolderOpen
import androidx.compose.material.icons.filled.History
import org.curodav.design.CurodavPage
import org.curodav.design.CurodavSearchBar
import android.webkit.MimeTypeMap
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items as gridItems
import androidx.compose.foundation.lazy.grid.itemsIndexed as gridItemsIndexed
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Description
import androidx.compose.material.icons.filled.EditCalendar
import androidx.compose.material.icons.filled.EditNote
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Event
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.CloudOff
import androidx.compose.material.icons.filled.CreateNewFolder
import androidx.compose.material.icons.filled.DeleteForever
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material.icons.filled.DriveFileMove
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Logout
import androidx.compose.material.icons.filled.PushPin
import androidx.compose.material.icons.filled.Restore
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.SelectAll
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Upload
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import org.curodav.design.CurodavBreadcrumbs
import org.curodav.design.CurodavConfirmDialog
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavTabTopBar
import org.curodav.design.CurodavListRow
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavTopBar
import org.curodav.design.TonalIcon
import org.curodav.design.kindColors
import org.curodav.design.tr
import org.curodav.design.trn
import org.curodav.mini.ItemTile
import org.curodav.mini.R
import org.curodav.sdk.FileItem
import org.curodav.sdk.TrashItem

private fun List<FileItem>.sorted(s: AppSettings): List<FileItem> {
    val key: Comparator<FileItem> = when (s.sortBy) {
        SortBy.Name -> compareBy { it.name.lowercase() }
        SortBy.Modified -> compareBy { it.modified }
        SortBy.Size -> compareBy { it.size }
    }
    return sortedWith(compareBy<FileItem> { !it.isFolder }.then(if (s.descending) key.reversed() else key))
}

private fun dayLabel(modified: String): String {
    val day = modified.take(10)
    val today = java.time.LocalDate.now()
    return when (day) { today.toString() -> tr(R.string.today); today.minusDays(1).toString() -> tr(R.string.yesterday); else -> day }
}

private fun openItem(model: FilesViewModel, item: FileItem, note: (FileItem) -> Boolean) { if (item.isFolder) model.openFolder(item.path) else if (!(isNote(item) && note(item))) model.openFile(item) }

// ---------------------------------------------------------------- Explore

@OptIn(ExperimentalMaterial3Api::class, ExperimentalFoundationApi::class)
@Composable
internal fun ExploreScreen(state: FilesState, settings: AppSettings, model: FilesViewModel, chips: @Composable () -> Unit, onMenu: (FileItem) -> Unit) {
    val note = LocalNoteOpener.current
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.GetMultipleContents()) { uris -> if (uris.isNotEmpty()) model.share(uris) }
    // A typed name is looked for on the whole server once the typing stops.
    LaunchedEffect(state.query) {
        if (state.query.trim().length >= 2) { kotlinx.coroutines.delay(400); model.searchServer(state.query) }
    }
    val found = state.results.takeIf { state.query.isNotBlank() }
    val everything = LocalEverything.current
    // Tasks, events and contacts come from the phone's copy at once; files come from the server's search.
    val here = remember(state.query) { everything.find(state.query) }
    val notebook = LocalNotebook.current
    Scaffold(topBar = {
        org.curodav.design.CurodavHeader(state.query, model::search, tr(R.string.search_everything), onSubmit = { model.searchServer(state.query) }, actions = {
            // Two actions: a note in one tap, and files from the phone.
            if (notebook != null) IconButton(notebook.write) { Icon(Icons.Filled.EditNote, tr(R.string.new_note_2)) }
            IconButton({ picker.launch("*/*") }) { Icon(Icons.Filled.Add, tr(R.string.add_files)) }
        }, chips = chips)
    }, contentWindowInsets = WindowInsets(0)) { pad ->
        CurodavPage(state.topPage, model::refresh, tr(R.string.your_files), Modifier.padding(pad).fillMaxSize()) {
            // Lists on cards, the same as Settings and the account card's pages: a row each, no wall of tiles.
            LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = CurodavSpacing.Xl)) {
                if (found != null || state.query.isNotBlank()) {
                    if (here.isNotEmpty()) item(key = "here") {
                        org.curodav.design.CurodavGroup(tr(R.string.tasks_events_and_contacts)) {
                            here.forEach { hit ->
                                ListItem(headlineContent = { Text(hit.title) }, supportingContent = hit.line.takeIf { it.isNotBlank() }?.let { { Text(it) } },
                                    leadingContent = { Icon(when (hit.kind) { org.curodav.mini.Hit.Kind.Task -> Icons.Filled.CheckCircle; org.curodav.mini.Hit.Kind.Event -> Icons.Filled.Event; org.curodav.mini.Hit.Kind.Contact -> Icons.Filled.Person },
                                        when (hit.kind) { org.curodav.mini.Hit.Kind.Task -> tr(R.string.task); org.curodav.mini.Hit.Kind.Event -> tr(R.string.event); org.curodav.mini.Hit.Kind.Contact -> tr(R.string.contact) }) },
                                    modifier = Modifier.clickable { everything.open(hit) })
                            }
                        }
                    }
                    if (found.isNullOrEmpty()) { if (here.isEmpty() || found == null) item { CurodavEmpty(if (found == null) tr(R.string.searching) else tr(R.string.nothing_matches), Modifier.fillMaxWidth()) } }
                    else items(found, key = { "f" + it.path }) { f -> FileRow(f, state.marks(f), model, settings, onMenu, showFolder = true) { openItem(model, it, note) } }
                    return@LazyColumn
                }
                if (notebook != null) item(key = "places") {
                    org.curodav.design.CurodavGroup(tr(R.string.places)) {
                        val (nc, nt) = kindColors(org.curodav.design.Kind.Document)
                        org.curodav.design.CurodavRow(null, tr(R.string.notebook), tr(R.string.notebook_line), leading = { ItemTile(Icons.Filled.Description, nc, nt, size = 36.dp) }, onClick = notebook.open)
                        val (jc, jt) = kindColors(org.curodav.design.Kind.Picture)
                        org.curodav.design.CurodavRow(null, tr(R.string.journal), tr(R.string.journal_line), leading = { ItemTile(Icons.Filled.EditCalendar, jc, jt, size = 36.dp) }, onClick = notebook.journal)
                    }
                }
                if (state.collections.isNotEmpty()) item(key = "collections") {
                    org.curodav.design.CurodavGroup("Collections") { state.collections.forEach { f -> AreaRow(f, model) } }
                }
                if (state.spaces.isNotEmpty()) item(key = "folders") {
                    org.curodav.design.CurodavGroup(tr(R.string.your_folders)) { state.spaces.forEach { f -> AreaRow(f, model) } }
                }
                item(key = "recent") {
                    org.curodav.design.CurodavGroup(tr(R.string.recent)) {
                        if (state.recent.isEmpty()) Text(if (state.offline) tr(R.string.recent_files_show_when_the_server_is_reached) else tr(R.string.nothing_has_changed_lately),
                            Modifier.padding(CurodavSpacing.Lg), color = MaterialTheme.colorScheme.onSurfaceVariant)
                        state.recent.take(5).forEach { f -> FileRow(f, state.marks(f), model, settings, onMenu, showFolder = true) { openItem(model, it, note) } }
                        if (state.recent.size > 5) TextButton(onClick = { model.showScreen(Screen.Recent) }, Modifier.padding(start = CurodavSpacing.Sm)) { Text(tr(R.string.see_all)) }
                    }
                }
            }
        }
    }
}

/** A collection, a folder of Home or a device's folder, as one row of a card. */
@Composable
private fun AreaRow(f: FileItem, model: FilesViewModel) {
    val (container, tint) = kindColors(areaKind(f.name))
    val where = when {
        f.path == org.curodav.mini.notes.data.Paths.ROOT -> tr(R.string.your_own_files)
        f.path.startsWith("Collections/") -> tr(R.string.collection)
        f.path.startsWith("Volumes/") -> tr(R.string.from_a_device)
        f.path == "Templates" -> tr(R.string.starters)
        f.path == "Home" -> tr(R.string.your_own_files)
        else -> tr(R.string.home)
    }
    org.curodav.design.CurodavRow(null, f.name, where, leading = { ItemTile(areaIcon(f.name), container, tint, size = 36.dp) }) { model.openFolder(f.path) }
}

// ---------------------------------------------------------------- Files

@OptIn(ExperimentalMaterial3Api::class, ExperimentalFoundationApi::class)
@Composable
internal fun FilesTab(state: FilesState, settings: AppSettings, model: FilesViewModel, chips: @Composable () -> Unit, onMenu: (FileItem) -> Unit, onNewFolder: () -> Unit, onMoveSelected: () -> Unit) {
    val note = LocalNoteOpener.current
    var addSheet by remember { mutableStateOf(false) }
    val context = LocalContext.current
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.GetMultipleContents()) { uris ->
        if (uris.isNotEmpty()) model.share(uris)
    }
    val scroll = TopAppBarDefaults.exitUntilCollapsedScrollBehavior()
    val parts = state.path.split('/').filter { it.isNotEmpty() }.drop(1)
    val alpha = org.curodav.mini.notes.data.Paths.ROOT
    val inAlpha = state.path == alpha || state.path.startsWith("$alpha/")
    val top = if (inAlpha) alpha else state.path.substringBefore('/')  // α, Templates, Collections, or Volumes for a folder shared by a device
    val first = if (state.path.isEmpty()) tr(R.string.files) to "" else (if (inAlpha) "α" else top) to top
    val inner = if (inAlpha) state.path.removePrefix(alpha).split('/').filter { it.isNotEmpty() } else parts
    val crumbs = listOf(first) + inner.indices.map { i -> inner[i] to ("$top/" + inner.take(i + 1).joinToString("/")) }
    val shown = (state.results ?: state.items).filter { state.query.isBlank() || it.name.contains(state.query, ignoreCase = true) }.sorted(settings)
    val files = shown.filter { !it.isFolder }
    val pictures = files.isNotEmpty() && files.count(::isImage) * 2 >= files.size
    val grid = state.results == null && when (settings.view) { ViewMode.Grid -> true; ViewMode.List -> false; ViewMode.Auto -> pictures }
    val selecting = state.selected.isNotEmpty()

    Scaffold(
        topBar = {
            Column {
                if (selecting) TopAppBar(
                    title = { Text(tr(R.string.selected, state.selected.size)) },
                    navigationIcon = { IconButton(onClick = model::clearSelection) { Icon(Icons.Filled.Close, tr(R.string.clear_selection)) } },
                    actions = {
                        IconButton(onClick = model::selectAll) { Icon(Icons.Filled.SelectAll, tr(R.string.select_all)) }
                        IconButton(onClick = model::pinSelected) { Icon(Icons.Filled.PushPin, tr(R.string.save_on_this_device)) }
                        IconButton(onClick = onMoveSelected) { Icon(Icons.Filled.DriveFileMove, tr(R.string.move)) }
                        IconButton(onClick = { model.delete(state.selected) }) { Icon(Icons.Filled.DeleteOutline, tr(R.string.delete)) }
                    })
                else CurodavTopBar((if (inAlpha) inner.lastOrNull() ?: "α" else parts.lastOrNull()) ?: state.path.ifEmpty { tr(R.string.all_files) }, onBack = if (state.path.isEmpty() && !state.searching) null else ({ model.back() }), actions = {
                    IconButton(onClick = { if (state.searching) model.stopSearch() else model.startSearch() }) { Icon(if (state.searching) Icons.Filled.Close else Icons.Filled.Search, tr(R.string.search)) }
                })
                if (state.searching) CurodavSearchBar(state.query, model::search, tr(R.string.find_by_name_search_key_for_the_whole_server), Modifier.padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Sm),
                    onSearch = { if (state.query.trim().length >= 2) model.searchServer(state.query) })
                else if (!selecting) { if (state.path.isEmpty()) org.curodav.design.CurodavChipRow { chips() } else CurodavBreadcrumbs(crumbs) { model.open(it) } }
            }
        },
        floatingActionButton = { if (state.canAdd && !selecting && !state.searching) ExtendedFloatingActionButton(onClick = { addSheet = true }, icon = { Icon(Icons.Filled.Add, null) }, text = { Text(tr(R.string.new_text)) }) },
        contentWindowInsets = WindowInsets(0),
    ) { pad ->
        CurodavPage(state.folderPage, model::refresh, tr(R.string.this_folder), Modifier.padding(pad).fillMaxSize()) {
            when {
                shown.isEmpty() -> LazyColumn(Modifier.fillMaxSize()) { item { if (state.query.isBlank()) CurodavEmpty(Icons.Filled.FolderOpen, tr(R.string.this_folder_is_empty)) else CurodavEmpty(tr(R.string.nothing_matches), Modifier.fillMaxWidth()) } }
                grid -> LazyVerticalGrid(GridCells.Adaptive(112.dp), contentPadding = PaddingValues(CurodavSpacing.Lg),
                    horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Lg)) {
                    gridItems(shown, key = { it.path }) { item ->
                        val picked = item.path in state.selected
                        Column(Modifier.combinedClickable(onClick = { if (selecting) model.toggleSelect(item.path) else openItem(model, item, note) }, onLongClick = { model.toggleSelect(item.path) })) {
                            Box(Modifier.fillMaxWidth().aspectRatio(1f).clip(RoundedCornerShape(20.dp)), contentAlignment = Alignment.Center) {
                                val bmp by produceState(model.cachedThumbnail(item), item.path) { value = model.thumbnail(item, 384) ?: value }
                                val b = bmp
                                if (b != null) Image(b, item.name, Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
                                else { val (c, t) = kindColors(kindOf(item)); Box(Modifier.fillMaxSize().background(c), contentAlignment = Alignment.Center) { Icon(iconFor(item), null, Modifier.size(40.dp), tint = t) } }
                                if (picked) Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.primary.copy(alpha = 0.55f)), contentAlignment = Alignment.Center) { Icon(Icons.Filled.Check, tr(R.string.selected, item.name), tint = MaterialTheme.colorScheme.onPrimary) }
                            }
                            Text(shownName(item), Modifier.padding(top = 6.dp), maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.labelMedium)
                        }
                    }
                }
                else -> LazyColumn { items(shown, key = { it.path }) { item -> Box(Modifier.animateItem()) { FileRow(item, state.marks(item), model, settings, onMenu, showFolder = state.results != null) { openItem(model, it, note) } } } }
            }
        }
    }
    if (addSheet) ModalBottomSheet(onDismissRequest = { addSheet = false }) {
        ListItem(headlineContent = { Text(tr(R.string.upload_files)) }, leadingContent = { Icon(Icons.Filled.Upload, null) }, modifier = Modifier.clickable { addSheet = false; picker.launch("*/*") })
        if (state.canFolder) ListItem(headlineContent = { Text(tr(R.string.new_folder_2)) }, leadingContent = { Icon(Icons.Filled.CreateNewFolder, null) }, modifier = Modifier.clickable { addSheet = false; onNewFolder() })
        androidx.compose.foundation.layout.Spacer(Modifier.padding(bottom = CurodavSpacing.Xl))
    }
}

// ---------------------------------------------------------------- Saved

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun SavedScreen(state: FilesState, settings: AppSettings, model: FilesViewModel, chips: @Composable () -> Unit, onMenu: (FileItem) -> Unit) {
    val note = LocalNoteOpener.current
    val scroll = TopAppBarDefaults.exitUntilCollapsedScrollBehavior()
    var confirm by remember { mutableStateOf(false) }
    Scaffold(topBar = {
        org.curodav.design.CurodavHeader(tr(R.string.search_all_files), { model.selectTab(Tab.Explore) }, chips = chips)
    }, contentWindowInsets = WindowInsets(0)) { pad ->
        Column(Modifier.padding(pad).fillMaxSize()) {
            if (state.saved.isEmpty()) CurodavEmpty(Icons.Filled.PushPin, tr(R.string.files_you_pin_open_without_the_server))
            else LazyColumn {
                item {
                    Row(Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg), verticalAlignment = Alignment.CenterVertically) {
                        Text(trn(R.plurals.n_files, state.saved.size) + " · " + sizeText(state.cacheBytes), Modifier.weight(1f), color = MaterialTheme.colorScheme.onSurfaceVariant)
                        TextButton(onClick = { confirm = true }) { Text(tr(R.string.remove_all)) }
                    }
                }
                items(state.saved, key = { it.path }) { f -> Box(Modifier.animateItem()) { FileRow(f, state.marks(f), model, settings, onMenu, showFolder = true) { openItem(model, it, note) } } }
            }
        }
    }
    if (confirm) CurodavConfirmDialog(tr(R.string.remove_all_saved_files), tr(R.string.they_are_deleted_from_this_phone_the_server), tr(R.string.remove), danger = true,
        onConfirm = { confirm = false; model.removeAllSaved() }, onDismiss = { confirm = false })
}

// ---------------------------------------------------------------- Recent, More, Trash, About

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun RecentScreen(state: FilesState, settings: AppSettings, model: FilesViewModel, onMenu: (FileItem) -> Unit) {
    val note = LocalNoteOpener.current
    Scaffold(topBar = { CurodavTopBar(tr(R.string.recent), onBack = { model.showScreen(null) }) }) { pad ->
        Box(Modifier.padding(pad).fillMaxSize()) {
            if (state.recent.isEmpty()) CurodavEmpty(Icons.Filled.History, tr(R.string.nothing_has_changed_lately))
            else LazyColumn {
                state.recent.groupBy { dayLabel(it.modified) }.forEach { (day, list) ->
                    item(key = "h$day") { CurodavSectionHeader(day) }
                    items(list, key = { "$day${it.path}" }) { f -> FileRow(f, state.marks(f), model, settings, onMenu, showFolder = true) { openItem(model, it, note) } }
                }
            }
        }
    }
}

@Composable
fun TrashScreen(state: FilesState, model: FilesViewModel, back: () -> Unit) {
    var purge by remember { mutableStateOf<TrashItem?>(null) }
    Scaffold(topBar = { CurodavTopBar(tr(R.string.trash), onBack = back) }) { pad ->
        Box(Modifier.padding(pad).fillMaxSize()) {
            if (state.trash.isEmpty()) CurodavEmpty(Icons.Filled.DeleteOutline, tr(R.string.the_trash_is_empty))
            else LazyColumn {
                items(state.trash, key = { it.id }) { t ->
                    val from = placeName(t.origin.substringBeforeLast('/', ""))
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.weight(1f)) {
                            CurodavListRow(t.name, if (t.isFolder) Icons.Filled.Folder else androidx.compose.material.icons.Icons.Filled.Info,
                                subtitle = listOf(from, sizeText(t.size), t.deleted.take(10)).filter { it.isNotEmpty() }.joinToString(" · "), leading = { TonalIcon(if (t.isFolder) Icons.Filled.Folder else Icons.Filled.DeleteOutline, size = 56.dp, shape = RoundedCornerShape(16.dp)) })
                        }
                        IconButton(onClick = { model.restoreFromTrash(t) }) { Icon(Icons.Filled.Restore, tr(R.string.restore, t.name)) }
                        IconButton(onClick = { purge = t }) { Icon(Icons.Filled.DeleteForever, tr(R.string.delete_for_good, t.name), tint = MaterialTheme.colorScheme.error) }
                    }
                }
            }
        }
    }
    purge?.let { t -> CurodavConfirmDialog(tr(R.string.delete_for_good_2, t.name), tr(R.string.it_cannot_be_restored_afterwards), tr(R.string.delete), danger = true, onConfirm = { purge = null; model.purgeFromTrash(t) }, onDismiss = { purge = null }) }
}
