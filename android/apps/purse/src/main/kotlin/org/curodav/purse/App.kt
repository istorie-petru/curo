/** The three tabs, the screens above them, and the pieces they share. */
package org.curodav.purse

import android.content.Intent
import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ReceiptLong
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.ArrowDownward
import androidx.compose.material.icons.filled.ArrowUpward
import androidx.compose.material.icons.filled.AccountBalance
import androidx.compose.material.icons.filled.Insights
import androidx.compose.material.icons.filled.SwapHoriz
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import org.curodav.design.AlertKind
import org.curodav.design.AskForNotifications
import org.curodav.design.CurodavAlert
import org.curodav.design.CurodavAlertHost
import org.curodav.design.CurodavBottomBarSlot
import org.curodav.design.CurodavScreens
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavStatusStrip
import org.curodav.design.TonalIcon
import org.curodav.design.rememberCurodavAlerts
import org.curodav.design.tr
import org.curodav.purse.data.Amounts
import org.curodav.purse.data.PurseState
import org.curodav.sdk.api.Transaction as Money

/** The three tabs, named as on the web. */
private val TABS = listOf(Tab.Transactions to Icons.AutoMirrored.Filled.ReceiptLong, Tab.Accounts to Icons.Filled.AccountBalance, Tab.Insights to Icons.Filled.Insights)

@Composable
fun PurseApp(shell: Shell, model: PurseViewModel) {
    AskForNotifications()
    val state by model.state.collectAsState()
    val alerts = rememberCurodavAlerts()
    LaunchedEffect(shell.message) { shell.message?.let { text ->
        val undo = shell.undo
        if (undo == null) alerts.show(text) else alerts.show(CurodavAlert(text, AlertKind.Undo, tr(R.string.undo), undo.undo, undo.passed))
        model.clearMessage()
    } }
    org.curodav.design.CurodavBackHandler(enabled = shell.screens.isNotEmpty() || shell.tab != Tab.Transactions) { model.back() }
    val saved = rememberSaveableStateHolder()
    val root = shell.screens.isEmpty()
    // Wide screens: a rail on the left instead of the bottom bar (design-system Adaptive.kt).
    val wide = org.curodav.design.curodavWide()
    Scaffold(
        contentWindowInsets = WindowInsets(0),
        snackbarHost = { CurodavAlertHost(alerts) },
        // The top panels of Transactions and Accounts hold the add buttons; there the round button only stays at hand further down.
        floatingActionButton = { if (root) { if (shell.tab == Tab.Insights) ExtendedFloatingActionButton(onClick = { model.adding() }, icon = { Icon(Icons.Filled.Add, null) }, text = { Text(tr(R.string.add)) })
            else androidx.compose.material3.SmallFloatingActionButton({ model.adding() }) { Icon(Icons.Filled.Add, tr(R.string.add)) } } },
        bottomBar = {
            Column(if (root) Modifier else Modifier.navigationBarsPadding()) {
                if ((root || state.offline) && shell.screens.lastOrNull() != Screen.Review) CurodavStatusStrip(state.offline, syncing = state.syncing, waiting = if (state.offline) state.waiting else 0,
                    offlineText = state.page.offlineText, onRetry = model::refresh)
                if (!wide) CurodavBottomBarSlot(root) {
                    NavigationBar {
                        TABS.forEach { (tab, icon) ->
                            NavigationBarItem(shell.tab == tab, { model.tab(tab) }, { Icon(icon, null) }, label = { Text(tab.label) })
                        }
                    }
                }
            }
        },
    ) { pad ->
        org.curodav.design.CurodavRailFrame(wide, {
            val tabs = TABS
            org.curodav.design.CurodavRail(tabs.map { (tab, icon) -> org.curodav.design.CurodavNavItem(tab.label, icon) }, tabs.indexOfFirst { it.first == shell.tab }) { model.tab(tabs[it].first) }
        }) {
        CurodavScreens(shell.tab to shell.screens, { it.second.size }, { (tab, screens) -> if (screens.isEmpty()) tab else screenKey(screens) },
            Modifier.padding(pad).fillMaxSize(),
            order = { it.first.ordinal }) { (tab, screens) ->
            val screen = screens.lastOrNull()
            saved.SaveableStateProvider(if (screen == null) tab.name else screenKey(screens)) {
                when (screen) {
                    null -> when (tab) {
                        Tab.Transactions -> TransactionsTab(state, model)
                        Tab.Accounts -> AccountsTab(state, model)
                        Tab.Insights -> InsightsTab(state, model)
                    }
                    is Screen.Entry -> EntryScreen(screen.editing, state, model, screen.kind, screen.account)
                    is Screen.Account -> AccountScreen(screen.uid, state, model)
                    Screen.Settings -> SettingsScreen(shell, state, model)
                    Screen.Review -> PurseReview(state, model::back)
                    Screen.Statistics -> org.curodav.design.CurodavStatisticsPage(tr(R.string.your_purse_receipts, java.time.LocalDate.now().year), model::back) { model.show(Screen.Review) }
                    Screen.About -> AboutScreen(shell, model)
                }
            }
        }
        }
    }
}

/** A page of Curodav in the browser. */
@Composable
fun OpenOnWeb(model: PurseViewModel, path: String) {
    val context = LocalContext.current
    val address = model.shell.collectAsState().value.connection?.baseUrl ?: return
    TextButton({
        runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(address.trimEnd('/') + path))) }.onFailure { model.say(tr(R.string.this_phone_has_no_browser)) }
    }) { Text(tr(R.string.open_on_the_web)) }
}

/** One transaction in a list: what it was, where from, and the amount with its sign. */
@Composable
fun MoneyRow(m: Money, state: PurseState, onClick: () -> Unit) = MoneyRow(m, state, null, null, onClick)

/** In one account's list: [effect] is what it did to that account, [after] the balance it left. */
@Composable
fun MoneyRow(m: Money, state: PurseState, effect: Pair<Long, String>?, after: String?, onClick: () -> Unit) {
    val accounts = state.named
    val from = accounts.firstOrNull { it.uid == m.account_uid }
    val to = accounts.firstOrNull { it.uid == m.to_account_uid }
    val waiting = state.ops.any { it.money.uid == m.uid && it.problem.isEmpty() }
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Sm), verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md)) {
        val colors = MaterialTheme.colorScheme
        TonalIcon(when (m.type) { "income" -> Icons.Filled.ArrowDownward; "transfer" -> Icons.Filled.SwapHoriz; else -> Icons.Filled.ArrowUpward },
            container = if (m.type == "income") colors.primaryContainer else colors.secondaryContainer, tint = if (m.type == "income") colors.onPrimaryContainer else colors.onSecondaryContainer)
        Column(Modifier.weight(1f)) {
            Text(if (m.type == "adjustment") tr(R.string.balance_correction) else m.description.ifBlank { m.tags.firstOrNull() ?: tr(when (m.type) { "income" -> R.string.income; "transfer" -> R.string.transfer; else -> R.string.expense }) }, maxLines = 1, overflow = TextOverflow.Ellipsis)
            val arrives = state.arrives[m.uid]
            val where = if (m.type == "transfer") "${from?.short.orEmpty()} → ${to?.short.orEmpty()}" + (if (arrives != null) ", ${Amounts.text(arrives)} ${to?.currency.orEmpty()}" else "") else from?.short.orEmpty()
            Text(listOf(where, m.tags.joinToString(", "), if (waiting) tr(R.string.waiting_to_send) else "").filter { it.isNotBlank() }.joinToString(" · "),
                style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        Column(horizontalAlignment = Alignment.End) {
            if (effect == null) Text(signed(m) + " " + from?.currency.orEmpty(), fontWeight = FontWeight.Medium, color = if (m.type == "income") colors.primary else colors.onSurface, maxLines = 1)
            else Text((if (effect.first > 0) "+" else "") + Amounts.text(effect.first) + " " + effect.second, fontWeight = FontWeight.Medium, color = if (effect.first > 0) colors.primary else colors.onSurface, maxLines = 1)
            if (after != null) Text(after, style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant, maxLines = 1)
        }
    }
}

fun signed(m: Money): String = when (m.type) { "income" -> "+"; "expense" -> "-"; "adjustment" -> if (m.amount > 0) "+" else ""; else -> "" } + Amounts.text(m.amount)
