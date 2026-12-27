package org.curodav.mini.tasks

import androidx.compose.foundation.layout.Row
import androidx.compose.material3.FilterChip
import android.content.Intent
import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Logout
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Loop
import androidx.compose.material.icons.filled.Menu
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Today
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.Today
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Snackbar
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.runtime.setValue
import androidx.compose.foundation.lazy.LazyListScope
import org.curodav.design.CurodavSegments
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.colorResource
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp
import org.curodav.design.CurodavScreens
import org.curodav.design.CurodavStatusStrip
import org.curodav.design.CurodavAlertBar
import org.curodav.design.CurodavAlert
import org.curodav.design.AlertKind
import org.curodav.design.CurodavSwap
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.navigationBarsPadding
import org.curodav.design.CurodavBottomBarSlot
import org.curodav.design.CurodavBrandMark
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavChoiceDialog
import org.curodav.design.CurodavConfirmDialog
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavSwitchRow
import org.curodav.design.CurodavTabTopBar
import org.curodav.design.CurodavTopBar
import org.curodav.design.CurodavValueRow
import org.curodav.design.ThemeMode
import org.curodav.design.CurodavScanButton
import org.curodav.design.tr
import org.curodav.mini.R

/** Today, Tasks and Habits, and the screens above them. `bar` is the app's bottom bar, shown at the root. */
@Composable
fun TasksApp(state: UiState, model: TasksViewModel, bar: @Composable (root: Boolean, offline: Boolean, syncing: Boolean) -> Unit) {
    org.curodav.design.CurodavBackHandler(enabled = state.screens.isNotEmpty()) { model.back() }
    val saved = rememberSaveableStateHolder()
    val screen = state.screens.lastOrNull()
    // Wide screens: a task, an event or a habit opens in the right panel beside the list it came from, as on the web.
    val wide = org.curodav.design.curodavWide()
    val panel = state.screens.singleOrNull()?.takeIf { wide }
    val stack = if (panel != null) emptyList() else state.screens
    Scaffold(
        contentWindowInsets = WindowInsets(0),
        snackbarHost = {
            // Notices time themselves in the view model; they wear the shared alert look.
            CurodavSwap(state.notice, key = { it?.id }) { notice ->
                if (notice != null) CurodavAlertBar(CurodavAlert(notice.text, if (notice.undo != null) AlertKind.Undo else AlertKind.Info, notice.undo?.let { tr(R.string.undo) }),
                    onAction = { notice.undo?.invoke() }, onDismiss = model::dismiss)
            }
        },
        bottomBar = { bar(screen == null || panel != null, state.offline, state.syncing || state.saving) },
    ) { pad ->
        CurodavScreens(state.tab to stack, { it.second.size }, { (tab, screens) -> if (screens.isEmpty()) tab else "${screens.size}:${screens.last()}" },
            Modifier.padding(pad).fillMaxSize()) { (tab, screens) ->
            val screen = screens.lastOrNull()
            if (screen == null) org.curodav.design.CurodavListDetail(panel?.let { p -> { androidx.compose.runtime.key(p) { Detail(p, state, model) } } }) {
                saved.SaveableStateProvider(tab.name) {
                    val habits by org.curodav.mini.MiniPlugins.on.collectAsState()
                    val switch = listOf(Tab.Tasks to tr(R.string.tasks), Tab.Habits to tr(R.string.habits)).filter { it.first != Tab.Habits || habits?.contains("habits") != false }.map { (part, name) -> org.curodav.mini.TitleChoice(name, tab == part) { model.tab(part) } }
                    when (tab) {
                        Tab.Agenda -> AgendaTab(state, model)
                        Tab.Tasks -> TasksTab(state, model, switch)
                        Tab.Habits -> if (habits?.contains("habits") == false) TasksTab(state, model, switch) else HabitsTab(state, model, switch)
                    }
                }
            } else androidx.compose.runtime.key(screens.size, screen) { Detail(screen, state, model) }
        }
    }
    state.adding?.let { QuickAddSheet(it, state, model) }
}

@Composable
private fun Detail(screen: Screen, state: UiState, model: TasksViewModel) = when (screen) {
    is Screen.Task -> TaskForm(screen, state, model)
    is Screen.Event -> EventForm(screen, state, model)
    is Screen.HabitDetail -> HabitScreen(screen.uid, state, model)
}

@Composable
fun NewButton(model: TasksViewModel) = ExtendedFloatingActionButton(onClick = { model.add() }, icon = { Icon(Icons.Filled.Add, null) }, text = { Text(tr(R.string.new_text)) })

/** Used when an event has no reminder of its own. */
private val leads get() = listOf(0 to tr(R.string.at_the_start), 5 to tr(R.string.n_5_minutes), 10 to tr(R.string.n_10_minutes), 15 to tr(R.string.n_15_minutes), 30 to tr(R.string.n_30_minutes), 60 to tr(R.string.n_1_hour))

/** The calendar and reminder rows of the app's settings. */
@Composable
fun TasksSettings(model: TasksViewModel) {
    val settings by model.settings.flow.collectAsState()
    var pick by remember { mutableStateOf<String?>(null) }
    CurodavSectionHeader(tr(R.string.calendar))
    CurodavValueRow(tr(R.string.week_starts_on), if (settings.sundayFirst) tr(R.string.sunday) else tr(R.string.monday)) { pick = "week" }
    CurodavValueRow(tr(R.string.agenda_opens_as), settings.defaultView.label) { pick = "view" }
    CurodavSectionHeader(tr(R.string.reminders))
    val context = androidx.compose.ui.platform.LocalContext.current
    var lead by remember { mutableStateOf(PhoneReminders.lead(context)) }
    // Where the server keeps each event's own reminders, an event with none rings never, so there is no lead to choose.
    if (!PhoneReminders.itemReminders(context)) CurodavValueRow(tr(R.string.before_an_event), leads.first { it.first == lead }.second) { pick = "lead" }
    Text(tr(R.string.which_reminders_come_the_morning_digest),
        Modifier.padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Sm), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    if (pick == "lead") CurodavChoiceDialog(tr(R.string.before_an_event), leads, lead, { v -> lead = v; PhoneReminders.setLead(context, v) }, { pick = null })
    when (pick) {
        "week" -> CurodavChoiceDialog(tr(R.string.week_starts_on), listOf(false to tr(R.string.monday), true to tr(R.string.sunday)), settings.sundayFirst, { v -> model.settings.update { it.copy(sundayFirst = v) } }, { pick = null })
        "view" -> CurodavChoiceDialog(tr(R.string.agenda_opens_as), AgendaView.entries.map { it to it.label }, settings.defaultView, { v -> model.settings.update { it.copy(defaultView = v) } }, { pick = null })
    }
}
