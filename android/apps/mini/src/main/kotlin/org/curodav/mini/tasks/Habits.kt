package org.curodav.mini.tasks

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.ChevronLeft
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.LocalFireDepartment
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Remove
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import java.time.LocalDate
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavLoading
import org.curodav.design.CurodavMonthGrid
import org.curodav.design.CurodavPage
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavStat
import org.curodav.design.CurodavTick
import org.curodav.design.CurodavTopBar
import org.curodav.design.CurodavWords
import org.curodav.design.DayMark
import org.curodav.design.TagColors
import org.curodav.design.tr
import org.curodav.design.trn
import org.curodav.mini.R
import org.curodav.mini.tasks.data.Dates
import org.curodav.mini.tasks.data.HabitRules
import org.curodav.mini.tasks.data.Op
import org.curodav.sdk.Habit

private fun number(value: Double) = if (value % 1.0 == 0.0) value.toLong().toString() else value.toString()

/** A streak in its own unit: "3 days", "1 week". */
internal fun streak(count: Int, unit: String) = when (unit) {
    "week" -> trn(R.plurals.n_weeks, count); "month" -> trn(R.plurals.n_months, count); else -> trn(R.plurals.n_days, count)
}

/** Today's state in words. */
private fun today(h: Habit): String = when {
    h.paused_today -> tr(R.string.paused) + (h.paused_until?.let { tr(R.string.until) + (Dates.date(it)?.let { d -> Dates.day(d) } ?: it) } ?: "")
    h.is_avoid -> if (h.today_value > 0) tr(R.string.slipped_today) else tr(R.string.clean_today)
    h.is_quantity -> tr(R.string.of, number(h.today_value), number(h.target), h.unit).trim()
    h.is_period -> tr(when (h.streak_unit) { "month" -> R.string.of_this_month; "day" -> R.string.of_today; else -> R.string.of_this_week }, h.period_done, h.period_target)
    h.done_today -> tr(R.string.done_today)
    h.due_today -> tr(R.string.due_today)
    else -> tr(R.string.not_due_today)
}

/** The check, or a stepper for an amount; an avoid habit logs a slip. */
@Composable
private fun Control(h: Habit, model: TasksViewModel) {
    if (h.is_quantity) Row(verticalAlignment = Alignment.CenterVertically) {
        IconButton({ model.setDay(h.uid, h.today, (h.today_value - 1).coerceAtLeast(0.0)) }, enabled = h.today_value > 0) { Icon(Icons.Filled.Remove, tr(R.string.one_less_of, h.title)) }
        Text(number(h.today_value))
        IconButton({ model.setDay(h.uid, h.today, h.today_value + 1) }) { Icon(Icons.Filled.Add, tr(R.string.one_more_of, h.title)) }
    } else if (h.is_avoid) TextButton({ model.check(h) }) { Text(if (h.today_value > 0) "Clear" else tr(R.string.slipped)) }
    else CurodavTick(h.done_today, h.title, { model.check(h) })
}

@Composable
private fun Dot(color: String?) = Box(Modifier.size(CurodavSpacing.Sm).clip(CircleShape).background(if (color == null) MaterialTheme.colorScheme.primary else TagColors.of(color)))

/** The compact row of the agenda. */
@Composable
fun HabitLine(h: Habit, model: TasksViewModel) {
    Row(Modifier.fillMaxWidth().clickable { model.show(Screen.HabitDetail(h.uid)) }.padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Xs),
        horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md), verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(CurodavSpacing.Xl * 2), contentAlignment = Alignment.Center) { Dot(h.color) }
        Column(Modifier.weight(1f)) {
            Text(h.title, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(today(h), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.tertiary)
        }
        Control(h, model)
    }
}

@OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class, androidx.compose.foundation.ExperimentalFoundationApi::class)
@Composable
fun HabitsTab(state: UiState, model: TasksViewModel, switch: List<org.curodav.mini.TitleChoice>) {
    var adding by rememberSaveable { mutableStateOf(false) }
    // The habit and day whose sheet is open.
    var editing by remember { mutableStateOf<Pair<String, String>?>(null) }
    Scaffold(topBar = {
        org.curodav.design.CurodavHeader(tr(R.string.search_tasks), { switch.firstOrNull { it.name == tr(R.string.tasks) }?.pick?.invoke() }, actions = {
            IconButton({ adding = true }) { Icon(Icons.Filled.Add, tr(R.string.new_habit)) }
        }) {
            // The same line as Tasks: its chips lead back there.
            val tasks = switch.firstOrNull { it.name == tr(R.string.tasks) }
            listOf(tr(R.string.today), tr(R.string.upcoming), tr(R.string.all)).forEach { name -> org.curodav.design.CurodavChip(name, false) { tasks?.pick?.invoke() } }
            org.curodav.design.CurodavChip(tr(R.string.habits), true) {}
        }
    }) { pad ->
        CurodavPage(state.page.copy(has = state.page.has || state.pending.isNotEmpty()), model::refresh, tr(R.string.your_habits), Modifier.padding(pad).fillMaxSize()) {
            val habits = state.data.habits.sortedWith(compareBy({ !it.due_today }, { it.title.lowercase() }))
            LazyColumn(Modifier.fillMaxSize()) {
                if (habits.isEmpty()) item { CurodavEmpty(Icons.Filled.LocalFireDepartment, tr(R.string.habits_you_keep_show_here), action = tr(R.string.new_habit)) { adding = true } }
                items(habits, key = { it.uid }) { h ->
                    Column(Modifier.fillMaxWidth().clickable { model.show(Screen.HabitDetail(h.uid)) }.padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Sm)) {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                            Dot(h.color)
                            Column(Modifier.weight(1f)) {
                                Text(h.title, style = MaterialTheme.typography.titleMedium)
                                Text(listOfNotNull(today(h), HabitRules.words(h.recurrence_label)).filter { it.isNotBlank() }.joinToString(" · "), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                            Row(Modifier.semantics(mergeDescendants = true) { contentDescription = tr(R.string.streak, streak(h.current_streak, h.streak_unit)) }, verticalAlignment = Alignment.CenterVertically) {
                                Icon(Icons.Filled.LocalFireDepartment, null, tint = MaterialTheme.colorScheme.tertiary)
                                Text("${h.current_streak}")
                            }
                            Control(h, model)
                        }
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                            h.week.forEach { d ->
                                val date = Dates.date(d.date) ?: return@forEach
                                val scheme = MaterialTheme.colorScheme
                                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                                    Text(CurodavWords.date(date, "EEEEE"), style = MaterialTheme.typography.labelSmall, color = scheme.onSurfaceVariant)
                                    // A yes or no day is ticked by a tap, a long press opens the note; an amount opens its sheet.
                                    Box(Modifier.size(CurodavSpacing.Xl * 1.4f).clip(CircleShape)
                                        .combinedClickable(enabled = !d.future, onLongClick = { editing = h.uid to d.date }) {
                                            if (h.is_quantity) editing = h.uid to d.date else model.setDay(h.uid, d.date, if (d.value > 0) 0.0 else 1.0)
                                        }
                                        .background(if (d.done) scheme.tertiary else if (d.partial) scheme.tertiaryContainer else Color.Transparent)
                                        .border(if (d.date == h.today) CurodavSpacing.Xs / 2 else CurodavSpacing.Xs / 4, if (d.off_day || d.future) scheme.outlineVariant else scheme.outline, CircleShape)
                                        .semantics { contentDescription = "${Dates.day(date)}, ${if (d.done) tr(R.string.day_done) else if (d.partial) tr(R.string.day_partly) else tr(R.string.not_logged)}" },
                                        contentAlignment = Alignment.Center) {
                                        Text("${date.dayOfMonth}", style = MaterialTheme.typography.labelSmall, color = if (d.done) scheme.onTertiary else if (d.future) scheme.outline else scheme.onSurface)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    if (adding) NewHabitSheet(state, model) { adding = false }
    editing?.let { (uid, date) ->
        state.data.habits.firstOrNull { it.uid == uid }?.let { HabitDaySheet(it, date, state, model) { editing = null } } ?: run { editing = null }
    }
}

@Composable
fun HabitScreen(opened: String, state: UiState, model: TasksViewModel) {
    // A habit made offline gets its real name once it is sent, also with its page open.
    val uid = model.resolve(opened)
    val settings by model.settings.flow.collectAsState()
    val full = state.habit?.takeIf { it.uid == uid }
        ?: state.data.habits.firstOrNull { it.uid == uid && uid.startsWith(Op.LOCAL) }
    val habit = full ?: state.data.habits.firstOrNull { it.uid == uid }
    LaunchedEffect(uid) { model.loadHabit(uid) }
    val now = LocalDate.now()
    var month by rememberSaveable { mutableStateOf(now.withDayOfMonth(1).toString()) }
    var selected by rememberSaveable { mutableStateOf(now.toString()) }
    Scaffold(topBar = { CurodavTopBar("", onBack = model::back) { habit?.let { HabitMenu(it, model) } } }) { pad ->
        if (habit == null) { CurodavEmpty(tr(R.string.this_habit_is_no_longer_here), Modifier.padding(pad).fillMaxSize()); return@Scaffold }
        Column(Modifier.padding(pad).fillMaxSize().imePadding().verticalScroll(rememberScrollState())) {
            HabitTitle(habit, model)
            Column(Modifier.padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Sm), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                Text(today(habit), color = MaterialTheme.colorScheme.onSurfaceVariant)
                Row(horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                    CurodavStat(streak(habit.current_streak, habit.streak_unit), tr(R.string.streak_2), Modifier.weight(1f))
                    CurodavStat(streak(habit.longest_streak, habit.streak_unit), tr(R.string.best), Modifier.weight(1f))
                    CurodavStat(habit.strength?.let { "$it%" } ?: tr(R.string.none_yet), tr(R.string.strength), Modifier.weight(1f))
                }
            }
            HabitDetails(habit, state, model)
            if (full == null) { if (!state.offline) CurodavLoading(Modifier.fillMaxWidth().padding(CurodavSpacing.Xl)) else CurodavEmpty(tr(R.string.the_days_of_this_habit_need_the_server), Modifier.fillMaxWidth()); return@Column }
            val days = remember(full.days) { full.days.associateBy { it.date } }
            val shown = LocalDate.parse(month)
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically) {
                IconButton({ month = shown.minusMonths(1).toString() }) { Icon(Icons.Filled.ChevronLeft, tr(R.string.previous_month)) }
                Text(CurodavWords.date(shown, "MMMM yyyy"), style = MaterialTheme.typography.titleMedium)
                IconButton({ month = shown.plusMonths(1).toString() }, enabled = shown.plusMonths(1) <= now) { Icon(Icons.Filled.ChevronRight, tr(R.string.next_month)) }
            }
            val day = LocalDate.parse(selected)
            CurodavMonthGrid(shown, if (settings.sundayFirst) 7 else 1, day, now, { d ->
                val entry = days[d.toString()]
                val value = entry?.value ?: 0.0
                val done = value > 0 && (!full.is_quantity || value >= full.target)
                DayMark(dots = if (entry?.note.isNullOrEmpty()) 0 else 1, filled = done, half = !done && value > 0)
            }) { d ->
                if (d <= now) {
                    // A second tap on the chosen day ticks it.
                    if (d.toString() == selected && !full.is_quantity) model.setDay(uid, selected, if ((days[selected]?.value ?: 0.0) > 0) 0.0 else 1.0)
                    selected = d.toString()
                }
            }
            val entry = days[selected]
            Column(Modifier.padding(CurodavSpacing.Lg), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                Text(Dates.day(day), style = MaterialTheme.typography.titleMedium)
                if (full.is_quantity) {
                    var amount by remember(selected, entry?.value) { mutableStateOf(number(entry?.value ?: 0.0)) }
                    val value = amount.replace(',', '.').toDoubleOrNull()
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                        OutlinedTextField(amount, { amount = it }, label = { Text(tr(R.string.amount_of, number(full.target), full.unit).trim()) }, singleLine = true,
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal), modifier = Modifier.weight(1f))
                        CurodavButton(tr(R.string.set), { value?.let { model.setDay(uid, selected, it) } }, enabled = value != null && value >= 0 && value != (entry?.value ?: 0.0) && !state.saving)
                    }
                } else {
                    val on = (entry?.value ?: 0.0) > 0
                    CurodavButton(if (full.is_avoid) { if (on) tr(R.string.clear_the_slip) else tr(R.string.log_a_slip) } else { if (on) tr(R.string.mark_not_done) else tr(R.string.mark_done) },
                        { model.setDay(uid, selected, if (on) 0.0 else 1.0) }, enabled = !state.saving)
                }
                var note by remember(selected, entry?.note) { mutableStateOf(entry?.note.orEmpty()) }
                OutlinedTextField(note, { note = it.take(500) }, label = { Text(tr(R.string.note_for_this_day)) }, modifier = Modifier.fillMaxWidth())
                if (note != entry?.note.orEmpty()) TextButton({ model.setDay(uid, selected, null, note) { model.say(tr(R.string.note_saved)) } }, enabled = !state.saving) { Text(tr(R.string.save_the_note)) }
            }
        }
    }
}
