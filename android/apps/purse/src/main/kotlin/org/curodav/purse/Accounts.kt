/** Accounts, as on the web: grouped rows with what each holds, the net worth per currency, and one account's transactions with the balance after each. */
package org.curodav.purse

import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AccountBalance
import androidx.compose.material.icons.filled.AccountBalanceWallet
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.CreditCard
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Payments
import androidx.compose.material.icons.filled.Savings
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import java.time.YearMonth
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavPage
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSheet
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavTopBar
import org.curodav.design.TonalIcon
import org.curodav.design.tr
import org.curodav.purse.data.Amounts
import org.curodav.purse.data.Ledger
import org.curodav.purse.data.PurseState
import org.curodav.sdk.api.Account as MoneyAccount

private fun icon(type: String): ImageVector = when (type) {
    "cash" -> Icons.Filled.Payments
    "savings" -> Icons.Filled.Savings
    "credit_card" -> Icons.Filled.CreditCard
    else -> Icons.Filled.AccountBalance
}

private fun Ledger.Group.title() = tr(when (this) {
    Ledger.Group.Everyday -> R.string.everyday
    Ledger.Group.Savings -> R.string.savings
    Ledger.Group.Credit -> R.string.credit
    Ledger.Group.Closed -> R.string.closed
})

/** "+120.00 this month", or that nothing moved. */
private fun monthWords(change: Long) = if (change == 0L) tr(R.string.no_change_this_month) else tr(R.string.n_this_month, (if (change > 0) "+" else "") + Amounts.text(change))

@Composable
fun AccountsTab(state: PurseState, model: PurseViewModel) {
    var adding by remember { mutableStateOf(false) }
    val accounts = state.accounts
    val now = YearMonth.now()
    val changes = remember(state.kept, state.ops) { accounts.associate { it.uid to Ledger.change(it.uid, state.items, state.arrives, now) } }
    // Closed accounts count toward nothing; a closed one still holding money stays in sight.
    val groups = remember(accounts, state.kept.closed) { Ledger.groups(accounts.filter { it.uid !in state.kept.closed || it.balance != 0L }, state.kept.closed) }
    val open = accounts.filter { it.uid !in state.kept.closed }
    val worth = open.groupBy { it.currency }.map { (c, list) -> Triple(c, list.sumOf { it.balance }, list.sumOf { changes[it.uid] ?: 0 }) }
    Column(Modifier.fillMaxSize()) {
        org.curodav.design.CurodavHeader(SEARCH_HINT, { model.tab(Tab.Transactions) }, actions = {
            if (state.can("finance.accounts")) IconButton({ adding = true }) { Icon(Icons.Filled.Add, tr(R.string.new_account)) }
        })
        CurodavPage(state.page, model::refresh, tr(R.string.your_money)) {
            LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = CurodavSpacing.Xl * 4)) {
                if (accounts.isEmpty()) item {
                    if (state.can("finance.accounts")) CurodavEmpty(Icons.Filled.AccountBalanceWallet, tr(R.string.accounts_hold_your_money_and_what_you_spend), action = tr(R.string.new_account)) { adding = true }
                    else Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
                        CurodavEmpty(Icons.Filled.AccountBalanceWallet, tr(R.string.accounts_hold_your_money_and_what_you_spend))
                        OpenOnWeb(model, "/finance/accounts")
                    }
                }
                // The net worth: one small card per currency, never added together.
                if (worth.isNotEmpty()) item(key = "worth") {
                    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Sm), horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                        worth.forEach { (currency, net, change) ->
                            Surface(Modifier.widthIn(min = 150.dp), shape = MaterialTheme.shapes.large, color = MaterialTheme.colorScheme.surfaceContainer) {
                                Column(Modifier.padding(CurodavSpacing.Lg)) {
                                    Text(tr(R.string.net_worth), style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                    Text("${Amounts.text(net)} $currency", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                                    Text(monthWords(change), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                }
                            }
                        }
                    }
                }
                groups.forEach { (group, list) ->
                    item(key = "g-$group") { CurodavSectionHeader(group.title()) }
                    items(list, key = { "a-${it.uid}" }) { a -> AccountRow(a, changes[a.uid] ?: 0, group == Ledger.Group.Closed, state) { model.show(Screen.Account(a.uid)) } }
                }
                if (accounts.isNotEmpty()) item { Box(Modifier.fillMaxWidth().padding(CurodavSpacing.Md), contentAlignment = Alignment.Center) { OpenOnWeb(model, "/finance/accounts") } }
            }
        }
    }
    if (adding) NewAccountSheet(state, model) { adding = false }
}

/** One account, as a Tasks row: the type's tile, the name with what it did this month, and the balance in a pill with its currency. */
@Composable
private fun AccountRow(a: MoneyAccount, change: Long, closed: Boolean, state: PurseState, onClick: () -> Unit) {
    val colors = MaterialTheme.colorScheme
    val waiting = state.ops.any { it.account?.uid == a.uid && it.problem.isEmpty() }
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Sm), verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md)) {
        TonalIcon(icon(a.type), 36.dp, RoundedCornerShape(10.dp), container = if (a.type == "savings") colors.tertiaryContainer else colors.secondaryContainer,
            tint = if (a.type == "savings") colors.onTertiaryContainer else colors.onSecondaryContainer)
        Column(Modifier.weight(1f)) {
            Text(a.name, maxLines = 1, overflow = TextOverflow.Ellipsis, color = if (closed) colors.onSurfaceVariant else colors.onSurface)
            Text(if (waiting) tr(R.string.waiting_to_send) else if (closed) tr(R.string.closed) else monthWords(change), style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant, maxLines = 1)
        }
        BalancePill(a)
    }
}

@Composable
private fun BalancePill(a: MoneyAccount) {
    val colors = MaterialTheme.colorScheme
    Surface(shape = CircleShape, color = if (a.balance < 0) colors.errorContainer else colors.surfaceContainerHigh) {
        Text("${Amounts.text(a.balance)} ${a.currency}", Modifier.widthIn(min = 96.dp).padding(horizontal = CurodavSpacing.Md, vertical = CurodavSpacing.Xs), textAlign = TextAlign.End,
            fontWeight = FontWeight.Medium, color = if (a.balance < 0) colors.onErrorContainer else colors.onSurface, maxLines = 1)
    }
}

/** One account: what it holds, then its transactions newest first with the balance each left. Set balance and a new transaction from here; the rest on the web. */
@Composable
fun AccountScreen(uid: String, state: PurseState, model: PurseViewModel) {
    val account = state.accounts.firstOrNull { it.uid == uid }
    var menu by remember { mutableStateOf(false) }
    var setting by remember { mutableStateOf(false) }
    val closed = uid in state.kept.closed || account?.closed == true
    val lines = remember(state.kept, state.ops, account?.balance) { if (account == null) emptyList() else Ledger.running(uid, state.items, state.arrives, account.balance) }
    val address = model.shell.collectAsState().value.connection?.baseUrl
    val context = LocalContext.current
    Scaffold(topBar = {
        CurodavTopBar(account?.name.orEmpty(), onBack = model::back) {
            if (account != null && !closed) IconButton({ model.show(Screen.Entry(account = uid)) }) { Icon(Icons.Filled.Add, tr(R.string.new_transaction_here)) }
            if (account != null) Box {
                IconButton({ menu = true }) { Icon(Icons.Filled.MoreVert, tr(R.string.account)) }
                DropdownMenu(menu, { menu = false }) {
                    if (!closed && state.can("finance.accounts")) DropdownMenuItem({ Text(tr(R.string.set_balance)) }, { menu = false; setting = true })
                    if (address != null) DropdownMenuItem({ Text(tr(R.string.open_on_the_web)) }, {
                        menu = false
                        runCatching { context.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(address.trimEnd('/') + "/finance/accounts/" + uid))) }
                            .onFailure { model.say(tr(R.string.this_phone_has_no_browser)) }
                    })
                }
            }
        }
    }) { pad ->
        if (account == null) { CurodavEmpty(Icons.Filled.AccountBalanceWallet, tr(R.string.no_transactions_in_this_account), Modifier.padding(pad).fillMaxWidth()); return@Scaffold }
        LazyColumn(Modifier.padding(pad).fillMaxSize(), contentPadding = PaddingValues(bottom = CurodavSpacing.Xl * 2)) {
            item(key = "top") {
                Column(Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Md)) {
                    Text("${Amounts.text(account.balance)} ${account.currency}", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold,
                        color = if (account.balance < 0) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurface)
                    Text(listOf(kindName(account.type), if (closed) tr(R.string.closed) else monthWords(Ledger.change(uid, state.items, state.arrives, YearMonth.now()))).joinToString(" · "),
                        style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            if (lines.isEmpty()) item { CurodavEmpty(Icons.Filled.AccountBalanceWallet, tr(R.string.no_transactions_in_this_account), Modifier.fillMaxWidth()) }
            lines.groupBy { it.money.date.take(7) }.forEach { (month, list) ->
                item(key = "m-$month") { CurodavSectionHeader(runCatching { org.curodav.design.CurodavWords.date(YearMonth.parse(month), "MMMM yyyy") }.getOrDefault(month)) }
                items(list, key = { it.money.uid }) { line ->
                    MoneyRow(line.money, state, line.effect to account.currency, tr(R.string.balance_after, Amounts.text(line.after))) { model.show(Screen.Entry(line.money)) }
                }
            }
            item { Box(Modifier.fillMaxWidth().padding(CurodavSpacing.Md), contentAlignment = Alignment.Center) { OpenOnWeb(model, "/finance/accounts/$uid") } }
        }
    }
    if (setting && account != null) SetBalanceSheet(account, { setting = false }) { model.setBalance(account, it); setting = false }
}

private fun kindName(type: String) = tr(when (type) { "cash" -> R.string.cash; "savings" -> R.string.savings; "credit_card" -> R.string.credit_card; else -> R.string.bank })

/** "Set balance": what the account holds today; the difference goes in as a balance correction. Done is the only button. */
@Composable
private fun SetBalanceSheet(account: MoneyAccount, close: () -> Unit, save: (Long) -> Unit) {
    var typed by rememberSaveable(account.uid) { mutableStateOf((if (account.balance < 0) "-" else "") + Amounts.typed(Math.abs(account.balance))) }
    val amount = Amounts.signed(typed)
    CurodavSheet(tr(R.string.set_balance), close) {
        OutlinedTextField(typed, { typed = it.take(14) }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.balance_today, account.currency)) }, singleLine = true, isError = amount == null,
            supportingText = { Text(if (amount == null) tr(R.string.an_amount_such_as_1250_50) else tr(R.string.set_balance_explained), color = MaterialTheme.colorScheme.onSurfaceVariant) },
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Text))
        CurodavButton(tr(R.string.done), { amount?.let(save) }, Modifier.fillMaxWidth(), enabled = amount != null)
    }
}
