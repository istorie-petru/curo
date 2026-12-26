/** Making a habit and changing one on its own page: every change saves by itself, only what is filled shows. */
package org.curodav.mini.tasks

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Remove
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilledTonalIconButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.Dp
import java.time.DayOfWeek
import java.time.LocalDate
import java.time.LocalTime
import java.time.format.TextStyle
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavChoices
import org.curodav.design.CurodavDateDialog
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSheet
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavTimeDialog
import org.curodav.design.CurodavWords
import org.curodav.design.TagColors
import org.curodav.design.tr
import org.curodav.mini.R
import org.curodav.mini.tasks.data.Dates
import org.curodav.mini.tasks.data.HabitRules
import org.curodav.mini.tasks.data.Repeat
import org.curodav.mini.tasks.data.RowRules
import org.curodav.sdk.Habit
import org.curodav.sdk.SpaceInfo

private fun clock(text: String?): LocalTime? = text?.let { Dates.time("2000-01-01T" + it.take(5)) }
private fun words(repeat: Repeat) = if (repeat == Repeat.Week(1)) tr(R.string.once_a_week) else if (repeat is Repeat.Week) tr(R.string.times_a_week, repeat.times) else HabitRules.words(HabitRules.label(repeat))

/** The seven days as round toggles, the week starting as the user set it; habits and repeating tasks and events share it. */
@Composable
internal fun DayCircles(days: Set<DayOfWeek>, sundayFirst: Boolean, onChange: (Set<DayOfWeek>) -> Unit) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        (if (sundayFirst) listOf(DayOfWeek.SUNDAY) + (DayOfWeek.entries - DayOfWeek.SUNDAY) else DayOfWeek.entries).forEach { day ->
            val on = day in days
            Box(Modifier.size(CurodavSpacing.Xl * 1.8f).clip(CircleShape)
                .background(if (on) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceContainerHighest)
                .clickable { onChange(if (on) days - day else days + day) }
                .semantics { contentDescription = CurodavWords.day(day); selected = on }, contentAlignment = Alignment.Center) {
                Text(CurodavWords.day(day, TextStyle.SHORT).take(2), style = MaterialTheme.typography.labelMedium, color = if (on) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

/**
 * How often something repeats, one picker for habits, tasks and events: the kinds each has ("day" every day, "days" chosen
 * days with the day circles under it, and its own others), the one on now, and the days when "days" is on.
 */
@Composable
internal fun RepeatChoices(kinds: List<Pair<String, String>>, now: String, days: Set<DayOfWeek>?, sundayFirst: Boolean, onKind: (String) -> Unit, onDays: (Set<DayOfWeek>) -> Unit) {
    CurodavChoices(tr(R.string.how_often), kinds, now, onKind)
    if (days != null) DayCircles(days, sundayFirst, onDays)
}

/** Every day, chosen days, or some times a week. A rule made on the web that none of these says stays until one is picked. */
@Composable
private fun RepeatPicker(repeat: Repeat, sundayFirst: Boolean, onChange: (Repeat) -> Unit) {
    RepeatChoices(listOf("day" to tr(R.string.every_day), "days" to tr(R.string.chosen_days), "week" to tr(R.string.times_a_week_2)),
        when (repeat) { Repeat.Daily -> "day"; is Repeat.Days -> "days"; is Repeat.Week -> "week"; is Repeat.Other -> "" }, (repeat as? Repeat.Days)?.days, sundayFirst,
        { onChange(when (it) { "day" -> Repeat.Daily; "days" -> repeat as? Repeat.Days ?: Repeat.Days(setOf(LocalDate.now().dayOfWeek)); else -> repeat as? Repeat.Week ?: Repeat.Week(3) }) },
        { onChange(Repeat.Days(it)) })
    when (repeat) {
        is Repeat.Days -> {}
        is Repeat.Week -> Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md)) {
            FilledTonalIconButton({ onChange(Repeat.Week(repeat.times - 1)) }, enabled = repeat.times > 1) { Icon(Icons.Filled.Remove, tr(R.string.fewer_times)) }
            Text(words(repeat), style = MaterialTheme.typography.titleMedium)
            FilledTonalIconButton({ onChange(Repeat.Week(repeat.times + 1)) }, enabled = repeat.times < HabitRules.MAX_TIMES) { Icon(Icons.Filled.Add, tr(R.string.more_times)) }
        }
        is Repeat.Other -> Text(tr(R.string.now, repeat.label), color = MaterialTheme.colorScheme.onSurfaceVariant)
        Repeat.Daily -> {}
    }
}

private val none = CurodavSpacing.Xs * 0

/** One filled detail: its value, a tap to change it, and a cross to take it away. */
@Composable
internal fun Detail(label: String, value: String, inset: Dp = CurodavSpacing.Lg, onRemove: (() -> Unit)? = null, onClick: (() -> Unit)?) {
    Row(Modifier.fillMaxWidth().then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier).heightIn(min = CurodavSpacing.Xl * 2).padding(horizontal = inset), verticalAlignment = Alignment.CenterVertically) {
        Text(label, Modifier.width(CurodavSpacing.Xl * 5), color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(value, Modifier.weight(1f))
        if (onRemove != null) IconButton(onRemove) { Icon(Icons.Filled.Close, tr(R.string.remove_2, label), Modifier.size(CurodavSpacing.Lg), tint = MaterialTheme.colorScheme.onSurfaceVariant) }
    }
}

/** "Add a detail" with the ones not filled yet; nothing when all are. */
@Composable
internal fun AddDetail(missing: List<Pair<String, () -> Unit>>, inset: Dp = CurodavSpacing.Lg) {
    if (missing.isEmpty()) return
    var open by remember { mutableStateOf(false) }
    Box {
        TextButton({ open = true }, contentPadding = PaddingValues(horizontal = inset)) { Text(tr(R.string.add_a_detail)) }
        DropdownMenu(open, { open = false }) { missing.forEach { (name, add) -> DropdownMenuItem({ Text(name) }, { open = false; add() }) } }
    }
}

@Composable
private fun TagChoice(chosen: List<String>, spaces: List<SpaceInfo>, close: () -> Unit, onChange: (List<String>) -> Unit) {
    CurodavSheet(tr(R.string.tags), close) {
        if (spaces.all { it.tags.isEmpty() }) Text(tr(R.string.no_tags_yet_make_them_in_curodav_on_the_web))
        spaces.filter { it.tags.isNotEmpty() }.forEach { space ->
            CurodavSectionHeader(space.name)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                space.tags.forEach { tag -> FilterChip(tag in chosen, { onChange(RowRules.toggle(chosen, tag, spaces)) }, { Text(tag) }) }
            }
        }
    }
}

@Composable
fun NewHabitSheet(state: UiState, model: TasksViewModel, close: () -> Unit) {
    var title by rememberSaveable { mutableStateOf("") }
    var repeat by remember { mutableStateOf<Repeat>(Repeat.Daily) }
    var reminder by remember { mutableStateOf<LocalTime?>(null) }
    var tags by remember { mutableStateOf(emptyList<String>()) }
    var pick by remember { mutableStateOf("") }
    val focus = remember { FocusRequester() }
    val rule = HabitRules.json(repeat)
    val ready = title.isNotBlank() && rule != null && !state.saving
    fun save() {
        if (!ready) return
        model.createHabit(JsonObject(buildMap {
            put("title", JsonPrimitive(title.trim())); put("repeat", rule)
            reminder?.let { put("reminder_time", JsonPrimitive(Dates.clock(it))) }
            if (tags.isNotEmpty()) put("tags", JsonArray(tags.map(::JsonPrimitive)))
        }), close)
    }
    CurodavSheet(tr(R.string.new_habit), close) {
        OutlinedTextField(title, { title = it.take(200) }, Modifier.fillMaxWidth().focusRequester(focus), label = { Text(tr(R.string.name)) }, singleLine = true,
            keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences, imeAction = ImeAction.Done), keyboardActions = KeyboardActions(onDone = { save() }))
        RepeatPicker(repeat, model.settings.flow.value.sundayFirst) { repeat = it }
        reminder?.let { at -> Detail(tr(R.string.reminder), Dates.clock(at), none, { reminder = null }) { pick = "reminder" } }
        if (tags.isNotEmpty()) Detail(if (tags.size == 1) tr(R.string.tag_2) else tr(R.string.tags), tags.joinToString(", "), none, { tags = emptyList() }) { pick = "tags" }
        AddDetail(listOfNotNull(if (reminder == null) tr(R.string.reminder) to { pick = "reminder" } else null, if (tags.isEmpty()) tr(R.string.tag_2) to { pick = "tags" } else null), none)
        // The page's own notices lie under the sheet.
        state.notice?.takeIf { it.undo == null }?.let { Text(it.text, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall) }
        CurodavButton(tr(R.string.done), ::save, enabled = ready)
    }
    LaunchedEffect(Unit) { kotlinx.coroutines.delay(300); runCatching { focus.requestFocus() } }
    if (pick == "reminder") CurodavTimeDialog(reminder ?: LocalTime.of(9, 0), { reminder = it }) { pick = "" }
    if (pick == "tags") TagChoice(tags, state.data.spaces, { pick = "" }) { tags = it }
}

/** The habit's name as the page's heading, typed over in place; it saves a moment after typing stops, and when the field is left. */
@Composable
fun HabitTitle(habit: Habit, model: TasksViewModel) {
    var text by remember(habit.uid) { mutableStateOf(habit.title) }
    var sent by remember(habit.uid) { mutableStateOf(habit.title) }
    // A name changed elsewhere shows, but an answer to the last save never takes away what was typed since.
    LaunchedEffect(habit.title) { if (text.trim() == sent && text.trim() != habit.title) text = habit.title; sent = habit.title }
    val focus = LocalFocusManager.current
    val save by rememberUpdatedState {
        val now = text.trim()
        if (now.isEmpty()) text = sent else if (now != sent) { sent = now; model.changeHabit(habit, "title" to JsonPrimitive(now)) }
    }
    BasicTextField(text, { text = it.replace("\n", "").take(200); if ('\n' in it) focus.clearFocus() },
        Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg).onFocusChanged { if (!it.isFocused) save() }.semantics { contentDescription = tr(R.string.name) },
        textStyle = MaterialTheme.typography.headlineSmall.copy(color = MaterialTheme.colorScheme.onSurface), cursorBrush = SolidColor(MaterialTheme.colorScheme.primary),
        keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences, imeAction = ImeAction.Done), keyboardActions = KeyboardActions(onDone = { focus.clearFocus() }))
    LaunchedEffect(text) { if (text.isNotBlank()) { kotlinx.coroutines.delay(1000); save() } }
    DisposableEffect(habit.uid) { onDispose { save() } }
}

private val colors = listOf("red", "orange", "amber", "green", "teal", "sky", "blue", "indigo", "purple", "pink", "brown", "slate")

@Composable
fun HabitDetails(habit: Habit, state: UiState, model: TasksViewModel) {
    var pick by remember { mutableStateOf("") }
    // A habit to avoid has no days on which it is due and nothing to remind of.
    val plain = !habit.is_avoid
    val repeat = HabitRules.parse(habit.recurrence_label)
    fun remind(at: LocalTime?) = model.changeHabit(habit, "reminder_time" to JsonPrimitive(at?.let(Dates::clock).orEmpty()))
    fun tag(names: List<String>) = model.changeHabit(habit, "tags" to JsonArray(names.map(::JsonPrimitive)))
    fun paint(name: String) = model.changeHabit(habit, "color" to JsonPrimitive(name))
    Column {
        if (plain) Detail(tr(R.string.how_often), words(repeat)) { pick = "repeat" }
        clock(habit.reminder_time)?.let { at -> Detail(tr(R.string.reminder), Dates.clock(at), onRemove = { remind(null) }) { pick = "reminder" } }
        if (habit.tags.isNotEmpty()) Detail(if (habit.tags.size == 1) tr(R.string.tag_2) else tr(R.string.tags), habit.tags.joinToString(", "), onRemove = { tag(emptyList()) }) { pick = "tags" }
        habit.color?.let { name -> Detail(tr(R.string.colour), org.curodav.design.colourName(name), onRemove = { paint("") }) { pick = "color" } }
        AddDetail(listOfNotNull(if (plain && habit.reminder_time.isNullOrBlank()) tr(R.string.reminder) to { pick = "reminder" } else null,
            if (habit.tags.isEmpty()) tr(R.string.tag_2) to { pick = "tags" } else null, if (habit.color == null) tr(R.string.colour) to { pick = "color" } else null))
    }
    when (pick) {
        "repeat" -> {
            var chosen by remember { mutableStateOf(repeat) }
            val close = {
                val rule = HabitRules.json(chosen)
                if (rule != null && HabitRules.label(chosen) != HabitRules.label(repeat)) model.changeHabit(habit, "repeat" to rule)
                pick = ""
            }
            CurodavSheet(habit.title, close) {
                RepeatPicker(chosen, model.settings.flow.value.sundayFirst) { chosen = it }
                CurodavButton(tr(R.string.done), close, enabled = chosen is Repeat.Other || HabitRules.json(chosen) != null)
            }
        }
        "reminder" -> CurodavTimeDialog(clock(habit.reminder_time) ?: LocalTime.of(9, 0), { remind(it) }) { pick = "" }
        "tags" -> TagChoice(habit.tags, state.data.spaces, { pick = "" }) { tag(it) }
        "color" -> CurodavSheet(tr(R.string.colour), { pick = "" }) {
            FlowRow(horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Md)) {
                colors.forEach { name ->
                    Box(Modifier.size(CurodavSpacing.Xl * 2).clip(CircleShape).background(TagColors.of(name)).clickable { paint(name); pick = "" }.semantics { contentDescription = org.curodav.design.colourName(name); selected = name == habit.color },
                        contentAlignment = Alignment.Center) { if (name == habit.color) Icon(Icons.Filled.Check, null, tint = Color.White) }
                }
            }
        }
    }
}

/** Pause, Resume and Archive wait behind the three dots. */
@Composable
fun HabitMenu(habit: Habit, model: TasksViewModel) {
    var open by remember { mutableStateOf(false) }
    var pausing by remember { mutableStateOf(false) }
    Box {
        IconButton({ open = true }) { Icon(Icons.Filled.MoreVert, tr(R.string.more)) }
        DropdownMenu(open, { open = false }) {
            @Composable fun item(label: String, action: () -> Unit) = DropdownMenuItem({ Text(label) }, { open = false; action() })
            if (habit.paused_today) item(tr(R.string.resume)) { model.resumeHabit(habit) }
            else if (!habit.is_avoid) item(tr(R.string.pause_until_a_day)) { pausing = true }
            item(tr(R.string.archive)) { model.back(); model.archiveHabit(habit) }
        }
    }
    // The server keeps a pause with its last day, so the day is asked for; the pause itself starts today.
    if (pausing) CurodavDateDialog(LocalDate.now().plusDays(6), { model.pauseHabit(habit, it) }) { pausing = false }
}
