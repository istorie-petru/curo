package org.curodav.sound

import org.curodav.design.trn
import org.curodav.design.CurodavAppIdentity
import org.curodav.design.CurodavConnectScreen
import org.curodav.design.CurodavSettingsScreen
import org.curodav.design.CurodavSettingsPage
import org.curodav.design.CurodavSettingsSection
import org.curodav.design.CurodavDownloads
import androidx.compose.material.icons.outlined.Headphones
import androidx.compose.material.icons.outlined.Lyrics
import org.curodav.design.CurodavSignOut
import org.curodav.design.CurodavAboutScreen
import android.app.Application
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.text.format.Formatter
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Logout
import androidx.compose.material.icons.automirrored.filled.QueueMusic
import androidx.compose.material.icons.automirrored.outlined.QueueMusic
import androidx.compose.material.icons.filled.BarChart
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.LibraryMusic
import androidx.compose.material.icons.filled.Menu
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material.icons.outlined.LibraryMusic
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.colorResource
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.media3.common.util.UnstableApi
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import org.curodav.design.AskForNotifications
import org.curodav.design.CurodavAlertHost
import org.curodav.design.CurodavBottomBarSlot
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavChoiceDialog
import org.curodav.design.CurodavChoices
import org.curodav.design.CurodavConfirmDialog
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavScanButton
import org.curodav.design.CurodavScreens
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSheet
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavStat
import org.curodav.design.CurodavSwitchRow
import org.curodav.design.CurodavTabTopBar
import org.curodav.design.CurodavTheme
import org.curodav.design.CurodavTopBar
import org.curodav.design.CurodavValueRow
import org.curodav.design.ThemeMode
import org.curodav.design.rememberCurodavAlerts
import org.curodav.sdk.ApiException
import org.curodav.sdk.Connection
import org.curodav.sdk.ConnectionStore
import org.curodav.sdk.CurodavClient
import org.curodav.sdk.api.api
import org.curodav.sdk.kept
import org.curodav.sdk.pairingConnection
import org.curodav.sound.music.MiniPlayer
import org.curodav.sound.music.Music
import org.curodav.sound.music.AlbumsPage
import org.curodav.sound.music.ArtistPage
import org.curodav.sound.music.ArtistsPage
import org.curodav.sound.music.EqualiserPage
import org.curodav.sound.music.FolderPage
import org.curodav.sound.music.GenresPage
import org.curodav.sound.music.GroupPage
import org.curodav.sound.music.HomePage
import org.curodav.sound.music.LibraryPage
import org.curodav.sound.music.LocalOpen
import org.curodav.sound.music.PlaylistsPage
import org.curodav.sound.music.SearchPage
import org.curodav.sound.music.SongsPage
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.material.icons.filled.Equalizer
import org.curodav.design.CurodavMotion
import org.curodav.sound.music.MusicState
import org.curodav.sound.music.MusicViewModel
import org.curodav.sound.music.PlayerScreen
import org.curodav.sound.music.PlaylistScreen
import org.curodav.design.CurodavProfileRow
import org.curodav.design.tr
import org.curodav.sdk.person

enum class Tab(private val words: Int) { Home(R.string.tab_home), Search(R.string.tab_search), Playlists(R.string.tab_playlists), Library(R.string.tab_library);
    val label get() = tr(words)
}

sealed interface Screen {
    /** An album, genre or automatic collection. */
    data class Songs(val key: String) : Screen
    data class Artist(val name: String) : Screen
    data class Playlist(val uid: String) : Screen
    /** A page of the library: artists, albums, recent, songs, favourites, kept, genres, playlists. */
    data class Section(val name: String) : Screen
    data class Folder(val path: String) : Screen
    data object Equaliser : Screen
    data object Statistics : Screen
    data object Downloads : Screen
    data object Settings : Screen
    data object About : Screen
}

/** The screen a key leads to. */
fun screenFor(key: String): Screen = when (key.substringBefore(':')) {
    "playlist" -> Screen.Playlist(key.substringAfter(':'))
    "artist" -> Screen.Artist(key.substringAfter(':'))
    "dir" -> Screen.Folder(key.substringAfter(':'))
    "list" -> Screen.Section(key.substringAfter(':'))
    else -> Screen.Songs(key)
}

data class ShellState(val connection: Connection? = null, val tab: Tab = Tab.Home, val screens: List<Screen> = emptyList(),
                      val loading: Boolean = false, val message: String? = null)

/** Connection, tabs and screens; the music itself lives in [MusicViewModel]. */
class ShellViewModel(app: Application) : AndroidViewModel(app) {
    private val connections = ConnectionStore(app)
    val settingsStore = SettingsStore(app)
    private val _state = MutableStateFlow(ShellState(connection = connections.load()))
    val state = _state.asStateFlow()

    /** The server is asked for the song list before the connection is kept, so a wrong token says so at once. */
    fun connect(connection: Connection) {
        val client = CurodavClient(connection)
        viewModelScope.launch {
            _state.update { it.copy(loading = true, message = null) }
            try {
                client.api.musicTracks().kept().items
                connections.save(connection)
                _state.update { it.copy(connection = connection, loading = false) }
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                _state.update { it.copy(loading = false, message = explain(e)) }
            } finally { client.close() }
        }
    }

    fun disconnect() { connections.clear(); _state.value = ShellState() }
    fun tab(tab: Tab) = _state.update { it.copy(tab = tab, screens = emptyList()) }
    fun show(screen: Screen) = _state.update { it.copy(screens = it.screens + screen) }
    fun back() = _state.update { if (it.screens.isNotEmpty()) it.copy(screens = it.screens.dropLast(1)) else it.copy(tab = Tab.Home) }
    fun clearMessage() = _state.update { it.copy(message = null) }
}

private fun explain(e: Exception): String = when {
    e is ApiException && e.status == 401 -> tr(R.string.the_server_did_not_accept_the_token)
    e is ApiException && e.status == 403 -> tr(R.string.the_token_needs_the_media_switches_make_a)
    e is ApiException && e.status == 404 -> tr(R.string.the_server_has_no_music_or_is_older_than)
    e is java.io.IOException -> org.curodav.design.CALM_AWAY
    else -> org.curodav.design.calmWords(e)
}

@Composable
fun soundApp() = CurodavAppIdentity("Curosound", colorResource(R.color.ic_launcher_background), painterResource(R.drawable.ic_launcher_foreground),
    "Kotlin, Jetpack Compose, Material 3, Media3, Ktor, Coil (Apache 2.0)")

@UnstableApi
class MainActivity : ComponentActivity() {
    private val model: ShellViewModel by viewModels()
    private val music: MusicViewModel by viewModels()

    override fun attachBaseContext(base: android.content.Context) { super.attachBaseContext(base); org.curodav.design.CurodavWords.dress(this, base) }

    override fun onCreate(savedInstanceState: Bundle?) {
        // The kept song index is read on its own thread while the window is being made, instead of after, on the main thread.
        if (savedInstanceState == null) Thread { org.curodav.sound.music.MusicStore.get(applicationContext) }.apply { priority = Thread.MAX_PRIORITY }.start()
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        if (savedInstanceState == null) pair(intent)
        org.curodav.design.CurodavAvatar.actions = org.curodav.design.CurodavAvatarActions({ model.show(Screen.Settings) }, { model.show(Screen.Statistics) }, { soundSignOut(model) }, app = "Sound")
        setContent {
            val settings by model.settingsStore.flow.collectAsState()
            CurodavTheme(dynamicColor = settings.dynamicColor, mode = settings.theme, app = org.curodav.design.CurodavApp.Sound) {
                Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                    val state by model.state.collectAsState()
                    val covers = remember(state.connection) { state.connection?.let { covers(applicationContext, CurodavClient(it)) } }
                    LaunchedEffect(state.connection) { if (state.connection == null) music.signedOut() else music.connected() }
                    CompositionLocalProvider(LocalCovers provides covers) {
                        if (state.connection == null) ConnectScreen(state, model) else SoundApp(state, model, music)
                    }
                }
            }
        }
    }

    override fun onResume() {
        super.onResume()
        music.refreshIfOld()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        pair(intent)
    }

    private fun pair(intent: Intent?) {
        val data = intent?.data ?: return
        if (data.scheme != "curodav" || data.host !in setOf("pair", "pair-all")) return
        org.curodav.sdk.Pairing.open(this, data.toString(), model::connect)
    }
}

@Composable
fun ConnectScreen(state: ShellState, model: ShellViewModel) {
    val context = LocalContext.current
    CurodavConnectScreen(soundApp(), state.loading, state.message, if (BuildConfig.DEBUG) "http://10.0.2.2:8464" else "",
        { text -> org.curodav.design.pairAll(context, text)?.also { model.connect(it) } != null }, { url, token -> model.connect(Connection(url, token)) })
}

@UnstableApi
@Composable
fun SoundApp(state: ShellState, model: ShellViewModel, music: MusicViewModel) {
    AskForNotifications()
    val alerts = rememberCurodavAlerts()
    val songs by music.state.collectAsState()
    val playing by music.player.playing.collectAsState()
    var player by rememberSaveable { mutableStateOf(false) }
    var review by rememberSaveable { mutableStateOf(false) }
    val current = playing.path
    val open: (String) -> Unit = { model.show(screenFor(it)) }
    // While the full player is up it shows the messages itself.
    songs.confirmRemove?.let { gone ->
        org.curodav.design.CurodavConfirmDialog(
            if (gone.size == 1) tr(R.string.remove_from_this_phone, gone.single().title.ifBlank { gone.single().path.substringAfterLast('/') }) else tr(R.string.remove_songs_from_this_phone, gone.size),
            tr(R.string.they_stay_on_the_server_and_in_your), tr(R.string.remove), music::confirmRemove, music::cancelRemove, danger = true)
    }
    LaunchedEffect(songs.message, player) { if (!player) songs.message?.let { music.clearMessage(); alerts.show(it) } }
    LaunchedEffect(songs.removed) {
        val gone = songs.removed ?: return@LaunchedEffect
        alerts.show(org.curodav.design.CurodavAlert(tr(R.string.deleted, gone.name), org.curodav.design.AlertKind.Undo, tr(R.string.undo), music::undoDelete, music::forgetRemoved))
    }
    LaunchedEffect(state.message) { state.message?.let { alerts.show(it); model.clearMessage() } }
    org.curodav.design.CurodavBackHandler(enabled = state.screens.isNotEmpty() || state.tab != Tab.Home) { model.back() }
    val saved = rememberSaveableStateHolder()
    // Wide screens: a rail instead of the bottom bar, and an album, artist or playlist opens in the right panel.
    val wide = org.curodav.design.curodavWide()
    val tabIcons = mapOf(Tab.Home to (Icons.Filled.Home to Icons.Outlined.Home), Tab.Search to (Icons.Filled.Search to Icons.Filled.Search),
        Tab.Playlists to (Icons.AutoMirrored.Filled.QueueMusic to Icons.AutoMirrored.Filled.QueueMusic),
        Tab.Library to (Icons.Filled.LibraryMusic to Icons.Outlined.LibraryMusic))
    val panel = state.screens.singleOrNull()?.takeIf { wide && (it is Screen.Songs || it is Screen.Artist || it is Screen.Playlist) }
    val stack = if (panel != null) emptyList() else state.screens
    CompositionLocalProvider(LocalOpen provides open, org.curodav.sound.music.LocalArtistPictures provides songs.artistPictures) {
        Box {
            Scaffold(
                snackbarHost = { CurodavAlertHost(alerts) },
                contentWindowInsets = WindowInsets(0),
                bottomBar = {
                    // The mini player and the tabs stay through every page, so the music is always one tap away.
                    Column(Modifier.background(MaterialTheme.colorScheme.background)) {
                        val track = remember(songs.tracks, current) { songs.tracks.firstOrNull { it.path == current } }
                        MiniPlayer(playing, track, music) { player = true }
                        val kept = remember(songs.files, songs.tracks, songs.offline) { if (songs.offline) songs.tracks.count { music.store.kept(it) } else 0 }
                        org.curodav.design.CurodavStatusStrip(songs.offline, onRetry = music::refresh, waiting = songs.waiting,
                            offlineText = if (!songs.page.has) songs.page.offlineText else if (kept == 0) tr(R.string.server_cant_be_reached_no_songs_on_this) else trn(R.plurals.n_songs_on_this_phone, kept),
                            offlineAction = if (kept == 0) null else tr(R.string.play_them) to { music.player.play(songs.tracks.filter { music.store.kept(it) }.map { it.path }, shuffle = true) },
                            note = songs.notDownloaded.takeIf { it > 0 }?.let { tr(R.string.song_limit_reached_not_downloaded, it) })
                        // Settings and Statistics are pages of their own: the tabs step aside there, as in the other apps.
                        val ownPage = state.screens.lastOrNull().let { it == Screen.Settings || it == Screen.Statistics }
                        if (!wide && !ownPage) NavigationBar(containerColor = MaterialTheme.colorScheme.background) {
                            val icons = mapOf(Tab.Home to (Icons.Filled.Home to Icons.Outlined.Home), Tab.Search to (Icons.Filled.Search to Icons.Filled.Search),
                                Tab.Playlists to (Icons.AutoMirrored.Filled.QueueMusic to Icons.AutoMirrored.Filled.QueueMusic),
                                Tab.Library to (Icons.Filled.LibraryMusic to Icons.Outlined.LibraryMusic))
                            Tab.entries.forEach { tab ->
                                NavigationBarItem(state.tab == tab, { model.tab(tab) }, { Icon(icons.getValue(tab).let { if (state.tab == tab) it.first else it.second }, null) }, label = { Text(tab.label) })
                            }
                        }
                    }
                },
            ) { pad ->
                org.curodav.design.CurodavRailFrame(wide, {
                    org.curodav.design.CurodavRail(Tab.entries.map { org.curodav.design.CurodavNavItem(it.label, tabIcons.getValue(it).second, tabIcons.getValue(it).first) },
                        state.tab.ordinal) { model.tab(Tab.entries[it]) }
                }) {
                CurodavScreens(state.tab to stack, { it.second.size }, { (tab, screens) -> if (screens.isEmpty()) tab else "${screens.size}:${screens.last()}" },
                    Modifier.padding(pad).fillMaxSize(),
                    order = { it.first.ordinal }) { (tab, screens) ->
                    val screen = screens.lastOrNull()
                    val all: (String) -> Unit = { name -> model.show(if (name == "folders") Screen.Folder("") else Screen.Section(name)) }
                    saved.SaveableStateProvider(if (screen == null) tab.name else "${screens.size}:$screen") {
                        when (screen) {
                            null -> org.curodav.design.CurodavListDetail(panel?.let { p -> {
                                when (p) {
                                    is Screen.Songs -> GroupPage(p.key, songs, music, current, model::back)
                                    is Screen.Artist -> ArtistPage(p.name, songs, music, current, model::back)
                                    is Screen.Playlist -> PlaylistScreen(p.uid, songs, music, current, model::back)
                                    else -> {}
                                }
                            } }) {
                                when (tab) {
                                    Tab.Home -> HomePage(songs, music, { model.tab(Tab.Search) }, { model.show(Screen.Settings) }, all, { model.show(Screen.Statistics) }, soundSignOut(model))
                                    Tab.Search -> SearchPage(songs, music, current)
                                    Tab.Playlists -> PlaylistsPage(songs, music, search = { model.tab(Tab.Search) })
                                    Tab.Library -> LibraryPage(songs, music, all) { model.tab(Tab.Search) }
                                }
                            }
                            is Screen.Songs -> GroupPage(screen.key, songs, music, current, model::back)
                            is Screen.Artist -> ArtistPage(screen.name, songs, music, current, model::back)
                            is Screen.Playlist -> PlaylistScreen(screen.uid, songs, music, current, model::back)
                            is Screen.Folder -> FolderPage(screen.path, songs, music, current, model::back)
                            is Screen.Section -> when (screen.name) {
                                "artists" -> ArtistsPage(songs, model::back)
                                "albums" -> AlbumsPage(songs, model::back)
                                "recent" -> AlbumsPage(songs, model::back, newest = true)
                                "genres" -> GenresPage(songs, model::back)
                                "playlists" -> PlaylistsPage(songs, music, model::back)
                                else -> SongsPage(screen.name, songs, music, current, model::back)
                            }
                            Screen.Equaliser -> EqualiserPage(songs, music, model::back)
                            Screen.Downloads -> org.curodav.sound.music.DownloadsPage(songs, music, model::back)
                            Screen.Statistics -> StatisticsScreen(songs, music, model) { review = true }
                            Screen.Settings -> SettingsScreen(state, model, songs, music)
                            Screen.About -> AboutScreen(state, model)
                        }
                    }
                }
                }
            }
            AnimatedVisibility(player && current != null, enter = slideInVertically(CurodavMotion.offset) { it }, exit = slideOutVertically(CurodavMotion.offset) { it }) {
                PlayerScreen(playing, songs, music) { player = false }
            }
            if (review) org.curodav.sound.music.SoundReview(songs, music) { review = false }
        }
    }
}

private fun time(seconds: Int) = when {
    seconds == 0 -> tr(R.string.n_0_min)
    seconds < 60 -> tr(R.string.under_a_minute)
    seconds < 3600 -> tr(R.string.min, seconds / 60)
    else -> tr(R.string.h_min, seconds / 3600, seconds % 3600 / 60)
}

@UnstableApi
@Composable
fun StatisticsScreen(songs: MusicState, music: MusicViewModel, model: ShellViewModel, review: () -> Unit) {
    var range by rememberSaveable { mutableStateOf("month") }
    LaunchedEffect(range) { music.loadStats(range) }
    val listened = songs.stats?.takeIf { it.first == range }?.second
    org.curodav.design.CurodavStatisticsScreen(model::back, tr(R.string.your_sound_replay, java.time.LocalDate.now().year), review, range, { range = it }, listened != null) {
        if (listened == null) return@CurodavStatisticsScreen
        Row(horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md)) {
            CurodavStat(time(listened.seconds), tr(R.string.listened), Modifier.weight(1f)); CurodavStat("${listened.plays}", tr(R.string.songs_played), Modifier.weight(1f))
        }
        listOf(tr(R.string.top_songs) to listened.songs.map { it.title.ifBlank { it.path } to it.plays }, tr(R.string.top_artists) to listened.artists.map { it.artist to it.plays },
            tr(R.string.top_albums) to listened.albums.map { it.album to it.plays }).forEach { (title, rows) ->
            if (rows.isNotEmpty()) CurodavSectionHeader(title)
            rows.forEach { (name, plays) -> org.curodav.design.CurodavRankRow(name, "$plays") }
        }
    }
}

/** What signing out costs in Sound, for Settings and the avatar menu. */
fun soundSignOut(model: ShellViewModel) = CurodavSignOut(tr(R.string.the_server_the_token_and_the_songs_kept_on), onSignOut = model::disconnect)

@Composable
fun SettingsScreen(state: ShellState, model: ShellViewModel, songs: MusicState, music: MusicViewModel) {
    val settings by model.settingsStore.flow.collectAsState()
    LaunchedEffect(Unit) { music.readLyricsOnline() }
    val online = songs.online ?: (songs.lyrics?.second?.online == true)
    val pages = listOf(
        CurodavSettingsPage(tr(R.string.playback), Icons.Outlined.Headphones,
            listOf(if (songs.settings.replayGain) tr(R.string.even_loudness) else "", if (songs.settings.equalizer) tr(R.string.equaliser_on) else "").filter { it.isNotEmpty() }.joinToString(", ").ifEmpty { tr(R.string.as_the_files_are) }) {
            CurodavSwitchRow(tr(R.string.even_loudness_replaygain), songs.settings.replayGain, music::replayGain, tr(R.string.turns_loud_tracks_down_when_the_files_carry))
            CurodavValueRow(tr(R.string.equaliser), if (songs.settings.equalizer) tr(R.string.on) else tr(R.string.off)) { model.show(Screen.Equaliser) }
            val p = songs.settings
            CurodavSectionHeader(tr(R.string.volume_and_devices))
            CurodavSwitchRow(tr(R.string.volume_at_0_pauses), p.zeroPauses, music::zeroPauses, tr(R.string.turning_it_up_again_plays_on))
            CurodavSwitchRow(tr(R.string.pause_when_headphones_go), p.pauseOnUnplug, music::pauseOnUnplug, tr(R.string.wired_or_bluetooth))
            if (p.pauseOnUnplug) CurodavSwitchRow(tr(R.string.play_on_when_they_come_back), p.playOnReturn, music::playOnReturn, tr(R.string.only_if_they_paused_it_within_30_min))
            CurodavSwitchRow(tr(R.string.volume_on_a_curve), p.volumeCurve, music::volumeCurve, tr(R.string.quiet_steps_close_together_the_top_one_full))
            CurodavSwitchRow(tr(R.string.fade_on_pause_and_play), p.fade, music::fade, tr(R.string.half_a_second_no_clicks))
            CurodavSwitchRow(tr(R.string.step_back_after_a_long_pause), p.stepBack, music::stepBack, tr(R.string.n_5_seconds_after_an_hour_away))
        },
        CurodavSettingsPage(tr(R.string.lyrics), Icons.Outlined.Lyrics, if (online) tr(R.string.looked_for_online) else tr(R.string.only_lyrics_on_the_server)) {
            CurodavSwitchRow(tr(R.string.look_for_lyrics_online), online, { music.lyricsOnline(it) },
                tr(R.string.the_server_asks_lrclib_sending_a_songs))
        },
    )
    CurodavSettingsScreen(model::back, soundApp(), state.connection, settings.theme, { v -> model.settingsStore.update { it.copy(theme = v) } }, soundSignOut(model),
        pages = pages, dynamicColor = settings.dynamicColor, onDynamicColor = { v -> model.settingsStore.update { it.copy(dynamicColor = v) } },
        downloads = CurodavDownloads(listOf("music/files"), org.curodav.sound.music.queueSummary(songs).let { if (it == tr(R.string.empty)) "" else it }) {
            CurodavSectionHeader(tr(R.string.queue))
            CurodavValueRow(tr(R.string.download_queue), org.curodav.sound.music.queueSummary(songs)) { model.show(Screen.Downloads) }
            CurodavSwitchRow(tr(R.string.download_songs_added_to_playlists), songs.settings.keepPlaylists, music::keepPlaylists,
                tr(R.string.songs_in_your_playlists_here_or_on_the_web))
            if (songs.settings.keepPlaylists) org.curodav.sound.music.SongLimitRow(songs.settings.songLimit, music::songLimit)
            if (songs.notDownloaded > 0) Text(tr(R.string.song_limit_reached_not_downloaded_nothing, songs.notDownloaded),
                Modifier.padding(horizontal = org.curodav.design.CurodavSpacing.Lg, vertical = org.curodav.design.CurodavSpacing.Sm),
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        },
        sync = CurodavSettingsSection(tr(R.string.songs_on_the_server, songs.tracks.size)) {
            CurodavValueRow(tr(R.string.refresh_the_music_list), tr(R.string.songs, songs.tracks.size)) { music.refresh() }
        })
}

@Composable
fun AboutScreen(state: ShellState, model: ShellViewModel) = CurodavAboutScreen(soundApp(), state.connection?.baseUrl.orEmpty(), model::back)
