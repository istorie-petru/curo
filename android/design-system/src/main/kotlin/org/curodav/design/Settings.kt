package org.curodav.design

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import android.text.format.Formatter
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.Logout
import androidx.compose.material.icons.outlined.Dns
import androidx.compose.material.icons.outlined.Download
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.Language
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.MoreVert
import androidx.compose.material.icons.outlined.Notifications
import androidx.compose.material.icons.outlined.Palette
import androidx.compose.material.icons.outlined.SdStorage
import androidx.compose.material.icons.outlined.Sync
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.ScaffoldDefaults
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.curodav.sdk.Connection
import org.curodav.sdk.person
import java.time.LocalDate

/*
 * Settings in every app: one hub, then a page per need. The app's own pages come first (Playback, Reading...), then the
 * same pages in every app: Appearance, Notifications, Downloads and storage, Sync and data, Privacy and lock, Server and
 * account, About. Each row says what is set, so most people never open it.
 */

/** One of the app's own settings pages: its row on the hub (icon, title, what is set) and its rows, or [onOpen] for a screen the app already has. */
class CurodavSettingsPage(val title: String, val icon: ImageVector, val summary: String, val onOpen: (() -> Unit)? = null,
                          val content: @Composable ColumnScope.() -> Unit = {})

/** A shared page's part that only the app knows: the hub summary and the rows, shown above the shared ones. */
class CurodavSettingsSection(val summary: String, val content: @Composable ColumnScope.() -> Unit)

/**
 * What an app downloads: the folders it keeps in [CurodavStorage] (moved together when the place changes), a summary for
 * the hub ("3 waiting") and its queue, drawn under the place and network rows. An app without downloads passes none and
 * gets a Storage page with the cache alone.
 */
class CurodavDownloads(val folders: List<String>, val summary: String, val queue: @Composable ColumnScope.() -> Unit)

/** What signing out costs on this phone; [unsent] changes not yet on the server are named in the warning. */
class CurodavSignOut(val forgets: String, val unsent: Int = 0, val onSignOut: () -> Unit)

/** The one sign-out question, also for apps that sign out from a menu. */
@Composable
fun CurodavSignOutDialog(signOut: CurodavSignOut, dismiss: () -> Unit) =
    CurodavConfirmDialog(tr(R.string.cd_sign_out_2), if (signOut.unsent == 0) tr(R.string.cd_this_phone_forgets, signOut.forgets)
        else tr(R.string.cd_changes_are_not_on_the_server_yet_and_are, signOut.unsent),
        if (signOut.unsent == 0) tr(R.string.cd_sign_out) else tr(R.string.cd_sign_out_and_lose_them), danger = true, onConfirm = { dismiss(); signOut.onSignOut() }, onDismiss = dismiss)

private const val HUB = ""

/**
 * The settings hub and its pages. [mode] and [dynamicColor] stay with the app (it already keeps them); everything else on
 * the shared pages is kept by [CurodavSettingsStore]. [dynamicColor] is null in an app without the wallpaper colours switch.
 */
@Composable
fun CurodavSettingsScreen(
    back: () -> Unit, app: CurodavAppIdentity, connection: Connection?, mode: ThemeMode, onMode: (ThemeMode) -> Unit, signOut: CurodavSignOut?,
    pages: List<CurodavSettingsPage> = emptyList(), dynamicColor: Boolean? = null, onDynamicColor: (Boolean) -> Unit = {},
    downloads: CurodavDownloads? = null, sync: CurodavSettingsSection? = null, privacy: CurodavSettingsSection? = null,
    edgeToEdge: Boolean = true,
) {
    val context = LocalContext.current
    val prefs by CurodavSettingsStore.flow(context).collectAsState()
    var page by rememberSaveable { mutableStateOf(CurodavAvatar.takeStart() ?: HUB) }
    CurodavBackHandler(page != HUB) { page = HUB }
    val serverVersion by produceState(CurodavUpdates.knownServerVersion(context, connection?.baseUrl.orEmpty()), connection) { value = CurodavUpdates.serverVersion(connection?.baseUrl.orEmpty(), context) }
    val update by produceState<CurodavUpdate?>(null) { value = CurodavUpdates.check(context, app.name.lowercase()) }
    val release = remember { CurodavRelease.of(context) }
    val insets = if (edgeToEdge) WindowInsets(0) else ScaffoldDefaults.contentWindowInsets
    val ownPage = pages.firstOrNull { "app:" + it.title == page }
    val title = when (page) {
        HUB -> tr(R.string.cd_settings); "appearance" -> tr(R.string.cd_appearance); "notifications" -> tr(R.string.cd_notifications)
        "downloads" -> if (downloads != null) tr(R.string.cd_downloads_and_storage) else tr(R.string.cd_storage); "sync" -> tr(R.string.cd_sync_and_data)
        "privacy" -> tr(R.string.cd_privacy_and_lock); "server" -> tr(R.string.cd_server_and_account); "about" -> tr(R.string.cd_about)
        else -> ownPage?.title ?: tr(R.string.cd_settings)
    }
    var menu by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val hubScroll = rememberScrollState()  // coming back from a page shows the hub where it was left
    Scaffold(contentWindowInsets = insets, topBar = {
        CurodavTopBar(title, onBack = { if (page == HUB) back() else page = HUB }) {
            if (page == "downloads") Box {
                IconButton({ menu = true }) { Icon(Icons.Outlined.MoreVert, tr(R.string.cd_more)) }
                DropdownMenu(menu, { menu = false }) {
                    DropdownMenuItem({ Text(tr(R.string.cd_empty_the_cache)) }, { menu = false; scope.launch { CurodavStorage.clearCache(context) } })
                }
            }
        }
    }) { pad ->
        CurodavScreens(page, depth = { if (it == HUB) 0 else 1 }, key = { it }, modifier = Modifier.padding(pad)) { shown ->
            // The hub is written in groups and About is a page of its own; every other page is laid out as headings over cards.
            val scroll = Modifier.fillMaxSize().verticalScroll(if (shown == HUB) hubScroll else rememberScrollState()).padding(bottom = CurodavSpacing.Xl)
            val body: @Composable (Modifier, @Composable ColumnScope.() -> Unit) -> Unit =
                if (shown == HUB || shown == "about") { m, c -> Column(m, content = c) } else { m, c -> CurodavCardedColumn(m, c) }
            body(scroll) {
                when (shown) {
                    HUB -> Hub(app, connection, prefs, pages, downloads, sync, privacy, mode, serverVersion, release, update) { page = it }
                    "appearance" -> AppearancePage(app, prefs, mode, onMode, dynamicColor, onDynamicColor)
                    "notifications" -> NotificationsPage(prefs)
                    "downloads" -> DownloadsPage(app, prefs, downloads)
                    "sync" -> sync?.content?.invoke(this)
                    "privacy" -> PrivacyPage(prefs, privacy)
                    "server" -> ServerPage(connection, serverVersion, release, signOut)
                    "about" -> AboutBody(app, connection?.baseUrl.orEmpty(), serverVersion, release, update)
                    else -> pages.firstOrNull { "app:" + it.title == shown }?.content?.invoke(this)
                }
            }
        }
    }
}

@Composable
private fun HubRow(icon: ImageVector, title: String, summary: String, onClick: () -> Unit) = CurodavRow(icon, title, summary, onClick = onClick)

@Composable
private fun Hub(app: CurodavAppIdentity, connection: Connection?, prefs: CurodavPrefs, pages: List<CurodavSettingsPage>, downloads: CurodavDownloads?,
                sync: CurodavSettingsSection?, privacy: CurodavSettingsSection?, mode: ThemeMode, serverVersion: String, release: CurodavRelease,
                update: CurodavUpdate?, open: (String) -> Unit) {
    val context = LocalContext.current
    CurodavProfileRow(connection) { connection?.person() }
    if (pages.isNotEmpty()) CurodavGroup(app.name) {
        pages.forEach { p -> HubRow(p.icon, p.title, p.summary) { p.onOpen?.invoke() ?: open("app:" + p.title) } }
    }
    CurodavGroup(tr(R.string.cd_general)) {
    HubRow(Icons.Outlined.Palette, tr(R.string.cd_appearance), lookSummary(prefs, mode)) { open("appearance") }
    val channels = remember { CurodavSettingsStore.channels(context) }
    HubRow(Icons.Outlined.Notifications, tr(R.string.cd_notifications), notifySummary(context, prefs, channels)) { open("notifications") }
    val place = remember(prefs.location) { CurodavStorage.place(context) }
    if (downloads != null) HubRow(Icons.Outlined.Download, tr(R.string.cd_downloads_and_storage),
        listOf(downloads.summary, tr(R.string.cd_free, place.label, Formatter.formatShortFileSize(context, place.free))).filter { it.isNotBlank() }.joinToString(" · ")) { open("downloads") }
    else HubRow(Icons.Outlined.SdStorage, tr(R.string.cd_storage), tr(R.string.cd_cache_and_what_this_app_keeps)) { open("downloads") }
    if (sync != null) HubRow(Icons.Outlined.Sync, tr(R.string.cd_sync_and_data), sync.summary) { open("sync") }
    HubRow(Icons.Outlined.Lock, tr(R.string.cd_privacy_and_lock),
        listOfNotNull(privacy?.summary?.takeIf { it.isNotBlank() }, if (prefs.secure) tr(R.string.cd_hidden_in_recent_apps) else null).joinToString(" · ").ifBlank { tr(R.string.cd_nothing_hidden) }) { open("privacy") }
    HubRow(Icons.Outlined.Dns, tr(R.string.cd_server_and_account),
        listOf(connection?.baseUrl?.let(::host).orEmpty(), when {
            serverVersion.isBlank() -> ""
            !CurodavVersion.serverIsEnough(serverVersion, release.minServer) -> tr(R.string.cd_curodav_too_old, serverVersion)
            else -> "Curodesk $serverVersion" }).filter { it.isNotBlank() }.joinToString(" · ").ifBlank { tr(R.string.cd_not_connected) }) { open("server") }
    HubRow(Icons.Outlined.Info, tr(R.string.cd_about), tr(R.string.cd_version, release.title) + if (update != null) tr(R.string.cd_update_available) else "") { open("about") }
    }
}

private fun host(url: String) = runCatching { Uri.parse(url).host }.getOrNull() ?: url

private fun lookSummary(prefs: CurodavPrefs, mode: ThemeMode): String {
    val theme = if (prefs.look == "account") tr(R.string.cd_as_on_the_web, prefs.shownLook.label) else prefs.shownLook.label
    val m = when (prefs.shownLook.forcedDark) { true -> tr(R.string.cd_dark); false -> tr(R.string.cd_light); null -> when (mode) { ThemeMode.System -> tr(R.string.cd_follows_the_phone); ThemeMode.Light -> tr(R.string.cd_light); ThemeMode.Dark -> tr(R.string.cd_dark) } }
    return "$theme, $m"
}

private fun notifySummary(context: Context, prefs: CurodavPrefs, channels: List<CurodavChannel>): String {
    if (!CurodavNotify.allowed(context)) return tr(R.string.cd_off_for_this_app_in_android)
    if (channels.isEmpty()) return if (prefs.quietOn) tr(R.string.cd_quiet_to, clock(prefs.quietFrom), clock(prefs.quietTo)) else tr(R.string.cd_sound_silent_or_off_for_each_kind)
    val on = channels.count { prefs.rule(it.id) != NotifyRule.Off }
    val quiet = if (prefs.quietOn) tr(R.string.cd_quiet_to_2, clock(prefs.quietFrom), clock(prefs.quietTo)) else ""
    return tr(R.string.cd_of_on, on, channels.size, quiet)
}

private fun clock(minutes: Int) = "%02d:%02d".format(minutes / 60, minutes % 60)

// ---- Appearance ----

@Composable
private fun ColumnScope.AppearancePage(app: CurodavAppIdentity, prefs: CurodavPrefs, mode: ThemeMode, onMode: (ThemeMode) -> Unit,
                                       dynamicColor: Boolean?, onDynamicColor: (Boolean) -> Unit) {
    val context = LocalContext.current
    var asking by remember { mutableStateOf("") }
    CurodavSectionHeader(tr(R.string.cd_theme))
    // The swatches wrap onto a second line rather than run off the screen.
    androidx.compose.foundation.layout.FlowRow(Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Sm),
        horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
        val account = CurodavLook.of(prefs.accountTheme)
        Swatch(tr(R.string.cd_as_on_the_web_2), account.swatch, prefs.look == "account", web = true) { CurodavSettingsStore.update(context) { it.copy(look = "account") } }
        CurodavLook.entries.forEach { look ->
            Swatch(look.label, look.swatch, prefs.look == look.key) { CurodavSettingsStore.update(context) { it.copy(look = look.key) } }
        }
    }
    CurodavSectionHeader(tr(R.string.cd_mode))
    val forced = prefs.shownLook.forcedDark
    if (forced != null) Text(tr(R.string.cd_is_always, prefs.shownLook.label, if (forced) tr(R.string.cd_dark) else tr(R.string.cd_light)), Modifier.padding(horizontal = CurodavSpacing.Lg),
        color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
    else SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Sm)) {
        val modes = listOf(ThemeMode.System to tr(R.string.cd_phone), ThemeMode.Light to tr(R.string.cd_light_2), ThemeMode.Dark to tr(R.string.cd_dark_2))
        modes.forEachIndexed { i, (m, label) ->
            SegmentedButton(mode == m, { onMode(m) }, SegmentedButtonDefaults.itemShape(i, modes.size)) { Text(label) }
        }
    }
    CurodavSectionHeader(tr(R.string.cd_colour))
    CurodavValueRow(tr(R.string.cd_accent), if (prefs.accent == "account") tr(R.string.cd_as_on_the_web_2) + (if (prefs.accountAccent.isBlank()) tr(R.string.cd_not_known_yet) else "") else tr(R.string.cd_s_own_colour, app.name)) { asking = "accent" }
    if (dynamicColor != null) CurodavSwitchRow(tr(R.string.cd_colours_from_your_wallpaper), dynamicColor, onDynamicColor, tr(R.string.cd_android_12_and_later_replaces_the_themes))
    CurodavSectionHeader(tr(R.string.cd_language))
    val web = tr(R.string.cd_as_on_the_web_2)
    CurodavValueRow(tr(R.string.cd_language), CurodavLanguages.firstOrNull { it.first == prefs.language }?.second
        ?: (web + if (prefs.accountLanguage.isBlank()) tr(R.string.cd_not_known_yet) else "")) { asking = "language" }
    CurodavSectionHeader(tr(R.string.cd_reading))
    CurodavValueRow(tr(R.string.cd_text_size), textSizes.firstOrNull { it.first == prefs.textScale }?.second ?: tr(R.string.cd_as_the_phone)) { asking = "text" }
    when (asking) {
        "accent" -> CurodavChoiceDialog(tr(R.string.cd_accent), listOf("app" to tr(R.string.cd_s_own_colour, app.name), "account" to tr(R.string.cd_as_on_the_web_2)), prefs.accent,
            { v -> CurodavSettingsStore.update(context) { it.copy(accent = v) } }) { asking = "" }
        "language" -> CurodavChoiceDialog(tr(R.string.cd_language), listOf("account" to web) + CurodavLanguages,
            prefs.language, { v -> CurodavSettingsStore.update(context) { it.copy(language = v) } }) { asking = "" }
        "text" -> CurodavChoiceDialog(tr(R.string.cd_text_size), textSizes, prefs.textScale, { v -> CurodavSettingsStore.update(context) { it.copy(textScale = v) } }) { asking = "" }
    }
}

private val textSizes get() = listOf(0.9f to tr(R.string.cd_smaller), 1f to tr(R.string.cd_as_the_phone), 1.15f to tr(R.string.cd_larger), 1.3f to tr(R.string.cd_largest))

@Composable
private fun Swatch(label: String, colours: Pair<Color, Color>, selected: Boolean, web: Boolean = false, onClick: () -> Unit) {
    Column(Modifier.width(64.dp).clickable(onClick = onClick).padding(CurodavSpacing.Xs), horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Xs)) {
        Box(Modifier.size(44.dp).clip(CircleShape)
            .border(if (selected) 3.dp else 1.dp, if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant, CircleShape)) {
            Row(Modifier.fillMaxSize()) {
                Box(Modifier.weight(1f).fillMaxHeight().background(colours.first))
                Box(Modifier.weight(1f).fillMaxHeight().background(colours.second))
            }
            // "As on the web" wears a globe, so it does not look like the theme it happens to show.
            if (web) Icon(Icons.Outlined.Language, null, Modifier.align(Alignment.Center).size(22.dp), tint = Color.White)
        }
        Text(label, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 2, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
    }
}

// ---- Notifications ----

@Composable
private fun ColumnScope.NotificationsPage(prefs: CurodavPrefs) {
    val context = LocalContext.current
    val channels = remember { CurodavSettingsStore.channels(context) }
    var choosing by remember { mutableStateOf<CurodavChannel?>(null) }
    var time by remember { mutableStateOf("") }
    fun systemSettings() = runCatching {
        context.startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName))
    }
    if (!CurodavNotify.allowed(context)) CurodavValueRow(tr(R.string.cd_notifications_are_off), tr(R.string.cd_android_blocks_them_for_this_app_tap_to)) { systemSettings() }
    CurodavSectionHeader(tr(R.string.cd_what_tells_you_and_how))
    if (channels.isEmpty()) Text(tr(R.string.cd_each_kind_of_notification_appears_here_with), Modifier.padding(horizontal = CurodavSpacing.Lg),
        color = MaterialTheme.colorScheme.onSurfaceVariant)
    channels.forEach { c ->
        ListItem(headlineContent = { Text(c.name) }, supportingContent = { Text(c.description) },
            trailingContent = { CurodavPill(prefs.rule(c.id).label, prefs.rule(c.id) == NotifyRule.Sound) },
            modifier = Modifier.clickable { choosing = c })
    }
    CurodavSectionHeader(tr(R.string.cd_quiet_hours))
    CurodavSwitchRow(tr(R.string.cd_silence_everything_at_night), prefs.quietOn, { on -> CurodavSettingsStore.update(context) { it.copy(quietOn = on) } }, tr(R.string.cd_everything_arrives_silently_in_these_hours))
    if (prefs.quietOn) {
        CurodavValueRow(tr(R.string.cd_from), clock(prefs.quietFrom)) { time = "from" }
        CurodavValueRow(tr(R.string.cd_to), clock(prefs.quietTo)) { time = "to" }
    }
    CurodavSectionHeader("Android")
    CurodavValueRow(tr(R.string.cd_sounds_and_vibration), tr(R.string.cd_in_androids_settings_for_this_app)) { systemSettings() }
    choosing?.let { c ->
        CurodavChoiceDialog(c.name, NotifyRule.entries.map { it to it.label }, prefs.rule(c.id),
            { v -> CurodavSettingsStore.update(context) { it.copy(rules = it.rules + (c.id to v)) } }) { choosing = null }
    }
    if (time.isNotEmpty()) {
        val now = if (time == "from") prefs.quietFrom else prefs.quietTo
        CurodavTimeDialog(java.time.LocalTime.of(now / 60, now % 60), { t ->
            val m = t.hour * 60 + t.minute
            CurodavSettingsStore.update(context) { if (time == "from") it.copy(quietFrom = m) else it.copy(quietTo = m) }
        }) { time = "" }
    }
}

/** A short state word on a tinted pill: colour marks the state, the text itself stays plain. */
@Composable
fun CurodavPill(text: String, strong: Boolean = false) {
    Surface(shape = RoundedCornerShape(12.dp), color = if (strong) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceContainerHigh) {
        Text(text, Modifier.padding(horizontal = 10.dp, vertical = 3.dp), style = MaterialTheme.typography.labelSmall,
            color = if (strong) MaterialTheme.colorScheme.onPrimaryContainer else MaterialTheme.colorScheme.onSurface)
    }
}

// ---- Downloads and storage ----

@Composable
private fun ColumnScope.DownloadsPage(app: CurodavAppIdentity, prefs: CurodavPrefs, downloads: CurodavDownloads?) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var asking by remember { mutableStateOf("") }
    var moving by remember { mutableStateOf<Float?>(null) }
    var problem by remember { mutableStateOf("") }
    // Asking Android for its cards is slow: the page opens with the place in use and learns of a card off the main thread.
    val places by produceState(listOf(remember(prefs.location) { CurodavStorage.place(context) }), prefs.location, moving) {
        value = withContext(Dispatchers.IO) { CurodavStorage.places(context) }
    }
    val place = places.firstOrNull { it.key == prefs.location } ?: places.first()
    val folders = downloads?.folders.orEmpty()
    val mine by produceState(0L, prefs.location, moving) { value = withContext(Dispatchers.IO) { CurodavStorage.appData(context, folders) } }
    val cache by produceState(0L, moving) { value = withContext(Dispatchers.IO) { CurodavStorage.cacheSize(context) } }
    StorageCard(app, place, mine + if (place.key == "phone") cache else 0L)
    if (downloads != null) {
        CurodavValueRow(tr(R.string.cd_location), if (places.size == 1) tr(R.string.cd_phone_no_sd_card_in_this_phone) else place.label + " · " +
            places.filter { it.key != place.key }.joinToString { tr(R.string.cd_has_free, it.label, Formatter.formatShortFileSize(context, it.free)) }) {
            if (places.size > 1 && moving == null) asking = "place"
        }
        moving?.let { LinearProgressIndicator({ it }, Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Sm)) }
        if (problem.isNotBlank()) Text(problem, Modifier.padding(horizontal = CurodavSpacing.Lg), color = MaterialTheme.colorScheme.error)
        CurodavValueRow(tr(R.string.cd_download_on), if (prefs.wifiOnly) tr(R.string.cd_wi_fi_only) else tr(R.string.cd_any_network)) { asking = "network" }
        CurodavValueRow(tr(R.string.cd_always_leave_free), Formatter.formatShortFileSize(context, prefs.keepFreeMb * 1024L * 1024L)) { asking = "free" }
        downloads.queue(this)
        CurodavSectionHeader(tr(R.string.cd_kept_on_this_phone))
        CurodavValueRow(tr(R.string.cd_downloads), Formatter.formatShortFileSize(context, mine)) {}
    }
    CurodavValueRow(tr(R.string.cd_cache), Formatter.formatShortFileSize(context, cache) + tr(R.string.cd_pictures_and_covers_made_again_when_needed)) {}
    when (asking) {
        "place" -> CurodavChoiceDialog(tr(R.string.cd_keep_downloads_on), places.map { it.key to tr(R.string.cd_free, it.label, Formatter.formatShortFileSize(context, it.free)) }, place.key, { to ->
            problem = ""
            moving = 0f
            scope.launch {
                problem = CurodavStorage.move(context, to, folders) { done, total -> moving = if (total == 0L) 1f else done.toFloat() / total }.orEmpty()
                moving = null
            }
        }) { asking = "" }
        "network" -> CurodavChoiceDialog(tr(R.string.cd_download_on), listOf(true to tr(R.string.cd_wi_fi_only), false to tr(R.string.cd_any_network)), prefs.wifiOnly,
            { v -> CurodavSettingsStore.update(context) { it.copy(wifiOnly = v) } }) { asking = "" }
        "free" -> CurodavChoiceDialog(tr(R.string.cd_always_leave_free), listOf(512, 1024, 2048, 5120, 10240).map { it to Formatter.formatShortFileSize(context, it * 1024L * 1024L) },
            prefs.keepFreeMb, { v -> CurodavSettingsStore.update(context) { it.copy(keepFreeMb = v) } }) { asking = "" }
    }
}

/** The place in use: the app's share, everything else and what is free, as one bar with a legend. */
@Composable
private fun StorageCard(app: CurodavAppIdentity, place: CurodavPlace, mine: Long) {
    val context = LocalContext.current
    val total = place.total.coerceAtLeast(1L)
    val free = place.free
    val other = (total - free - mine).coerceAtLeast(0L)
    Surface(Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Sm), shape = RoundedCornerShape(CurodavRadius.Lg),
        color = MaterialTheme.colorScheme.surfaceContainerLow) {
        Column(Modifier.padding(CurodavSpacing.Lg), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
            Row(Modifier.fillMaxWidth()) {
                Text(place.label, Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
                Text(tr(R.string.cd_free_of, Formatter.formatShortFileSize(context, free), Formatter.formatShortFileSize(context, place.total)),
                    color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
            }
            Row(Modifier.fillMaxWidth().height(10.dp).clip(RoundedCornerShape(5.dp)).background(MaterialTheme.colorScheme.surfaceContainerHighest)) {
                val a = (mine.toFloat() / total).coerceIn(0f, 1f); val b = (other.toFloat() / total).coerceIn(0f, 1f - a)
                if (a > 0f) Box(Modifier.weight(a).fillMaxHeight().background(MaterialTheme.colorScheme.primary))
                if (b > 0f) Box(Modifier.weight(b).fillMaxHeight().background(MaterialTheme.colorScheme.outline))
                if (1f - a - b > 0.001f) Spacer(Modifier.weight(1f - a - b))
            }
            Row(horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Lg)) {
                Legend(MaterialTheme.colorScheme.primary, "${app.name} ${Formatter.formatShortFileSize(context, mine)}")
                Legend(MaterialTheme.colorScheme.outline, tr(R.string.cd_other, Formatter.formatShortFileSize(context, other)))
                Legend(MaterialTheme.colorScheme.surfaceContainerHighest, tr(R.string.cd_free_2))
            }
        }
    }
}

@Composable
private fun Legend(colour: Color, text: String) = Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
    Box(Modifier.size(10.dp).clip(CircleShape).background(colour))
    Text(text, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

// ---- Privacy, server, about ----

@Composable
private fun ColumnScope.PrivacyPage(prefs: CurodavPrefs, privacy: CurodavSettingsSection?) {
    val context = LocalContext.current
    privacy?.content?.invoke(this)
    CurodavSectionHeader(tr(R.string.cd_this_screen))
    CurodavSwitchRow(tr(R.string.cd_hide_in_recent_apps), prefs.secure, { on -> CurodavSettingsStore.update(context) { it.copy(secure = on) } },
        tr(R.string.cd_recent_apps_shows_a_blank_card_and))
}

@Composable
private fun ColumnScope.ServerPage(connection: Connection?, serverVersion: String, release: CurodavRelease, signOut: CurodavSignOut?) {
    var leaving by remember { mutableStateOf(false) }
    CurodavValueRow(tr(R.string.cd_server), connection?.baseUrl ?: tr(R.string.cd_not_connected)) {}
    CurodavValueRow(tr(R.string.cd_curodav_on_the_server), serverLine(serverVersion, release)) {}
    if (signOut != null) ListItem(headlineContent = { Text(tr(R.string.cd_sign_out)) }, supportingContent = { Text(tr(R.string.cd_forget_the_server_on_this_phone)) },
        leadingContent = { Icon(Icons.AutoMirrored.Outlined.Logout, null) }, modifier = Modifier.clickable { leaving = true })
    if (leaving && signOut != null) CurodavSignOutDialog(signOut) { leaving = false }
}

private fun serverLine(version: String, release: CurodavRelease): String = when {
    version.isBlank() -> tr(R.string.cd_its_version_is_not_known) + if (release.minServer.isNotBlank()) tr(R.string.cd_this_app_needs_or_later, release.minServer) else ""
    !CurodavVersion.serverIsEnough(version, release.minServer) -> tr(R.string.cd_too_old_this_app_needs_or_later, version, release.minServer)
    else -> "$version" + if (release.minServer.isNotBlank()) tr(R.string.cd_this_app_needs_or_later_2, release.minServer) else ""
}

private fun releasedOn(day: String): String = runCatching {
    CurodavWords.date(LocalDate.parse(day), "d MMMM yyyy")
}.getOrDefault("")

@Composable
private fun AboutBody(app: CurodavAppIdentity, server: String, serverVersion: String, release: CurodavRelease, update: CurodavUpdate?) {
    val context = LocalContext.current
    fun open(url: String) { runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) } }
    Column(Modifier.fillMaxWidth().padding(CurodavSpacing.Xl), horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Xs)) {
        CurodavAppMark(app, CurodavSpacing.Xl * 3)
        Text(app.fullName, Modifier.padding(top = CurodavSpacing.Md), style = MaterialTheme.typography.headlineSmall)
        Text(tr(R.string.cd_version, release.title), style = MaterialTheme.typography.bodyLarge)
        Text(releasedOn(release.released).let { if (it.isBlank()) tr(R.string.cd_development_build) else tr(R.string.cd_released, it) },
            color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
        Spacer(Modifier.height(CurodavSpacing.Xs))
        if (update != null) Box(Modifier.clickable { open(update.link) }) { CurodavPill(tr(R.string.cd_update_available_2, update.title), strong = true) }
        // "Up to date" only when GitHub was really asked; a development build has no release to compare with.
        else if (release.released.isNotBlank() && CurodavUpdates.lastChecked(context) > 0) CurodavPill(tr(R.string.cd_up_to_date))
    }
    if (update != null) CurodavValueRow(tr(R.string.cd_get, update.version.text), tr(R.string.cd_downloads_the_apk_android_asks_before)) { open(update.link) }
    if (release.released.isNotBlank()) CurodavValueRow(tr(R.string.cd_whats_new_in, release.version), tr(R.string.cd_the_release_notes_on_github)) {
        open("https://github.com/istorie-petru/curodesk/releases/tag/v${release.version}")
    }
    CurodavSectionHeader(tr(R.string.cd_server))
    CurodavValueRow(server.ifBlank { tr(R.string.cd_not_connected) }, serverLine(serverVersion, release)) {}
    CurodavSectionHeader(tr(R.string.cd_build))
    CurodavValueRow(tr(R.string.cd_build_number), release.build.toString()) {}
    CurodavValueRow(tr(R.string.cd_goes_with), "Curodesk ${release.web}") {}
    CurodavSectionHeader(tr(R.string.cd_project))
    CurodavValueRow(tr(R.string.cd_author), "István") {}
    CurodavValueRow(tr(R.string.cd_source_code), "github.com/istorie-petru/curodesk") { open("https://github.com/istorie-petru/curodesk") }
    CurodavValueRow(tr(R.string.cd_licence), "GNU Affero General Public License v3.0") { open("https://www.gnu.org/licenses/agpl-3.0.html") }
    CurodavValueRow(tr(R.string.cd_built_with), app.builtWith) {}
}

/** About as a screen of its own, for apps that still open it from elsewhere. */
@Composable
fun CurodavAboutScreen(app: CurodavAppIdentity, server: String, back: () -> Unit, edgeToEdge: Boolean = true) {
    val context = LocalContext.current
    val release = remember { CurodavRelease.of(context) }
    val serverVersion by produceState(CurodavUpdates.knownServerVersion(context, server), server) { value = CurodavUpdates.serverVersion(server, context) }
    val update by produceState<CurodavUpdate?>(null) { value = CurodavUpdates.check(context, app.name.lowercase()) }
    Scaffold(topBar = { CurodavTopBar(tr(R.string.cd_about), onBack = back) }, contentWindowInsets = if (edgeToEdge) WindowInsets(0) else ScaffoldDefaults.contentWindowInsets) { pad ->
        Column(Modifier.padding(pad).fillMaxSize().verticalScroll(rememberScrollState()).padding(bottom = CurodavSpacing.Xl)) {
            AboutBody(app, server, serverVersion, release, update)
        }
    }
}
