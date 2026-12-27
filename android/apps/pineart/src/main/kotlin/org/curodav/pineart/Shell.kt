package org.curodav.pineart

import org.curodav.design.CurodavAppIdentity
import org.curodav.design.CurodavConnectScreen
import org.curodav.design.CurodavSettingsScreen
import org.curodav.design.CurodavSettingsPage
import org.curodav.design.CurodavSettingsSection
import androidx.compose.material.icons.outlined.AccountCircle
import androidx.compose.material.icons.outlined.Collections
import androidx.compose.material.icons.outlined.Widgets
import org.curodav.design.CurodavSignOut
import org.curodav.design.CurodavAboutScreen
import org.curodav.pineart.data.Logic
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
import androidx.compose.material.icons.filled.Image
import androidx.compose.material.icons.filled.Dashboard
import androidx.compose.material.icons.outlined.Image
import androidx.compose.material.icons.outlined.Dashboard
import androidx.compose.foundation.layout.aspectRatio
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
import org.curodav.sdk.pairingConnection
import org.curodav.sdk.pictureUrl
import org.curodav.pineart.art.ArtState
import org.curodav.pineart.art.ArtViewModel
import org.curodav.pineart.art.PictureScreen
import org.curodav.pineart.art.SaveSheet
import org.curodav.pineart.art.BoardPage
import org.curodav.pineart.art.BoardsPage
import org.curodav.pineart.art.CategoriesPage
import org.curodav.pineart.art.CleanupPage
import org.curodav.pineart.art.CropScreen
import org.curodav.pineart.art.FeedPage
import org.curodav.pineart.art.FoundPage
import org.curodav.pineart.art.KeywordsPage
import org.curodav.pineart.art.Label
import org.curodav.pineart.art.PageTitle
import org.curodav.pineart.art.ProfileSheet
import org.curodav.pineart.art.RulesPage
import org.curodav.pineart.art.TrashPage
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.material.icons.filled.GridView
import androidx.compose.material.icons.filled.BookmarkBorder
import androidx.compose.material.icons.automirrored.filled.Article
import androidx.compose.material.icons.filled.Sell
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.core.content.FileProvider
import org.curodav.design.AlertKind
import org.curodav.design.CurodavAlert
import org.curodav.design.CurodavStatusStrip
import org.curodav.design.CurodavProfileRow
import org.curodav.design.tr
import org.curodav.sdk.person

/** What a pushed screen's place on it (scrolled to, page shown) is kept under. */
internal fun screenKey(screens: List<Screen>): String = "${screens.size}:" + when (val screen = screens.last()) {
    is Screen.Pictures -> "pictures:${screen.opened}"
    else -> screen.toString()
}

/** Art in Curo 6: the feed and the boards. Articles and saved links are Curocast's, Keywords is on the account card. */
enum class Tab(private val words: Int) { Feed(R.string.tab_feed), Boards(R.string.tab_boards);
    val label get() = tr(words)
}

sealed interface Screen {
    data class Board(val uid: String) : Screen
    /** [opened] tells one opening from the next: the same list opened at another picture starts afresh. */
    data class Pictures(val uids: List<String>, val start: Int, val opened: Long = System.nanoTime()) : Screen
    /** Everything carrying a keyword, wherever it was tapped. */
    data class Found(val keyword: String) : Screen
    data class Crop(val uid: String) : Screen
    data object Settings : Screen
    data object Review : Screen
    data object Statistics : Screen
    data object Keywords : Screen
    data object Categories : Screen
    data object Rules : Screen
    data object Cleanup : Screen
    data object Trash : Screen
    data object About : Screen
}

data class ShellState(val connection: Connection? = null, val tab: Tab = Tab.Feed, val screens: List<Screen> = emptyList(),
                      val loading: Boolean = false, val message: String? = null)

/** Connection, tabs and screens; the pictures themselves live in [ArtViewModel]. */
class ShellViewModel(app: Application) : AndroidViewModel(app) {
    private val connections = ConnectionStore(app)
    val settingsStore = SettingsStore(app)
    private val _state = MutableStateFlow(ShellState(connection = connections.load()))
    val state = _state.asStateFlow()

    /** The server is asked for the pictures before the connection is kept, so a wrong token says so at once. */
    fun connect(connection: Connection) {
        val client = CurodavClient(connection)
        viewModelScope.launch {
            _state.update { it.copy(loading = true, message = null) }
            try {
                client.api.artCollection(sensitive = false)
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
    fun back() = _state.update { if (it.screens.isNotEmpty()) it.copy(screens = it.screens.dropLast(1)) else it.copy(tab = Tab.Feed) }
    fun clearMessage() = _state.update { it.copy(message = null) }
}

private fun explain(e: Exception): String = when {
    e is ApiException && e.status == 401 -> tr(R.string.the_server_did_not_accept_the_token)
    e is ApiException && e.status == 403 -> tr(R.string.this_token_is_not_for_pineart_make_a_new)
    e is ApiException && e.status == 404 -> tr(R.string.the_server_has_no_art_or_is_older_than_the)
    e is java.io.IOException -> org.curodav.design.CALM_AWAY
    else -> org.curodav.design.calmWords(e)
}

@Composable
fun pineartApp() = CurodavAppIdentity("Art", colorResource(R.color.ic_launcher_background), painterResource(R.drawable.ic_launcher_foreground),
    "Kotlin, Jetpack Compose, Material 3, Ktor, Coil (Apache 2.0)")

class MainActivity : ComponentActivity() {
    private val model: ShellViewModel by viewModels()
    private val art: ArtViewModel by viewModels()

    override fun attachBaseContext(base: android.content.Context) { super.attachBaseContext(base); org.curodav.design.CurodavWords.dress(this, base) }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        if (savedInstanceState == null) { pair(intent); receive(intent); widget(intent) }
        org.curodav.design.CurodavAvatar.actions = org.curodav.design.CurodavAvatarActions({ model.show(Screen.Settings) }, { model.show(Screen.Statistics) }, { pineartSignOut(model) }, app = "Pineart", places = {
            // Like Mini's More: pages that need no tab of their own.
            listOf(org.curodav.design.CurodavShortcut(tr(R.string.tab_keywords), Icons.Filled.Sell, art.state.value.art.keywords.size.toString()) { model.show(Screen.Keywords) })
        })
        setContent {
            val settings by model.settingsStore.flow.collectAsState()
            CurodavTheme(mode = settings.theme, app = org.curodav.design.CurodavApp.Pineart) {
                Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                    val state by model.state.collectAsState()
                    val pictures by art.state.collectAsState()
                    val covers = remember(state.connection, pictures.nsfw) { state.connection?.let { covers(applicationContext, CurodavClient(it), private = pictures.nsfw) } }
                    LaunchedEffect(state.connection) { if (state.connection == null) { art.signedOut() } else art.connected() }
                    CompositionLocalProvider(LocalCovers provides covers, org.curodav.pineart.art.LocalNsfw provides pictures.nsfw) {
                        if (state.connection == null) ConnectScreen(state, model)
                        else {
                            PineartApp(state, model, art, pictures)
                            if (pictures.incoming.isNotEmpty()) SaveSheet(pictures, art)
                        }
                    }
                }
            }
        }
    }

    override fun onStart() {
        super.onStart()
        art.came()
    }

    override fun onStop() {
        super.onStop()
        if (!isChangingConfigurations) art.left()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        pair(intent)
        receive(intent)
        widget(intent)
    }

    /** A widget's picture opens over the collection; one the app is not showing right now is not opened. */
    private fun widget(intent: Intent?) {
        val link = intent?.dataString?.takeIf { it.startsWith(PICTURE_LINK) } ?: return
        val state = art.state.value
        val uids = Logic.visible(state.art.items, state.art.keywords, state.nsfw).map { it.uid }
        val at = uids.indexOf(link.removePrefix(PICTURE_LINK))
        // The tapped picture leads the list, so each tap is a page of its own.
        if (at >= 0) { model.tab(Tab.Feed); model.show(Screen.Pictures(uids.drop(at) + uids.take(at), 0)) }
    }

    private fun pair(intent: Intent?) {
        val data = intent?.data ?: return
        if (data.scheme != "curodav" || data.host !in setOf("pair", "pair-all")) return
        org.curodav.sdk.Pairing.open(this, data.toString(), model::connect)
    }

    /** Pictures another app shares are held until the user says how to save them. */
    private fun receive(intent: Intent?) {
        intent ?: return
        if (intent.type?.startsWith("image/") != true) return
        @Suppress("DEPRECATION")
        val uris = when (intent.action) {
            Intent.ACTION_SEND -> listOfNotNull(intent.getParcelableExtra<android.net.Uri>(Intent.EXTRA_STREAM))
            Intent.ACTION_SEND_MULTIPLE -> intent.getParcelableArrayListExtra<android.net.Uri>(Intent.EXTRA_STREAM).orEmpty()
            else -> emptyList()
        }
        if (uris.isNotEmpty()) art.receive(uris)
    }
}

@Composable
fun ConnectScreen(state: ShellState, model: ShellViewModel) {
    val context = LocalContext.current
    CurodavConnectScreen(pineartApp(), state.loading, state.message, if (BuildConfig.DEBUG) "http://10.0.2.2:8464" else "",
        { text -> org.curodav.design.pairAll(context, text)?.also { model.connect(it) } != null }, { url, token -> model.connect(Connection(url, token)) })
}

@Composable
fun PineartApp(state: ShellState, model: ShellViewModel, art: ArtViewModel, pictures: ArtState) {
    val alerts = rememberCurodavAlerts()
    val context = LocalContext.current
    fun open(uids: List<String>, start: Int) = model.show(Screen.Pictures(uids, start))
    val keyword: (String) -> Unit = { model.show(Screen.Found(it)) }
    val add = rememberLauncherForActivityResult(ActivityResultContracts.PickMultipleVisualMedia(50)) { uris -> if (uris.isNotEmpty()) art.receive(uris) }
    LaunchedEffect(pictures.message) { pictures.message?.let { art.clearMessage(); alerts.show(it) } }
    LaunchedEffect(pictures.binned) {
        val n = pictures.binned.size
        if (n > 0) alerts.show(CurodavAlert(if (n == 1) tr(R.string.moved_to_the_trash) else tr(R.string.moved_to_the_trash_2, n), AlertKind.Undo, tr(R.string.undo), art::undoBin, art::forgetBinned))
    }
    LaunchedEffect(pictures.share) {
        val file = pictures.share ?: return@LaunchedEffect
        val uri = FileProvider.getUriForFile(context, context.packageName + ".files", file)
        val send = Intent(Intent.ACTION_SEND).setType("image/*").putExtra(Intent.EXTRA_STREAM, uri).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        runCatching { context.startActivity(Intent.createChooser(send, null)) }
        art.shared()
    }
    LaunchedEffect(state.message) { state.message?.let { alerts.show(it); model.clearMessage() } }
    org.curodav.design.CurodavBackHandler(enabled = state.screens.isNotEmpty() || state.tab != Tab.Feed) { model.back() }
    fun go(tab: Tab) { model.tab(tab); art.refreshIfOld() }
    val saved = rememberSaveableStateHolder()
    var kept by rememberSaveable { mutableStateOf(emptyList<String>()) }
    LaunchedEffect(state.screens) {
        val open = state.screens.indices.map { screenKey(state.screens.subList(0, it + 1)) }
        (kept - open.toSet()).forEach(saved::removeState)
        kept = open
    }
    val settings = { model.show(Screen.Settings) }
    // Wide screens: a rail on the left instead of the bottom bar (design-system Adaptive.kt).
    val wide = org.curodav.design.curodavWide()
    Scaffold(
        // Without the bar under it, an alert has to stay clear of the gesture area itself.
        snackbarHost = { CurodavAlertHost(alerts, if (state.screens.isEmpty()) Modifier else Modifier.navigationBarsPadding()) },
        contentWindowInsets = WindowInsets(0),
        bottomBar = {
            Column(if (state.screens.isEmpty() || !pictures.offline) Modifier else Modifier.navigationBarsPadding()) {
                CurodavStatusStrip(pictures.offline, offlineText = pictures.page.offlineText, onRetry = art::refresh)
                if (!wide) CurodavBottomBarSlot(state.screens.isEmpty()) {
                    NavigationBar(containerColor = MaterialTheme.colorScheme.background) {
                        val icons = mapOf(Tab.Feed to Icons.Filled.GridView, Tab.Boards to Icons.Filled.Dashboard)
                        Tab.entries.forEach { tab ->
                            // Tapping the feed again shuffles it.
                            NavigationBarItem(state.tab == tab, { if (tab == Tab.Feed && state.tab == tab) art.reshuffle() else go(tab) },
                                { Icon(icons.getValue(tab), null) }, label = { Text(tab.label) },
                                // The icon sits on the pill, so it takes the pill's own ink: primary on primaryContainer was red on red (István 2026-12-24).
                                colors = NavigationBarItemDefaults.colors(selectedIconColor = MaterialTheme.colorScheme.onPrimaryContainer, selectedTextColor = MaterialTheme.colorScheme.primary,
                                    indicatorColor = MaterialTheme.colorScheme.primaryContainer))
                        }
                    }
                }
            }
        },
    ) { pad ->
        org.curodav.design.CurodavRailFrame(wide && state.screens.none { it is Screen.Pictures || it is Screen.Crop }, {
            val icons = mapOf(Tab.Feed to Icons.Filled.GridView, Tab.Boards to Icons.Filled.Dashboard)
            org.curodav.design.CurodavRail(Tab.entries.map { org.curodav.design.CurodavNavItem(it.label, icons.getValue(it)) }, state.tab.ordinal) { i ->
                val tab = Tab.entries[i]
                if (tab == Tab.Feed && state.tab == tab) art.reshuffle() else go(tab)
            }
        }) {
        CurodavScreens(state.tab to state.screens, { it.second.size }, { (tab, screens) -> if (screens.isEmpty()) tab else screenKey(screens) },
            Modifier.padding(pad).fillMaxSize(),
            order = { it.first.ordinal }) { (tab, screens) ->
            val screen = screens.lastOrNull()
            saved.SaveableStateProvider(if (screen == null) tab.name else screenKey(screens)) {
                when (screen) {
                    null -> when (tab) {
                        Tab.Feed -> FeedPage(pictures, art, { add.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }, settings, ::open)
                        Tab.Boards -> BoardsPage(pictures, art, { model.tab(Tab.Feed) }) { model.show(Screen.Board(it)) }
                    }
                    is Screen.Board -> BoardPage(screen.uid, pictures, art, model::back, ::open)
                    is Screen.Pictures -> PictureScreen(screen.uids, screen.start, art, pictures, model::back, ::open, keyword) { model.show(Screen.Crop(it)) }
                    is Screen.Found -> FoundPage(screen.keyword, pictures, art, model::back, ::open)
                    is Screen.Crop -> CropScreen(screen.uid, pictures, art, model::back)
                    Screen.Settings -> SettingsScreen(state, model, pictures, art)
                    Screen.Review -> PineartReview(pictures.art, model::back)
                    Screen.Statistics -> org.curodav.design.CurodavStatisticsPage("Art Gallery Night ${java.time.LocalDate.now().year}", model::back) { model.show(Screen.Review) }
                    Screen.Keywords -> KeywordsPage(pictures, art, model::back, keyword)
                    Screen.Categories -> CategoriesPage(pictures, art, model::back)
                    Screen.Rules -> RulesPage(pictures, art, model::back)
                    Screen.Cleanup -> CleanupPage(pictures, art, model::back, ::open)
                    Screen.Trash -> TrashPage(pictures, art, model::back)
                    Screen.About -> AboutScreen(state, model)
                }
            }
        }
        }
    }
}

/** Signing out of Pineart, for Settings and the avatar menu. */
fun pineartSignOut(model: ShellViewModel) = CurodavSignOut(tr(R.string.the_server_and_the_token), onSignOut = model::disconnect)

@Composable
fun SettingsScreen(state: ShellState, model: ShellViewModel, pictures: ArtState, art: ArtViewModel) {
    val settings by model.settingsStore.flow.collectAsState()
    var profile by remember { mutableStateOf(false) }
    val context = LocalContext.current
    val widgets = remember { android.appwidget.AppWidgetManager.getInstance(context) }
    val unlock = org.curodav.design.rememberCurodavUnlock("Art", tr(R.string.nsfw_mode_is_locked))
    fun pin(receiver: Class<*>) { widgets.requestPinAppWidget(android.content.ComponentName(context, receiver), null, null) }
    val pages = listOfNotNull(
        CurodavSettingsPage(tr(R.string.collection), androidx.compose.material.icons.Icons.Outlined.Collections,
            listOf(if (pictures.nsfw) tr(R.string.nsfw_mode) else "", if (pictures.locked) tr(R.string.locked) else "", tr(R.string.categories, pictures.art.categories.size)).filter { it.isNotEmpty() }.joinToString(", ")) {
            CurodavSwitchRow(tr(R.string.nsfw_mode), pictures.nsfw, { on -> if (on && pictures.locked) unlock { art.nsfw(true) } else art.nsfw(on) }, tr(R.string.on_shows_only_nsfw_off_hides_it))
            CurodavSwitchRow(tr(R.string.lock_nsfw_mode), pictures.locked, { on -> if (on) art.lock(true) else unlock { art.lock(false) } },
                tr(R.string.turning_it_on_asks_for_the_phones_screen))
            CurodavValueRow(tr(R.string.categories_2), pictures.art.categories.joinToString(", ") { it.name }.ifBlank { tr(R.string.none) }) { model.show(Screen.Categories) }
            CurodavValueRow(tr(R.string.graph_rules), if (pictures.art.rules.size == 1) tr(R.string.n_1_rule) else tr(R.string.rules, pictures.art.rules.size)) { model.show(Screen.Rules) }
            CurodavValueRow(tr(R.string.cleanup), tr(R.string.unused_keywords_and_look_alike_pictures)) { model.show(Screen.Cleanup) }
        },
        CurodavSettingsPage(tr(R.string.profile), androidx.compose.material.icons.Icons.Outlined.AccountCircle,
            pictures.art.profile.display_name.ifBlank { tr(R.string.name_and_text_avatar_and_banner) }, onOpen = { profile = true }),
        if (!widgets.isRequestPinAppWidgetSupported) null else CurodavSettingsPage(tr(R.string.widgets), androidx.compose.material.icons.Icons.Outlined.Widgets, tr(R.string.a_changing_picture_the_newest_ones)) {
            CurodavValueRow(tr(R.string.add_a_picture_widget), tr(R.string.a_different_picture_every_half_hour_hold_it)) { pin(PictureWidgetReceiver::class.java) }
            CurodavValueRow(tr(R.string.add_a_newest_pictures_widget), tr(R.string.your_latest_pictures_side_by_side)) { pin(MosaicWidgetReceiver::class.java) }
        },
    )
    CurodavSettingsScreen(model::back, pineartApp(), state.connection, settings.theme, { v -> model.settingsStore.update { it.copy(theme = v) } }, pineartSignOut(model),
        pages = pages,
        sync = CurodavSettingsSection(if (pictures.art.synced.isEmpty()) tr(R.string.not_set_up) else tr(R.string.last_read_utc, pictures.art.synced.take(16).replace('T', ' '))) {
            CurodavValueRow(tr(R.string.pineart_sync), if (pictures.art.synced.isEmpty()) tr(R.string.set_it_up_in_curodav_on_the_web_settings) else tr(R.string.last_read_utc, pictures.art.synced.take(16).replace('T', ' '))) { art.refresh() }
            CurodavValueRow(tr(R.string.trash), if (pictures.art.trash.size == 1) tr(R.string.n_1_picture) else tr(R.string.pictures, pictures.art.trash.size)) { model.show(Screen.Trash) }
        })
    if (profile) ProfileSheet(pictures, art) { profile = false }
}

@Composable
fun AboutScreen(state: ShellState, model: ShellViewModel) = CurodavAboutScreen(pineartApp(), state.connection?.baseUrl.orEmpty(), model::back)
