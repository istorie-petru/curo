package org.curodav.mini

import org.curodav.design.CurodavAppIdentity
import org.curodav.design.CurodavConnectScreen
import androidx.compose.runtime.SideEffect
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Description
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.Today
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.Description
import androidx.compose.material.icons.outlined.Folder
import androidx.compose.material.icons.outlined.Today
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.colorResource
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.Dp
import org.curodav.design.AskForNotifications
import org.curodav.design.CurodavAction
import org.curodav.design.CurodavBottomBarSlot
import org.curodav.design.CurodavBrandMark
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavScanButton
import org.curodav.design.CurodavSheet
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavStatusStrip
import org.curodav.design.tr
import org.curodav.mini.files.FilesApp
import org.curodav.mini.files.FilesViewModel
import org.curodav.mini.notes.NotesApp
import org.curodav.mini.notes.NotesViewModel
import org.curodav.mini.notes.ordinary
import org.curodav.mini.tasks.TasksApp
import org.curodav.mini.tasks.TasksViewModel
import org.curodav.sdk.Connection
import org.curodav.sdk.Pairing
import org.curodav.mini.files.Tab as FileTab
import org.curodav.mini.notes.Screen as NoteScreen
import org.curodav.mini.notes.Tab as NoteTab
import org.curodav.mini.tasks.Tab as TaskTab

@Composable
fun miniApp() = CurodavAppIdentity("Mini", colorResource(R.color.ic_launcher_background), painterResource(R.drawable.ic_launcher_foreground),
    "Kotlin, Jetpack Compose, Material 3 and Ktor (Apache 2.0), Tiptap, ProseMirror and Prism (MIT)")

@Composable
fun ConnectScreen(state: MiniState, connect: (Connection) -> Unit) {
    val context = LocalContext.current
    CurodavConnectScreen(miniApp(), state.connecting, state.message, if (BuildConfig.DEBUG) "http://10.0.2.2:8464" else "",
        { text -> org.curodav.design.pairAll(context, text)?.also(connect) != null }, { url, token -> connect(Connection(url, token)) })
}

@Composable
fun MiniApp(state: MiniState, mini: MiniViewModel, tasks: TasksViewModel, notes: NotesViewModel, files: FilesViewModel, contacts: org.curodav.mini.contacts.ContactsViewModel) {
    val agenda by tasks.state.collectAsState()
    androidx.compose.runtime.LaunchedEffect(agenda.data.events) { contacts.eventsRead(agenda.data.events) }
    AskForNotifications()
    val taskState by tasks.state.collectAsState()
    val noteState by notes.state.collectAsState()
    val fileState by files.state.collectAsState()
    val fileSettings by files.settings.collectAsState()
    val snapshot by notes.store.snapshot.collectAsState()
    // Back from another part's first screen leads to Today; each part handles its own screens before this.
    // Notebook is a place of Explorer, so back from its first screen goes to Explorer (Curo 6).
    BackHandler(enabled = state.place != Place.Today && state.place != Place.More) {
        if (state.place == Place.Notes) { mini.go(Place.Files); files.selectTab(FileTab.Files) } else { mini.go(Place.Today); tasks.tab(TaskTab.Agenda) }
    }

    fun go(place: Place) {
        when (place) {
            Place.Today -> tasks.tab(TaskTab.Agenda)
            Place.Tasks -> tasks.tab(TaskTab.Tasks)
            Place.Notes -> notes.tab(NoteTab.Explore)
            Place.Files -> if (state.place == Place.Files) files.home() else files.selectTab(FileTab.Files)  // again on Explorer: back to α
            Place.More -> Unit
        }
        mini.go(place)
    }

    // Notes and the tasks wait on the phone; they are counted when they cannot go.
    // Pages read from the answers the phone kept still mean the server is away (AN-11).
    val reachAway by org.curodav.sdk.ServerReach.unreachable.collectAsState()
    val offline = taskState.offline || noteState.offline || fileState.offline || reachAway
    val waiting = if (!offline) 0 else taskState.pending.size + remember(snapshot) { snapshot.unsent().size + snapshot.edits.size }
    // Wide screens: a rail on the left instead of the bottom bar (design-system Adaptive.kt).
    val wide = org.curodav.design.curodavWide()
    val plugins by MiniPlugins.on.collectAsState()
    // Curo 6: Today, Tasks and Explorer; Notebook and its notes are places inside Explorer.
    val places = listOf(Place.Today to (Icons.Filled.Today to Icons.Outlined.Today), Place.Tasks to (Icons.Filled.CheckCircle to Icons.Outlined.CheckCircle),
        Place.Files to (Icons.Filled.Folder to Icons.Outlined.Folder))
    val notebookOn = plugins?.contains("notebook") != false  // Notebook leaves Explorer with the Notebook plugin
    val bar: @Composable (Boolean, Boolean, Boolean) -> Unit = { root, partOffline, syncing ->
        val away = partOffline || waiting > 0
        Column(if (root || !away) Modifier else Modifier.navigationBarsPadding()) {
            CurodavStatusStrip(partOffline, syncing = syncing, waiting = waiting,
                offlineText = if (taskState.page.has || snapshot.notes.isNotEmpty() || fileState.topPage.has) org.curodav.design.CALM_OFFLINE else org.curodav.design.CALM_AWAY,
                onRetry = { tasks.refresh(); notes.refresh(); files.refresh() })
            if (!wide) CurodavBottomBarSlot(root) {
                NavigationBar {
                    places.forEach { (place, icons) ->
                        val here = state.place.onBar == place
                        NavigationBarItem(here, { go(place) }, { Icon(if (here) icons.first else icons.second, null) }, label = { Text(place.label) })
                    }
                }
            }
        }
    }

    // The search at the top of Files also finds tasks, events and contacts in the phone's copy, and opens them where they live.
    val contactState by contacts.state.collectAsState()
    val everything = remember(taskState.data, contactState.data) {
        org.curodav.mini.files.Everything({ q -> Everywhere.find(q, taskState.tasks, taskState.events, contactState.data.items, java.time.LocalDate.now().toString()) }) { hit ->
            when (hit.kind) {
                Hit.Kind.Task -> { go(Place.Tasks); tasks.show(org.curodav.mini.tasks.Screen.Task(hit.uid)) }
                Hit.Kind.Event -> { go(Place.Today); tasks.show(org.curodav.mini.tasks.Screen.Event(hit.uid)) }
                Hit.Kind.Contact -> { mini.page(MorePage.Contacts); contacts.show(hit.uid) }
            }
        }
    }
    var review by rememberSaveable { mutableStateOf(false) }
    val saved = rememberSaveableStateHolder()
    org.curodav.design.CurodavRailFrame(wide, {
        org.curodav.design.CurodavRail(places.map { (place, icons) -> org.curodav.design.CurodavNavItem(place.label, icons.second, icons.first) }, places.indexOfFirst { it.first == (if (state.place == Place.More) state.from else state.place).onBar }) { go(places[it].first) }
    }) {
    Box(Modifier.fillMaxSize()) {
    saved.SaveableStateProvider(state.place.name) {
        when (state.place) {
            Place.Today, Place.Tasks -> TasksApp(taskState, tasks, bar)
            // Notes are files in Collections/Notes: each part leads to the other at the same place.
            Place.Notes -> NotesApp(noteState, notes, bar) { path -> mini.go(Place.Files); files.openFolder(path) }
            Place.Files -> androidx.compose.runtime.CompositionLocalProvider(org.curodav.mini.files.LocalEverything provides everything,
                org.curodav.mini.files.LocalNotebook provides if (!notebookOn) null else org.curodav.mini.files.Notebook(
                    open = { mini.go(Place.Notes); notes.tab(NoteTab.Explore) },
                    journal = { mini.go(Place.Notes); notes.tab(NoteTab.Explore); notes.openWeek() },
                    write = { mini.go(Place.Notes); notes.tab(NoteTab.Explore); notes.quickNote() })) { FilesApp(fileState, fileSettings, files, bar) { item ->
                val note = org.curodav.mini.notes.data.Paths.noteAt(item.path, snapshot.notes.values.map { it.meta })
                if (note != null) { mini.go(Place.Notes); notes.tab(NoteTab.Explore); notes.show(NoteScreen.Editor(note.uid)) }
                note != null
            } }
            Place.More -> MoreApp(state, mini, tasks, notes, files, contacts, bar) { review = true }
        }
    }
    }
    }

    val connection = state.connection
    if (review && connection != null) MiniReview(connection, taskState.tasks, taskState.events, taskState.data.habits, snapshot.notes.values) { review = false }

    state.incoming?.let { incoming ->
        CurodavSheet(tr(R.string.shared_with_curodav), { mini.receive(null) }) {
            fun done(place: Place) { mini.receive(null); mini.go(place) }
            if (incoming.text.isNotBlank() || incoming.pictures) CurodavAction(tr(R.string.put_in_a_note), Icons.Filled.Description) {
                val pictures = if (incoming.pictures) incoming.files.take(20) else emptyList()
                done(Place.Notes); notes.receive(org.curodav.mini.notes.Shared(incoming.text, pictures))
            }
            if (incoming.text.isNotBlank() && incoming.files.isEmpty()) CurodavAction(tr(R.string.make_a_task), Icons.Filled.CheckCircle) {
                done(Place.Tasks); tasks.tab(TaskTab.Tasks); tasks.add(incoming.text.replace('\n', ' ').take(500))
            }
            if (incoming.files.isNotEmpty()) CurodavAction(tr(R.string.save_in_files), Icons.Filled.Folder) { done(Place.Files); files.share(incoming.files) }
        }
    }
}
