package org.curodav.plack

import androidx.compose.material.icons.filled.Download
import org.curodav.design.CurodavChoices
import org.curodav.design.CurodavAppIdentity
import org.curodav.design.CurodavAppMark
import org.curodav.design.CurodavSettingsScreen
import org.curodav.design.CurodavSettingsPage
import org.curodav.design.CurodavSettingsSection
import org.curodav.design.CurodavDownloads
import androidx.compose.material.icons.outlined.AutoStories
import androidx.compose.material.icons.automirrored.outlined.MenuBook
import org.curodav.design.CurodavSignOut
import org.curodav.design.CurodavSignOutDialog
import org.curodav.design.CurodavAboutScreen
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.foundation.layout.statusBarsPadding
import android.content.Intent
import android.net.Uri
import android.text.format.Formatter
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Logout
import androidx.compose.material.icons.filled.BarChart
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.DownloadDone
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.colorResource
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import org.curodav.design.CurodavChoiceDialog
import org.curodav.design.CurodavConfirmDialog
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavListRow
import org.curodav.design.CurodavLoading
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavStat
import org.curodav.design.CurodavSwitchRow
import org.curodav.design.CurodavTabTopBar
import org.curodav.design.CurodavTopBar
import org.curodav.design.CurodavValueRow
import org.curodav.design.ThemeMode
import org.curodav.design.CurodavProfileRow
import org.curodav.design.tr
import org.curodav.sdk.person

/** The brand squircle with the mark, drawn from the same vector the launcher icon uses. */
@Composable
fun plackApp() = CurodavAppIdentity(if (Part.watches) "Curofinn" else "Curoread", colorResource(R.color.ic_launcher_background), painterResource(R.drawable.ic_launcher_foreground),
    "Kotlin, Jetpack Compose, Material 3, Media3, Ktor, Coil (Apache 2.0)")

private fun time(seconds: Int) = when {
    seconds == 0 -> tr(R.string.n_0_min)
    seconds < 60 -> tr(R.string.under_a_minute)
    seconds < 3600 -> tr(R.string.min, seconds / 60)
    else -> tr(R.string.h_min, seconds / 3600, seconds % 3600 / 60)
}


@Composable
fun StatisticsScreen(state: MediaState, model: MediaViewModel) {
    var range by rememberSaveable { mutableStateOf("month") }
    LaunchedEffect(range) { model.loadStats(range) }
    val stats = state.stats?.takeIf { it.first == range }?.second
    org.curodav.design.CurodavStatisticsScreen(model::back, tr(R.string.your_plack_marginalia, java.time.LocalDate.now().year), { model.show(Screen.Review) }, range, { range = it },
        stats != null, edgeToEdge = false) {
        if (stats == null) return@CurodavStatisticsScreen
        CurodavSectionHeader(tr(R.string.reading))
        listOf(time(stats.seconds) to tr(R.string.time_read), "${stats.days_read}" to tr(R.string.days_with_reading), "${stats.books_read}" to tr(R.string.books_read_in),
            "${stats.finished.total}" to tr(R.string.finished_2), "${stats.streak.current}" to tr(R.string.day_streak), "${stats.streak.longest}" to tr(R.string.longest_streak)).chunked(2).forEach { pair ->
            Row(horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md)) { pair.forEach { (value, label) -> CurodavStat(value, label, Modifier.weight(1f)) } }
        }
        if (stats.top_books.isNotEmpty()) CurodavSectionHeader(tr(R.string.most_time))
        stats.top_books.forEach { b -> org.curodav.design.CurodavRankRow(b.title, time(b.seconds)) { model.show(Screen.Item(b.uid)) } }
    }
}

@Composable
fun DownloadsScreen(state: MediaState, model: MediaViewModel) {
    val context = LocalContext.current
    val kept = remember(state.downloads, state.items) { model.downloaded() }
    Scaffold(topBar = { CurodavTopBar(tr(R.string.downloads), onBack = model::back) }) { pad ->
        if (kept.isEmpty()) CurodavEmpty(Icons.Filled.Download, tr(R.string.books_you_open_or_keep_show_here_for), Modifier.padding(pad).fillMaxWidth())
        else LazyColumn(Modifier.padding(pad).fillMaxSize()) {
            item { CurodavSectionHeader(tr(R.string.files_2, kept.size, Formatter.formatShortFileSize(context, kept.sumOf { it.third }))) }
            items(kept, key = { it.first.uid + it.second.edition + it.second.format }) { (item, file, size) ->
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.weight(1f)) {
                        CurodavListRow(item.title, Icons.Filled.DownloadDone, subtitle = "${file.format} · ${Formatter.formatShortFileSize(context, size)}", onClick = { model.show(Screen.Item(item.uid)) })
                    }
                    IconButton(onClick = { model.removeDownload(item, file) }) { Icon(Icons.Filled.Delete, tr(R.string.remove_from_this_device, item.title)) }
                }
            }
        }
    }
}

/** What signing out costs in Plack, for Settings and the avatar menu. */
fun plackSignOut(model: MediaViewModel) = CurodavSignOut(tr(R.string.the_server_and_the_token_books_kept_on_the), onSignOut = model::disconnect)

@Composable
fun SettingsScreen(state: MediaState, model: MediaViewModel) {
    val settings by model.settingsStore.flow.collectAsState()
    val book = rememberBookPrefs()
    val comic = rememberComicPrefs()
    val b = book.value
    val c = comic.value
    val kept = remember(state.downloads, state.items) { model.downloaded() }
    val pages = listOf(
        CurodavSettingsPage(tr(R.string.books), Icons.AutoMirrored.Outlined.MenuBook, listOf(if (b.paged) tr(R.string.pages) else tr(R.string.scrolling), if (b.justify) tr(R.string.justified) else "", tr(R.string.pt, b.size))
            .filter { it.isNotEmpty() }.joinToString(", ")) {
            Text(tr(R.string.the_same_as_in_the_readers_own_settings_tap), Modifier.padding(horizontal = CurodavSpacing.Lg),
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            CurodavSwitchRow(tr(R.string.turn_pages), b.paged, { book.value = b.copy(paged = it) }, tr(R.string.off_the_book_scrolls))
            CurodavSwitchRow(tr(R.string.justify_text), b.justify, { book.value = b.copy(justify = it) })
            CurodavSwitchRow(tr(R.string.hyphenate), b.hyphenate, { book.value = b.copy(hyphenate = it) })
            CurodavSwitchRow(tr(R.string.volume_keys_turn_pages), b.volumeKeys, { book.value = b.copy(volumeKeys = it) })
            CurodavSwitchRow(tr(R.string.keep_the_screen_on), b.keepOn, { book.value = b.copy(keepOn = it) })
        },
        CurodavSettingsPage(tr(R.string.comics_and_pdf), Icons.Outlined.AutoStories, listOf(if (c.pageNumber) tr(R.string.page_number) else "", if (c.crop) tr(R.string.borders_cut) else "")
            .filter { it.isNotEmpty() }.joinToString(", ").ifEmpty { tr(R.string.as_the_pages_are) }) {
            CurodavSwitchRow(tr(R.string.page_number), c.pageNumber, { comic.value = c.copy(pageNumber = it) })
            CurodavSwitchRow(tr(R.string.cut_borders), c.crop, { comic.value = c.copy(crop = it) })
            CurodavSwitchRow(tr(R.string.volume_keys_turn_pages), c.volumeKeys, { comic.value = c.copy(volumeKeys = it) })
            CurodavSwitchRow(tr(R.string.keep_the_screen_on), c.keepOn, { comic.value = c.copy(keepOn = it) })
        },
    )
    CurodavSettingsScreen(model::back, plackApp(), state.connection, settings.theme, { v -> model.settingsStore.update { it.copy(theme = v) } }, plackSignOut(model),
        pages = pages, dynamicColor = settings.dynamicColor, onDynamicColor = { v -> model.settingsStore.update { it.copy(dynamicColor = v) } },
        downloads = CurodavDownloads(listOf("books"), if (kept.isEmpty()) "" else tr(R.string.books_2, kept.size)) {
            CurodavSectionHeader(tr(R.string.on_this_phone))
            CurodavValueRow(tr(R.string.books_on_this_phone), if (kept.isEmpty()) tr(R.string.none) else tr(R.string.remove_them_one_by_one, kept.size)) { model.show(Screen.Downloads) }
        },
        sync = CurodavSettingsSection(tr(R.string.entries, state.items.size)) {
            CurodavValueRow(tr(R.string.refresh_the_library), tr(R.string.entries, state.items.size)) { model.refresh() }
        }, edgeToEdge = false)
}

@Composable
fun AboutScreen(state: MediaState, model: MediaViewModel) = CurodavAboutScreen(plackApp(), state.connection?.baseUrl.orEmpty(), model::back, edgeToEdge = false)
