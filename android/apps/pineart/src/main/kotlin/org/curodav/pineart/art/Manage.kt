package org.curodav.pineart.art

import androidx.compose.material.icons.filled.Category
import androidx.compose.material.icons.filled.DeleteOutline
import org.curodav.design.CurodavSheet
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.DeleteForever
import androidx.compose.material.icons.filled.Restore
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavConfirmDialog
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavSwitchRow
import org.curodav.design.tr
import org.curodav.pineart.R
import org.curodav.pineart.data.Logic
import org.curodav.pineart.data.Search
import org.curodav.sdk.api.ArtCategory as KeywordCategory

@Composable
private fun Page(title: String, back: () -> Unit, actions: @Composable () -> Unit = {}, content: @Composable () -> Unit) {
    Column(Modifier.fillMaxSize()) {
        PageTitle(title, back) { actions() }
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(bottom = CurodavSpacing.Xl * 2)) { content() }
    }
}

/** Everything carrying one keyword; a sensitive keyword shows here because it was asked for by name. */
@Composable
fun FoundPage(keyword: String, state: ArtState, model: ArtViewModel, back: () -> Unit, open: (List<String>, Int) -> Unit) {
    var search by rememberSaveable(keyword, stateSaver = SearchSaver) { mutableStateOf(Search(keywords = setOf(keyword), sort = state.search.sort, seed = state.search.seed)) }
    var selected by remember { mutableStateOf(emptySet<String>()) }
    val found = remember(state.art, state.nsfw, search) { Logic.find(state.art, state.nsfw, search) }
    Column(Modifier.fillMaxSize()) {
        if (selected.isNotEmpty()) Selection(selected, { selected = emptySet() }, state, model) else PageTitle(keyword, back)
        Wall(found, open, selected = selected, select = { selected = if (it in selected) selected - it else selected + it }, empty = { CurodavEmpty(tr(R.string.nothing_matches), Modifier.fillMaxWidth()) },
            header = { SearchBar(search, state.art, tr(R.string.search_these), { change -> search = change(search) }) })
    }
}

@Composable
fun ProfileSheet(state: ArtState, model: ArtViewModel, close: () -> Unit) {
    var name by remember { mutableStateOf(state.art.profile.display_name) }
    var description by remember { mutableStateOf(state.art.profile.description) }
    CurodavSheet(tr(R.string.profile), close) {
        OutlinedTextField(name, { name = it }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.name)) }, singleLine = true)
        OutlinedTextField(description, { description = it }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.text_under_the_name)) }, maxLines = 3)
        Text(tr(R.string.this_is_your_curodav_profile_the_same), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        CurodavButton(tr(R.string.save), { model.profile(name.trim(), description.trim()); close() }, Modifier.fillMaxWidth())
    }
}

@Composable
fun CategoriesPage(state: ArtState, model: ArtViewModel, back: () -> Unit) {
    var editing by remember { mutableStateOf<KeywordCategory?>(null) }
    Page(tr(R.string.categories_2), back, { IconButton({ editing = KeywordCategory("") }) { Icon(Icons.Filled.Add, tr(R.string.new_category)) } }) {
        if (state.art.categories.isEmpty()) CurodavEmpty(Icons.Filled.Category, tr(R.string.categories_group_keywords_such_as_character), action = tr(R.string.new_category)) { editing = KeywordCategory("") }
        state.art.categories.forEach { c ->
            val count = state.art.keywords.count { it.category.equals(c.name, true) }
            ListItem(headlineContent = { Text(c.name) }, supportingContent = { Text((if (count == 1) tr(R.string.n_1_keyword) else tr(R.string.keywords, count)) + if (c.links_enabled) tr(R.string.with_links) else "") }, modifier = Modifier.clickable { editing = c })
        }
    }
    editing?.let { c ->
        var name by remember { mutableStateOf(c.name) }
        var links by remember { mutableStateOf(c.links_enabled) }
        CurodavSheet(if (c.name.isEmpty()) tr(R.string.new_category) else c.name, { editing = null }) {
            OutlinedTextField(name, { name = it }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.name)) }, singleLine = true)
            CurodavSwitchRow(tr(R.string.keywords_here_have_links), links, { links = it }, tr(R.string.such_as_a_creators_page))
            CurodavButton(tr(R.string.save), { model.saveCategory(c.name.ifEmpty { name.trim() }, name.trim(), links); editing = null }, Modifier.fillMaxWidth(), enabled = name.isNotBlank() && '/' !in name)
            if (c.name.isNotEmpty()) TextButton({ model.deleteCategory(c.name); editing = null }) { Text(tr(R.string.delete_its_keywords_stay), color = MaterialTheme.colorScheme.error) }
        }
    }
}

@Composable
fun RulesPage(state: ArtState, model: ArtViewModel, back: () -> Unit) {
    var adding by remember { mutableStateOf(false) }
    Page(tr(R.string.graph_rules), back, { IconButton({ adding = true }, enabled = state.art.categories.size >= 2) { Icon(Icons.Filled.Add, tr(R.string.new_rule)) } }) {
        Text(tr(R.string.a_rule_hides_the_line_between_two_keywords), Modifier.padding(CurodavSpacing.Lg), color = MaterialTheme.colorScheme.onSurfaceVariant)
        state.art.rules.forEach { r ->
            ListItem(headlineContent = { Text(r.name.ifBlank { tr(R.string.and, r.from_category, r.to_category) }) },
                supportingContent = { Text(tr(R.string.no_line_from_to_that_has_a, r.from_category, r.to_category, r.via_category)) },
                trailingContent = { IconButton({ model.deleteRule(r.uid) }) { Icon(Icons.Filled.Delete, tr(R.string.delete_the_rule)) } })
        }
    }
    if (adding) {
        var name by remember { mutableStateOf("") }
        var from by remember { mutableStateOf("") }
        var to by remember { mutableStateOf("") }
        var via by remember { mutableStateOf("") }
        val options = state.art.categories.map { it.name to it.name }
        CurodavSheet(tr(R.string.new_rule), { adding = false }) {
            Choice(tr(R.string.no_line_from), options, from) { from = it }
            Choice("to", options, to) { to = it }
            Choice(tr(R.string.when_the_second_already_connects_to), options, via) { via = it }
            OutlinedTextField(name, { name = it }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.name_optional)) }, singleLine = true)
            CurodavButton(tr(R.string.add), { model.addRule(name.trim(), from, to, via); adding = false }, Modifier.fillMaxWidth(), enabled = from.isNotEmpty() && to.isNotEmpty() && via.isNotEmpty())
        }
    }
}

@Composable
fun CleanupPage(state: ArtState, model: ArtViewModel, back: () -> Unit, open: (List<String>, Int) -> Unit) {
    val used = remember(state.art) { (state.art.items.flatMap { it.tags } + state.art.boards.flatMap { it.query + it.sub_tags }).map { it.lowercase() }.toSet() }
    // Keywords of binned pictures count as unused here only when nothing at all holds them.
    val unused = state.art.keywords.filter { it.name.lowercase() !in used }
    val byUid = remember(state.art) { state.art.items.associateBy { it.uid } }
    var asking by remember { mutableStateOf(false) }
    Page(tr(R.string.cleanup), back) {
        Label(tr(R.string.unused_keywords))
        if (unused.isEmpty()) Text(tr(R.string.none), Modifier.padding(horizontal = CurodavSpacing.Lg))
        else {
            Text(unused.joinToString(", ") { it.name }, Modifier.padding(horizontal = CurodavSpacing.Lg))
            TextButton({ asking = true }, Modifier.padding(horizontal = CurodavSpacing.Sm)) { Text(tr(R.string.delete_them), color = MaterialTheme.colorScheme.error) }
        }
        Label(tr(R.string.look_alike_pictures))
        CurodavButton(tr(R.string.look_for_them), model::findLookAlikes, Modifier.padding(horizontal = CurodavSpacing.Lg), enabled = !state.busy)
        state.lookAlikes?.let { pairs ->
            if (pairs.isEmpty()) Text(tr(R.string.no_pictures_look_alike), Modifier.padding(CurodavSpacing.Lg))
            pairs.forEach { pair ->
                val both = pair.mapNotNull { byUid[it] }
                if (both.size == 2) Row(Modifier.fillMaxWidth().padding(CurodavSpacing.Lg), horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md), verticalAlignment = Alignment.Top) {
                    both.forEachIndexed { i, p ->
                        Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                            Tile(p) { open(both.map { it.uid }, i) }
                            Text("${p.width} × ${p.height}", style = MaterialTheme.typography.labelSmall)
                            TextButton({ model.bin(listOf(p.uid)) }) { Text(tr(R.string.delete_this_one)) }
                        }
                    }
                }
            }
        }
    }
    if (asking) CurodavConfirmDialog(tr(R.string.delete_unused_keywords, unused.size), tr(R.string.they_are_on_no_picture_and_no_board), tr(R.string.delete), danger = true,
        onConfirm = { asking = false; model.deleteKeywords(unused.map { it.name }) }, onDismiss = { asking = false })
}

@Composable
fun TrashPage(state: ArtState, model: ArtViewModel, back: () -> Unit) {
    var purging by remember { mutableStateOf<List<String>?>(null) }
    Page(tr(R.string.trash), back, { if (state.art.trash.isNotEmpty()) TextButton({ purging = state.art.trash.map { it.uid } }) { Text(tr(R.string.empty)) } }) {
        if (state.art.trash.isEmpty()) CurodavEmpty(Icons.Filled.DeleteOutline, tr(R.string.the_trash_is_empty))
        state.art.trash.forEach { t ->
            ListItem(headlineContent = { Text(t.title.ifBlank { tr(R.string.picture) }) }, supportingContent = { Text(tr(R.string.deleted_2, t.deleted_at.take(10))) },
                leadingContent = { Thumb(t.uid, t.version, Modifier.size(56.dp).clip(RoundedCornerShape(10.dp)), t.color) },
                trailingContent = {
                    Row {
                        IconButton({ model.restore(t.uid) }) { Icon(Icons.Filled.Restore, tr(R.string.restore)) }
                        IconButton({ purging = listOf(t.uid) }) { Icon(Icons.Filled.DeleteForever, tr(R.string.delete_for_good), tint = MaterialTheme.colorScheme.error) }
                    }
                })
        }
    }
    purging?.let { uids ->
        CurodavConfirmDialog(if (uids.size == 1) tr(R.string.delete_this_picture_for_good) else tr(R.string.delete_pictures_for_good, uids.size), tr(R.string.they_cannot_be_restored_afterwards), tr(R.string.delete), danger = true,
            onConfirm = { purging = null; model.purge(uids) }, onDismiss = { purging = null })
    }
}
