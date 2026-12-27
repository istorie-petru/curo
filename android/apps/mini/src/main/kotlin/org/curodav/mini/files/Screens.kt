package org.curodav.mini.files

import androidx.compose.material.icons.filled.Home
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import android.content.Intent
import android.graphics.BitmapFactory
import android.webkit.MimeTypeMap
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.background
import androidx.compose.ui.draw.clip
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material.icons.filled.DriveFileMove
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Explore
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.MoreHoriz
import androidx.compose.material.icons.filled.PushPin
import androidx.compose.material.icons.filled.Save
import androidx.compose.material.icons.outlined.Explore
import androidx.compose.material.icons.outlined.Folder
import androidx.compose.material.icons.outlined.MoreHoriz
import androidx.compose.material.icons.outlined.PushPin
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Checkbox
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.foundation.layout.Box
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.SnackbarResult
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import org.curodav.design.CurodavScreens
import org.curodav.design.CurodavStatusStrip
import org.curodav.design.CurodavAlertHost
import org.curodav.design.CurodavAlert
import org.curodav.design.AlertKind
import org.curodav.design.rememberCurodavAlerts
import org.curodav.design.CurodavBottomBarSlot
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.navigationBarsPadding
import org.curodav.design.CurodavLoading
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavConfirmDialog
import org.curodav.design.CurodavError
import org.curodav.design.CurodavListRow
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavTextDialog
import org.curodav.design.CurodavTopBar
import org.curodav.design.TonalIcon
import org.curodav.sdk.Conflict
import org.curodav.design.CurodavScanButton
import org.curodav.design.tr
import org.curodav.design.trn
import org.curodav.mini.R
import org.curodav.sdk.Connection
import org.curodav.sdk.pairingConnection
import org.curodav.sdk.FileItem

internal sealed interface Dialog {
    data object NewFolder : Dialog
    data class Rename(val item: FileItem) : Dialog
    data class Move(val items: List<FileItem>) : Dialog
}

/** Files; [openNote] hands a note's Markdown file to Notes. */
@Composable
fun FilesApp(state: FilesState, settings: AppSettings, model: FilesViewModel, bar: @Composable (root: Boolean, offline: Boolean, syncing: Boolean) -> Unit, openNote: (FileItem) -> Boolean = { false }) =
    androidx.compose.runtime.CompositionLocalProvider(LocalNoteOpener provides openNote) { FilesBody(state, settings, model, bar) }

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun FilesBody(state: FilesState, settings: AppSettings, model: FilesViewModel, bar: @Composable (root: Boolean, offline: Boolean, syncing: Boolean) -> Unit) {
    org.curodav.design.AskForNotifications()
    val alerts = rememberCurodavAlerts()
    var dialog by remember { mutableStateOf<Dialog?>(null) }
    var menu by remember { mutableStateOf<FileItem?>(null) }
    val context = LocalContext.current

    LaunchedEffect(state.external) {
        state.external?.let { f ->
            val uri = FileProvider.getUriForFile(context, context.packageName + ".files", f)
            val mime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(f.extension.lowercase()) ?: "*/*"
            runCatching { context.startActivity(Intent.createChooser(Intent(Intent.ACTION_VIEW).setDataAndType(uri, mime).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), null)) }
            model.externalHandled()
        }
    }
    LaunchedEffect(state.message) {
        val text = state.message ?: return@LaunchedEffect
        alerts.show(if (state.undoIds.isEmpty()) CurodavAlert(text) else CurodavAlert(text, AlertKind.Undo, tr(R.string.undo), model::undoDelete, model::clearUndo))
        model.clearMessage()
    }
    BackHandler(enabled = state.selected.isNotEmpty() || state.doc != null || state.screen != null || state.query.isNotBlank() || state.tab != Tab.Files || state.path != model.volumeOf(state.path).path) { model.back() }

    val onTabs = state.doc == null && state.screen == null
    Scaffold(
        bottomBar = { bar(onTabs, state.offline, false) },
        snackbarHost = { CurodavAlertHost(alerts) },
        contentWindowInsets = WindowInsets(0),
    ) { pad ->
    CurodavScreens(Triple(state.doc, state.screen, state.tab), { (doc, screen, _) -> if (doc != null) 2 else if (screen != null) 1 else 0 },
        { (doc, screen, tab) -> if (doc != null) "doc:${doc.item.path}" else screen ?: tab }, Modifier.padding(bottom = pad.calculateBottomPadding())) { (doc, screen, tab) ->
    if (doc != null) DocScreen(doc, onBack = { model.back() }, onSave = model::saveText)
    else if (screen != null) when (screen) {
        Screen.Recent -> RecentScreen(state, settings, model) { menu = it }
    }
    else Box {
        val chips: @Composable () -> Unit = {
            // One chip a volume, found on the server; a tap hops to that volume's top.
            val at = model.volumeOf(state.path)
            // Short chips (István 2026-12-27): α as home, the other volumes by their letter alone (the name is read aloud), Saved for the phone.
            state.volumes.forEach { v ->
                val home = v.path == org.curodav.mini.notes.data.Paths.ROOT
                androidx.compose.material3.FilterChip(tab == Tab.Files && v == at, { model.openFolder(v.path) }, { Text(v.letter, maxLines = 1) },
                    androidx.compose.ui.Modifier.semantics { contentDescription = if (home) "α" else v.label },
                    leadingIcon = if (home) { { Icon(Icons.Filled.Home, null, androidx.compose.ui.Modifier.size(18.dp)) } } else null,
                    shape = androidx.compose.foundation.shape.CircleShape)
            }
            org.curodav.design.CurodavChip(tr(R.string.saved), tab == Tab.Saved) { model.selectTab(Tab.Saved) }
        }
        when (tab) {
            Tab.Files -> FilesTab(state, settings, model, chips, onMenu = { menu = it }, onNewFolder = { dialog = Dialog.NewFolder }, onMoveSelected = { dialog = Dialog.Move(state.items.filter { it.path in state.selected }) },
                onRename = { model.clearSelection(); dialog = Dialog.Rename(it) })
            Tab.Saved -> SavedScreen(state, settings, model, chips) { menu = it }
        }
    }
    }
    }

    menu?.let { item ->
        ModalBottomSheet(onDismissRequest = { menu = null }) {
            ListItem(headlineContent = { Text(shownName(item), maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.titleMedium) },
                supportingContent = { Text(listOf(if (item.isFolder) tr(R.string.folder) else sizeText(item.size), placeName(item.path.substringBeforeLast('/', ""))).joinToString(" · ")) },
                leadingContent = { FileThumb(item, model) })
            if (!item.isFolder) ListItem(headlineContent = { Text(if (item.path in state.pinned || state.saved.any { it.path == item.path }) tr(R.string.remove_from_this_device) else tr(R.string.save_on_this_device)) },
                leadingContent = { Icon(Icons.Filled.PushPin, null) }, modifier = Modifier.clickable { menu = null; model.togglePin(item) })
            if (item.can_change) {
                ListItem(headlineContent = { Text(tr(R.string.rename)) }, leadingContent = { Icon(Icons.Filled.Edit, null) }, modifier = Modifier.clickable { menu = null; dialog = Dialog.Rename(item) })
                ListItem(headlineContent = { Text(tr(R.string.move)) }, leadingContent = { Icon(Icons.Filled.DriveFileMove, null) }, modifier = Modifier.clickable { menu = null; dialog = Dialog.Move(listOf(item)) })
                ListItem(headlineContent = { Text(tr(R.string.delete)) }, leadingContent = { Icon(Icons.Filled.DeleteOutline, null, tint = MaterialTheme.colorScheme.error) }, modifier = Modifier.clickable { menu = null; model.delete(listOf(item.path)) })
            }
            androidx.compose.foundation.layout.Spacer(Modifier.padding(bottom = CurodavSpacing.Xl))
        }
    }
    when (val d = dialog) {
        Dialog.NewFolder -> CurodavTextDialog(tr(R.string.new_folder_2), tr(R.string.name), confirm = tr(R.string.create), onConfirm = { model.newFolder(it); dialog = null }, onDismiss = { dialog = null })
        is Dialog.Rename -> CurodavTextDialog(tr(R.string.rename), tr(R.string.name), d.item.name, onConfirm = { model.rename(d.item, it); dialog = null }, onDismiss = { dialog = null })
        is Dialog.Move -> FolderPicker(model, tr(R.string.move_to_2, if (d.items.size == 1) d.items[0].name else tr(R.string.items, d.items.size)), exclude = d.items.map { it.path }.toSet(),
            onPick = { dest -> if (d.items.size == 1) model.move(d.items[0], dest) else model.moveSelected(dest); dialog = null }, onDismiss = { dialog = null })
        null -> {}
    }
    state.conflict?.let { ConflictDialog(it, model) }
    // Files added from inside a folder go to that folder unless another is chosen.
    if (state.shared.isNotEmpty()) FolderPicker(model, trn(R.plurals.save_n_files_to, state.shared.size), exclude = emptySet(), confirm = tr(R.string.save_here),
        start = state.path.ifEmpty { org.curodav.mini.notes.data.Paths.ROOT }, onPick = { model.uploadShared(it) }, onDismiss = model::cancelShare)
}

/** Keep both / Replace / Skip for the first clashing name, with Apply to all. */
@Composable
private fun ConflictDialog(c: ConflictState, model: FilesViewModel) {
    val name = c.taken.firstOrNull { it !in c.chosen } ?: return
    var all by remember(name) { mutableStateOf(false) }
    AlertDialog(
        onDismissRequest = model::cancelConflict,
        title = { Text(tr(R.string.already_exists, name)) },
        text = {
            Column {
                Text(tr(R.string.choose_what_to_do_with_the_file_you_are))
                if (c.taken.size - c.chosen.size > 1) Row(Modifier.clickable { all = !all }.padding(top = CurodavSpacing.Md), verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(all, { all = it }); Text(tr(R.string.apply_to_all_clashes, c.taken.size - c.chosen.size))
                }
            }
        },
        confirmButton = {
            Row {
                TextButton(onClick = { model.resolveConflict(Conflict.Skip, all) }) { Text(tr(R.string.skip)) }
                TextButton(onClick = { model.resolveConflict(Conflict.Replace, all) }) { Text(tr(R.string.replace)) }
                TextButton(onClick = { model.resolveConflict(Conflict.KeepBoth, all) }) { Text(tr(R.string.keep_both)) }
            }
        },
    )
}

/** A folder chooser used for Move and for saving shared files. */
@Composable
internal fun FolderPicker(model: FilesViewModel, title: String, exclude: Set<String>, confirm: String = tr(R.string.move_here),
    start: String = org.curodav.mini.notes.data.Paths.ROOT, onPick: (String) -> Unit, onDismiss: () -> Unit) {
    // Curo has no Home: the place of one's own files is α (Collections/Notes on the server), where folders can be made.
    var path by remember { mutableStateOf(start) }
    var folders by remember { mutableStateOf<List<FileItem>>(emptyList()) }
    LaunchedEffect(path) { folders = runCatching { model.folders(path) }.getOrDefault(emptyList()) }
    AlertDialog(
        onDismissRequest = onDismiss, title = { Text(title) },
        text = {
            Column {
                Text(placeName(path), style = MaterialTheme.typography.bodySmall)
                if (path.contains('/')) CurodavListRow("..", Icons.Filled.Folder, onClick = { path = path.substringBeforeLast('/') })
                LazyColumn(Modifier.weight(1f, fill = false)) { items(folders.filter { it.path !in exclude }, key = { it.path }) { f -> CurodavListRow(f.name, Icons.Filled.Folder, onClick = { path = f.path }) } }
            }
        },
        confirmButton = { TextButton(onClick = { onPick(path) }) { Text(confirm) } },
        dismissButton = { TextButton(onClick = onDismiss) { Text(tr(R.string.cancel)) } },
    )
}

@Composable
internal fun DocScreen(doc: Doc, onBack: () -> Unit, onSave: (FileItem, String) -> Unit) {
    var text by remember(doc) { mutableStateOf((doc as? Doc.Text)?.text ?: "") }
    Scaffold(topBar = {
        CurodavTopBar(doc.item.name, onBack = onBack, actions = {
            if (doc is Doc.Text && doc.editable) IconButton(onClick = { onSave(doc.item, text) }, enabled = text != doc.text) { Icon(Icons.Filled.Save, tr(R.string.save)) }
        })
    }) { pad ->
        when (doc) {
            is Doc.Text -> OutlinedTextField(text, { text = it }, readOnly = !doc.editable, modifier = Modifier.padding(pad).fillMaxSize().padding(CurodavSpacing.Sm))
            is Doc.Image -> {
                // Decoded off the main thread at screen size, so opening a large photo does not freeze the screen.
                val decoded by androidx.compose.runtime.produceState<Pair<Boolean, androidx.compose.ui.graphics.ImageBitmap?>>(false to null, doc) {
                    value = true to kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.Default) { decodeSmall(doc.bytes, 1080)?.asImageBitmap() }
                }
                val (done, shown) = decoded
                if (!done) CurodavLoading(Modifier.padding(pad).fillMaxSize())
                else if (shown == null) CurodavError(tr(R.string.this_picture_cannot_be_shown), modifier = Modifier.padding(pad).fillMaxSize())
                else Image(shown, doc.item.name, Modifier.padding(pad).fillMaxSize(), contentScale = ContentScale.Fit)
            }
        }
    }
}
