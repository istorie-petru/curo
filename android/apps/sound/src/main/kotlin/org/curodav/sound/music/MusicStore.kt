package org.curodav.sound.music

import android.content.Context
import java.io.File
import java.security.MessageDigest
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.KSerializer
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.MapSerializer
import kotlinx.serialization.builtins.serializer
import kotlinx.serialization.json.Json
import org.curodav.sdk.CurodavClient
import org.curodav.sdk.api.api
import org.curodav.sdk.api.MusicPlaysBody
import org.curodav.sdk.body
import org.curodav.sdk.Play
import org.curodav.sdk.Playlists
import org.curodav.sdk.Track

/** The player's own settings and the queue it resumes. */
@Serializable
data class PlayerSettings(
    val replayGain: Boolean = true, val equalizer: Boolean = false, val bands: List<Float> = Bands.flat,
    val queue: List<String> = emptyList(), val index: Int = 0, val position: Long = 0,
    /** Songs added to a playlist (here or on the web) download by themselves; on unless turned off. */
    val keepPlaylists: Boolean = true,
    /** The most songs the phone keeps by itself through [keepPlaylists]; 0 is no limit. Songs kept by hand do not stop at it. */
    val songLimit: Int = 1000,
    /** Songs taken off the phone by hand: playlists do not bring them back until they are kept by hand again. */
    val removedByHand: List<String> = emptyList(),
    /** The phone's media volume turned to 0 pauses; turning it up again plays on. */
    val zeroPauses: Boolean = true,
    /** Headphones or a Bluetooth speaker going away pauses, so the song does not carry on out loud. */
    val pauseOnUnplug: Boolean = true,
    /** Headphones that come back within half an hour play on, when their going away paused the song. */
    val playOnReturn: Boolean = false,
    /** Pause and play fade over half a second. */
    val fade: Boolean = true,
    /** After a pause of an hour or more, the song starts five seconds earlier. */
    val stepBack: Boolean = false,
    /** The volume keys on a tan curve: quiet steps close together, the top step full. */
    val volumeCurve: Boolean = true,
)

/** What music the phone keeps: the track index, the playlists, downloaded files, unsent plays and the player's settings. */
class MusicStore private constructor(context: Context) {
    private val folder = File(context.filesDir, "music")
    private val app = context.applicationContext
    /** Downloaded songs live in the place chosen under Settings, Downloads and storage (phone or SD card). */
    private fun songsDir() = File(org.curodav.design.CurodavStorage.place(app).root, "music/files").apply { mkdirs() }
    private val json = Json { ignoreUnknownKeys = true }
    private val sending = Mutex()
    /** The changes waiting for the server: one queue for the app and its widget, as two on one file would lose changes. */
    val outbox = org.curodav.sdk.Outbox(File(app.filesDir, "sound-outbox.json"))
    /** The covers kept on the phone (the same store the picture loader reads), for the notification and lock screen. */
    val pictures by lazy { org.curodav.design.KeptPictures(app, "covers", 128L * 1024 * 1024) }

    private fun <T> read(name: String, serializer: KSerializer<T>, fallback: T): T =
        runCatching { json.decodeFromString(serializer, File(folder, name).readText()) }.getOrDefault(fallback)

    private fun <T> write(name: String, serializer: KSerializer<T>, value: T) {
        folder.mkdirs()
        val part = File(folder, "$name.part")
        part.writeText(json.encodeToString(serializer, value))
        part.renameTo(File(folder, name))
    }

    @Volatile var tracks: List<Track> = read("tracks.json", ListSerializer(Track.serializer()), emptyList())
        private set
    @Volatile var playlists: Playlists = read("playlists.json", Playlists.serializer(), Playlists())
        private set

    /** Artists with a picture of their own, each with the picture's time, so their circles show it without a connection too. */
    @Volatile var artistPictures: Map<String, Long> = read("artists.json", MapSerializer(String.serializer(), Long.serializer()), emptyMap())
        private set

    @Synchronized fun keepArtistPictures(next: Map<String, Long>) {
        if (next == artistPictures) return
        artistPictures = next; write("artists.json", MapSerializer(String.serializer(), Long.serializer()), next)
    }

    @Synchronized fun keepTracks(next: List<Track>) { tracks = next; write("tracks.json", ListSerializer(Track.serializer()), next) }
    @Synchronized fun keepPlaylists(next: Playlists) { playlists = next; write("playlists.json", Playlists.serializer(), next) }

    /** Loudness the phone measured itself (path to LUFS, peak), for kept songs the server has not measured. */
    @Volatile private var measured: Map<String, List<Double>>? = null
    private val measuredSerializer = MapSerializer(String.serializer(), ListSerializer(Double.serializer()))

    @Synchronized fun measuredLoudness(path: String): Pair<Double, Double>? =
        (measured ?: read("loudness.json", measuredSerializer, emptyMap()).also { measured = it })[path]?.takeIf { it.size == 2 }?.let { it[0] to it[1] }

    @Synchronized fun keepLoudness(path: String, loudness: Double, peak: Double) {
        val next = (measured ?: read("loudness.json", measuredSerializer, emptyMap())) + (path to listOf(loudness, peak))
        measured = next; write("loudness.json", measuredSerializer, next)
    }

    @Synchronized fun settings(): PlayerSettings = read("player.json", PlayerSettings.serializer(), PlayerSettings())
    @Synchronized fun change(change: (PlayerSettings) -> PlayerSettings): PlayerSettings = change(settings()).also { write("player.json", PlayerSettings.serializer(), it) }

    /** Where a downloaded track is kept. */
    fun file(track: Track): File = fileFor(track.path)

    private fun fileFor(path: String): File = File(songsDir(), nameFor(path))

    private val names = java.util.concurrent.ConcurrentHashMap<String, String>()
    private fun nameFor(path: String): String = names.getOrPut(path) {
        val name = MessageDigest.getInstance("SHA-1").digest(path.toByteArray()).joinToString("") { "%02x".format(it) }
        "$name.${path.substringAfterLast('.', "audio").lowercase().filter { it.isLetterOrDigit() }}"
    }

    /**
     * The names of the songs kept on the phone, read with one look at the folder (off the main thread, by [rescanKept]),
     * so pages ask [kept] from memory instead of touching the disk once per song.
     */
    @Volatile private var keptNames: Set<String>? = null

    fun kept(track: Track): Boolean = keptNames?.let { nameFor(track.path) in it } ?: file(track).exists()

    /** How many songs are on the phone (the lyrics beside them and unfinished parts not counted). */
    fun keptCount(): Int = (keptNames ?: songsDir().list()?.toHashSet().orEmpty()).count { !it.endsWith(".lyrics") && !it.endsWith(".part") }

    /** Reads the downloads folder again: when the app opens, after downloads finish, after songs are removed or moved. */
    fun rescanKept() { keptNames = songsDir().list()?.toHashSet().orEmpty() }

    /** Songs renamed or moved on the server (old path to present path): their downloads and the resumed queue follow. */
    @Synchronized fun follow(moved: Map<String, String>) {
        if (moved.isEmpty()) return
        for ((old, new) in moved) {
            val from = fileFor(old)
            val to = fileFor(new)
            if (from.exists() && !to.exists()) from.renameTo(to)
            // The lyrics kept beside a song go with it.
            File(from.path + ".lyrics").let { if (it.exists()) it.renameTo(File(to.path + ".lyrics")) }
        }
        rescanKept()
        val queue = settings().queue
        if (queue.any { it in moved }) change { it.copy(queue = queue.map { path -> moved[path] ?: path }) }
    }

    fun downloadedBytes() = songsDir().listFiles().orEmpty().sumOf { it.length() }

    @Synchronized fun addPlay(play: Play) = write("plays.json", ListSerializer(Play.serializer()), unsent() + play)
    @Synchronized private fun unsent() = read("plays.json", ListSerializer(Play.serializer()), emptyList())
    @Synchronized private fun sent(ids: Set<String>) = write("plays.json", ListSerializer(Play.serializer()), unsent().filterNot { it.uid in ids })

    /** Sends waiting plays; without a connection they stay for next time. */
    suspend fun sendPlays(client: CurodavClient) = sending.withLock {
        while (true) {
            val batch = unsent().take(500)
            if (batch.isEmpty()) break
            client.api.musicPlays(MusicPlaysBody(batch.map { it.body() }))
            sent(batch.map { it.uid }.toSet())
        }
    }

    fun clear() { folder.deleteRecursively(); tracks = emptyList(); playlists = Playlists(); artistPictures = emptyMap() }

    companion object {
        @Volatile private var one: MusicStore? = null
        fun get(context: Context): MusicStore = one ?: synchronized(this) { one ?: MusicStore(context.applicationContext).also { one = it } }
    }
}
