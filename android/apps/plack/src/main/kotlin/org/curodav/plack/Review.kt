/** Curoread Marginalia: the year (or month) in reading as a keepsake PDF, from the reading the server keeps. */
package org.curodav.plack

import org.curodav.design.CurodavWords
import org.curodav.design.trn
import android.content.Context
import android.graphics.Bitmap
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import coil3.request.ImageRequest
import coil3.request.SuccessResult
import coil3.request.allowHardware
import coil3.toBitmap
import java.time.LocalDate
import org.curodav.design.CurodavWrappedScreen
import org.curodav.design.WrapChart
import org.curodav.design.WrapFigure
import org.curodav.design.WrapMoment
import org.curodav.design.WrapRow
import org.curodav.design.Wrapped
import org.curodav.design.tr
import org.curodav.sdk.MediaItem
import org.curodav.sdk.ReadingStats
import org.curodav.sdk.coverUrl

@Composable
fun PlackReview(state: MediaState, model: MediaViewModel) {
    var period by rememberSaveable { mutableStateOf("year") }
    LaunchedEffect(period) { model.loadReview(period) }
    val stats = state.review?.takeIf { it.first == period }?.second
    val today = LocalDate.now()
    val month = CurodavWords.month(today.month)
    val covers = LocalCovers.current
    val context = LocalContext.current
    val made by produceState<Pair<Boolean, Wrapped?>>(false to null, stats, state.items, period) {
        value = false to null
        if (stats != null) value = true to plackWrapped(context, covers, stats, state.items, if (period == "year") "${today.year}" else month)
    }
    CurodavWrappedScreen("Curoread Marginalia", listOf("year" to "${today.year}", "month" to month), period, { period = it }, made.second, made.first, model::back,
        problem = if (state.offline && stats == null) tr(R.string.your_marginalia_need_a_connection_to_the) else null)
}

private fun n(value: Int) = "%,d".format(CurodavWords.locale, value)
private fun count(value: Int, things: Int) = trn(things, value, n(value))
private fun spent(seconds: Int) = if (seconds < 3600) count(seconds / 60, R.plurals.n_minutes) else tr(R.string.h_min, seconds / 3600, seconds % 3600 / 60)

private suspend fun cover(context: Context, covers: Covers?, item: MediaItem?): Bitmap? {
    if (covers == null || item == null || item.cover.isEmpty()) return null
    val request = ImageRequest.Builder(context).data(covers.client.coverUrl(item.uid, item.cover, 600)).size(600, 900).allowHardware(false).build()
    return runCatching { (covers.loader.execute(request) as? SuccessResult)?.image?.toBitmap() }.getOrNull()
}

private suspend fun plackWrapped(context: Context, covers: Covers?, stats: ReadingStats, items: List<MediaItem>, period: String): Wrapped? {
    if (stats.seconds == 0 && stats.finished.total == 0) return null
    val byUid = items.associateBy { it.uid }
    val top = stats.top_books.firstOrNull()
    val authors = stats.top_books.flatMap { b -> byUid[b.uid]?.authors.orEmpty().map { it to b.seconds } }.groupBy({ it.first }, { it.second })
        .map { it.key to it.value.sum() }.sortedByDescending { it.second }
    val topCover = cover(context, covers, top?.let { byUid[it.uid] })
    val finished = stats.finished.total
    val (persona, why) = when {
        finished >= 12 -> tr(R.string.the_page_devourer) to tr(R.string.finished_bookmarks_fear_you, finished)
        stats.streak.longest >= 14 -> tr(R.string.the_nightly_reader) to tr(R.string.days_in_a_row_one_more_chapter_every_single, stats.streak.longest)
        stats.started >= 4 && stats.started > finished * 2 -> tr(R.string.the_serial_starter) to tr(R.string.new_beginnings_endings_can_wait, stats.started)
        else -> tr(R.string.the_slow_burner) to tr(R.string.you_read_at_the_pace_the_pages_asked_for_no)
    }
    return Wrapped(
        product = "Curoread Marginalia", period = period, color = 0xFF6E2A44.toInt(),
        headline = WrapFigure(n(stats.seconds / 60), tr(R.string.minutes_spent_between_the_pages)), persona = persona, personaLine = why,
        numbersTitle = tr(R.string.between_the_lines),
        figures = listOf(
            WrapFigure(n(stats.days_read), tr(R.string.days_you_opened_a_book)),
            WrapFigure(n(stats.books_read), tr(R.string.books_you_wandered_into)),
            WrapFigure(n(finished), if (finished == 1) tr(R.string.story_you_saw_through_to_the_end) else tr(R.string.stories_you_saw_through_to_the_end)),
            WrapFigure(n(stats.started), tr(R.string.fresh_first_pages)),
            WrapFigure(n(stats.streak.longest), tr(R.string.days_in_a_row_your_longest_streak)),
            WrapFigure(n(stats.seconds / 60 / stats.days_read.coerceAtLeast(1)), tr(R.string.minutes_on_a_reading_day)),
        ),
        moments = listOfNotNull(
            top?.let { WrapMoment(tr(R.string.the_one_that_would_not_let_go), it.title, tr(R.string.together, spent(it.seconds)), topCover) },
            authors.firstOrNull()?.let { WrapMoment(tr(R.string.your_co_conspirator), it.first, tr(R.string.inside_their_head, spent(it.second))) },
        ),
        chartsTitle = tr(R.string.the_top_shelf),
        charts = listOf(
            WrapChart(tr(R.string.where_the_hours_went), stats.top_books.take(5).map { WrapRow(it.title, spent(it.seconds), it.seconds.toDouble()) }),
            WrapChart(tr(R.string.authors_in_residence), authors.take(5).map { WrapRow(it.first, spent(it.second), it.second.toDouble()) }),
        ),
        signOff = tr(R.string.end_of_volume_the_margins_are_yours_keep, period), cover = topCover,
    )
}
