/** Tracking: what is being read or watched and what waits, each with its status to change. No counting of pages or episodes. */
package org.curodav.plack

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Checklist
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavPage
import org.curodav.design.tr

@Composable
fun TrackingTab(state: MediaState, model: MediaViewModel) {
    var only by rememberSaveable { mutableStateOf("") }
    var searching by rememberSaveable { mutableStateOf(false) }
    var query by rememberSaveable { mutableStateOf("") }
    fun leave() { searching = false; query = "" }
    BackHandler(searching) { leave() }
    val headings = mapOf("current" to tr(R.string.watching_and_reading), "planned" to tr(R.string.to_watch_or_read), "finished" to tr(R.string.finished), "paused" to tr(R.string.on_hold), "dropped" to tr(R.string.dropped))
    val lists = remember(state.items, only, query) {
        Statuses.filter { only.isEmpty() || it == only }
            .map { status -> status to Catalogue.withStatus(state.items, status).filter { Catalogue.matches(it, query) } }
            // Under All, what is done with stays short.
            .map { (status, list) -> status to if (only.isEmpty() && query.isBlank() && status == "finished") list.take(10) else list }
            .filter { it.second.isNotEmpty() }
    }
    Column(Modifier.fillMaxSize()) {
        if (searching) SearchRow(query, { query = it }, tr(R.string.search_what_you_track)) { leave() }
        else TopRow(tr(R.string.search_what_you_track), listOf("" to tr(R.string.all), "current" to tr(R.string.in_progress), "planned" to tr(R.string.planned), "finished" to tr(R.string.finished), "paused" to tr(R.string.on_hold), "dropped" to tr(R.string.dropped)), only, { only = it }, { searching = true }) {
            IconButton({ model.show(Screen.Add) }) { Icon(Icons.Filled.Add, tr(R.string.add_to_the_library)) }
        }
        CurodavPage(state.page, model::refresh, tr(R.string.what_you_track)) {
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 48.dp)) {
            if (lists.isEmpty()) item { if (query.isNotBlank()) CurodavEmpty(tr(R.string.nothing_matches), Modifier.fillMaxWidth())
                else CurodavEmpty(Icons.Filled.Checklist, tr(R.string.what_you_read_watch_or_plan_shows_here), action = tr(R.string.add_the_first)) { model.show(Screen.Add) } }
            lists.forEach { (status, list) ->
                if (only.isEmpty()) item(key = "h$status") { Heading(headings.getValue(status)) }
                items(list, key = { it.uid }) { item ->
                    Row(Modifier.fillMaxWidth().clickable { model.show(Screen.Item(item.uid)) }.padding(horizontal = Side, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                        Cover(item, Modifier.width(52.dp), subtitle = "", caption = false) { model.show(Screen.Item(item.uid)) }
                        Column(Modifier.weight(1f)) {
                            Text(item.title, style = MaterialTheme.typography.titleSmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
                            Text(listOf(item.kind_name, item.year).filter { it.isNotBlank() }.joinToString(" · "), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                        StatusPill(item) { model.setStatus(item.uid, it) }
                    }
                }
            }
        }
        }
    }
}
