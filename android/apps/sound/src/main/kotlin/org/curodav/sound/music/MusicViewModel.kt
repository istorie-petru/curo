package org.curodav.sound.music

import android.app.Application
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.media3.common.util.UnstableApi
import androidx.work.WorkInfo
import androidx.work.WorkManager
import java.util.UUID
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.curodav.sound.Downloads
import org.curodav.sound.MUSIC_DOWNLOADS
import org.curodav.sound.PATH_TAG
import org.curodav.sound.WIFI_TAG
import androidx.work.NetworkType
import org.curodav.design.tr
import org.curodav.sdk.serverFeatures
import org.curodav.sdk.ApiException
import org.curodav.sdk.ConnectionStore
import org.curodav.sdk.CurodavClient
import org.curodav.sdk.api.api
import org.curodav.sdk.api.ApiFile
import org.curodav.sdk.api.MusicSwitchBody
import org.curodav.sdk.kept
import org.curodav.sdk.ListeningStats
import org.curodav.sdk.Lyrics
import org.curodav.sdk.Playlist
import org.curodav.sdk.Playlists
import org.curodav.sdk.Rules
import org.curodav.sdk.Track
import org.curodav.sdk.Outbox
import org.curodav.sdk.ServerReach
import org.curodav.sdk.calmText
import org.curodav.sound.Extras
import org.curodav.sound.R

data class MusicState(
    val tracks: List<Track> = emptyList(),
    val playlists: Playlists = Playlists(),
    /** Artists with a picture of their own (set on the web), each with the picture's time. */
    val artistPictures: Map<String, Long> = emptyMap(),
    val settings: PlayerSettings = PlayerSettings(),
    /** Downloads under way: how many tracks are left. */
    val downloading: Int = 0,
    val files: Int = 0,
    /** Songs waiting to be downloaded or downloading, and songs whose download failed. */
    val queue: List<QueuedSong> = emptyList(),
    val failed: List<QueuedSong> = emptyList(),
    val lyrics: Pair<String, Lyrics>? = null,
    /** Whether the server may ask for lyrics online; not known until it has said. */
    val online: Boolean? = null,
    val stats: Pair<String, ListeningStats>? = null,
    val message: String? = null,
    /** A playlist just removed, which can be brought back. */
    val removed: Playlist? = null,
    /** No network, or the server did not answer: only the songs on the phone can play. */
    val offline: Boolean = false,
    val refreshing: Boolean = false,
    /** The music list was read since the app opened. */
    val read: Boolean = false,
    /** What the server refused at the last read. */
    val problem: String? = null,
    /** The figures of the year in review, apart from those of the Statistics page. */
    val review: Pair<String, ListeningStats>? = null,
    /** Likes and playlist changes made while the server was away, waiting to be sent. */
    val waiting: Int = 0,
    /** Songs about to be taken off the phone, once the person says yes. */
    val confirmRemove: List<Track>? = null,
    /** Playlist songs not downloaded because the song limit was reached; nothing is ever removed for it. */
    val notDownloaded: Int = 0,
) {
    val page get() = org.curodav.design.CurodavPageData(read || tracks.isNotEmpty(), refreshing, offline, problem)
}

@UnstableApi
class MusicViewModel(app: Application) : AndroidViewModel(app) {
    private val connections = ConnectionStore(app)
    val store = MusicStore.get(app)
    private var client: CurodavClient? = null
    private var address: String? = null
    private val _state = MutableStateFlow(MusicState(store.tracks, store.playlists, store.artistPictures, store.settings()))
    val state = _state.asStateFlow()
    val player = PlayerLink(app, viewModelScope)
    /** Likes and playlist changes made while the server is away; sent first on every refresh. */
    private val outbox get() = store.outbox

    private var readAt = 0L
    private var network = true
    private val unwatch: () -> Unit

    init {
        // What is kept on the phone is read once, away from the main thread; the pages then ask it from memory.
        viewModelScope.launch(Dispatchers.IO) { store.rescanKept(); _state.update { it.copy(files = it.files + 1) } }
        watchDownloads()
        // A page read from the kept answers is still the server away: only songs on the phone can play then.
        viewModelScope.launch { ServerReach.unreachable.collect { away -> if (away) _state.update { it.copy(offline = true) } } }
        viewModelScope.launch { outbox.changes.collect { waiting -> _state.update { it.copy(waiting = waiting.size, tracks = Waiting.tracks(it.tracks, waiting)) } } }
        player.playable = { path -> !(_state.value.offline || ServerReach.unreachable.value) || _state.value.tracks.firstOrNull { it.path == path }?.let { store.kept(it) } == true }
        player.refused = { say(tr(R.string.not_on_this_phone_connect_to_play_it)) }
        player.unmovable = { say(tr(R.string.this_song_cant_be_moved_through_while_it)) }
        unwatch = org.curodav.design.watchNetwork(app) { online ->
            viewModelScope.launch {
                if (online == network) return@launch
                network = online
                if (online) refresh() else _state.update { it.copy(offline = true) }
            }
        }
    }

    override fun onCleared() { unwatch(); player.release(); client?.close() }

    /** On coming back to the app, a list older than five minutes is read again. */
    fun refreshIfOld() { if (System.currentTimeMillis() - readAt > 5 * 60_000L) refresh() }

    /** Called whenever the app is connected; a first call joins a running player and fetches the index. */
    fun connected() {
        val connection = connections.load() ?: return
        if (address == connection.baseUrl + connection.token) return
        address = connection.baseUrl + connection.token
        client?.close(); client = CurodavClient(connection); readsChanges = null
        player.connect()
        refresh()
    }

    fun signedOut() {
        Downloads.cancelTracks(getApplication())
        player.stop(); store.clear(); outbox.clear(); Extras.pictures(getApplication()).clear(); address = null; client?.close(); client = null
        _state.value = MusicState()
    }

    /** The server's mark of the last read of the song index, kept with the index itself (signing out empties both). */
    private val cursorFile get() = java.io.File(getApplication<Application>().filesDir, "music/tracks.cursor")
    private var readsChanges: Boolean? = null

    /** The song index; only the changes laid over the kept songs when the server can say them. */
    private suspend fun trackIndex(c: CurodavClient): org.curodav.sdk.TrackList {
        val can = readsChanges ?: runCatching { org.curodav.sdk.CHANGES_SINCE in c.serverFeatures() }.getOrDefault(false).also { readsChanges = it }
        if (!can) return c.api.musicTracks().kept()
        val since = withContext(Dispatchers.IO) { runCatching { cursorFile.readText() }.getOrDefault("") }
        val kept = store.tracks
        if (since.isEmpty() || kept.isEmpty()) return c.api.musicTracks().kept()
        val answer = c.api.musicTracks(since).kept()
        return if (!answer.partial) answer else answer.copy(items = org.curodav.sdk.Deltas.merge(kept, answer.items, answer.removed, org.curodav.sdk.Track::path), partial = false, removed = emptyList())
    }

    fun refresh() {
        val c = client ?: return
        viewModelScope.launch {
            _state.update { it.copy(refreshing = true) }
            try {
                withContext(Dispatchers.IO) { store.sendPlays(c) }
                sendWaiting(c)
                val index = trackIndex(c)
                val tracks = Waiting.tracks(index.items, outbox.changes.value)
                val playlists = Waiting.playlists(c.api.musicPlaylists().kept(), outbox.changes.value)
                withContext(Dispatchers.IO) { store.follow(index.moved); store.keepTracks(tracks); store.keepPlaylists(playlists); store.keepArtistPictures(index.artist_pictures); runCatching { cursorFile.writeText(index.cursor) } }
                val away = ServerReach.unreachable.value
                if (!away) readAt = System.currentTimeMillis()
                _state.update { it.copy(tracks = tracks, playlists = playlists, artistPictures = index.artist_pictures, offline = away, refreshing = false, read = true, problem = null) }
                keepPlaylistSongs()
                if (!away) withContext(Dispatchers.IO) { runCatching { Extras.backfill(getApplication(), c, store, tracks) } }
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                // A token without the media switches, an old server or no connection: the kept copy stays.
                val said = when {
                    e is java.io.IOException -> null
                    e is ApiException && e.status == 403 -> tr(R.string.this_token_is_not_for_sound_or_music_is)
                    e is ApiException && e.status == 404 -> tr(R.string.the_server_has_music_switched_off_or_is)
                    else -> calmText(e, tr(R.string.the_music_list_could_not_be_fetched))
                }
                _state.update { it.copy(offline = e is java.io.IOException, refreshing = false, problem = said) }
            }
        }
    }

    /** Sends waiting plays and reads the playlists and collections again, since listening changes them. */
    fun refreshCollections() {
        val c = client ?: return
        viewModelScope.launch {
            runCatching { withContext(Dispatchers.IO) { store.sendPlays(c) }; Waiting.playlists(c.api.musicPlaylists().kept(), outbox.changes.value) }.onSuccess { found ->
                withContext(Dispatchers.IO) { store.keepPlaylists(found) }
                _state.update { it.copy(playlists = found) }
                keepPlaylistSongs()
            }.onFailure { if (it is CancellationException) throw it }
        }
    }

    fun say(message: String) = _state.update { it.copy(message = message) }
    fun clearMessage() = _state.update { it.copy(message = null) }

    /** Sends the changes made while the server was away; one the server refused is said once, quietly. */
    private suspend fun sendWaiting(c: CurodavClient) {
        if (outbox.waiting == 0) return
        val refused = outbox.send { Waiting.send(c, it) }
        if (refused > 0) say(if (refused == 1) tr(R.string.the_server_did_not_take_one_change_made) else tr(R.string.the_server_did_not_take_changes_made_offline, refused))
    }

    private fun act(done: String? = null, call: suspend (CurodavClient) -> Unit) {
        val c = client ?: return
        viewModelScope.launch {
            try {
                call(c)
                val playlists = c.api.musicPlaylists().kept()
                withContext(Dispatchers.IO) { store.keepPlaylists(playlists) }
                _state.update { it.copy(playlists = playlists, message = done) }
                keepPlaylistSongs()
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                say(calmText(e, tr(R.string.this_needs_a_connection_to_the_server)))
            }
        }
    }

    /**
     * A like or a playlist change shows at once and is kept in the outbox until the server has it: sent straight away when it
     * answers, else on the next refresh (the strip counts what waits).
     */
    private fun queue(kind: String, key: String, body: kotlinx.serialization.json.JsonObject = kotlinx.serialization.json.JsonObject(emptyMap()),
                      replacing: Boolean = false, done: String? = null) {
        outbox.add(kind, key, body, replacing)
        val shown = Waiting.playlists(store.playlists, outbox.of(kind).takeLast(1))
        val tracks = Waiting.tracks(_state.value.tracks, outbox.of(Waiting.FAVOURITE))
        viewModelScope.launch {
            withContext(Dispatchers.IO) { store.keepPlaylists(shown); store.keepTracks(tracks) }
            _state.update { it.copy(playlists = shown, tracks = tracks, message = done ?: it.message) }
            if (kind == Waiting.FAVOURITE) PlayerWidgets.redraw(getApplication())
            keepPlaylistSongs()
            val c = client ?: return@launch
            sendWaiting(c)
            if (outbox.waiting == 0) refreshCollections()
        }
    }

    fun favourite(path: String) {
        val on = _state.value.tracks.firstOrNull { it.path == path }?.favourite != true
        queue(Waiting.FAVOURITE, path, Waiting.favourite(on), replacing = true)
    }

    fun create(name: String, tracks: List<String>? = null, rules: Rules? = null) =
        queue(Waiting.NEW, UUID.randomUUID().toString(), Waiting.playlist(name, tracks = tracks, rules = rules), done = tr(R.string.made, name))
    fun addTo(playlist: Playlist, paths: List<String>) {
        val now = _state.value.playlists.items.firstOrNull { it.uid == playlist.uid } ?: playlist
        queue(Waiting.CHANGE, playlist.uid, Waiting.playlist(tracks = now.tracks + paths), done = tr(R.string.added_to, playlist.name))
    }
    fun change(uid: String, name: String? = null, description: String? = null, tracks: List<String>? = null, rules: Rules? = null) =
        queue(Waiting.CHANGE, uid, Waiting.playlist(name, description, tracks, rules))

    fun picture(uid: String, uri: Uri?) = act { c ->
        val bytes = uri?.let { withContext(Dispatchers.IO) { getApplication<Application>().contentResolver.openInputStream(it)?.use { s -> s.readBytes() } } } ?: return@act
        c.api.musicSetPicture(uid, ApiFile("picture", bytes, "image/*"))
    }

    fun delete(playlist: Playlist) { queue(Waiting.DELETE, playlist.uid); _state.update { s -> s.copy(removed = playlist) } }
    fun undoDelete() {
        val gone = _state.value.removed ?: return
        _state.update { it.copy(removed = null) }
        // While the removal still waits, bringing it back is only shown; the server is sent both in order.
        outbox.add(Waiting.RESTORE, gone.uid, replacing = false)
        val back = store.playlists.let { p -> if (p.items.any { it.uid == gone.uid }) p else p.copy(items = p.items + gone) }
        viewModelScope.launch {
            withContext(Dispatchers.IO) { store.keepPlaylists(back) }
            _state.update { it.copy(playlists = back) }
            client?.let { sendWaiting(it); if (outbox.waiting == 0) refreshCollections() }
        }
    }
    fun forgetRemoved() = _state.update { it.copy(removed = null) }

    /** Keeps songs for listening without a connection; it goes on when the app is left. */
    fun download(tracks: List<Track>) {
        val wanted = tracks.filter { !store.kept(it) }
        if (wanted.isEmpty()) { say(tr(R.string.already_on_this_phone)); return }
        val asked = wanted.map { it.path }.toSet()
        if (_state.value.settings.removedByHand.any { it in asked }) settings { it.copy(removedByHand = it.removedByHand.filterNot { p -> p in asked }) }
        Downloads.queueTracks(getApplication(), wanted)
        say(if (wanted.size == 1) tr(R.string.downloading_1_song) else tr(R.string.downloading_songs_2, wanted.size))
    }

    private fun watchDownloads() {
        viewModelScope.launch {
            var done = emptySet<UUID>()
            var first = true
            WorkManager.getInstance(getApplication<Application>()).getWorkInfosByTagFlow(MUSIC_DOWNLOADS).collect { infos ->
                val finished = infos.filter { it.state.isFinished }
                val failed = finished.any { it.state == WorkInfo.State.FAILED && it.id !in done }
                done = finished.map { it.id }.toSet()
                val left = infos.size - finished.size
                val works = infos.mapNotNull { info ->
                    val path = info.tags.firstOrNull { it.startsWith(PATH_TAG) }?.removePrefix(PATH_TAG) ?: return@mapNotNull null
                    DownloadQueue.Work(path, info.state, WIFI_TAG in info.tags || info.constraints.requiredNetworkType == NetworkType.UNMETERED,
                        info.progress.getBoolean(org.curodav.sound.TrackWorker.TURN, true))
                }
                val (queue, lost) = DownloadQueue.rows(works)
                withContext(Dispatchers.IO) { store.rescanKept() }
                val gone = lost.filter { f -> _state.value.tracks.firstOrNull { it.path == f.path }?.let { store.kept(it) } != true }
                _state.update { it.copy(downloading = left, files = it.files + 1, queue = queue, failed = gone,
                    message = if (failed && !first) tr(R.string.a_song_could_not_be_downloaded) else it.message) }
                first = false
            }
        }
    }

    private val comesBack get() = tr(R.string.playlist_songs_come_back_on_the_next)

    private fun inPlaylists(paths: Collection<String>): Boolean {
        val state = _state.value
        return state.settings.keepPlaylists && state.playlists.items.any { p -> p.tracks.any { it in paths } }
    }

    fun cancelQueued(path: String) {
        Downloads.cancelTrack(getApplication(), path)
        if (inPlaylists(listOf(path))) say(comesBack)
    }

    fun cancelQueue() {
        val paths = _state.value.queue.map { it.path }
        Downloads.cancelTracks(getApplication())
        say(if (inPlaylists(paths)) comesBack else tr(R.string.download_queue_emptied))
    }

    /** Songs waiting for Wi-Fi download on any connection; songs that failed are asked for once more. */
    fun downloadNow(paths: List<String>) {
        val tracks = Music.named(_state.value.tracks, paths).filter { !store.kept(it) }
        if (tracks.isNotEmpty()) Downloads.queueTracks(getApplication(), tracks)
    }

    /** Removing songs from the phone always asks first, naming the song or how many. */
    fun askRemove(tracks: List<Track>) { if (tracks.isNotEmpty()) _state.update { it.copy(confirmRemove = tracks) } }
    fun cancelRemove() = _state.update { it.copy(confirmRemove = null) }
    fun confirmRemove() {
        val tracks = _state.value.confirmRemove ?: return
        _state.update { it.copy(confirmRemove = null) }
        settings { it.copy(removedByHand = (it.removedByHand + tracks.map { t -> t.path }).distinct().takeLast(5000)) }
        removeDownloads(tracks)
    }

    fun songLimit(limit: Int) {
        settings { it.copy(songLimit = limit) }
        keepPlaylistSongs()
    }

    fun keepPlaylists(on: Boolean) {
        settings { it.copy(keepPlaylists = on) }
        if (on) keepPlaylistSongs()
    }

    /**
     * Queues the playlist songs that are not on the phone yet, up to the song limit; what is already waiting stays as it is. It
     * follows the download setting (Wi-Fi only when Settings, Downloads and storage says so) and never removes anything.
     */
    private fun keepPlaylistSongs() {
        if (!_state.value.settings.keepPlaylists) { _state.update { it.copy(notDownloaded = 0) }; return }
        viewModelScope.launch(Dispatchers.IO) {
            val state = _state.value
            val held = state.settings.removedByHand.toSet()
            val wanted = Music.named(state.tracks, state.playlists.items.flatMap { it.tracks }.distinct()).filter { !store.kept(it) && it.path !in held }
            val queued = state.queue.map { it.path }.toSet()
            val (take, skipped) = SongLimit.split(wanted, state.settings.songLimit, store.keptCount() + queued.size) { it.path in queued }
            if (take.isNotEmpty()) Downloads.queueTracks(getApplication(), take)
            _state.update { it.copy(notDownloaded = skipped) }
        }
    }

    private fun removeDownloads(tracks: List<Track>) {
        viewModelScope.launch(Dispatchers.IO) { tracks.forEach { store.file(it).delete(); Extras.drop(getApplication(), client, store, it) }; store.rescanKept(); _state.update { it.copy(files = it.files + 1) } }
    }

    private fun settings(change: (PlayerSettings) -> PlayerSettings) {
        val next = store.change(change)
        _state.update { it.copy(settings = next) }
        PlaybackService.instance?.applySettings()
    }

    fun replayGain(on: Boolean) = settings { it.copy(replayGain = on) }
    fun equalizer(on: Boolean) = settings { it.copy(equalizer = on) }
    fun zeroPauses(on: Boolean) = settings { it.copy(zeroPauses = on) }
    fun pauseOnUnplug(on: Boolean) = settings { it.copy(pauseOnUnplug = on, playOnReturn = it.playOnReturn && on) }
    fun playOnReturn(on: Boolean) = settings { it.copy(playOnReturn = on) }
    fun fade(on: Boolean) = settings { it.copy(fade = on) }
    fun stepBack(on: Boolean) = settings { it.copy(stepBack = on) }
    fun volumeCurve(on: Boolean) = settings { it.copy(volumeCurve = on) }
    fun bands(next: List<Float>) = settings { it.copy(equalizer = true, bands = next) }

    fun loadLyrics(track: Track, again: Boolean = false) {
        val c = client
        val kept = java.io.File(store.file(track).path + ".lyrics")
        val json = kotlinx.serialization.json.Json { ignoreUnknownKeys = true }
        _state.update { it.copy(lyrics = null) }
        viewModelScope.launch {
            val found = runCatching { c!!.api.musicLyrics(track.ref, again = again).kept() }.onSuccess { l ->
                withContext(Dispatchers.IO) { kept.parentFile?.mkdirs(); kept.writeText(json.encodeToString(Lyrics.serializer(), l)) }
            }.getOrElse { if (it is CancellationException) throw it; runCatching { json.decodeFromString(Lyrics.serializer(), kept.readText()) }.getOrDefault(Lyrics()) }
            _state.update { it.copy(lyrics = track.path to found, online = found.online.takeIf { found.source.isNotEmpty() || found.online } ?: it.online) }
        }
    }

    fun readLyricsOnline() {
        val c = client ?: return
        viewModelScope.launch { runCatching { c.api.musicLyricsOnlineState().online }.onSuccess { on -> _state.update { it.copy(online = on) } } }
    }

    fun lyricsOnline(on: Boolean, then: Track? = null) = act {
        it.api.musicLyricsOnline(MusicSwitchBody(on))
        _state.update { s -> s.copy(online = on) }
        if (then != null) loadLyrics(then, again = true)
    }

    fun loadReview(range: String) {
        val c = client ?: return
        viewModelScope.launch {
            runCatching { c.api.musicStats(range).kept() }.onSuccess { s -> _state.update { it.copy(review = range to s) } }.onFailure { if (it is CancellationException) throw it }
        }
    }

    fun loadStats(range: String) {
        val c = client ?: return
        _state.update { it.copy(stats = null) }
        viewModelScope.launch {
            runCatching { c.api.musicStats(range).kept() }.onSuccess { s -> _state.update { it.copy(stats = range to s) } }.onFailure { if (it is CancellationException) throw it }
        }
    }
}
