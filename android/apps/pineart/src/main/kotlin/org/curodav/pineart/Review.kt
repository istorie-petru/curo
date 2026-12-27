/** Pineart Gallery Night: the year (or month) in pictures as a keepsake PDF. Sensitive pictures are never in it. */
package org.curodav.pineart

import org.curodav.design.CurodavWords
import org.curodav.design.trn
import android.content.Context
import android.graphics.Bitmap
import androidx.compose.runtime.Composable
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
import java.time.Month
import org.curodav.design.CurodavWrappedScreen
import org.curodav.design.WrapChart
import org.curodav.design.WrapFigure
import org.curodav.design.WrapMoment
import org.curodav.design.WrapRow
import org.curodav.design.Wrapped
import org.curodav.design.tr
import org.curodav.pineart.data.Logic
import org.curodav.sdk.api.ArtCollection
import org.curodav.sdk.api.ArtItem as Picture
import org.curodav.sdk.pictureUrl

@Composable
fun PineartReview(art: ArtCollection, close: () -> Unit) {
    var period by rememberSaveable { mutableStateOf("year") }
    val today = LocalDate.now()
    val month = CurodavWords.month(today.month)
    val covers = LocalCovers.current
    val context = LocalContext.current
    val made by produceState<Pair<Boolean, Wrapped?>>(false to null, art, period) {
        value = false to null
        val since = if (period == "year") "${today.year}-" else today.toString().take(8)
        val added = Logic.visible(art.items, art.keywords, false).filter { it.added_at.startsWith(since) }
        value = true to pineartWrapped(context, covers, art, added, if (period == "year") "${today.year}" else month, period == "year")
    }
    CurodavWrappedScreen("Pineart Gallery Night", listOf("year" to "${today.year}", "month" to month), period, { period = it }, made.second, made.first, close)
}

private fun n(value: Int) = "%,d".format(CurodavWords.locale, value)
private fun count(value: Int, things: Int) = trn(things, value, n(value))

private suspend fun bitmap(context: Context, covers: Covers?, picture: Picture?): Bitmap? {
    if (covers == null || picture == null) return null
    val request = ImageRequest.Builder(context).data(covers.client.pictureUrl(picture, 700)).size(700, 700).allowHardware(false).build()
    return runCatching { (covers.loader.execute(request) as? SuccessResult)?.image?.toBitmap() }.getOrNull()
}

private suspend fun pineartWrapped(context: Context, covers: Covers?, art: ArtCollection, added: List<Picture>, period: String, byMonth: Boolean): Wrapped? {
    if (added.isEmpty()) return null
    val ordered = added.sortedBy { it.added_at }
    val sensitive = art.keywords.filter { it.sensitive }.map { it.name.lowercase() }.toSet()
    val words = added.flatMap { it.tags }.filter { it.lowercase() !in sensitive }.groupingBy { it }.eachCount().entries.sortedByDescending { it.value }
    val months = added.groupingBy { it.added_at.substring(5, 7).toInt() }.eachCount().entries.sortedByDescending { it.value }
    fun month(m: Int) = CurodavWords.month(Month.of(m))
    val top = words.firstOrNull()
    val muse = top?.let { t -> ordered.lastOrNull { t.key in it.tags } }
    val (persona, why) = when {
        top != null && top.value * 20 >= added.size * 9 && added.size >= 4 -> tr(R.string.the_devotee) to tr(R.string.of_your_wall_says_obsession_but_make_it_art, top.value * 100 / added.size, top.key)
        words.size >= 15 -> tr(R.string.the_magpie) to tr(R.string.different_keywords_if_it_glitters_it_gets, words.size)
        added.size >= 200 -> tr(R.string.the_hoarder_of_beautiful_things) to tr(R.string.pictures_your_walls_are_running_out_of_wall, n(added.size))
        else -> tr(R.string.the_curator) to tr(R.string.only_the_pieces_that_earned_their_place)
    }
    val first = bitmap(context, covers, ordered.first())
    val latest = bitmap(context, covers, ordered.last())
    val museBitmap = bitmap(context, covers, muse)
    val untitled = tr(R.string.untitled_mysterious)
    return Wrapped(
        product = "Pineart Gallery Night", period = period, color = 0xFF9E2218.toInt(),
        headline = WrapFigure(n(added.size), if (added.size == 1) tr(R.string.new_piece_on_your_walls) else tr(R.string.new_pieces_on_your_walls)), persona = persona, personaLine = why,
        numbersTitle = tr(R.string.the_exhibition),
        figures = listOfNotNull(
            WrapFigure(n(added.size), tr(R.string.pieces_acquired_no_auction_needed)),
            WrapFigure(n(words.size), tr(R.string.keywords_in_your_visual_vocabulary)),
            WrapFigure(n(art.boards.count { !it.automatic }), if (art.boards.count { !it.automatic } == 1) tr(R.string.room_in_your_gallery) else tr(R.string.rooms_in_your_gallery)),
            if (byMonth) WrapFigure(n(months.size), if (months.size == 1) tr(R.string.month_with_fresh_paint) else tr(R.string.months_with_fresh_paint)) else null,
            if (byMonth) months.firstOrNull()?.let { WrapFigure(n(it.value), tr(R.string.arrived_in_your_big_opening, month(it.key))) } else null,
            WrapFigure(n(added.count { it.height > it.width }), tr(R.string.tall_ones_portrait_people_unite)),
        ),
        moments = listOfNotNull(
            WrapMoment(tr(R.string.the_opening_piece), ordered.first().title.ifBlank { untitled }, tr(if (byMonth) R.string.where_the_year_began else R.string.where_the_month_began), first),
            top?.let { WrapMoment(tr(R.string.your_muse), it.key, tr(R.string.answer_to_it, count(it.value, R.plurals.n_pictures)), museBitmap) },
            if (ordered.size > 1) WrapMoment(tr(R.string.wet_paint), ordered.last().title.ifBlank { untitled }, tr(R.string.the_newest_thing_on_the_wall), latest) else null,
        ),
        chartsTitle = tr(R.string.the_curators_notes),
        charts = listOf(
            WrapChart(tr(R.string.recurring_themes), words.take(5).map { WrapRow(it.key, count(it.value, R.plurals.n_pictures), it.value.toDouble()) }),
            WrapChart(tr(R.string.opening_nights), if (byMonth) months.take(5).map { WrapRow(month(it.key), count(it.value, R.plurals.n_pictures), it.value.toDouble()) } else emptyList()),
        ),
        signOff = tr(R.string.the_gallery_closes_on_please_do_not_touch, period), cover = latest ?: first,
    )
}
