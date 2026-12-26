package org.curodav.mini.notes

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedCard
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import java.util.UUID
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import org.curodav.design.CurodavAction
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavChoices
import org.curodav.design.CurodavConfirmDialog
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavTopBar
import org.curodav.design.tr
import org.curodav.mini.R
import org.curodav.mini.notes.data.Snapshot
import org.curodav.sdk.NotebookLibrary

private val fieldNames get() = listOf(
    "title" to tr(R.string.title), "subtitle" to tr(R.string.subtitle), "year" to tr(R.string.year), "container_title" to tr(R.string.in_journal_or_book), "publisher" to tr(R.string.publisher), "place" to tr(R.string.place),
    "edition" to tr(R.string.edition), "volume" to tr(R.string.volume), "issue" to tr(R.string.issue), "pages" to tr(R.string.pages), "editors" to tr(R.string.editors), "isbn" to "ISBN", "issn" to "ISSN", "doi" to "DOI",
    "url" to tr(R.string.address), "accessed" to tr(R.string.accessed), "institution" to tr(R.string.institution), "degree" to tr(R.string.degree), "note" to tr(R.string.note), "summary" to tr(R.string.summary))
private val mainFields = setOf("title", "subtitle", "year", "container_title", "publisher", "place", "pages")

private fun org.curodav.sdk.Source.fields(): Map<String, String> = mapOf(
    "title" to title, "subtitle" to subtitle, "year" to year, "container_title" to container_title, "publisher" to publisher, "place" to place, "edition" to edition,
    "volume" to volume, "issue" to issue, "pages" to pages, "editors" to editors, "isbn" to isbn, "issn" to issn, "doi" to doi, "url" to url, "accessed" to accessed,
    "institution" to institution, "degree" to degree, "note" to note, "summary" to summary)

private fun copy(context: Context, text: String, html: String) {
    val clip = if (html.isNotEmpty()) ClipData.newHtmlText("Citation", text, html) else ClipData.newPlainText("Citation", text)
    context.getSystemService(ClipboardManager::class.java).setPrimaryClip(clip)
}

@Composable
private fun Field(label: String, value: String) {
    if (value.isBlank()) return
    Column(Modifier.padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Xs)) {
        Text(label, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        SelectionContainer { Text(value) }
    }
}

/** A change still on its way, or one the server would not take. */
@Composable
private fun PendingBanner(uid: String, snapshot: Snapshot, model: NotesViewModel) {
    val edit = snapshot.edits.firstOrNull { it.uid == uid } ?: return
    val refused = edit.problem.isNotEmpty() || edit.duplicateOf.isNotEmpty()
    Surface(color = if (refused) MaterialTheme.colorScheme.errorContainer else MaterialTheme.colorScheme.secondaryContainer, modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(CurodavSpacing.Lg)) {
            when {
                edit.duplicateOf.isNotEmpty() -> {
                    val twin = snapshot.library.sources.firstOrNull { it.uid == edit.duplicateOf }
                    Text(tr(R.string.a_source_like_this_is_already_in_the_library, twin?.let { ": ${it.title}" }.orEmpty()))
                    Row {
                        TextButton({ model.discardEdit(uid); model.back() }) { Text(tr(R.string.keep_the_existing_one)) }
                        TextButton({ model.keepBoth(uid) }) { Text(tr(R.string.keep_both)) }
                    }
                }
                refused -> { Text(tr(R.string.not_saved_on_the_server, edit.problem)); TextButton({ model.discardEdit(uid) }) { Text(tr(R.string.discard_the_change)) } }
                else -> Text(tr(R.string.changes_will_be_sent_to_the_server), style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}

@Composable
fun SourceScreen(uid: String, state: UiState, snapshot: Snapshot, library: NotebookLibrary, model: NotesViewModel) {
    val source = library.sources.firstOrNull { it.uid == uid }
    val context = LocalContext.current
    LaunchedEffect(uid, snapshot.edits.isEmpty()) { model.loadCitation(uid) }
    Scaffold(topBar = { CurodavTopBar(tr(R.string.source), onBack = model::back) { if (source != null) IconButton({ model.show(Screen.SourceEdit(uid)) }) { Icon(Icons.Filled.Edit, tr(R.string.edit)) } } }) { pad ->
        if (source == null) CurodavEmpty(tr(R.string.this_source_is_no_longer_here), Modifier.padding(pad).fillMaxSize())
        else Column(Modifier.padding(pad).fillMaxSize().verticalScroll(rememberScrollState())) {
            PendingBanner(uid, snapshot, model)
            Column(Modifier.padding(CurodavSpacing.Lg), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Xs)) {
                SelectionContainer { Text(source.title, style = MaterialTheme.typography.headlineSmall) }
                Text(listOf(source.authors.joinToString(", ") { it.name }, source.year, library.types[source.type] ?: source.type).filter { it.isNotBlank() }.joinToString(" · "), color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            state.citation?.takeIf { it.first == uid }?.second?.let { c ->
                listOf(Triple(tr(R.string.footnote), c.footnote, c.footnote_html), Triple(tr(R.string.reference), c.reference, c.reference_html)).filter { it.second.isNotBlank() }.forEach { (name, text, html) ->
                    OutlinedCard(Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Xs)) {
                        Row(Modifier.padding(CurodavSpacing.Md), verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) { Text(name, style = MaterialTheme.typography.labelSmall); SelectionContainer { Text(text) } }
                            IconButton({ copy(context, text, html); model.say(tr(R.string.copied, name)) }) { Icon(Icons.Filled.ContentCopy, tr(R.string.copy, name)) }
                        }
                    }
                }
            }
            val values = source.fields()
            fieldNames.drop(1).forEach { (key, label) -> Field(label, values[key].orEmpty()) }
            Field(tr(R.string.keywords), source.keywords.joinToString(", "))
            values["url"]?.takeIf { it.startsWith("http") }?.let { url -> TextButton({ runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) } }, Modifier.padding(horizontal = CurodavSpacing.Sm)) { Text(tr(R.string.open_the_address)) } }
            val citing = snapshot.notes.values.filter { uid in it.sources }
            if (citing.isNotEmpty()) { CurodavSectionHeader(tr(R.string.in_these_notes)); citing.forEach { NoteRow(it, snapshot, model) } }
        }
    }
}

/** Back from a form with changes asks first. */
@Composable
private fun Form(title: String, changed: Boolean, ready: Boolean, model: NotesViewModel, save: () -> Unit, content: @Composable () -> Unit) {
    var asking by remember { mutableStateOf(false) }
    val back = { if (changed) asking = true else model.back() }
    BackHandler(onBack = back)
    Scaffold(topBar = { CurodavTopBar(title, onBack = back) { TextButton(save, enabled = ready) { Text(tr(R.string.save)) } } }) { pad ->
        Column(Modifier.padding(pad).fillMaxSize().imePadding().verticalScroll(rememberScrollState()).padding(CurodavSpacing.Lg), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) { content() }
    }
    if (asking) CurodavConfirmDialog(tr(R.string.discard_the_changes), tr(R.string.what_you_typed_here_has_not_been_saved), tr(R.string.discard), onConfirm = { asking = false; model.back() }, onDismiss = { asking = false }, danger = true)
}

@Composable
fun SourceEditor(uid: String, library: NotebookLibrary, model: NotesViewModel) {
    val source = remember(uid) { library.sources.firstOrNull { it.uid == uid } }
    val before = remember(uid) { source?.fields().orEmpty() }
    val values = remember(uid) { mutableStateMapOf<String, String>().apply { putAll(before) } }
    var type by remember(uid) { mutableStateOf(source?.type ?: "book") }
    val authorsBefore = remember(uid) { source?.authors.orEmpty().map { it.family to it.given } }
    val authors = remember(uid) { mutableStateListOf<Pair<String, String>>().apply { addAll(authorsBefore); if (isEmpty()) add("" to "") } }
    var more by remember { mutableStateOf(false) }
    val kept = authors.map { it.first.trim() to it.second.trim() }.filter { it.first.isNotEmpty() || it.second.isNotEmpty() }
    val different = values.filter { (k, v) -> v.trim() != before[k].orEmpty() }
    val changed = different.isNotEmpty() || kept != authorsBefore || type != (source?.type ?: "book")
    Form(if (source == null) tr(R.string.new_source) else tr(R.string.edit_source), changed, values["title"].orEmpty().isNotBlank() && (changed || source == null), model, save = {
        val fields = buildJsonObject {
            different.forEach { (k, v) -> put(k, v.trim()) }
            if (source == null || type != source.type) put("type", type)
            if (kept != authorsBefore) put("authors", JsonArray(kept.map { (family, given) -> JsonObject(mapOf("family" to JsonPrimitive(family), "given" to JsonPrimitive(given))) }))
        }
        val target = uid.ifEmpty { UUID.randomUUID().toString() }
        model.saveSource(target, fields)
        if (uid.isEmpty()) model.replace(Screen.SourceView(target)) else model.back()
    }) {
        CurodavChoices(tr(R.string.type), library.types.toList().ifEmpty { listOf("book" to tr(R.string.book)) }, type) { type = it }
        @Composable fun field(key: String, label: String) = OutlinedTextField(values[key].orEmpty(), { values[key] = it }, label = { Text(label) }, modifier = Modifier.fillMaxWidth(), singleLine = key !in setOf("note", "summary", "title"))
        field("title", tr(R.string.title))
        authors.forEachIndexed { i, (family, given) ->
            Row(horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm), verticalAlignment = Alignment.CenterVertically) {
                OutlinedTextField(family, { authors[i] = it to given }, label = { Text(tr(R.string.family_name)) }, singleLine = true, modifier = Modifier.weight(1f))
                OutlinedTextField(given, { authors[i] = family to it }, label = { Text(tr(R.string.given_name)) }, singleLine = true, modifier = Modifier.weight(1f))
                IconButton({ authors.removeAt(i) }) { Icon(Icons.Filled.Close, tr(R.string.remove_author)) }
            }
        }
        CurodavAction(tr(R.string.add_an_author), Icons.Filled.Add) { authors.add("" to "") }
        fieldNames.drop(1).filter { more || it.first in mainFields || before[it.first].orEmpty().isNotEmpty() }.forEach { (key, label) -> field(key, label) }
        if (!more) TextButton({ more = true }) { Text(tr(R.string.more_fields)) }
    }
}

@Composable
fun EntryScreen(uid: String, snapshot: Snapshot, library: NotebookLibrary, model: NotesViewModel) {
    val entry = library.entries.firstOrNull { it.uid == uid }
    Scaffold(topBar = { CurodavTopBar(tr(R.string.entry), onBack = model::back) { if (entry != null) IconButton({ model.show(Screen.EntryEdit(uid)) }) { Icon(Icons.Filled.Edit, tr(R.string.edit)) } } }) { pad ->
        if (entry == null) CurodavEmpty(tr(R.string.this_entry_is_no_longer_here), Modifier.padding(pad).fillMaxSize())
        else Column(Modifier.padding(pad).fillMaxSize().verticalScroll(rememberScrollState())) {
            PendingBanner(uid, snapshot, model)
            Column(Modifier.padding(CurodavSpacing.Lg), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Xs)) {
                SelectionContainer { Text(entry.name, style = MaterialTheme.typography.headlineSmall) }
                Text(listOf(entry.kind, entry.subject).filter { it.isNotBlank() }.joinToString(" · "), color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Field(tr(R.string.also_called), entry.aliases.joinToString(", "))
            Field(tr(R.string.definition), entry.definition)
            entry.sections.forEach { Field(it.title.ifBlank { tr(R.string.section) }, it.text) }
            val mentions = remember(snapshot.notes, uid) { snapshot.notes.values.filter { "entry:$uid" in it.blocks.toString() } }
            if (mentions.isNotEmpty()) { CurodavSectionHeader(tr(R.string.mentioned_in)); mentions.forEach { NoteRow(it, snapshot, model) } }
        }
    }
}

@Composable
fun EntryEditor(uid: String, library: NotebookLibrary, model: NotesViewModel) {
    val entry = remember(uid) { library.entries.firstOrNull { it.uid == uid } }
    var name by remember(uid) { mutableStateOf(entry?.name.orEmpty()) }
    var kind by remember(uid) { mutableStateOf(entry?.kind ?: library.entry_kinds.firstOrNull().orEmpty()) }
    var subject by remember(uid) { mutableStateOf(entry?.subject.orEmpty()) }
    val aliasesBefore = remember(uid) { entry?.aliases.orEmpty().joinToString(", ") }
    var aliases by remember(uid) { mutableStateOf(aliasesBefore) }
    var definition by remember(uid) { mutableStateOf(entry?.definition.orEmpty()) }
    val sectionsBefore = remember(uid) { entry?.sections.orEmpty().map { it.title to it.text } }
    val sections = remember(uid) { mutableStateListOf<Pair<String, String>>().apply { addAll(sectionsBefore) } }
    val fields = buildJsonObject {
        if (entry == null || name.trim() != entry.name) put("name", name.trim())
        if (entry == null || kind.trim() != entry.kind) put("kind", kind.trim())
        if (entry == null || subject.trim() != entry.subject) put("subject", subject.trim())
        if (aliases != aliasesBefore) put("aliases", JsonArray(aliases.split(',').map { it.trim() }.filter { it.isNotEmpty() }.map { JsonPrimitive(it) }))
        if (definition != entry?.definition.orEmpty()) put("definition", definition)
        if (sections.toList() != sectionsBefore) put("sections", JsonArray(sections.filter { it.first.isNotBlank() || it.second.isNotBlank() }
            .map { (t, body) -> JsonObject(mapOf("title" to JsonPrimitive(t.trim()), "text" to JsonPrimitive(body))) }))
    }
    val changed = if (entry == null) name.isNotBlank() || definition.isNotBlank() else fields.isNotEmpty()
    Form(if (entry == null) tr(R.string.new_entry) else tr(R.string.edit_entry), changed, name.isNotBlank() && changed, model, save = {
        val target = uid.ifEmpty { UUID.randomUUID().toString() }
        model.saveEntry(target, fields)
        if (uid.isEmpty()) model.replace(Screen.EntryView(target)) else model.back()
    }) {
        OutlinedTextField(name, { name = it }, label = { Text(tr(R.string.name)) }, singleLine = true, modifier = Modifier.fillMaxWidth())
        if (library.entry_kinds.isNotEmpty()) CurodavChoices(tr(R.string.kind), library.entry_kinds.map { it to it }, kind) { kind = it }
        OutlinedTextField(subject, { subject = it }, label = { Text(tr(R.string.subject)) }, singleLine = true, modifier = Modifier.fillMaxWidth())
        if (library.entry_subjects.isNotEmpty()) CurodavChoices("", library.entry_subjects.map { it to it }, subject) { subject = it }
        OutlinedTextField(aliases, { aliases = it }, label = { Text(tr(R.string.also_called_comma_between_names)) }, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(definition, { definition = it }, label = { Text(tr(R.string.definition)) }, minLines = 4, modifier = Modifier.fillMaxWidth())
        sections.forEachIndexed { i, (title, body) ->
            Row(verticalAlignment = Alignment.CenterVertically) {
                OutlinedTextField(title, { sections[i] = it to body }, label = { Text(tr(R.string.section_title)) }, singleLine = true, modifier = Modifier.weight(1f))
                IconButton({ sections.removeAt(i) }) { Icon(Icons.Filled.Close, tr(R.string.remove_section)) }
            }
            OutlinedTextField(body, { sections[i] = title to it }, label = { Text(tr(R.string.section_text)) }, minLines = 3, modifier = Modifier.fillMaxWidth())
        }
        CurodavAction(tr(R.string.add_a_section), Icons.Filled.Add) { sections.add("" to "") }
    }
}
