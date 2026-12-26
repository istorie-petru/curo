/** The month at a glance: spent and earned, what each account holds, and what is coming up. */
package org.curodav.purse

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AccountBalanceWallet
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.ChevronLeft
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.ErrorOutline
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import java.time.LocalDate
import java.time.YearMonth
import org.curodav.design.CurodavConfirmDialog
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavPage
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavWords
import org.curodav.design.tr
import org.curodav.purse.data.Amounts
import org.curodav.purse.data.Ledger
import org.curodav.purse.data.Op
import org.curodav.purse.data.PurseState

fun shortDay(iso: String?): String = runCatching { CurodavWords.date(LocalDate.parse(iso), "d MMM") }.getOrDefault("")

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun HomeTab(state: PurseState, model: PurseViewModel) {
    var month by rememberSaveable { mutableStateOf(YearMonth.now().toString()) }
    var refused by remember { mutableStateOf<Op?>(null) }
    var adding by remember { mutableStateOf(false) }
    val shown = YearMonth.parse(month)
    val accounts = state.accounts
    val totals = remember(state, month) { Ledger.month(state.items, accounts, shown) }
    val currencies = remember(accounts) { accounts.map { it.currency }.distinct() }
    val oldest = state.kept.since.take(7)
    // The shared header: its search is History's, the month arrows are the page's actions and the month is the first heading.
    Column(Modifier.fillMaxSize()) {
    org.curodav.design.CurodavHeader(SEARCH_HINT, { model.tab(Tab.History) }, actions = {
        IconButton({ month = shown.minusMonths(1).toString() }, enabled = oldest.isEmpty() || month > oldest) { Icon(Icons.Filled.ChevronLeft, tr(R.string.month_before)) }
        IconButton({ month = shown.plusMonths(1).toString() }, enabled = shown < YearMonth.now()) { Icon(Icons.Filled.ChevronRight, tr(R.string.month_after)) }
    })
    CurodavPage(state.page, model::refresh, tr(R.string.your_money)) {
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = CurodavSpacing.Xl * 4)) {
            item { CurodavSectionHeader(CurodavWords.date(shown, "MMMM yyyy")) }
            items(currencies, key = { "m-$it" }) { currency ->
                val sum = totals[currency] ?: Ledger.Totals()
                Surface(Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Xs), shape = MaterialTheme.shapes.extraLarge, color = MaterialTheme.colorScheme.primaryContainer) {
                    Column(Modifier.padding(CurodavSpacing.Xl)) {
                        Text(tr(R.string.spent), style = MaterialTheme.typography.labelLarge)
                        Text("${Amounts.text(sum.spent)} $currency", style = MaterialTheme.typography.headlineLarge, fontWeight = FontWeight.Bold)
                        Text(tr(R.string.income_2, Amounts.text(sum.income), currency), style = MaterialTheme.typography.bodyMedium)
                    }
                }
            }
            items(state.refused, key = { "x-${it.id}" }) { op ->
                Surface(Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Xs), shape = MaterialTheme.shapes.medium, color = MaterialTheme.colorScheme.errorContainer) {
                    Row(Modifier.clickable { refused = op }.padding(CurodavSpacing.Md), horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md), verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Filled.ErrorOutline, null)
                        Column(Modifier.weight(1f)) {
                            Text(tr(R.string.not_saved, op.money.description.ifBlank { Amounts.text(op.money.amount) }))
                            Text(op.problem, style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
            }
            if (accounts.isEmpty()) item {
                if (state.can("finance.accounts")) CurodavEmpty(Icons.Filled.AccountBalanceWallet, tr(R.string.accounts_hold_your_money_and_what_you_spend), action = tr(R.string.new_account)) { adding = true }
                else Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
                    CurodavEmpty(Icons.Filled.AccountBalanceWallet, tr(R.string.accounts_hold_your_money_and_what_you_spend))
                    OpenOnWeb(model, "/finance/accounts")
                }
            }
            else item {
                Row(Modifier.fillMaxWidth().padding(end = CurodavSpacing.Xs), verticalAlignment = Alignment.Bottom) {
                    Column(Modifier.weight(1f)) { CurodavSectionHeader(tr(R.string.accounts)) }
                    if (state.can("finance.accounts")) IconButton({ adding = true }, Modifier.size(40.dp)) { Icon(Icons.Filled.Add, tr(R.string.new_account)) }
                }
            }
            items(accounts.filter { it.uid !in state.kept.closed || it.balance != 0L }, key = { "a-${it.uid}" }) { a ->
                Row(Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Sm)) {
                    Text(a.name, Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text("${Amounts.text(a.balance)} ${a.currency}", fontWeight = FontWeight.Medium, color = if (a.balance < 0) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurface)
                }
            }
        }
    }
    }
    if (adding) NewAccountSheet(state, model) { adding = false }
    refused?.let { op ->
        CurodavConfirmDialog(tr(R.string.discard_this_change), tr(R.string.the_server_refused_it_discarding_keeps_what, op.problem), tr(R.string.discard), danger = true,
            onConfirm = { refused = null; model.purse.forget(op) }, onDismiss = { refused = null })
    }
}
