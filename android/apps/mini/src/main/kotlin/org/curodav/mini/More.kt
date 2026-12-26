package org.curodav.mini

import androidx.compose.material.icons.filled.CloudDone
import org.curodav.design.CurodavAppMark
import org.curodav.design.CurodavSettingsScreen
import org.curodav.design.CurodavSettingsPage
import org.curodav.design.CurodavSettingsSection
import org.curodav.design.CurodavSignOut
import androidx.compose.material.icons.outlined.Description
import androidx.compose.material.icons.outlined.Event
import androidx.compose.material.icons.outlined.Folder
import androidx.compose.material.icons.outlined.PhoneAndroid
import org.curodav.design.CurodavAboutScreen
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.foundation.layout.statusBarsPadding
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Logout
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Sync
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.platform.LocalContext
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import org.curodav.design.AlertKind
import org.curodav.design.CurodavAlert
import org.curodav.design.CurodavAlertHost
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavChoiceDialog
import org.curodav.design.CurodavConfirmDialog
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavSwitchRow
import org.curodav.design.CurodavTabTopBar
import org.curodav.design.CurodavTopBar
import org.curodav.design.CurodavValueRow
import org.curodav.design.ThemeMode
import org.curodav.design.rememberCurodavAlerts
import org.curodav.mini.contacts.ContactsScreen
import org.curodav.mini.contacts.ContactsViewModel
import org.curodav.mini.contacts.PhoneSettings
import org.curodav.mini.files.FileOp
import org.curodav.mini.files.FilesSettings
import org.curodav.mini.files.FilesViewModel
import org.curodav.mini.files.TrashScreen
import org.curodav.mini.notes.NotesSettings
import org.curodav.mini.notes.NotesViewModel
import org.curodav.mini.tasks.TasksSettings
import org.curodav.mini.tasks.TasksViewModel
import org.curodav.mini.tasks.data.Op
import org.curodav.mini.tasks.data.Queue
import org.curodav.mini.notes.Screen as NoteScreen
import org.curodav.design.CurodavProfileRow
import org.curodav.design.tr
import org.curodav.sdk.person

/** More and the screens under it. */
@Composable
fun MoreApp(state: MiniState, mini: MiniViewModel, tasks: TasksViewModel, notes: NotesViewModel, files: FilesViewModel, contacts: ContactsViewModel,
            bar: @Composable (root: Boolean, offline: Boolean, syncing: Boolean) -> Unit, review: () -> Unit) {
    val taskState by tasks.state.collectAsState()
    val noteState by notes.state.collectAsState()
    val fileState by files.state.collectAsState()
    val contactState by contacts.state.collectAsState()
    val alerts = rememberCurodavAlerts()
    LaunchedEffect(contactState.message) { contactState.message?.let { contacts.clearMessage(); alerts.show(CurodavAlert(it, AlertKind.Info)) } }
    LaunchedEffect(state.message) { state.message?.let { mini.clearMessage(); alerts.show(it) } }
    LaunchedEffect(fileState.message) { fileState.message?.let { files.clearMessage(); alerts.show(CurodavAlert(it, AlertKind.Info)) } }
    // The account card's pages open over a tab: back returns to it. Contacts takes back first for a contact or the form.
    org.curodav.design.CurodavBackHandler(enabled = state.page != null) { mini.closePage() }
    val back = { mini.closePage() }
    LaunchedEffect(state.page) { if (state.page == null) mini.closePage() }
    Scaffold(
        snackbarHost = { CurodavAlertHost(alerts) }, contentWindowInsets = WindowInsets(0),
        bottomBar = { bar(state.page == null, taskState.offline || noteState.offline, taskState.syncing || noteState.syncing) },
    ) { pad ->
        androidx.compose.foundation.layout.Box(Modifier.padding(pad).fillMaxSize()) {
            when (state.page) {
                null -> Unit
                MorePage.Contacts -> ContactsScreen(contacts, back)
                MorePage.Trash -> TrashScreen(fileState, files, back)
                MorePage.Changes -> ChangesScreen(mini, tasks, notes, files, contacts, back)
                MorePage.Settings -> SettingsScreen(state, mini, tasks, notes, files, contacts, back)
                MorePage.Statistics -> org.curodav.design.CurodavStatisticsPage(tr(R.string.your_mini_rundown, java.time.LocalDate.now().year), { mini.closePage() }, review)
                MorePage.About -> AboutScreen(state, back)
            }
        }
    }
}

/** Everything made or changed on this phone that the server does not have yet. */
@Composable
private fun ChangesScreen(mini: MiniViewModel, tasks: TasksViewModel, notes: NotesViewModel, files: FilesViewModel, contacts: ContactsViewModel, back: () -> Unit) {
    val contactState by contacts.state.collectAsState()
    val taskState by tasks.state.collectAsState()
    val fileState by files.state.collectAsState()
    val snapshot by notes.store.snapshot.collectAsState()
    val unsent = snapshot.unsent()
    Scaffold(topBar = { CurodavTopBar(tr(R.string.changes_waiting_2), onBack = back) }, contentWindowInsets = WindowInsets(0)) { pad ->
        Column(Modifier.padding(pad).fillMaxSize().verticalScroll(rememberScrollState())) {
            if (contactState.data.ops.isEmpty() && taskState.pending.isEmpty() && fileState.queued.isEmpty() && unsent.isEmpty() && snapshot.edits.isEmpty()) {
                CurodavEmpty(Icons.Filled.CloudDone, tr(R.string.everything_is_on_the_server))
                return@Column
            }
            CurodavButton(tr(R.string.send_now), { tasks.refresh(); notes.refresh(); files.refreshAll(); contacts.refresh() }, Modifier.padding(horizontal = CurodavSpacing.Lg))
            if (fileState.queued.isNotEmpty()) CurodavSectionHeader(tr(R.string.files))
            fileState.queued.forEach { op ->
                val clash = op.why == FileOp.CLASH
                WaitingRow(op.title, op.problem, tr(R.string.will_be_sent), if (clash) op.title to tr(R.string.moved_or_deleted) else null) {
                    if (clash) TextButton({ files.forceWaiting(op.id) }) { Text(tr(R.string.keep_the_phones)) }
                    else if (op.problem.isNotEmpty() && op.why.isEmpty()) TextButton({ files.retryWaiting(op.id) }) { Text(tr(R.string.try_again)) }
                    TextButton({ files.discardWaiting(op.id) }) { Text(tr(if (clash) R.string.keep_the_webs else if (op.why == FileOp.KEPT) R.string.ok else R.string.discard)) }
                }
            }
            if (contactState.data.ops.isNotEmpty()) CurodavSectionHeader(tr(R.string.contacts))
            contactState.data.ops.forEach { op ->
                WaitingRow(op.title.ifBlank { tr(R.string.a_contact) }, op.problem, tr(R.string.will_be_sent)) {
                    if (op.problem.isNotEmpty() && !op.gone) TextButton({ contacts.retry(op.id) }) { Text(tr(R.string.try_again)) }
                    TextButton({ contacts.discard(op.id) }) { Text(tr(R.string.discard)) }
                }
            }
            if (taskState.pending.isNotEmpty()) CurodavSectionHeader(tr(R.string.tasks_events_and_habits))
            taskState.pending.forEach { op ->
                val what = when (op.kind) { Op.NEW -> tr(R.string.new_task); Op.DAY -> tr(R.string.habit, op.date); Op.EVENT_NEW -> tr(R.string.new_event); Op.EVENT_CHANGE -> tr(R.string.event_changed); Op.EVENT_DELETE -> tr(R.string.event_deleted); Op.HABIT_NEW -> tr(R.string.new_habit); Op.HABIT_CHANGE -> tr(R.string.habit_changed); Op.HABIT_PAUSE -> tr(R.string.habit_paused); Op.HABIT_RESUME -> tr(R.string.habit_resumed); else -> tr(R.string.task_changed) }
                val clash = op.why == Op.CLASH
                WaitingRow(op.title.ifBlank { what }, op.problem, tr(R.string.will_be_sent_2, what), Queue.sides(op)) {
                    if (op.problem.isNotEmpty() && op.why != Op.GONE) TextButton({ tasks.useMine(op.id) }) { Text(tr(if (clash) R.string.keep_the_phones else R.string.try_again)) }
                    TextButton({ tasks.discard(op.id) }) { Text(tr(if (clash) R.string.keep_the_webs else R.string.discard)) }
                }
            }
            if (unsent.isNotEmpty() || snapshot.edits.isNotEmpty()) CurodavSectionHeader(tr(R.string.notes_and_library))
            unsent.forEach { n ->
                ListItem(headlineContent = { Text(n.meta.title.ifBlank { tr(R.string.untitled) }) }, supportingContent = { Text(n.problem.ifEmpty { tr(R.string.will_be_sent) }) },
                    modifier = Modifier.clickable { mini.go(Place.Notes); notes.show(NoteScreen.Editor(n.uid)) })
            }
            snapshot.edits.forEach { e ->
                ListItem(headlineContent = { Text(e.fields["title"]?.toString()?.trim('"') ?: e.fields["name"]?.toString()?.trim('"') ?: e.kind) },
                    supportingContent = { Text(e.problem.ifEmpty { tr(R.string.will_be_sent) }) },
                    modifier = Modifier.clickable { mini.go(Place.Notes); notes.show(if (e.kind == "source") NoteScreen.SourceView(e.uid) else NoteScreen.EntryView(e.uid)) })
            }
        }
    }
}

/** A waiting change: what it is, how it stands, both versions when it was changed in two places, and what can be done. */
@Composable
private fun WaitingRow(title: String, problem: String, waiting: String, sides: Pair<String, String>? = null, buttons: @Composable () -> Unit) {
    ListItem(headlineContent = { Text(title) }, supportingContent = {
        Column {
            Text(problem.ifEmpty { waiting }, color = if (problem.isEmpty()) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.error)
            if (sides != null) {
                Text(tr(R.string.on_this_phone_2, sides.first))
                Text(tr(R.string.on_the_web, sides.second))
            }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) { buttons() }
        }
    })
}

/** Everything this phone made that the server does not have yet, by name; signing out loses it. */
@Composable
internal fun miniWaiting(tasks: TasksViewModel, notes: NotesViewModel, files: FilesViewModel, contacts: ContactsViewModel): List<String> {
    val contactState by contacts.state.collectAsState()
    val taskState by tasks.state.collectAsState()
    val snapshot by notes.store.snapshot.collectAsState()
    val fileState by files.state.collectAsState()
    return taskState.pending.map { it.title.ifBlank { tr(R.string.a_task) } } + fileState.queued.map { it.title } + snapshot.unsent().map { it.meta.title.ifBlank { tr(R.string.untitled) } } +
        snapshot.edits.map { tr(R.string.a_change_to, it.kind) } + contactState.data.ops.map { it.title.ifBlank { tr(R.string.a_contact) } }
}

/** Signing out of Mini, for Settings and the avatar menu. */
internal fun miniSignOut(mini: MiniViewModel, tasks: TasksViewModel, notes: NotesViewModel, files: FilesViewModel, contacts: ContactsViewModel, unsent: Int) =
    CurodavSignOut(tr(R.string.the_server_the_token_and_its_copy_of_your), unsent) {
        tasks.disconnect(); contacts.disconnect(); files.removeAllSaved(); files.disconnect(); notes.disconnect(); mini.disconnected()
    }

@Composable
private fun SettingsScreen(state: MiniState, mini: MiniViewModel, tasks: TasksViewModel, notes: NotesViewModel, files: FilesViewModel, contacts: ContactsViewModel, back: () -> Unit) {
    val appearance by mini.appearance.flow.collectAsState()
    val waiting = miniWaiting(tasks, notes, files, contacts)
    val pages = listOf(
        CurodavSettingsPage(tr(R.string.calendar_and_reminders), Icons.Outlined.Event, tr(R.string.week_start_agenda_reminders)) { TasksSettings(tasks) },
        CurodavSettingsPage(tr(R.string.notes), Icons.Outlined.Description, tr(R.string.tag_for_new_notes_journal_reminder_pictures)) { NotesSettings(notes) },
        CurodavSettingsPage(tr(R.string.files), Icons.Outlined.Folder, tr(R.string.order_view_files_saved_on_this_phone)) { FilesSettings(files) },
        CurodavSettingsPage(tr(R.string.contacts_and_calendar_in_android), Icons.Outlined.PhoneAndroid, tr(R.string.your_contacts_and_events_in_the_phones_own)) { PhoneSettings(contacts) },
    )
    CurodavSettingsScreen(back, miniApp(), state.connection, appearance.theme, { v -> mini.appearance.update { it.copy(theme = v) } },
        miniSignOut(mini, tasks, notes, files, contacts, waiting.size), pages = pages, dynamicColor = appearance.dynamicColor,
        onDynamicColor = { v -> mini.appearance.update { it.copy(dynamicColor = v) } },
        sync = CurodavSettingsSection(if (waiting.isEmpty()) tr(R.string.everything_is_on_the_server) else tr(R.string.changes_waiting, waiting.size)) {
            CurodavValueRow(tr(R.string.changes_waiting_2), if (waiting.isEmpty()) tr(R.string.none) else tr(R.string.not_yet_on_the_server, waiting.size)) { mini.open(MorePage.Changes) }
            CurodavValueRow(tr(R.string.send_and_read_again_now), tr(R.string.tasks_notes_files_and_contacts)) { tasks.refresh(); notes.refresh(); files.refreshAll(); contacts.refresh() }
        })
}

@Composable
private fun AboutScreen(state: MiniState, back: () -> Unit) = CurodavAboutScreen(miniApp(), state.connection?.baseUrl.orEmpty(), back)
