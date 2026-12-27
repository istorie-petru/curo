package org.curodav.mini.tasks

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ChevronLeft
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import java.time.LocalDate
import java.time.format.TextStyle
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavWords
import org.curodav.design.TagColors
import org.curodav.design.tr
import org.curodav.design.trn
import org.curodav.mini.R
import org.curodav.mini.tasks.data.Agenda
import org.curodav.mini.tasks.data.Dates
import org.curodav.mini.tasks.data.FourWeeks
import org.curodav.sdk.EventItem
import org.curodav.sdk.SpaceInfo
import org.curodav.sdk.TaskItem

/**
 * Four weeks on a phone (design A, István 2026-12-27), as the web's: four rows of days with coloured dots and lines for all-day
 * events, today in a ring, the picked day filled, and the picked day's items on a card under the grid. A tap picks a day; a
 * tap on the picked day opens it in the list. The arrows move a week.
 */
@Composable
fun FourWeeksView(day: LocalDate, today: LocalDate, first: Int, events: List<EventItem>, tasks: List<TaskItem>, spaces: List<SpaceInfo>, tagColors: Map<String, String>,
                  model: TasksViewModel, go: (LocalDate) -> Unit, openDay: (LocalDate) -> Unit) {
    // The window keeps its own place, so picking a day in its last row does not move it.
    var start by rememberSaveable { mutableStateOf(FourWeeks.window(day, first).first().toString()) }
    val kept = FourWeeks.window(LocalDate.parse(start), first)
    val days = if (day in kept) kept else FourWeeks.window(day, first)
    androidx.compose.runtime.LaunchedEffect(days.first()) { start = days.first().toString() }
    // Today is picked when the view opens, or the first day when today is outside it.
    androidx.compose.runtime.LaunchedEffect(Unit) { val pick = FourWeeks.opening(days, today); if (pick != day) go(pick) }
    val owners = remember(spaces) { spaces.map { it.tags + it.name to it.color } }
    fun colour(e: EventItem) = TagColors.of(FourWeeks.colourOf(e.tags, owners, tagColors))
    val bars = remember(events, days) { FourWeeks.bars(events, days) }
    val scheme = MaterialTheme.colorScheme

    LazyColumn(Modifier.fillMaxSize()) {
        item(key = "head") {
            Row(Modifier.fillMaxWidth().padding(start = CurodavSpacing.Lg), verticalAlignment = Alignment.CenterVertically) {
                Text(tr(R.string.to_2, CurodavWords.date(days.first(), "d MMM"), CurodavWords.date(days.last(), "d MMM")), Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
                IconButton({ start = LocalDate.parse(start).minusWeeks(1).toString(); go(day.minusWeeks(1)) }) { Icon(Icons.Filled.ChevronLeft, tr(R.string.earlier)) }
                IconButton({ start = LocalDate.parse(start).plusWeeks(1).toString(); go(day.plusWeeks(1)) }) { Icon(Icons.Filled.ChevronRight, tr(R.string.later)) }
            }
        }
        item(key = "grid") {
            Column(Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Sm)) {
                Row {
                    (0 until 7).forEach { i ->
                        Box(Modifier.weight(1f), contentAlignment = Alignment.Center) {
                            Text(CurodavWords.day(java.time.DayOfWeek.of((first - 1 + i) % 7 + 1), TextStyle.NARROW), style = MaterialTheme.typography.labelSmall, color = scheme.onSurfaceVariant)
                        }
                    }
                }
                (0 until 4).forEach { row ->
                    Box(Modifier.fillMaxWidth().height(68.dp)) {
                        Row(Modifier.fillMaxSize()) {
                            (0 until 7).forEach { i ->
                                val d = days[row * 7 + i]
                                DayCell(d, d == today, d == day, d < today, Agenda.eventsOn(events, d).map(::colour), Agenda.tasksOn(tasks, d).count { !it.finished },
                                    Modifier.weight(1f)) { if (d == day) openDay(d) else go(d) }
                            }
                        }
                        // All-day lines under the dots, broken at the row's end; the second lane sits 2dp lower.
                        bars.filter { it.row == row }.forEach { bar ->
                            val event = events.firstOrNull { it.uid == bar.uid } ?: return@forEach
                            Row(Modifier.fillMaxWidth().offset(y = (58 + bar.lane * 5).dp)) {
                                if (bar.from > 0) Spacer(Modifier.weight(bar.from.toFloat()))
                                Box(Modifier.weight((bar.to - bar.from + 1).toFloat()).padding(horizontal = 4.dp).height(3.dp).clip(RoundedCornerShape(2.dp)).background(colour(event)))
                                if (bar.to < 6) Spacer(Modifier.weight((6 - bar.to).toFloat()))
                            }
                        }
                    }
                }
            }
        }
        item(key = "card") {
            val e = Agenda.eventsOn(events, day)
            val t = Agenda.tasksOn(tasks, day)
            Surface(Modifier.fillMaxWidth().padding(CurodavSpacing.Lg), shape = RoundedCornerShape(16.dp), color = scheme.surfaceContainerLow) {
                Column {
                    val named = CurodavWords.date(day, "EEEE d MMMM")
                    Row(Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Md), verticalAlignment = Alignment.CenterVertically) {
                        Text(if (day == today) tr(R.string.today_comma, named) else named, Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
                        Text(trn(R.plurals.n_items, e.size + t.size), style = MaterialTheme.typography.labelMedium, color = scheme.onSurfaceVariant)
                    }
                    if (e.isEmpty() && t.isEmpty()) {
                        HorizontalDivider()
                        Text(tr(R.string.nothing_planned), Modifier.padding(CurodavSpacing.Lg), color = scheme.onSurfaceVariant)
                    }
                    e.forEach { ev ->
                        HorizontalDivider()
                        ItemLine(if (ev.all_day) tr(R.string.all_day) else Dates.time(ev.start_at)?.let(Dates::clock).orEmpty(), ev.title, { Dot(colour(ev)) }) { model.show(Screen.Event(ev.uid)) }
                    }
                    t.forEach { task ->
                        HorizontalDivider()
                        ItemLine(Dates.time(task.due_at)?.let(Dates::clock).orEmpty(), task.title, { Ring(scheme.onSurfaceVariant, 12) }, pill = tr(R.string.task)) { model.show(Screen.Task(task.uid)) }
                    }
                }
            }
        }
    }
}

@Composable
private fun DayCell(d: LocalDate, isToday: Boolean, picked: Boolean, past: Boolean, dots: List<Color>, tasks: Int, modifier: Modifier, onClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Column(modifier.fillMaxSize().clickable(onClick = onClick).padding(top = 6.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.size(32.dp).clip(CircleShape)
            .background(if (picked) scheme.primary else Color.Transparent)
            .border(if (isToday && !picked) 1.5.dp else 0.dp, if (isToday && !picked) scheme.primary.copy(alpha = 0.45f) else Color.Transparent, CircleShape),
            contentAlignment = Alignment.Center) {
            Text("${d.dayOfMonth}", style = MaterialTheme.typography.bodyMedium,
                color = when { picked -> scheme.onPrimary; isToday -> scheme.primary; past -> scheme.onSurfaceVariant.copy(alpha = 0.75f); else -> scheme.onSurface })
        }
        Row(Modifier.padding(top = 4.dp).height(16.dp), horizontalArrangement = Arrangement.spacedBy(2.dp), verticalAlignment = Alignment.CenterVertically) {
            val fade = if (past) 0.55f else 1f
            val marks = dots.map { it.copy(alpha = it.alpha * fade) to false } + List(tasks) { scheme.onSurfaceVariant.copy(alpha = fade) to true }
            marks.take(3).forEach { (c, ring) -> if (ring) Ring(c, 6) else Dot(c, 6) }
            if (marks.size > 3) Text("+${marks.size - 3}", style = MaterialTheme.typography.labelSmall.copy(lineHeight = 14.sp), color = scheme.onSurfaceVariant, maxLines = 1, softWrap = false)
        }
    }
}

@Composable
private fun Dot(c: Color, size: Int = 8) = Box(Modifier.size(size.dp).clip(CircleShape).background(c))

@Composable
private fun Ring(c: Color, size: Int) = Box(Modifier.size(size.dp).border(1.dp, c, CircleShape))

@Composable
private fun ItemLine(time: String, title: String, mark: @Composable () -> Unit, pill: String? = null, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Md), verticalAlignment = Alignment.CenterVertically) {
        Text(time, Modifier.width(52.dp), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)
        Box(Modifier.width(20.dp), contentAlignment = Alignment.CenterStart) { mark() }
        Text(title, Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
        if (pill != null) Text(pill, Modifier.clip(RoundedCornerShape(50)).background(MaterialTheme.colorScheme.surfaceContainerHighest).padding(horizontal = 10.dp, vertical = 2.dp),
            style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}
