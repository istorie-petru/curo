package org.curodav.mini.notes

import androidx.compose.material.icons.automirrored.filled.MenuBook
import org.curodav.design.CurodavPage
import org.curodav.design.CurodavSearchBar
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.material3.FilledIconButton
import androidx.compose.material.icons.filled.Search
import androidx.compose.ui.unit.dp
import org.curodav.mini.ItemTile
import org.curodav.mini.notes.data.Paths
import org.curodav.design.Kind
import org.curodav.design.kindColors
import androidx.compose.foundation.layout.Spacer
import androidx.compose.material.icons.filled.EditNote
import androidx.compose.material.icons.filled.FolderOpen
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.CalendarMonth
import androidx.compose.material.icons.filled.ChevronLeft
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.Description
import androidx.compose.material.icons.filled.FilterList
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.FolderOff
import androidx.compose.material.icons.filled.Label
import androidx.compose.material.icons.filled.MenuBook
import androidx.compose.material.icons.filled.PhoneAndroid
import androidx.compose.material.icons.filled.PushPin
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Sell
import androidx.compose.material3.ElevatedCard
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedCard
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.text.style.TextOverflow
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import org.curodav.design.CurodavMoreOptions
import org.curodav.design.CurodavBreadcrumbs
import org.curodav.design.CurodavChoices
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavListRow
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSheet
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavTabTopBar
import org.curodav.design.CurodavTopBar
import org.curodav.design.TagColors
import org.curodav.design.TonalIcon
import org.curodav.design.tr
import org.curodav.design.trn
import org.curodav.mini.R
import org.curodav.mini.notes.data.Blocks
import org.curodav.mini.notes.data.Note
import org.curodav.mini.notes.data.Search
import org.curodav.mini.notes.data.Snapshot
import org.curodav.mini.notes.data.Weeks
import org.curodav.sdk.Entry
import org.curodav.sdk.NotebookLibrary
import org.curodav.sdk.Source

/** Notes outside the journal and templates: what Explore and the Library list. The journal shows only in its own tab. */
fun Snapshot.ordinary() = notes.values.filter { !it.meta.template && it.meta.journal_week.isEmpty() }

private val shortDate get() = DateTimeFormatter.ofPattern("d MMM", org.curodav.design.CurodavWords.locale)
fun date(iso: String): String = runCatching { java.time.OffsetDateTime.parse(iso).toInstant() }.recoverCatching { Instant.parse(iso) }
    .map { it.atZone(ZoneId.systemDefault()).toLocalDate().let { d -> if (d.year == LocalDate.now().year) d.format(shortDate) else d.toString() } }.getOrDefault("")

@Composable
private fun TagDots(snapshot: Snapshot, tags: List<String>) {
    tags.take(3).forEach { t -> Box(Modifier.size(CurodavSpacing.Sm).clip(CircleShape).background(TagColors.of(snapshot.index.tag_colors[t]))) }
}

@Composable
fun NoteRow(note: Note, snapshot: Snapshot, model: NotesViewModel, found: String? = null, onClick: () -> Unit = { model.show(Screen.Editor(note.uid)) }) {
    // Worked out once per note change, not on every redraw of the list.
    val snippet = found ?: remember(note.blocks, note.meta.title) { Blocks.firstLine(note.blocks, title = note.meta.title) }
    val changed = remember(note.meta.updated_at) { date(note.meta.updated_at) }
    val unsent = note.fresh || note.dirty.isNotEmpty()
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Sm),
        horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md), verticalAlignment = Alignment.CenterVertically) {
        val (container, tint) = kindColors(Kind.Document)
        ItemTile(if (note.meta.pinned) Icons.Filled.PushPin else Icons.Filled.EditNote, container, tint, size = 40.dp)
        Column(Modifier.weight(1f)) {
            Text(note.meta.title.ifBlank { tr(R.string.untitled) }, maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (snippet.isNotBlank()) Text(snippet, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Row(horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Xs), verticalAlignment = Alignment.CenterVertically) {
                Text(changed, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                TagDots(snapshot, note.meta.tags)
                if (note.meta.note_type.isNotEmpty()) Text(note.meta.note_type, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        if (unsent) Surface(color = MaterialTheme.colorScheme.secondaryContainer, shape = MaterialTheme.shapes.small) { Icon(Icons.Filled.PhoneAndroid, tr(R.string.only_on_this_phone_so_far), Modifier.padding(CurodavSpacing.Xs).size(CurodavSpacing.Lg)) }
    }
}

/**
 * The searchable words of every note, worked out once per change, off the main thread and only once a search is
 * typed, so opening a tab never waits for every note's text to be read.
 */
@Composable
private fun searchIndex(notes: Collection<Note>, wanted: Boolean): List<Pair<Note, String>> {
    val index by androidx.compose.runtime.produceState(emptyList<Pair<Note, String>>(), notes, wanted) {
        if (wanted) value = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.Default) {
            notes.map { it to Search.fold(listOf(it.meta.title, it.meta.tags.joinToString(" "), it.meta.space, it.meta.note_type, Blocks.text(it.blocks)).joinToString("\n")) }
        }
    }
    return index
}

private fun snippet(note: Note, words: List<String>): String {
    val lines = Blocks.text(note.blocks).lineSequence()
    return lines.firstOrNull { line -> val f = Search.fold(line); words.any { it in f } }?.trim()?.take(120) ?: Blocks.firstLine(note.blocks)
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun ExploreTab(state: UiState, snapshot: Snapshot, model: NotesViewModel, chips: @Composable () -> Unit) {
    var query by rememberSaveable { mutableStateOf("") }
    val scroll = TopAppBarDefaults.exitUntilCollapsedScrollBehavior()
    val notes = remember(snapshot.notes) { snapshot.ordinary().sortedByDescending { it.meta.updated_at } }
    val words = Search.words(query)
    val index = searchIndex(notes, words.isNotEmpty())
    Scaffold(
        topBar = {
            org.curodav.design.CurodavHeader(query, { query = it }, tr(R.string.search_notes), actions = {
                IconButton({ model.creating(tag = model.settings.flow.value.defaultTag) }) { Icon(Icons.Filled.Add, tr(R.string.new_note_2)) }
            }, chips = chips)
        }) { pad ->
        CurodavPage(org.curodav.design.CurodavPageData(state.read || snapshot.notes.isNotEmpty(), state.syncing, state.offline, state.problem), model::refresh, tr(R.string.your_notes), Modifier.padding(pad).fillMaxSize()) {
        LazyColumn(Modifier.fillMaxSize()) {
            // The first sync of many notes says how far it got; the line itself is the app's status strip.
            if (state.syncing) state.progress?.takeIf { it.second > 20 }?.let { item { Text(tr(R.string.of_notes, it.first, it.second), Modifier.padding(horizontal = CurodavSpacing.Lg), style = MaterialTheme.typography.bodySmall) } }
            if (words.isNotEmpty()) {
                val found = index.filter { Search.matches(it.second, words) }
                if (found.isEmpty()) item { CurodavEmpty(tr(R.string.nothing_matches), Modifier.fillMaxWidth()) }
                items(found.map { it.first }, key = { it.uid }) { NoteRow(it, snapshot, model, snippet(it, words)) }
                return@LazyColumn
            }
            // The week's nudge is one quiet line, and only until that week's note is begun.
            val week = Weeks.key(LocalDate.now())
            val written = snapshot.notes.values.any { it.meta.journal_week == week && !Blocks.isEmpty(it.blocks) }
            if (Weeks.ending(LocalDate.now()) && !written) item {
                Surface(onClick = { model.openWeek() }, modifier = Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Xs),
                    shape = MaterialTheme.shapes.large, color = MaterialTheme.colorScheme.surfaceContainerHigh) {
                    Row(Modifier.padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Md), horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md), verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Filled.CalendarMonth, null, Modifier.size(20.dp), tint = MaterialTheme.colorScheme.primary)
                        Text(tr(R.string.write_about_week, Weeks.number(week)), Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
                        Text(tr(R.string.open), style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.primary)
                    }
                }
            }
            val pinned = notes.filter { it.meta.pinned }
            if (pinned.isNotEmpty()) {
                item { CurodavSectionHeader(tr(R.string.pinned)) }
                item {
                    androidx.compose.foundation.lazy.LazyRow(contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = CurodavSpacing.Lg),
                        horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                        items(pinned, key = { "p" + it.uid }) { note ->
                            Surface(onClick = { model.show(Screen.Editor(note.uid)) }, modifier = Modifier.width(160.dp), shape = MaterialTheme.shapes.large,
                                color = MaterialTheme.colorScheme.surfaceContainerLow) {
                                Column(Modifier.padding(CurodavSpacing.Md), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                    Text(note.meta.title.ifBlank { tr(R.string.untitled) }, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                    Text(remember(note.blocks, note.meta.title) { Blocks.firstLine(note.blocks, 80, note.meta.title) }, style = MaterialTheme.typography.bodySmall,
                                        color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 2, overflow = TextOverflow.Ellipsis)
                                }
                            }
                        }
                    }
                }
            }
            item { CurodavSectionHeader(tr(R.string.recent)) }
            if (notes.isEmpty()) item { CurodavEmpty(Icons.Filled.Description, tr(R.string.your_notes_show_here), action = tr(R.string.new_note_2)) { model.creating(tag = model.settings.flow.value.defaultTag) } }
            items(notes.take(30), key = { "r" + it.uid }) { NoteRow(it, snapshot, model) }
            item { Spacer(Modifier.size(CurodavSpacing.Xl * 2)) }
        }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LibraryTab(part: Int, snapshot: Snapshot, library: NotebookLibrary, model: NotesViewModel, chips: @Composable () -> Unit) {
    var query by rememberSaveable { mutableStateOf("") }
    var type by rememberSaveable { mutableStateOf("") }
    var author by rememberSaveable { mutableStateOf("") }
    var year by rememberSaveable { mutableStateOf("") }
    var kind by rememberSaveable { mutableStateOf("") }
    var subject by rememberSaveable { mutableStateOf("") }
    var filtering by remember { mutableStateOf(false) }
    val scroll = TopAppBarDefaults.exitUntilCollapsedScrollBehavior()
    val words = Search.words(query)
    val narrowed = when (part) { 1 -> type.isNotEmpty() || author.isNotEmpty() || year.isNotEmpty(); 2 -> kind.isNotEmpty() || subject.isNotEmpty(); else -> false }
    Scaffold(
        topBar = {
            org.curodav.design.CurodavHeader(query, { query = it }, when (part) { 1 -> tr(R.string.search_citations); 2 -> tr(R.string.search_entries); else -> tr(R.string.search_notes) },
                trailing = { if (part > 0) IconButton(onClick = { filtering = true }) { Icon(Icons.Filled.FilterList, tr(R.string.filter), tint = if (narrowed) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant) } },
                actions = {
                    IconButton({ when (part) { 0 -> model.creating(tag = model.settings.flow.value.defaultTag); 1 -> model.show(Screen.SourceEdit("")); else -> model.show(Screen.EntryEdit("")) } }) {
                        Icon(Icons.Filled.Add, when (part) { 1 -> tr(R.string.new_citation); 2 -> tr(R.string.new_entry); else -> tr(R.string.new_note_2) })
                    }
                }, chips = chips)
        }) { pad ->
        Column(Modifier.padding(pad).fillMaxSize()) {
            when (part) {
                0 -> {
                    val notes = remember(snapshot.notes) { snapshot.ordinary().sortedByDescending { it.meta.updated_at } }
                    val index = searchIndex(notes, words.isNotEmpty())
                    LazyColumn(Modifier.fillMaxSize()) {
                        if (words.isEmpty()) {
                            items(snapshot.index.spaces, key = { it.name }) { s ->
                                CurodavListRow(s.name, Icons.Filled.Folder, subtitle = trn(R.plurals.n_notes, notes.count { it.meta.space.equals(s.name, ignoreCase = true) }), onClick = { model.show(Screen.Folder(s.name)) },
                                    leading = { TonalIcon(Icons.Filled.Folder, container = TagColors.of(s.color).copy(alpha = 0.18f)) })
                            }
                            item { CurodavListRow(tr(R.string.unfiled), Icons.Filled.FolderOff, subtitle = trn(R.plurals.n_notes, notes.count { it.meta.space.isEmpty() }), onClick = { model.show(Screen.Folder("")) }) }
                        } else {
                            val found = index.filter { Search.matches(it.second, words) }
                            if (found.isEmpty()) item { CurodavEmpty(tr(R.string.nothing_matches), Modifier.fillMaxWidth()) }
                            items(found.map { it.first }, key = { it.uid }) { NoteRow(it, snapshot, model, snippet(it, words)) }
                        }
                    }
                }
                1 -> {
                    val shown = remember(library.sources, query, type, author, year) {
                        library.sources.filter { s ->
                            (type.isEmpty() || s.type == type) && (year.isEmpty() || s.year == year) && (author.isEmpty() || s.authors.any { it.name == author }) &&
                                Search.matches(Search.fold(s.title + " " + s.authors.joinToString(" ") { it.name } + " " + s.year + " " + s.keywords.joinToString(" ")), words)
                        }.sortedBy { Search.fold(it.authors.firstOrNull()?.family?.ifBlank { null } ?: it.title) }
                    }
                    LazyColumn(Modifier.fillMaxSize()) {
                        item { CurodavSectionHeader(tr(R.string.sources, shown.size)) }
                        items(shown, key = { it.uid }) { s -> SourceRow(s, library) { model.show(Screen.SourceView(s.uid)) } }
                    }
                }
                else -> {
                    val shown = remember(library.entries, query, kind, subject) {
                        library.entries.filter { e -> (kind.isEmpty() || e.kind == kind) && (subject.isEmpty() || e.subject == subject) &&
                            Search.matches(Search.fold(e.name + " " + e.aliases.joinToString(" ") + " " + e.definition), words) }.sortedBy { Search.fold(it.name) }
                    }
                    LazyColumn(Modifier.fillMaxSize()) {
                        if (shown.isEmpty()) item { if (library.entries.isNotEmpty()) CurodavEmpty(tr(R.string.nothing_matches), Modifier.fillMaxWidth()) else CurodavEmpty(Icons.AutoMirrored.Filled.MenuBook, tr(R.string.entries_of_your_notebook_show_here)) }
                        shown.groupBy { Search.fold(it.name).firstOrNull()?.uppercase() ?: "#" }.forEach { (letter, list) ->
                            item(key = "h$letter") { CurodavSectionHeader(letter) }
                            items(list, key = { it.uid }) { e -> EntryRow(e) { model.show(Screen.EntryView(e.uid)) } }
                        }
                    }
                }
            }
        }
    }
    if (filtering) CurodavSheet(tr(R.string.filter), { filtering = false }) {
        if (part == 1) {
            CurodavChoices(tr(R.string.type), listOf("" to tr(R.string.any)) + library.sources.map { it.type }.distinct().map { it to (library.types[it] ?: it) }, type) { type = it }
            val authors = remember(library.sources) { library.sources.flatMap { s -> s.authors.map { it.name } }.filter { it.isNotBlank() }.groupingBy { it }.eachCount().entries.sortedByDescending { it.value }.take(30).map { it.key } }
            CurodavMoreOptions(tr(R.string.author_and_year), open = author.isNotEmpty() || year.isNotEmpty()) {
                CurodavChoices(tr(R.string.author_the_most_frequent), listOf("" to tr(R.string.any)) + authors.map { it to it }, author) { author = it }
                val years = remember(library.sources) { library.sources.map { it.year }.filter { it.isNotBlank() }.distinct().sortedDescending().take(40) }
                CurodavChoices(tr(R.string.year), listOf("" to tr(R.string.any)) + years.map { it to it }, year) { year = it }
            }
        } else {
            CurodavChoices(tr(R.string.kind), listOf("" to tr(R.string.any)) + library.entry_kinds.map { it to it }, kind) { kind = it }
            CurodavChoices(tr(R.string.subject), listOf("" to tr(R.string.any)) + library.entry_subjects.map { it to it }, subject) { subject = it }
        }
    }
}

@Composable
fun SourceRow(s: Source, library: NotebookLibrary, onClick: () -> Unit) =
    CurodavListRow(s.title.ifBlank { tr(R.string.untitled) }, Icons.Filled.MenuBook, subtitle = listOf(s.authors.joinToString(", ") { it.name }, s.year, library.types[s.type] ?: s.type).filter { it.isNotBlank() }.joinToString(" · "), onClick = onClick)

@Composable
fun EntryRow(e: Entry, onClick: () -> Unit) =
    CurodavListRow(e.name, Icons.Filled.Sell, subtitle = listOf(e.kind, e.subject).filter { it.isNotBlank() }.joinToString(" · "), onClick = onClick)

@Composable
fun FolderScreen(folder: Screen.Folder, snapshot: Snapshot, model: NotesViewModel, showInFiles: (String) -> Unit = {}) {
    var type by rememberSaveable { mutableStateOf("") }
    var sort by rememberSaveable { mutableStateOf("changed") }
    var options by remember { mutableStateOf(false) }
    val all = remember(snapshot.notes, folder) { snapshot.ordinary().filter { it.meta.space.equals(folder.space, ignoreCase = true) && (folder.tag.isEmpty() || folder.tag in it.meta.tags) } }
    val shown = all.filter { type.isEmpty() || it.meta.note_type == type }.sortedWith(
        compareByDescending<Note> { it.meta.pinned }.then(when (sort) { "title" -> compareBy { Search.fold(it.meta.title) }; "made" -> compareByDescending { it.meta.created_at }; else -> compareByDescending { it.meta.updated_at } }))
    val tags = if (folder.tag.isEmpty()) snapshot.index.spaces.firstOrNull { it.name == folder.space }?.tags.orEmpty() else emptyList()
    val path = Paths.folder(folder.space, folder.tag)
    val (box, ink) = kindColors(Kind.Folder)
    Scaffold(topBar = { CurodavTopBar(folder.tag.ifEmpty { folder.space.ifEmpty { tr(R.string.unfiled) } }, onBack = model::back) {
            IconButton(onClick = { showInFiles(path) }) { Icon(Icons.Filled.FolderOpen, tr(R.string.show_in_files)) }
            IconButton(onClick = { options = true }) { Icon(Icons.Filled.FilterList, tr(R.string.sort_and_filter)) }
        } },
        floatingActionButton = { ExtendedFloatingActionButton(onClick = { model.creating(folder.space, folder.tag) }, icon = { Icon(Icons.Filled.Add, null) }, text = { Text(tr(R.string.new_note_2)) }) }) { pad ->
        LazyColumn(Modifier.padding(pad).fillMaxSize()) {
            // The same trail Files shows for this folder: Notes, the space, the tag.
            item {
                CurodavBreadcrumbs(listOf(tr(R.string.notes) to "notes", folder.space.ifEmpty { tr(R.string.unfiled) } to "space") + (if (folder.tag.isNotEmpty()) listOf(folder.tag to "tag") else emptyList())) {
                    when (it) { "notes" -> { model.back(); if (folder.tag.isNotEmpty()) model.back() }; "space" -> if (folder.tag.isNotEmpty()) model.back() }
                }
            }
            items(tags, key = { "t$it" }) { t ->
                CurodavListRow(t, Icons.Filled.Folder, subtitle = tr(R.string.tag) + notesCount(all.count { t in it.meta.tags }), onClick = { model.show(Screen.Folder(folder.space, t)) },
                    leading = { val tint = snapshot.index.tag_colors[t]?.let { TagColors.of(it) }; ItemTile(Icons.Filled.Folder, tint?.copy(alpha = 0.22f) ?: box, tint ?: ink) })
            }
            if (shown.isEmpty()) item { CurodavEmpty(Icons.Filled.Description, tr(R.string.no_notes_here)) }
            items(shown, key = { it.uid }) { Box(Modifier.animateItem()) { NoteRow(it, snapshot, model) } }
        }
    }
    if (options) CurodavSheet(tr(R.string.sort_and_filter), { options = false }) {
        CurodavChoices(tr(R.string.sort_by), listOf("changed" to tr(R.string.last_changed), "made" to tr(R.string.newest), "title" to tr(R.string.title)), sort) { sort = it }
        CurodavChoices(tr(R.string.type), listOf("" to tr(R.string.any)) + all.map { it.meta.note_type }.filter { it.isNotEmpty() }.distinct().map { it to it }, type) { type = it }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun JournalTab(snapshot: Snapshot, model: NotesViewModel, chips: @Composable () -> Unit) {
    val context = androidx.compose.ui.platform.LocalContext.current
    val permission = androidx.activity.compose.rememberLauncherForActivityResult(androidx.activity.result.contract.ActivityResultContracts.RequestPermission()) {}
    androidx.compose.runtime.LaunchedEffect(Unit) {
        val seen = context.getSharedPreferences("asked", android.content.Context.MODE_PRIVATE)
        if (android.os.Build.VERSION.SDK_INT >= 33 && model.settings.flow.value.reminder && !seen.getBoolean("notifications", false)) {
            seen.edit().putBoolean("notifications", true).apply()
            permission.launch(android.Manifest.permission.POST_NOTIFICATIONS)
        }
    }
    val today = LocalDate.now()
    val current = Weeks.key(today)
    var year by rememberSaveable { mutableIntStateOf(Weeks.year(current)) }
    var query by rememberSaveable { mutableStateOf("") }
    val weeks = remember(snapshot.notes) { snapshot.notes.values.filter { it.meta.journal_week.isNotEmpty() && !it.meta.template }.associateBy { it.meta.journal_week } }
    val written = weeks.filter { Weeks.year(it.key) == year && !Blocks.isEmpty(it.value.blocks) }
    val words = Search.words(query)
    val scroll = TopAppBarDefaults.exitUntilCollapsedScrollBehavior()
    Scaffold(topBar = {
        org.curodav.design.CurodavHeader(query, { query = it }, tr(R.string.search_the_journal), actions = {
            IconButton({ model.openWeek(current) }) { Icon(Icons.Filled.CalendarMonth, tr(R.string.this_week_2)) }
        }, chips = chips)
    }) { pad ->
        LazyColumn(Modifier.padding(pad).fillMaxSize()) {
            item {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically) {
                    IconButton(onClick = { year-- }) { Icon(Icons.Filled.ChevronLeft, tr(R.string.previous_year)) }
                    Text("$year", style = MaterialTheme.typography.titleLarge)
                    IconButton(onClick = { year++ }, enabled = year < Weeks.year(current)) { Icon(Icons.Filled.ChevronRight, tr(R.string.next_year)) }
                }
                val start = if (year == Weeks.year(current)) (Weeks.number(current) - 4).coerceAtLeast(0) else 0
                val strip = rememberLazyListState(start)
                androidx.compose.foundation.lazy.LazyRow(state = strip, contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = CurodavSpacing.Lg), horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                    items(Weeks.count(year), key = { "$year-$it" }) { i ->
                        val key = "%d-%02d".format(year, i + 1)
                        val filled = key in written
                        val monday = Weeks.monday(year, i + 1)
                        OutlinedCard(onClick = { model.openWeek(key) }, enabled = key <= current,
                            border = androidx.compose.foundation.BorderStroke(if (key == current) CurodavSpacing.Xs / 2 else CurodavSpacing.Xs / 4, if (key == current) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant)) {
                            Column(Modifier.background(if (filled) MaterialTheme.colorScheme.primaryContainer else Color.Transparent).padding(CurodavSpacing.Md), horizontalAlignment = Alignment.CenterHorizontally) {
                                val ink = if (filled) MaterialTheme.colorScheme.onPrimaryContainer else Color.Unspecified
                                Text("${i + 1}", style = MaterialTheme.typography.titleMedium, color = ink)
                                Text(monday.format(shortDate), style = MaterialTheme.typography.labelSmall, color = ink)
                            }
                        }
                    }
                }
            }
            val list = if (words.isEmpty()) written.values else weeks.values.filter { Search.matches(Search.fold(it.meta.journal_week + " " + Blocks.text(it.blocks)), words) }
            if (list.isEmpty()) item { CurodavEmpty(if (words.isEmpty()) tr(R.string.nothing_written_in, year) else tr(R.string.nothing_matches), Modifier.fillMaxWidth()) }
            items(list.sortedByDescending { it.meta.journal_week }, key = { it.uid }) { n ->
                val y = Weeks.year(n.meta.journal_week); val w = Weeks.number(n.meta.journal_week)
                val monday = Weeks.monday(y, w.coerceIn(1, Weeks.count(y)))
                CurodavListRow(tr(R.string.week_to, w, monday.format(shortDate), monday.plusDays(6).format(shortDate)), Icons.Filled.CalendarMonth,
                    subtitle = if (words.isEmpty()) Blocks.firstLine(n.blocks) else snippet(n, words), trailing = if (words.isEmpty()) "" else "$y", onClick = { model.openWeek(n.meta.journal_week) })
            }
        }
    }
}

private fun notesCount(n: Int) = trn(R.plurals.n_notes, n)
