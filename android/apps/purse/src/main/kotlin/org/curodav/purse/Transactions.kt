/** Transactions, as on the web: one month at a time, income and expenses that count, transfers shown apart; a search looks through the whole year kept. */
package org.curodav.purse

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ReceiptLong
import androidx.compose.material.icons.filled.AccountBalanceWallet
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.ArrowDownward
import androidx.compose.material.icons.filled.ArrowUpward
import androidx.compose.material.icons.filled.SwapHoriz
import androidx.compose.foundation.layout.size
import androidx.compose.material3.TextButton
import androidx.compose.ui.unit.dp
import org.curodav.sdk.api.MonthlyLimit as MoneyLimit
import androidx.compose.material.icons.filled.ChevronLeft
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.ErrorOutline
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
import java.time.LocalDate
import java.time.YearMonth
import org.curodav.design.CurodavChip
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavPage
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavWords
import org.curodav.design.tr
import org.curodav.purse.data.Amounts
import org.curodav.purse.data.Ledger
import org.curodav.purse.data.PurseState
import org.curodav.sdk.api.Transaction as Money

fun shortDay(iso: String?): String = runCatching { CurodavWords.date(LocalDate.parse(iso), "d MMM") }.getOrDefault("")

private fun heading(iso: String): String = runCatching {
    val date = LocalDate.parse(iso)
    when (date) {
        LocalDate.now() -> tr(R.string.today)
        LocalDate.now().minusDays(1) -> tr(R.string.yesterday)
        else -> CurodavWords.date(date, if (date.year == LocalDate.now().year) "EEE d MMM" else "d MMM yyyy")
    }
}.getOrDefault(iso)

/** The search of Transactions; Accounts' and Insights' search pill opens it. */
val SEARCH_HINT get() = tr(R.string.search_hint)

@Composable
fun TransactionsTab(state: PurseState, model: PurseViewModel) {
    var month by rememberSaveable { mutableStateOf(YearMonth.now().toString()) }
    var query by rememberSaveable { mutableStateOf("") }
    var type by rememberSaveable { mutableStateOf("") }
    var account by rememberSaveable { mutableStateOf("") }
    val shown = YearMonth.parse(month)
    val accounts = state.accounts
    val oldest = state.kept.since.take(7)
    val searching = query.isNotBlank()
    val main = state.kept.overview.currency.takeIf { c -> accounts.any { it.currency == c } }.orEmpty()
    // The kind and account chips narrow both the month and a search; a balance correction goes with the transfers, as on the web.
    val narrowed = remember(state.kept, state.ops, type, account) {
        state.items.filter { m -> (type.isEmpty() || m.type == type || (type == "transfer" && m.type == "adjustment")) && (account.isEmpty() || m.account_uid == account || m.to_account_uid == account) }
    }
    val found = remember(narrowed, query) {
        val needle = query.trim().lowercase()
        if (needle.isEmpty()) emptyList() else narrowed.filter { m -> needle in m.description.lowercase() || m.tags.any { needle in it.lowercase() } || needle in Amounts.text(m.amount) }
    }
    val sections = remember(narrowed, accounts, month) { Ledger.sections(narrowed, accounts, shown, main) }
    // The sums and the limits always count the whole month, whatever the chips show.
    val whole = remember(state.kept, state.ops, month) { Ledger.sections(state.items, accounts, shown, main) }
    val limits = state.limits.filter { l -> whole.any { it.currency == l.currency } }
    // Income and transfers start folded, so the spending and its limits come first, as on the web's phone page.
    var folded by rememberSaveable { mutableStateOf(listOf("income", "transfer")) }
    var limiting by remember { mutableStateOf<MoneyLimit?>(null) }
    val green = MaterialTheme.colorScheme.primary
    Column(Modifier.fillMaxSize()) {
        org.curodav.design.CurodavHeader(query, { query = it }, SEARCH_HINT, chips = {
            listOf("" to tr(R.string.all), "expense" to tr(R.string.spent), "income" to tr(R.string.income), "transfer" to tr(R.string.transfers)).forEach { (key, name) -> CurodavChip(name, type == key) { type = key } }
            val open = state.named.filter { it.uid !in state.kept.closed }
            if (open.size > 1) open.forEach { a -> CurodavChip(a.short, account == a.uid) { account = if (account == a.uid) "" else a.uid } }
        })
        CurodavPage(state.page.copy(has = state.page.has || state.items.isNotEmpty()), model::refresh, tr(R.string.your_money)) {
            LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = CurodavSpacing.Xl * 4)) {
                items(state.refused, key = { "x-${it.id}" }) { op ->
                    Surface(Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Xs), shape = MaterialTheme.shapes.medium, color = MaterialTheme.colorScheme.errorContainer) {
                        // A tap lets it go at once, with Undo for a while instead of a question first.
                        Row(Modifier.clickable { model.discard(op) }.padding(CurodavSpacing.Md), horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md), verticalAlignment = Alignment.CenterVertically) {
                            Icon(Icons.Filled.ErrorOutline, null)
                            Column(Modifier.weight(1f)) {
                                Text(tr(R.string.not_saved, op.money.description.ifBlank { Amounts.text(op.money.amount) }))
                                Text(op.problem, style = MaterialTheme.typography.bodySmall)
                            }
                            Text(tr(R.string.discard), style = MaterialTheme.typography.labelLarge)
                        }
                    }
                }
                if (searching) {
                    if (found.isEmpty()) item { CurodavEmpty(tr(R.string.nothing_matches), Modifier.fillMaxWidth()) }
                    found.groupBy { it.date }.forEach { (date, list) ->
                        item(key = "d-$date") { CurodavSectionHeader(heading(date)) }
                        items(list, key = { it.uid }) { m -> MoneyRow(m, state) { model.show(Screen.Entry(m)) } }
                    }
                } else if (state.named.isEmpty()) item {
                    if (state.can("finance.accounts")) CurodavEmpty(Icons.Filled.AccountBalanceWallet, tr(R.string.accounts_hold_your_money_and_what_you_spend), action = tr(R.string.new_account)) { model.tab(Tab.Accounts) }
                    else Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
                        CurodavEmpty(Icons.Filled.AccountBalanceWallet, tr(R.string.accounts_hold_your_money_and_what_you_spend))
                        OpenOnWeb(model, "/finance/accounts")
                    }
                } else {
                    item(key = "hero") {
                        MonthHero(whole.firstOrNull() ?: Ledger.Section(accounts.first().currency, emptyList(), emptyList(), emptyList(), 0), whole.drop(1), shown, oldest, { month = shown.minusMonths(1).toString() }, { month = shown.plusMonths(1).toString() }) { model.adding(it) }
                    }
                    if (state.can("finance.limits") || limits.isNotEmpty()) {
                        val over = limits.count { Ledger.against(it, state.items, accounts, shown) > it.amount }
                        item(key = "f-limits") { FoldHeader(tr(R.string.monthly_limits), if (over > 0) tr(R.string.n_over_limit, over) else if (limits.isEmpty()) "" else tr(R.string.on_track),
                            "limits" !in folded, if (over > 0) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.primary) { folded = folded.flip("limits") } }
                        if ("limits" !in folded) {
                            items(limits, key = { "l-${it.currency}-${it.tag}" }) { l ->
                                LimitRow(l, Ledger.against(l, state.items, accounts, shown), if (state.can("finance.limits")) ({ limiting = l }) else null)
                            }
                            if (state.can("finance.limits")) item(key = "l-add") {
                                TextButton({ limiting = MoneyLimit("", main.ifEmpty { accounts.first().currency }) }, Modifier.padding(start = CurodavSpacing.Sm)) {
                                    Icon(Icons.Filled.Add, null, Modifier.size(18.dp)); Text(" " + tr(R.string.set_a_monthly_limit))
                                }
                            }
                        }
                    }
                    if (sections.all { it.income.isEmpty() && it.expenses.isEmpty() && it.transfers.isEmpty() }) item {
                        CurodavEmpty(Icons.AutoMirrored.Filled.ReceiptLong, if (state.items.isEmpty()) tr(R.string.what_you_spend_and_earn_shows_here) else tr(R.string.nothing_this_month))
                    }
                    val many = sections.size > 1
                    sections.forEach { s ->
                        part(s.currency, "income", tr(R.string.income), s.income, "+${Amounts.text(s.incomeTotal)} ${s.currency}", many, folded, green, { folded = folded.flip(it) }, state, model)
                        part(s.currency, "expense", tr(R.string.expenses), s.expenses, "-${Amounts.text(s.expensesTotal)} ${s.currency}", many, folded, null, { folded = folded.flip(it) }, state, model)
                        part(s.currency, "transfer", tr(R.string.transfers), s.transfers, tr(R.string.not_counted), many, folded, null, { folded = folded.flip(it) }, state, model)
                    }
                }
                // The phone keeps a year; the rest is one tap away.
                if (state.items.isNotEmpty()) item { Box(Modifier.fillMaxWidth().padding(CurodavSpacing.Md), contentAlignment = Alignment.Center) { OpenOnWeb(model, "/finance/transactions") } }
            }
        }
    }
    limiting?.let { l ->
        val taken = state.limits.filter { it.currency == l.currency }.map { it.tag }.toSet()
        LimitEditSheet(l, state.kept.overview.tags.map { it.name }.filter { it !in taken }, { limiting = null }, { model.purse.limit(it); limiting = null },
            if (l.tag.isEmpty()) null else ({ model.purse.noLimit(l); limiting = null }))
    }
}

private fun List<String>.flip(key: String) = if (key in this) this - key else this + key

/** One kind of the month: a folding heading with its total (transfers say they are not counted), then its rows, newest first. */
private fun LazyListScope.part(currency: String, kind: String, title: String, rows: List<Money>, total: String, many: Boolean, folded: List<String>, color: androidx.compose.ui.graphics.Color?,
                               flip: (String) -> Unit, state: PurseState, model: PurseViewModel) {
    if (rows.isEmpty()) return
    val open = kind !in folded
    item(key = "h-$currency-$kind") { FoldHeader(if (many) "$title · $currency" else title, total, open, color ?: MaterialTheme.colorScheme.onSurface) { flip(kind) } }
    if (open) items(rows, key = { it.uid }) { m -> MoneyRow(m, state) { model.show(Screen.Entry(m)) } }
}

/** The month at the top: what is left of the income, how much of it is spent against how far the month is, and the three ways to add. */
@Composable
private fun MonthHero(s: Ledger.Section, others: List<Ledger.Section>, shown: YearMonth, oldest: String, before: () -> Unit, after: () -> Unit, add: (String) -> Unit) {
    val on = MaterialTheme.colorScheme.onPrimary
    PurseHero {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(CurodavWords.date(shown, "MMMM yyyy"), Modifier.weight(1f), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
            IconButton(before, enabled = oldest.isEmpty() || shown.toString() > oldest) { Icon(Icons.Filled.ChevronLeft, tr(R.string.month_before), tint = on) }
            IconButton(after, enabled = shown < YearMonth.now()) { Icon(Icons.Filled.ChevronRight, tr(R.string.month_after), tint = if (shown < YearMonth.now()) on else on.copy(alpha = 0.35f)) }
        }
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md)) {
            Text("${Amounts.text(s.left)} ${s.currency}", style = MaterialTheme.typography.headlineLarge, fontWeight = FontWeight.Bold, maxLines = 1)
            HeroTag(tr(R.string.left_label))
        }
        val today = if (shown == YearMonth.now()) LocalDate.now().dayOfMonth.toFloat() / shown.lengthOfMonth() else null
        SpentBar(if (s.incomeTotal > 0) s.expensesTotal.toFloat() / s.incomeTotal else if (s.expensesTotal > 0) 1f else 0f, today)
        Text(if (s.incomeTotal > 0) tr(R.string.spent_of_income, Amounts.text(s.expensesTotal), Amounts.text(s.incomeTotal)) else tr(R.string.spent_no_income, Amounts.text(s.expensesTotal)),
            style = MaterialTheme.typography.bodyMedium)
        others.forEach { o -> Text(tr(R.string.other_currency_left, o.currency, Amounts.text(o.left)), style = MaterialTheme.typography.bodySmall, color = on.copy(alpha = 0.85f)) }
        Row(Modifier.padding(top = CurodavSpacing.Sm), horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
            HeroButton(Icons.Filled.ArrowUpward, tr(R.string.expense)) { add("expense") }
            HeroButton(Icons.Filled.ArrowDownward, tr(R.string.income)) { add("income") }
            HeroButton(Icons.Filled.SwapHoriz, tr(R.string.transfer)) { add("transfer") }
        }
    }
}
