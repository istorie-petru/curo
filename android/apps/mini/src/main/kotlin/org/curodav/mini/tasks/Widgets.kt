package org.curodav.mini.tasks

import org.curodav.mini.MainActivity
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.update
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.glance.GlanceId
import androidx.glance.GlanceModifier
import androidx.glance.GlanceTheme
import androidx.glance.action.Action
import androidx.glance.action.ActionParameters
import androidx.glance.action.actionParametersOf
import androidx.glance.action.clickable
import androidx.glance.appwidget.GlanceAppWidget
import androidx.glance.appwidget.GlanceAppWidgetReceiver
import androidx.glance.appwidget.SizeMode
import androidx.glance.appwidget.action.ActionCallback
import androidx.glance.appwidget.action.actionRunCallback
import androidx.glance.appwidget.action.actionStartActivity
import androidx.glance.appwidget.cornerRadius
import androidx.glance.appwidget.provideContent
import androidx.glance.appwidget.updateAll
import androidx.glance.background
import androidx.glance.layout.Alignment
import androidx.glance.layout.Box
import androidx.glance.layout.Column
import androidx.glance.layout.Row
import androidx.glance.layout.Spacer
import androidx.glance.layout.fillMaxSize
import androidx.glance.layout.fillMaxWidth
import androidx.glance.layout.height
import androidx.glance.layout.padding
import androidx.glance.layout.size
import androidx.glance.layout.width
import androidx.glance.text.FontWeight
import androidx.glance.text.Text
import androidx.glance.text.TextAlign
import androidx.glance.text.TextStyle
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.curodav.design.CurodavWidgetTheme
import org.curodav.design.WidgetCheckRow
import org.curodav.design.WidgetEmpty
import org.curodav.design.WidgetIconButton
import org.curodav.design.WidgetLead
import org.curodav.design.WidgetLine
import org.curodav.design.WidgetPanel
import org.curodav.design.WidgetRow
import org.curodav.design.WidgetSizes
import org.curodav.design.WidgetStep
import org.curodav.design.WidgetTitle
import org.curodav.design.widgetStep
import org.curodav.mini.tasks.data.Agenda
import org.curodav.mini.tasks.data.Data
import org.curodav.mini.tasks.data.Dates
import org.curodav.sdk.ConnectionStore
import org.curodav.sdk.CurodavClient
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.format.TextStyle as DayStyle
import java.util.Locale
import org.curodav.design.CurodavWords
import org.curodav.design.tr
import org.curodav.design.trn
import org.curodav.mini.R

/** The last tick made in a widget: what it was, and the status or amount before it, so Undo can put that back. */
@kotlinx.serialization.Serializable
data class LastTick(val habit: Boolean, val uid: String, val text: String, val before: String, val at: Long) {
    /** Undo is offered for ten seconds, as inside the app. */
    fun shown(now: Long) = now - at in 0 until SHOWN

    companion object { const val SHOWN = 10_000L }
}

/** Kept on the phone, as the app may be gone between a tick and its Undo. */
internal object LastTicks {
    private fun prefs(context: Context) = context.applicationContext.getSharedPreferences("widget_ticks", Context.MODE_PRIVATE)
    fun load(context: Context): LastTick? = prefs(context).getString("last", null)?.let { runCatching { kotlinx.serialization.json.Json.decodeFromString(LastTick.serializer(), it) }.getOrNull() }
    fun clear(context: Context) = prefs(context).edit().remove("last").apply()

    fun save(context: Context, tick: LastTick) {
        prefs(context).edit().putString("last", kotlinx.serialization.json.Json.encodeToString(LastTick.serializer(), tick)).apply()
        // Drawn once more when its time is over, which takes Undo away.
        val app = context.applicationContext
        CoroutineScope(Dispatchers.Default).launch { kotlinx.coroutines.delay(LastTick.SHOWN); Widgets.refresh(app) }
    }
}

/** The tick just made, for as long as it can be taken back. */
@Composable
private fun undoable(context: Context): LastTick? {
    val version by Widgets.version.collectAsState()
    return remember(version) { LastTicks.load(context)?.takeIf { it.shown(System.currentTimeMillis()) } }
}

@Composable
private fun UndoLine(tick: LastTick) {
    Row(GlanceModifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Column(GlanceModifier.defaultWeight()) { WidgetLine(tick.text, secondary = true, size = 12.sp) }
        Text(tr(R.string.undo), GlanceModifier.clickable(actionRunCallback<UndoTick>()).padding(horizontal = 8.dp, vertical = 4.dp), maxLines = 1,
            style = TextStyle(color = GlanceTheme.colors.primary, fontSize = 13.sp, fontWeight = FontWeight.Bold))
    }
}

/** The agenda, month and habit widgets read the offline copy and are drawn again after every sync and every change. */
object Widgets {
    /** A widget still on screen redraws from the newest copy when this moves. */
    val version = MutableStateFlow(0)

    fun refresh(context: Context) {
        val app = context.applicationContext
        version.update { it + 1 }
        CoroutineScope(Dispatchers.Default).launch { runCatching { AgendaWidget().updateAll(app); MonthWidget().updateAll(app); HabitsWidget().updateAll(app); TodayWidget().updateAll(app) } }
    }
}

private fun open(context: Context, what: String): Action = actionStartActivity(
    Intent(context, MainActivity::class.java).setAction(Intent.ACTION_VIEW).setData(Uri.parse("curo-productivity://$what")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))

private fun cached(context: Context): Data? = if (ConnectionStore(context).load() == null) null else PhoneReminders.data(context)

@Composable
private fun latest(context: Context): Data? {
    val version by Widgets.version.collectAsState()
    return remember(version) { cached(context) }
}

/** One line of the agenda: an event or a task, with when it happens ("All day" for an event without a time, empty for a task without one). */
private data class Entry(val day: LocalDate, val lead: String, val title: String, val task: String? = null, val sort: String)

private fun entries(data: Data, from: LocalDate, days: Int, now: LocalDateTime): List<Entry> = (0 until days).flatMap { i ->
    val day = from.plusDays(i.toLong())
    val events = Agenda.eventsOn(data.events, day).filter { e ->
        // Today, what has ended is gone; all-day events stay all day.
        day != now.toLocalDate() || e.all_day || (Dates.time(e.end_at) ?: Dates.time(e.start_at))?.let { day.atTime(it) >= now } != false
    }.map { e ->
        val time = Dates.time(e.start_at)?.takeIf { !e.all_day && Dates.date(e.start_at) == day }
        Entry(day, time?.let(Dates::clock) ?: tr(R.string.all_day), e.title.ifBlank { tr(R.string.event) }, sort = time?.let(Dates::clock) ?: "00:00")
    }
    val tasks = Agenda.tasksOn(data.tasks.filter { !it.finished }, day).map { t ->
        Entry(day, Dates.time(t.due_at)?.let(Dates::clock).orEmpty(), t.title.ifBlank { tr(R.string.task) }, t.uid, Dates.time(t.due_at)?.let(Dates::clock) ?: "99:99")
    }
    (events + tasks).sortedBy { it.sort }
}

/** Events show their time in the first column; tasks show a tick box there, and their time, if any, at the end. */
@Composable
private fun EntryLine(context: Context, e: Entry) {
    if (e.task == null) WidgetRow(e.lead, e.title, open(context, "agenda"), leadWidth = WidgetLead)
    else WidgetCheckRow(false, e.title, actionRunCallback<TickTask>(actionParametersOf(TickTask.Uid to e.task)), trailing = e.lead)
}

/** Today's agenda: the next thing when small, then today, then today and the days after with tick boxes. */
class AgendaWidget : GlanceAppWidget() {
    override val sizeMode = SizeMode.Responsive(WidgetSizes.all)

    override suspend fun provideGlance(context: Context, id: GlanceId) {
        provideContent { CurodavWidgetTheme(org.curodav.design.CurodavApp.Mini) { WidgetPanel(open(context, "agenda")) { Content(context, latest(context)) } } }
    }

    @Composable
    private fun Content(context: Context, data: Data?) {
        if (data == null) { WidgetEmpty(tr(R.string.open_curodav_mini_to_connect)); return }
        val now = LocalDateTime.now()
        val today = now.toLocalDate()
        val step = widgetStep()
        val upcoming = entries(data, today, 7, now)
        val next = upcoming.firstOrNull()
        val undo = undoable(context)
        when (step) {
            WidgetStep.Tiny -> Column(GlanceModifier.fillMaxSize(), verticalAlignment = Alignment.CenterVertically, horizontalAlignment = Alignment.CenterHorizontally) {
                // Never the bare date: that is the Month widget's face, and a resized agenda must still read as the agenda.
                val head = when {
                    next == null -> tr(R.string.free)
                    next.day == today && next.lead.length == 5 -> next.lead
                    next.day == today -> tr(R.string.today)
                    else -> CurodavWords.day(next.day.dayOfWeek, DayStyle.SHORT)
                }
                Text(head, maxLines = 1, style = TextStyle(color = GlanceTheme.colors.primary, fontSize = 16.sp, fontWeight = FontWeight.Bold))
                WidgetLine(next?.title ?: tr(R.string.this_week_3), secondary = true, size = 11.sp)
            }
            WidgetStep.Wide, WidgetStep.Long -> Column(GlanceModifier.fillMaxSize(), verticalAlignment = Alignment.CenterVertically) {
                if (undo != null) UndoLine(undo)
                else if (next == null) WidgetLine(tr(R.string.nothing_ahead_this_week), secondary = true)
                else { WidgetTitle(if (next.day == today) tr(R.string.next) else Dates.day(next.day, today)); EntryLine(context, next) }
            }
            else -> Column(GlanceModifier.fillMaxSize()) {
                Row(GlanceModifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Column(GlanceModifier.defaultWeight()) {
                        WidgetTitle(CurodavWords.date(today, "EEEE d MMMM"))
                        val late = Agenda.overdue(data.tasks.filter { !it.finished }, today).size
                        if (late > 0 && step != WidgetStep.Small) WidgetLine(trn(R.plurals.n_overdue_tasks, late), secondary = true, size = 11.sp)
                    }
                    if (step != WidgetStep.Small) WidgetIconButton(org.curodav.design.R.drawable.widget_add, tr(R.string.new_task_or_event), open(context, "new"))
                }
                Spacer(GlanceModifier.height(6.dp))
                if (undo != null) UndoLine(undo)
                val rows = when (step) { WidgetStep.Small -> 3; WidgetStep.Medium -> 3; WidgetStep.Tall -> 6; else -> 10 } - (if (undo != null) 1 else 0)
                val shown = if (step == WidgetStep.Full) upcoming else upcoming.filter { it.day == today }.ifEmpty { upcoming }
                if (shown.isEmpty()) WidgetLine(tr(R.string.nothing_ahead_this_week), secondary = true)
                var day: LocalDate? = null
                shown.take(rows).forEach { e ->
                    if (e.day != day && (e.day != today || day != null)) WidgetLine(Dates.day(e.day, today), secondary = true, size = 11.sp)
                    day = e.day
                    EntryLine(context, e)
                }
                if (shown.size > rows) WidgetLine(tr(R.string.and_more, shown.size - rows), secondary = true, size = 11.sp)
            }
        }
    }
}

/** The month: today's date when small, the week with marks, then the whole month with a mark on each busy day. */
class MonthWidget : GlanceAppWidget() {
    override val sizeMode = SizeMode.Responsive(WidgetSizes.all)

    override suspend fun provideGlance(context: Context, id: GlanceId) {
        val sundayFirst = context.getSharedPreferences("settings_tasks", Context.MODE_PRIVATE).getBoolean("sunday", false)
        provideContent { CurodavWidgetTheme(org.curodav.design.CurodavApp.Mini) { WidgetPanel(open(context, "agenda")) { Month(context, latest(context), sundayFirst) } } }
    }

    @Composable
    private fun Month(context: Context, data: Data?, sundayFirst: Boolean) {
        val today = LocalDate.now()
        val busy = { day: LocalDate -> data != null && (Agenda.eventsOn(data.events, day).isNotEmpty() || Agenda.tasksOn(data.tasks.filter { !it.finished }, day).isNotEmpty()) }
        val counts = data?.let { trn(R.plurals.n_events, Agenda.eventsOn(it.events, today).size) + ", " + trn(R.plurals.n_tasks, Agenda.tasksOn(it.tasks.filter { t -> !t.finished }, today).size) } ?: ""
        val first = if (sundayFirst) 7 else 1
        when (val step = widgetStep()) {
            WidgetStep.Tiny, WidgetStep.Small -> Column(GlanceModifier.fillMaxSize(), verticalAlignment = Alignment.CenterVertically, horizontalAlignment = Alignment.CenterHorizontally) {
                WidgetLine(CurodavWords.day(today.dayOfWeek, DayStyle.SHORT), secondary = true, size = 11.sp)
                Text("${today.dayOfMonth}", style = TextStyle(color = GlanceTheme.colors.primary, fontSize = if (step == WidgetStep.Tiny) 22.sp else 40.sp, fontWeight = FontWeight.Bold))
                if (step == WidgetStep.Small) { WidgetLine(CurodavWords.month(today.month), size = 12.sp); WidgetLine(counts, secondary = true, size = 11.sp) }
            }
            // In one row it stays a calendar: today's date in its circle, or the whole week, so it never reads like the agenda.
            WidgetStep.Wide -> Row(GlanceModifier.fillMaxSize(), verticalAlignment = Alignment.CenterVertically) {
                Box(GlanceModifier.size(30.dp).cornerRadius(15.dp).background(GlanceTheme.colors.primary), contentAlignment = Alignment.Center) {
                    Text("${today.dayOfMonth}", style = TextStyle(color = GlanceTheme.colors.onPrimary, fontSize = 13.sp, fontWeight = FontWeight.Bold))
                }
                Column(GlanceModifier.defaultWeight().padding(start = 8.dp)) {
                    WidgetLine(CurodavWords.day(today.dayOfWeek, DayStyle.FULL), size = 12.sp)
                    WidgetLine(CurodavWords.month(today.month), secondary = true, size = 11.sp)
                }
            }
            WidgetStep.Long -> Box(GlanceModifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                val start = today.minusDays(((today.dayOfWeek.value - first + 7) % 7).toLong())
                Week(context, (0..6).map { start.plusDays(it.toLong()) }, today, today.month.value, busy, false, circle = 22.dp)
            }
            WidgetStep.Medium -> Column(GlanceModifier.fillMaxSize(), verticalAlignment = Alignment.CenterVertically, horizontalAlignment = Alignment.CenterHorizontally) {
                WidgetTitle(CurodavWords.date(today, "MMMM yyyy"))
                Spacer(GlanceModifier.height(6.dp))
                val start = today.minusDays(((today.dayOfWeek.value - first + 7) % 7).toLong())
                Week(context, (0..6).map { start.plusDays(it.toLong()) }, today, today.month.value, busy, true)
                Spacer(GlanceModifier.height(6.dp))
                WidgetLine(counts, secondary = true, size = 12.sp)
            }
            else -> Column(GlanceModifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally) {
                WidgetTitle(CurodavWords.date(today, "MMMM yyyy"))
                Spacer(GlanceModifier.height(4.dp))
                val firstOfMonth = today.withDayOfMonth(1)
                val start = firstOfMonth.minusDays(((firstOfMonth.dayOfWeek.value - first + 7) % 7).toLong())
                val weeks = ((today.lengthOfMonth() + (firstOfMonth.toEpochDay() - start.toEpochDay()).toInt() + 6) / 7)
                Row(GlanceModifier.fillMaxWidth()) {
                    (0..6).forEach { i ->
                        Text(CurodavWords.day(start.plusDays(i.toLong()).dayOfWeek, DayStyle.NARROW), GlanceModifier.defaultWeight(),
                            style = TextStyle(color = GlanceTheme.colors.onSurfaceVariant, fontSize = 11.sp, textAlign = TextAlign.Center))
                    }
                }
                // The weeks share the height, so a taller widget spreads the month instead of leaving space below.
                (0 until weeks).forEach { w -> Box(GlanceModifier.fillMaxWidth().defaultWeight(), contentAlignment = Alignment.Center) {
                    Week(context, (0..6).map { start.plusDays((w * 7 + it).toLong()) }, today, today.month.value, busy, false) } }
            }
        }
    }

    @Composable
    private fun Week(context: Context, days: List<LocalDate>, today: LocalDate, month: Int, busy: (LocalDate) -> Boolean, names: Boolean, circle: Dp = 26.dp) {
        Row(GlanceModifier.fillMaxWidth()) {
            days.forEach { day ->
                // The same room above the number as the mark takes below, so the numbers sit in the middle of their row.
                Column(GlanceModifier.defaultWeight().padding(top = if (names) 0.dp else 4.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                    if (names) Text(CurodavWords.day(day.dayOfWeek, DayStyle.NARROW), style = TextStyle(color = GlanceTheme.colors.onSurfaceVariant, fontSize = 11.sp))
                    val isToday = day == today
                    Box(GlanceModifier.size(circle).cornerRadius(circle / 2).let { if (isToday) it.background(GlanceTheme.colors.primary) else it },
                        contentAlignment = Alignment.Center) {
                        Text("${day.dayOfMonth}", style = TextStyle(fontSize = 12.sp, fontWeight = if (isToday) FontWeight.Bold else FontWeight.Normal,
                            color = when { isToday -> GlanceTheme.colors.onPrimary; day.monthValue != month -> GlanceTheme.colors.outline; else -> GlanceTheme.colors.onSurface }))
                    }
                    Box(GlanceModifier.size(4.dp).cornerRadius(2.dp).let { if (busy(day)) it.background(GlanceTheme.colors.tertiary) else it }) {}
                }
            }
        }
    }
}

/** Today's habits with a tick each; an amount counts one more. */
class HabitsWidget : GlanceAppWidget() {
    override val sizeMode = SizeMode.Responsive(WidgetSizes.all)

    override suspend fun provideGlance(context: Context, id: GlanceId) {
        provideContent { CurodavWidgetTheme(org.curodav.design.CurodavApp.Mini) { WidgetPanel(open(context, "habits")) { Content(context, latest(context)) } } }
    }

    @Composable
    private fun Content(context: Context, data: Data?) {
        if (data == null) { WidgetEmpty(tr(R.string.open_curodav_mini_to_connect)); return }
        val habits = data.habits.filter { !it.paused_today && !it.is_avoid && (it.due_today || it.done_today) }.sortedWith(compareBy({ it.done_today }, { it.title.lowercase() }))
        val done = habits.count { it.done_today }
        val step = widgetStep()
        val undo = undoable(context)
        if (step == WidgetStep.Tiny) Column(GlanceModifier.fillMaxSize(), verticalAlignment = Alignment.CenterVertically, horizontalAlignment = Alignment.CenterHorizontally) {
            Text("$done/${habits.size}", style = TextStyle(color = GlanceTheme.colors.primary, fontSize = 18.sp, fontWeight = FontWeight.Bold))
            WidgetLine(tr(R.string.tiny_habits), secondary = true, size = 11.sp)
        } else Column(GlanceModifier.fillMaxSize()) {
            WidgetTitle(if (habits.isEmpty()) tr(R.string.habits) else tr(R.string.habits_of, done, habits.size))
            if (undo != null) UndoLine(undo)
            else if (habits.isEmpty()) WidgetLine(tr(R.string.nothing_due_today), secondary = true)
            val rows = when (step) { WidgetStep.Wide, WidgetStep.Long -> 1; WidgetStep.Small, WidgetStep.Medium -> 3; WidgetStep.Tall -> 7; else -> 10 } - (if (undo != null) 1 else 0)
            habits.take(rows).forEach { h ->
                val tick = actionRunCallback<TickHabit>(actionParametersOf(TickHabit.Uid to h.uid))
                // An amount not reached yet shows how far it is; a tap counts one more.
                if (h.is_quantity && !h.done_today) WidgetRow("${habitAmount(h.today_value)}/${habitAmount(h.target)}", h.title, tick, leadWidth = WidgetLead)
                else WidgetCheckRow(h.done_today, h.title, tick)
            }
            if (habits.size > rows && rows > 0) WidgetLine(tr(R.string.and_more, habits.size - rows), secondary = true, size = 11.sp)
        }
    }
}

/**
 * The whole day in one widget: what is left of today's events, the tasks due (late ones first, marked) and the habits
 * still to do, each ticked where it stands. Tiny shows how much is left; a line shows the next thing and the counts.
 */
class TodayWidget : GlanceAppWidget() {
    override val sizeMode = SizeMode.Responsive(WidgetSizes.all)

    override suspend fun provideGlance(context: Context, id: GlanceId) {
        provideContent { CurodavWidgetTheme(org.curodav.design.CurodavApp.Mini) { WidgetPanel(open(context, "agenda")) { Content(context, latest(context)) } } }
    }

    @Composable
    private fun Content(context: Context, data: Data?) {
        if (data == null) { WidgetEmpty(tr(R.string.open_curodav_mini_to_connect)); return }
        val now = LocalDateTime.now()
        val today = now.toLocalDate()
        val open = data.tasks.filter { !it.finished }
        val events = entries(data, today, 1, now).filter { it.task == null }
        val late = Agenda.overdue(open, today).map { t -> Entry(today, tr(R.string.widget_late), t.title.ifBlank { tr(R.string.task) }, t.uid, "") }
        val due = entries(data, today, 1, now).filter { it.task != null }
        val tasks = late + due.filter { d -> late.none { it.task == d.task } }
        val habits = data.habits.filter { !it.paused_today && !it.is_avoid && it.due_today && !it.done_today }.sortedBy { it.title.lowercase() }
        val left = events.size + tasks.size + habits.size
        val undo = undoable(context)
        val step = widgetStep()
        val counts = listOfNotNull(
            events.size.takeIf { it > 0 }?.let { trn(R.plurals.n_events, it) },
            tasks.size.takeIf { it > 0 }?.let { trn(R.plurals.n_tasks, it) },
            habits.size.takeIf { it > 0 }?.let { trn(R.plurals.n_habits, it) },
        ).joinToString(", ").ifEmpty { tr(R.string.nothing_left_today) }
        when (step) {
            WidgetStep.Tiny -> Column(GlanceModifier.fillMaxSize(), verticalAlignment = Alignment.CenterVertically, horizontalAlignment = Alignment.CenterHorizontally) {
                if (left == 0) WidgetLine(tr(R.string.all_done), secondary = true, size = 12.sp)
                else {
                    Text("$left", style = TextStyle(color = GlanceTheme.colors.primary, fontSize = 18.sp, fontWeight = FontWeight.Bold))
                    WidgetLine(tr(R.string.widget_left), secondary = true, size = 11.sp)
                }
            }
            WidgetStep.Wide, WidgetStep.Long -> Column(GlanceModifier.fillMaxSize(), verticalAlignment = Alignment.CenterVertically) {
                val next = events.firstOrNull() ?: tasks.firstOrNull()
                WidgetTitle(next?.let { "${if (it.task == null) it.lead else tr(R.string.task)} · ${it.title}" } ?: habits.firstOrNull()?.title ?: tr(R.string.today))
                if (undo != null) UndoLine(undo) else WidgetLine(counts, secondary = true, size = 12.sp)
            }
            else -> Column(GlanceModifier.fillMaxSize()) {
                Row(GlanceModifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Column(GlanceModifier.defaultWeight()) {
                        WidgetTitle(CurodavWords.date(today, if (step == WidgetStep.Small) "EEE d MMM" else "EEEE d MMMM"))
                        if (step != WidgetStep.Small) WidgetLine(counts, secondary = true, size = 11.sp)
                    }
                    if (step != WidgetStep.Small) WidgetIconButton(org.curodav.design.R.drawable.widget_add, tr(R.string.new_task_or_event), open(context, "new"))
                }
                Spacer(GlanceModifier.height(6.dp))
                if (undo != null) UndoLine(undo)
                else if (left == 0) WidgetLine(tr(R.string.nothing_left_today), secondary = true)
                var rows = when (step) { WidgetStep.Small, WidgetStep.Medium -> 3; WidgetStep.Tall -> 6; else -> 10 } - (if (undo != null) 1 else 0)
                val shown = rows
                // Events first, as they keep their time; then tasks, then habits.
                events.take(rows).forEach { EntryLine(context, it) }
                rows -= minOf(rows, events.size)
                tasks.take(rows).forEach { t ->
                    WidgetCheckRow(false, t.title, actionRunCallback<TickTask>(actionParametersOf(TickTask.Uid to t.task!!)), trailing = t.lead)
                }
                rows -= minOf(rows, tasks.size)
                habits.take(rows).forEach { h ->
                    val tick = actionRunCallback<TickHabit>(actionParametersOf(TickHabit.Uid to h.uid))
                    if (h.is_quantity) WidgetRow("${habitAmount(h.today_value)}/${habitAmount(h.target)}", h.title, tick, leadWidth = WidgetLead) else WidgetCheckRow(false, h.title, tick)
                }
                if (left > shown) WidgetLine(tr(R.string.and_more, left - shown), secondary = true, size = 11.sp)
            }
        }
    }
}

/** An amount short enough for the first column: 2000 is "2k", 1500 is "1.5k". */
internal fun habitAmount(v: Double): String = when {
    v >= 1000 -> "%.1f".format(Locale.ENGLISH, v / 1000).removeSuffix(".0") + "k"
    v == Math.floor(v) -> v.toLong().toString()
    else -> "%.1f".format(Locale.ENGLISH, v)
}

/** What one tap adds to an amount: 1 up to a target of 10, then a round tenth of it (2,000 ml goes up by 200). */
internal fun habitStep(target: Double): Double {
    if (target <= 10) return 1.0
    val tenth = target / 10
    val power = Math.pow(10.0, Math.floor(Math.log10(tenth)))
    return listOf(1.0, 2.0, 5.0, 10.0).map { it * power }.first { it >= tenth * 0.75 }
}

/** A tick in a widget is queued on the phone and sent at once when the server is reachable. */
private suspend fun sendNow(context: Context) {
    val connection = ConnectionStore(context).load() ?: return
    Widgets.refresh(context)
    val client = CurodavClient(connection)
    try {
        Pending.send(context, client)
        PhoneReminders.reschedule(context)
    } catch (e: Exception) {
        if (e is kotlinx.coroutines.CancellationException) throw e
    } finally {
        client.close()
        Widgets.refresh(context)
    }
}

class TickTask : ActionCallback {
    override suspend fun onAction(context: Context, glanceId: GlanceId, parameters: ActionParameters) {
        val task = PhoneReminders.data(context).tasks.firstOrNull { it.uid == parameters[Uid] } ?: return
        Pending.change(context, task, JsonObject(mapOf("status" to JsonPrimitive("done"))))
        LastTicks.save(context, LastTick(false, task.uid, tr(R.string.done_2, task.title), task.status, System.currentTimeMillis()))
        sendNow(context)
    }

    companion object { val Uid = ActionParameters.Key<String>("uid") }
}

class TickHabit : ActionCallback {
    override suspend fun onAction(context: Context, glanceId: GlanceId, parameters: ActionParameters) {
        val habit = PhoneReminders.data(context).habits.firstOrNull { it.uid == parameters[Uid] } ?: return
        val value = when { habit.is_quantity -> habit.today_value + habitStep(habit.target); habit.done_today -> 0.0; else -> 1.0 }
        Pending.day(context, habit, habit.uid, habit.today, value)
        val text = when { habit.is_quantity -> tr(R.string.of_2, habit.title, habitAmount(value), habitAmount(habit.target)); value > 0 -> tr(R.string.done_2, habit.title); else -> tr(R.string.not_done_2, habit.title) }
        val before = if (habit.is_quantity) habit.today_value else if (habit.done_today) 1.0 else 0.0
        LastTicks.save(context, LastTick(true, habit.uid, text, before.toString(), System.currentTimeMillis()))
        sendNow(context)
    }

    companion object { val Uid = ActionParameters.Key<String>("habit") }
}

/** Puts back what the last tick changed: the task's status, or the habit's amount of today. */
class UndoTick : ActionCallback {
    override suspend fun onAction(context: Context, glanceId: GlanceId, parameters: ActionParameters) {
        val last = LastTicks.load(context) ?: return
        LastTicks.clear(context)
        val data = PhoneReminders.data(context)
        if (last.habit) data.habits.firstOrNull { it.uid == last.uid }?.let { Pending.day(context, it, it.uid, it.today, last.before.toDoubleOrNull() ?: 0.0) }
        else Pending.change(context, data.tasks.firstOrNull { it.uid == last.uid } ?: org.curodav.sdk.TaskItem(last.uid), JsonObject(mapOf("status" to JsonPrimitive(last.before))))
        sendNow(context)
    }
}

class AgendaWidgetReceiver : GlanceAppWidgetReceiver() { override val glanceAppWidget: GlanceAppWidget = AgendaWidget() }
class MonthWidgetReceiver : GlanceAppWidgetReceiver() { override val glanceAppWidget: GlanceAppWidget = MonthWidget() }
class HabitsWidgetReceiver : GlanceAppWidgetReceiver() { override val glanceAppWidget: GlanceAppWidget = HabitsWidget() }
class TodayWidgetReceiver : GlanceAppWidgetReceiver() { override val glanceAppWidget: GlanceAppWidget = TodayWidget() }
