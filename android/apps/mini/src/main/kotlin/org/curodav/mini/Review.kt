/** Mini Rundown: the year (or month) of tasks, events, habits and notes as a keepsake PDF, counted on the phone. */
package org.curodav.mini

import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import java.time.LocalDate
import java.util.Locale
import kotlinx.coroutines.CancellationException
import org.curodav.design.CurodavWords
import org.curodav.design.CurodavWrappedScreen
import org.curodav.design.WrapChart
import org.curodav.design.WrapFigure
import org.curodav.design.WrapMoment
import org.curodav.design.WrapRow
import org.curodav.design.Wrapped
import org.curodav.design.tr
import org.curodav.design.trn
import org.curodav.mini.notes.data.Blocks
import org.curodav.mini.notes.data.Note
import org.curodav.mini.tasks.data.Agenda
import org.curodav.mini.tasks.data.Dates
import org.curodav.sdk.Connection
import org.curodav.sdk.CurodavClient
import org.curodav.sdk.EventItem
import org.curodav.sdk.Habit
import org.curodav.sdk.TaskItem
import org.curodav.sdk.events

@Composable
fun MiniReview(connection: Connection, tasks: List<TaskItem>, known: List<EventItem>, habits: List<Habit>, notes: Collection<Note>, close: () -> Unit) {
    var period by rememberSaveable { mutableStateOf("year") }
    val today = LocalDate.now()
    val from = if (period == "year") today.withDayOfYear(1) else today.withDayOfMonth(1)
    // The phone keeps only a few months of events, so the whole period is asked for; offline, what it keeps is counted.
    val events by produceState<List<EventItem>?>(null, period) {
        value = null
        val client = CurodavClient(connection)
        value = try { client.events(from.toString(), today.toString()) }
        catch (e: Exception) { if (e is CancellationException) throw e; known }
        finally { client.close() }
    }
    val month = CurodavWords.month(today.month)
    val wrapped = androidx.compose.runtime.remember(events, tasks, habits, notes, period) {
        events?.let { miniWrapped(tasks, it, habits, notes, from, today, if (period == "year") "${today.year}" else month, period == "year") }
    }
    CurodavWrappedScreen(tr(R.string.mini_rundown), listOf("year" to "${today.year}", "month" to month), period, { period = it }, wrapped, events != null, close)
}

private fun n(value: Int) = "%,d".format(Locale.ENGLISH, value)
private fun count(value: Int, things: Int) = trn(things, value, n(value))

private fun miniWrapped(tasks: List<TaskItem>, events: List<EventItem>, habits: List<Habit>, notes: Collection<Note>,
                        from: LocalDate, today: LocalDate, period: String, byMonth: Boolean): Wrapped? {
    fun inside(text: String?) = Dates.date(text)?.let { it >= from && it <= today } == true
    val done = tasks.filter { it.status == "done" && inside(it.completed_at ?: it.updated_at) }
    val been = events.filter { inside(it.start_at) }
    val written = notes.filter { !it.meta.template && inside(it.meta.created_at) }
    val streak = habits.filter { !it.is_avoid }.maxByOrNull { it.current_streak }?.takeIf { it.current_streak > 1 }
    if (done.isEmpty() && been.isEmpty() && written.isEmpty() && streak == null) return null
    val dates = done.mapNotNull { Dates.date(it.completed_at ?: it.updated_at) }
    val weekdays = dates.groupingBy { it.dayOfWeek }.eachCount().entries.sortedByDescending { it.value }
    val months = dates.groupingBy { it.month }.eachCount().entries.sortedByDescending { it.value }
    val tags = done.flatMap { it.tags }.groupingBy { it }.eachCount().entries.sortedByDescending { it.value }
    val minutes = been.filter { !it.all_day }.sumOf { e -> Dates.date(e.start_at)?.let { day -> Agenda.minutes(e, day) }?.let { it.last - it.first } ?: 0 }
    val words = written.map { note -> note to Blocks.text(note.blocks).split(Regex("\\s+")).count { it.isNotBlank() } }
    val total = words.sumOf { it.second }
    val weekend = dates.count { it.dayOfWeek.value >= 6 }
    fun day(d: java.time.DayOfWeek) = CurodavWords.day(d)
    val (persona, why) = when {
        dates.size >= 5 && weekend * 20 >= dates.size * 7 -> tr(R.string.the_weekend_warrior) to tr(R.string.of_your_ticks_landed_on_saturday_or_sunday, weekend * 100 / dates.size)
        weekdays.firstOrNull()?.key == java.time.DayOfWeek.MONDAY && dates.size >= 5 -> tr(R.string.the_monday_slayer) to tr(R.string.mondays_are_your_best_day_we_are_as)
        written.size > done.size -> tr(R.string.the_scribe) to tr(R.string.more_notes_written_than_boxes_ticked)
        streak != null && streak.current_streak >= 30 -> tr(R.string.the_unbroken) to tr(R.string.and_still_going, streak.title, streak.current_streak)
        else -> tr(R.string.the_steady_hand) to tr(R.string.no_drama_no_panic_things_simply_got_done)
    }
    val longest = words.maxByOrNull { it.second }?.takeIf { it.second > 0 }
    return Wrapped(
        product = tr(R.string.mini_rundown), period = period, color = 0xFF0B6B39.toInt(),
        headline = if (done.isNotEmpty()) WrapFigure(n(done.size), if (done.size == 1) tr(R.string.thing_crossed_off) else tr(R.string.things_crossed_off))
        else WrapFigure(n(been.size + written.size), tr(R.string.things_on_the_record)),
        persona = persona, personaLine = why, numbersTitle = tr(R.string.crossed_off),
        figures = listOf(
            WrapFigure(n(done.size), tr(R.string.tasks_sent_to_the_done_pile)),
            WrapFigure(n(been.size), tr(R.string.events_your_calendar_swallowed)),
            WrapFigure(n(minutes / 60), if (minutes / 60 == 1) tr(R.string.hour_booked_give_or_take) else tr(R.string.hours_booked_give_or_take)),
            WrapFigure(n(written.size), tr(R.string.notes_saved_from_oblivion)),
            WrapFigure(n(total), tr(R.string.words_you_put_somewhere_safe)),
            WrapFigure(n(streak?.current_streak ?: 0), tr(R.string.your_hottest_habit_streak)),
        ),
        moments = listOfNotNull(
            weekdays.firstOrNull()?.let { WrapMoment(tr(R.string.your_power_day), day(it.key), tr(R.string.fell_on_it, count(it.value, R.plurals.n_tasks))) },
            streak?.let { WrapMoment(tr(R.string.still_on_fire), it.title, tr(R.string.in_a_row_your_best_is, org.curodav.mini.tasks.streak(it.current_streak, it.streak_unit), it.longest_streak)) },
            longest?.let { WrapMoment(tr(R.string.your_magnum_opus), it.first.meta.title.ifBlank { tr(R.string.untitled) }, tr(R.string.the_longest_thing_you_wrote, count(it.second, R.plurals.n_words))) },
        ),
        chartsTitle = tr(R.string.the_leaderboard),
        charts = listOf(
            WrapChart(tr(R.string.where_the_effort_went), tags.take(5).map { WrapRow(it.key, count(it.value, R.plurals.n_tasks), it.value.toDouble()) }),
            WrapChart(tr(R.string.days_that_delivered), weekdays.take(5).map { WrapRow(day(it.key), count(it.value, R.plurals.n_tasks), it.value.toDouble()) }),
            WrapChart(tr(R.string.busiest_months), if (byMonth) months.take(5).map { WrapRow(CurodavWords.month(it.key), count(it.value, R.plurals.n_tasks), it.value.toDouble()) } else emptyList()),
        ),
        signOff = tr(R.string.handled_the_list_never_ends_but_neither_do, period),
    )
}
