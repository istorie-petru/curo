/** Settings and About. */
package org.curodav.feeds

import org.curodav.design.CurodavSettingsScreen
import org.curodav.design.CurodavSignOut
import org.curodav.design.CurodavAboutScreen
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import java.time.format.DateTimeFormatter
import org.curodav.design.CurodavChoiceDialog
import org.curodav.design.CurodavConfirmDialog
import org.curodav.design.CurodavProfileRow
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavSwitchRow
import org.curodav.design.CurodavTimeDialog
import org.curodav.design.CurodavTopBar
import org.curodav.design.CurodavValueRow
import org.curodav.design.ThemeMode
import org.curodav.sdk.person
import org.curodav.design.CurodavSettingsPage
import org.curodav.design.CurodavSettingsSection
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Schedule
import org.curodav.design.tr

/** Signing out of Feeds, for Settings and the avatar menu. */
fun feedsSignOut(waiting: Int, model: FeedsViewModel) = CurodavSignOut(tr(R.string.the_server_the_token_and_its_copy_of_your), waiting, model::disconnect)

@Composable
fun SettingsScreen(shell: Shell, model: FeedsViewModel) {
    val settings by model.settings.flow.collectAsState()
    val state by model.state.collectAsState()
    val plan = settings.plan
    var time by remember { mutableStateOf<String?>(null) }
    var count by remember { mutableStateOf(false) }
    val clock = DateTimeFormatter.ofPattern("HH:mm")
    val pages = listOf(CurodavSettingsPage(tr(R.string.digest), Icons.Outlined.Schedule,
        if (plan.on) tr(R.string.and_articles, plan.morning.format(clock), plan.evening.format(clock), plan.count) else tr(R.string.off)) {
        CurodavSwitchRow(tr(R.string.quiet_digest), plan.on, { on -> model.settings.update { it.copy(plan = it.plan.copy(on = on)) } },
            tr(R.string.one_notification_in_the_morning_and_one_in))
        CurodavValueRow(tr(R.string.morning), plan.morning.format(clock)) { time = "morning" }
        CurodavValueRow(tr(R.string.evening), plan.evening.format(clock)) { time = "evening" }
        CurodavValueRow(tr(R.string.articles_in_a_digest), "${plan.count}") { count = true }
    })
    CurodavSettingsScreen(model::back, feedsApp(), shell.connection, settings.theme, { v -> model.settings.update { it.copy(theme = v) } }, feedsSignOut(state.waiting, model),
        pages = pages,
        sync = CurodavSettingsSection(if (state.waiting == 0) tr(R.string.everything_is_on_the_server) else tr(R.string.marks_waiting, state.waiting)) {
            CurodavValueRow(tr(R.string.read_and_star_marks_waiting), if (state.waiting == 0) tr(R.string.none) else tr(R.string.not_yet_on_the_server, state.waiting)) {}
        })
    if (count) CurodavChoiceDialog(tr(R.string.articles_in_a_digest), (1..5).map { it to "$it" }, plan.count, { v -> model.settings.update { it.copy(plan = it.plan.copy(count = v)) } }, { count = false })
    time?.let { which ->
        CurodavTimeDialog(if (which == "morning") plan.morning else plan.evening, { t -> model.settings.update { it.copy(plan = if (which == "morning") it.plan.copy(morning = t) else it.plan.copy(evening = t)) } }, { time = null })
    }
}

@Composable
fun AboutScreen(shell: Shell, model: FeedsViewModel) = CurodavAboutScreen(feedsApp(), shell.connection?.baseUrl.orEmpty(), model::back)
