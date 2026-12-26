/** Curosound Replay: the year (or month) in music as a keepsake PDF, from the plays the server keeps. */
package org.curodav.sound.music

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
import androidx.media3.common.util.UnstableApi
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
import org.curodav.sdk.ListeningStats
import org.curodav.sdk.Track
import org.curodav.sdk.artistPictureUrl
import org.curodav.sdk.trackCoverUrl
import org.curodav.sound.Covers
import org.curodav.sound.LocalCovers
import org.curodav.sound.R

@UnstableApi
@Composable
fun SoundReview(state: MusicState, model: MusicViewModel, close: () -> Unit) {
    var period by rememberSaveable { mutableStateOf("year") }
    LaunchedEffect(period) { model.loadReview(period) }
    val stats = state.review?.takeIf { it.first == period }?.second
    val today = LocalDate.now()
    val month = CurodavWords.month(today.month)
    val covers = LocalCovers.current
    val context = LocalContext.current
    // The pair says whether the figures are in; an empty period has no keepsake.
    val made by produceState<Pair<Boolean, Wrapped?>>(false to null, stats, state.tracks, period) {
        value = false to null
        if (stats != null) value = true to soundWrapped(context, covers, stats, state.tracks, state.artistPictures, if (period == "year") "${today.year}" else month)
    }
    CurodavWrappedScreen("Curosound Replay", listOf("year" to "${today.year}", "month" to month), period, { period = it }, made.second, made.first, close,
        problem = if (state.offline && stats == null) tr(R.string.your_replay_needs_a_connection_to_the_server) else null)
}

private fun n(value: Int) = "%,d".format(CurodavWords.locale, value)
private fun count(value: Int, things: Int) = trn(things, value, n(value))

private suspend fun cover(context: Context, covers: Covers?, track: Track?): Bitmap? {
    if (covers == null || track == null || !track.has_cover) return null
    return picture(context, covers, covers.client.trackCoverUrl(track, 700))
}

private suspend fun picture(context: Context, covers: Covers, url: String): Bitmap? {
    val request = ImageRequest.Builder(context).data(url).size(700, 700).allowHardware(false).build()
    return runCatching { (covers.loader.execute(request) as? SuccessResult)?.image?.toBitmap() }.getOrNull()
}

private suspend fun soundWrapped(context: Context, covers: Covers?, stats: ListeningStats, tracks: List<Track>, pictures: Map<String, Long>, period: String): Wrapped? {
    if (stats.plays == 0) return null
    val byPath = tracks.associateBy { it.path }
    val minutes = stats.seconds / 60
    val artist = stats.artists.firstOrNull()
    val song = stats.songs.firstOrNull()
    fun title(path: String, name: String) = name.ifBlank { path.substringAfterLast('/') }
    val genre = stats.songs.mapNotNull { s -> byPath[s.path]?.genre?.takeIf { it.isNotBlank() }?.let { it to s.plays } }
        .groupBy({ it.first }, { it.second }).maxByOrNull { it.value.sum() }?.key
    // The headliner's own picture (set on the web) first, else a cover of theirs.
    val own = artist?.let { a -> pictures.entries.firstOrNull { it.key.equals(a.artist, true) } }
    val artistCover = own?.let { (name, at) -> covers?.let { picture(context, it, it.client.artistPictureUrl(name, at)) } } ?: cover(context, covers, artist?.let { a -> tracks.firstOrNull { Music.owner(it).equals(a.artist, true) && it.has_cover } })
    val songCover = cover(context, covers, song?.let { byPath[it.path] })
    val perDay = minutes / stats.days.coerceAtLeast(1)
    val (persona, why) = when {
        artist != null && artist.plays * 5 >= stats.plays * 2 -> tr(R.string.the_loyalist) to tr(R.string.got_of_your_plays_that_is_not_a_phase_that, artist.artist, artist.plays * 100 / stats.plays)
        stats.days >= 200 -> tr(R.string.the_daily_ritualist) to tr(R.string.music_on_days_silence_barely_stood_a_chance, stats.days)
        perDay >= 90 -> tr(R.string.the_marathoner) to tr(R.string.minutes_on_a_listening_day_your_headphones, perDay)
        else -> tr(R.string.the_free_spirit) to tr(R.string.no_single_artist_could_pin_you_down_you)
    }
    return Wrapped(
        product = "Curosound Replay", period = period, color = 0xFF4A2A96.toInt(),
        headline = WrapFigure(n(minutes), tr(R.string.minutes_with_your_headphones_on)), persona = persona, personaLine = why,
        numbersTitle = tr(R.string.the_soundcheck),
        figures = listOf(
            WrapFigure(n(stats.plays), tr(R.string.times_you_pressed_play_or_let_it_roll)),
            WrapFigure(n(stats.days), if (stats.days == 1) tr(R.string.day_with_a_soundtrack) else tr(R.string.days_with_a_soundtrack)),
            WrapFigure(n(perDay), tr(R.string.minutes_on_an_average_listening_day)),
            WrapFigure(if (stats.seconds >= 3600) n(stats.seconds / 3600) else "<1", if (stats.seconds / 3600 == 1) tr(R.string.hour_if_you_sat_through_it_in_one_go) else tr(R.string.hours_if_you_sat_through_it_in_one_go)),
        ) + listOfNotNull(song?.let { WrapFigure("${it.plays}×", tr(R.string.you_replayed_your_anthem)) }, artist?.let { WrapFigure("${it.plays}", tr(R.string.visits_to_your_headliner)) }),
        moments = listOfNotNull(
            artist?.let { WrapMoment(tr(R.string.your_headliner), it.artist, tr(R.string.and_they_should_send_you_a_thank_you_card, count(it.plays, R.plurals.n_plays), count(it.seconds / 60, R.plurals.n_minutes)), artistCover) },
            song?.let { WrapMoment(tr(R.string.your_anthem), title(it.path, it.title), tr(R.string.you_came_back, it.artist, count(it.plays, R.plurals.n_times)), songCover) },
            genre?.let { WrapMoment(tr(R.string.your_home_turf), it, tr(R.string.the_genre_your_favourites_keep_returning_to)) },
        ),
        chartsTitle = tr(R.string.heavy_rotation),
        charts = listOf(
            WrapChart(tr(R.string.on_repeat), stats.songs.take(5).map { WrapRow(listOf(title(it.path, it.title), it.artist).filter(String::isNotBlank).joinToString(" · "), count(it.plays, R.plurals.n_plays), it.plays.toDouble()) }),
            WrapChart(tr(R.string.the_line_up), stats.artists.take(5).map { WrapRow(it.artist, count(it.plays, R.plurals.n_plays), it.plays.toDouble()) }),
            WrapChart(tr(R.string.worn_out_records), stats.albums.take(5).map { WrapRow(it.album, count(it.plays, R.plurals.n_plays), it.plays.toDouble()) }),
        ),
        signOff = tr(R.string.that_was_your_played_loud_see_you_at_the, period), cover = songCover ?: artistCover,
    )
}
