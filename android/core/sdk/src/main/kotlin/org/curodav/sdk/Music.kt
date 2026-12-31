package org.curodav.sdk

import io.ktor.client.request.header
import io.ktor.client.request.prepareGet
import io.ktor.http.HttpHeaders
import io.ktor.client.statement.bodyAsChannel
import io.ktor.utils.io.jvm.javaio.toInputStream
import java.io.File
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import org.curodav.sdk.api.MusicLyrics
import org.curodav.sdk.api.MusicPlayBody
import org.curodav.sdk.api.MusicPlaylist
import org.curodav.sdk.api.MusicPlaylists
import org.curodav.sdk.api.MusicRules
import org.curodav.sdk.api.MusicRulesBody
import org.curodav.sdk.api.MusicStats
import org.curodav.sdk.api.MusicTrack
import org.curodav.sdk.api.MusicTracks

/*
 * Sound's calls are the generated client's (`client.api.musicTracks()` and the rest). The types below are what Sound keeps on
 * the phone (the index, playlists, waiting changes, the player's queue), so they stay as they are: `kept()` turns the server's
 * answer into them, and `body()` turns them into what the server takes.
 */

/**
 * One track of the music folder. `path` names it for good; calls and addresses name it by [ref], its `uid`. `id` is only the
 * number a copy kept before 6.1 still holds (the server sends none since MG-4); such a copy is read again from the server.
 */
@Serializable
data class Track(
    val id: Int = 0, val path: String, val title: String = "", val artist: String = "", val albumartist: String = "", val album: String = "",
    val track: Int = 0, val disc: Int = 0, val date: String = "", val genre: String = "", val duration: Double = 0.0, val added_at: String = "",
    val has_cover: Boolean = false, val version: Long = 0, val plays: Int = 0, val last_played: String? = null, val favourite: Boolean = false,
    /** Decibels that bring the song to an even level, measured by the server; null when it has not measured it (yet). */
    val gain: Double? = null,
    val uid: String = "",
) {
    val ref: String get() = uid
}

@Serializable
data class TrackList(
    val items: List<Track> = emptyList(), val scannable: Boolean = false, val moved: Map<String, String> = emptyMap(),
    /** Artists with a picture of their own (artist.jpg in their folder, set on the web), each with the picture's time. */
    val artist_pictures: Map<String, Long> = emptyMap(),
    /** With CHANGES_SINCE: what to send as `since` next time, whether `items` holds only the changes, and the paths gone. */
    val cursor: String = "", val partial: Boolean = false, val removed: List<String> = emptyList(),
)

/** What a smart playlist picks by; empty fields do not narrow. */
@Serializable
data class Rules(
    val artist: String? = null, val genre: String? = null, val year_from: Int? = null, val year_to: Int? = null, val favourite: Boolean? = null,
    val min_plays: Int? = null, val added_days: Int? = null, val order: String? = null, val limit: Int? = null,
)

@Serializable
data class Playlist(val uid: String, val name: String, val description: String = "", val rules: Rules? = null, val picture: String = "", val tracks: List<String> = emptyList())

/** A collection the server makes from listening; `since` is the first day it counts. */
@Serializable
data class Collection(val key: String, val name: String, val since: String = "", val tracks: List<String> = emptyList())

@Serializable
data class Playlists(val items: List<Playlist> = emptyList(), val collections: List<Collection> = emptyList()) {
    /** The collections still growing; a month's or a year's Top kept when it ended ("past-…") is apart, under [past]. */
    val live: List<Collection> get() = collections.filterNot { it.key.startsWith("past-") }
    /** Each month's and year's Top as it stood when that time ended, newest first (István 2026-12-27). */
    val past: List<Collection> get() = collections.filter { it.key.startsWith("past-") }
}

@Serializable
data class Lyrics(val synced: String = "", val plain: String = "", val source: String = "", val online: Boolean = false)

@Serializable
data class Play(val uid: String, val path: String, val at: String, val day: String, val seconds: Int)

@Serializable
data class Ranked(val path: String = "", val title: String = "", val artist: String = "", val album: String = "", val plays: Int = 0, val seconds: Int = 0)

@Serializable
data class ListeningStats(val plays: Int = 0, val seconds: Int = 0, val days: Int = 0, val songs: List<Ranked> = emptyList(), val artists: List<Ranked> = emptyList(), val albums: List<Ranked> = emptyList())


fun MusicTrack.kept() = Track(0, path, title, artist, albumartist, album, track.toInt(), disc.toInt(), date, genre, duration, added_at, has_cover, version,
    plays.toInt(), last_played.ifEmpty { null }, favourite, gain, uid)

fun MusicTracks.kept() = TrackList(items.map { it.kept() }, scannable, moved, artist_pictures, cursor, partial, removed)

/** The server answers an unset rule as empty or 0, which Sound keeps as not set. */
fun MusicRules.kept() = Rules(artist.ifEmpty { null }, genre.ifEmpty { null }, year_from.unset(), year_to.unset(), favourite.takeIf { it }, min_plays.unset(),
    added_days.unset(), order.ifEmpty { null }, limit.unset())

private fun Long.unset() = takeIf { it > 0 }?.toInt()

fun MusicPlaylist.kept() = Playlist(uid, name, description, rules?.kept(), picture, tracks)

fun MusicPlaylists.kept() = Playlists(items.map { it.kept() }, collections.map { Collection(it.key, it.name, it.since, it.tracks) })

fun MusicLyrics.kept() = Lyrics(synced, plain, source, online)

fun MusicStats.kept() = ListeningStats(plays.toInt(), seconds.toInt(), days.toInt(),
    songs.map { Ranked(path = it.path, title = it.title, artist = it.artist, plays = it.plays.toInt(), seconds = it.seconds.toInt()) },
    artists.map { Ranked(artist = it.artist, plays = it.plays.toInt(), seconds = it.seconds.toInt()) },
    albums.map { Ranked(album = it.album, artist = it.artist, plays = it.plays.toInt(), seconds = it.seconds.toInt()) })

/** Only the rules given are sent; a smart playlist without an order is sorted by what was added last, as before. */
fun Rules.body() = MusicRulesBody(artist, genre, year_from?.toLong(), year_to?.toLong(), favourite, min_plays?.toLong(), added_days?.toLong(),
    order ?: "recently_added", limit?.toLong())

fun Play.body() = MusicPlayBody(uid, path, at, day, seconds.toDouble())

fun CurodavClient.streamUrl(track: Track) = url("media/music/tracks/${track.ref}/stream") + "?v=${track.version}"

/**
 * A track's cover at the size the server makes nearest above [size] (96, 300, 600 or 1200, as webapp curosound music.SIZES): a list's
 * 120 and a tile's 300 are one picture to fetch and keep, not two (2026-12-31).
 */
fun CurodavClient.trackCoverUrl(track: Track, size: Int = 400) =
    url("media/music/tracks/${track.ref}/cover") + "?size=${coverStep(size)}&v=${track.version}"

/** The smallest of the server's music cover sizes at least [size]; 0, the picture as it is, stays 0. */
fun coverStep(size: Int): Int = if (size <= 0) 0 else intArrayOf(96, 300, 600, 1200).firstOrNull { it >= size } ?: 1200

/** An artist's own picture; `version` is the time from [TrackList.artist_pictures], so a changed picture is fetched again. */
fun CurodavClient.artistPictureUrl(name: String, version: Long) =
    url("media/music/artists/picture") + "?name=" + java.net.URLEncoder.encode(name, "UTF-8") + "&v=$version"

fun CurodavClient.playlistPictureUrl(playlist: Playlist) = url("media/music/playlists/${playlist.uid}/picture") + "?v=${playlist.picture}"

/** Streams a track into [target] through a part file; the generated `musicStream` would hold the whole song in memory. */
suspend fun CurodavClient.downloadTrack(track: Track, target: File) {
    // The part file carries the song's version, so a download cut off goes on from where it stopped (a Range ask), and a song
    // changed on the server meanwhile starts over (2026-12-31: on a bad connection every retry began again at zero).
    val part = File(target.path + ".${track.version}.part")
    withContext(Dispatchers.IO) {
        target.parentFile?.mkdirs()
        target.parentFile?.listFiles { f -> f.name.startsWith(target.name + ".") && f.name.endsWith(".part") && f != part }?.forEach { it.delete() }
    }
    val have = part.length()
    http.prepareGet(streamUrl(track)) { authorize(this); if (have > 0) header(HttpHeaders.Range, "bytes=$have-") }.execute { response ->
        if (have > 0 && response.status.value == 416) { withContext(Dispatchers.IO) { part.delete() }; throw java.io.IOException("The kept part no longer fits") }
        check(response)
        val append = have > 0 && response.status.value == 206
        withContext(Dispatchers.IO) {
            response.bodyAsChannel().toInputStream().use { input -> java.io.FileOutputStream(part, append).use { input.copyTo(it) } }
            if (!part.renameTo(target)) throw java.io.IOException("Could not keep the track")
        }
    }
}
