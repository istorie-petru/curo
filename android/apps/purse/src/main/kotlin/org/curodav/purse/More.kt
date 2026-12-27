/** Settings and About. */
package org.curodav.purse

import org.curodav.design.CurodavSettingsScreen
import org.curodav.design.CurodavSignOut
import org.curodav.design.CurodavAboutScreen
import android.appwidget.AppWidgetManager
import android.content.ComponentName
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.layout.Column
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
import androidx.compose.foundation.clickable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import org.curodav.design.CurodavChoiceDialog
import org.curodav.design.CurodavConfirmDialog
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavSwitchRow
import org.curodav.design.CurodavTopBar
import org.curodav.design.CurodavValueRow
import org.curodav.design.ThemeMode
import org.curodav.design.hasScreenLock
import org.curodav.design.rememberCurodavUnlock
import org.curodav.purse.data.PurseState
import org.curodav.design.CurodavProfileRow
import org.curodav.design.CurodavSettingsPage
import org.curodav.design.CurodavSettingsSection
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Widgets
import org.curodav.design.tr
import org.curodav.sdk.person

/** Signing out of Purse, for Settings and the avatar menu. */
fun purseSignOut(state: PurseState, model: PurseViewModel) = CurodavSignOut(tr(R.string.the_server_the_token_and_its_copy_of_your), state.waiting, model::disconnect)

@Composable
fun SettingsScreen(shell: Shell, state: PurseState, model: PurseViewModel) {
    val settings by model.settings.flow.collectAsState()
    val context = LocalContext.current
    val unlock = rememberCurodavUnlock("Money", tr(R.string.confirm_to_change_the_lock))
    val widgets = remember { AppWidgetManager.getInstance(context) }
    val pages = if (!widgets.isRequestPinAppWidgetSupported) emptyList() else listOf(
        CurodavSettingsPage(tr(R.string.widgets), Icons.Outlined.Widgets, tr(R.string.add_button_and_month_on_the_home_screen)) {
            CurodavValueRow(tr(R.string.add_the_add_button), tr(R.string.one_tap_to_a_new_entry)) { widgets.requestPinAppWidget(ComponentName(context, AddWidgetReceiver::class.java), null, null) }
            CurodavValueRow(tr(R.string.add_the_month), tr(R.string.spent_and_income_this_month)) { widgets.requestPinAppWidget(ComponentName(context, MonthWidgetReceiver::class.java), null, null) }
        })
    CurodavSettingsScreen(model::back, purseApp(), shell.connection, settings.theme, { v -> model.settings.update { it.copy(theme = v) } }, purseSignOut(state, model),
        pages = pages,
        sync = CurodavSettingsSection(if (state.waiting == 0) tr(R.string.everything_is_on_the_server) else tr(R.string.entries_waiting, state.waiting)) {
            CurodavValueRow(tr(R.string.entries_waiting_2), if (state.waiting == 0) tr(R.string.none) else tr(R.string.not_yet_on_the_server, state.waiting)) {}
        },
        privacy = CurodavSettingsSection(listOfNotNull(if (!settings.lock) null else if (hasScreenLock(context)) tr(R.string.locked) else tr(R.string.lock_on_waits_for_a_screen_lock), if (settings.hideInWidget) tr(R.string.amounts_hidden_in_the_widget) else null).joinToString(", ")) {
            CurodavSectionHeader("Money")
            CurodavSwitchRow(tr(R.string.lock_with_the_screen_lock), settings.lock, { on -> if (on) model.settings.update { it.copy(lock = true) } else unlock { model.settings.update { it.copy(lock = false) } } },
                if (hasScreenLock(context)) tr(R.string.asked_on_opening_and_after_half_a_minute) else tr(R.string.this_phone_has_no_screen_lock_yet))
            CurodavSwitchRow(tr(R.string.hide_amounts_in_the_widget), settings.hideInWidget, { on -> model.settings.update { it.copy(hideInWidget = on) }; refreshWidgets(context) })
        }, edgeToEdge = false)
}

@Composable
fun AboutScreen(shell: Shell, model: PurseViewModel) = CurodavAboutScreen(purseApp(), shell.connection?.baseUrl.orEmpty(), model::back, edgeToEdge = false)
