/** Where the money goes: by tag, month after month, and how long it would last. */
package org.curodav.purse

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Insights
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import java.time.LocalDate
import java.time.YearMonth
import java.time.format.TextStyle
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavPage
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSheet
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavWords
import org.curodav.design.tr
import org.curodav.purse.data.Amounts
import org.curodav.purse.data.Ledger
import org.curodav.purse.data.PurseState
import org.curodav.sdk.api.MonthlyLimit as MoneyLimit

@Composable
fun InsightsTab(state: PurseState, model: PurseViewModel) {
    var year by rememberSaveable { mutableStateOf(false) }
    var chosen by rememberSaveable { mutableStateOf("") }
    val accounts = state.accounts
    val currencies = remember(accounts) { accounts.map { it.currency }.distinct() }
    val currency = chosen.takeIf { it in currencies } ?: state.kept.overview.currency.takeIf { it in currencies } ?: currencies.firstOrNull().orEmpty()
    val today = LocalDate.now()
    val items = remember(state.kept, state.ops) { state.items }
    val tags = remember(items, currency, year) { Ledger.byTag(items, accounts, currency, if (year) today.withDayOfYear(1) else today.withDayOfMonth(1), today) }
    val limits = if (year) emptyList() else state.limits.filter { it.currency == currency }
    // A tag with a limit stays in sight before anything is spent on it, and counts as the limit does.
    val rows = tags.take(10).toMutableList().apply { limits.forEach { l -> if (none { it.first == l.tag }) add(tags.firstOrNull { it.first == l.tag } ?: (l.tag to 0L)) } }
    var limiting by remember { mutableStateOf<MoneyLimit?>(null) }
    val months = remember { (5 downTo 0).map { YearMonth.now().minusMonths(it.toLong()) } }
    val flow = remember(items, currency) { months.map { it to (Ledger.month(items, accounts, it)[currency] ?: Ledger.Totals()) } }
    val runway = remember(items, currency) {
        // Months before the first entry would make the spending look smaller than it is.
        val first = items.lastOrNull()?.date?.take(7)
        Ledger.runway(items, accounts, currency, months.filter { first != null && it.toString() >= first })
    }
    Column(Modifier.fillMaxSize()) {
    org.curodav.design.CurodavHeader(SEARCH_HINT, { model.tab(Tab.Transactions) }, chips = {
        org.curodav.design.CurodavChip(tr(R.string.this_month), !year) { year = false }
        org.curodav.design.CurodavChip(tr(R.string.this_year), year) { year = true }
        if (currencies.size > 1) currencies.forEach { c -> org.curodav.design.CurodavChip(c, currency == c) { chosen = c } }
    })
    CurodavPage(state.page, model::refresh, tr(R.string.your_money)) {
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(bottom = CurodavSpacing.Xl * 4)) {
        CurodavSectionHeader(tr(R.string.spent_by_tag))
        if (rows.isEmpty()) CurodavEmpty(Icons.Filled.Insights, if (year) tr(R.string.nothing_spent_this_year) else tr(R.string.nothing_spent_this_month))
        val most = tags.firstOrNull()?.second ?: 1L
        rows.forEach { (tag, amount) ->
            val limit = limits.firstOrNull { it.tag == tag }
            TagRow(if (tag == "Untagged") tr(R.string.untagged) else tag, if (limit == null) amount else Ledger.against(limit, items, accounts, YearMonth.now()), limit, currency, most,
                // Limits are a month's, and money without a tag cannot have one.
                if (!year && tag != "Untagged" && state.can("finance.limits")) ({ limiting = limit ?: MoneyLimit(tag, currency) }) else null) { limit?.let(model.purse::noLimit) }
        }
        CurodavSectionHeader(tr(R.string.last_6_months))
        val peak = flow.maxOfOrNull { maxOf(it.second.spent, it.second.income) }?.coerceAtLeast(1) ?: 1L
        Row(Modifier.fillMaxWidth().height(160.dp).padding(horizontal = CurodavSpacing.Lg), horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md)) {
            flow.forEach { (month, sum) ->
                val name = CurodavWords.month(month.month, TextStyle.SHORT)
                Column(Modifier.weight(1f).fillMaxHeight().semantics(mergeDescendants = true) { contentDescription = tr(R.string.spent_income, name, Amounts.text(sum.spent), Amounts.text(sum.income)) },
                    horizontalAlignment = Alignment.CenterHorizontally) {
                    Row(Modifier.weight(1f), horizontalArrangement = Arrangement.spacedBy(3.dp), verticalAlignment = Alignment.Bottom) {
                        listOf(sum.spent to MaterialTheme.colorScheme.primary, sum.income to MaterialTheme.colorScheme.secondaryContainer).forEach { (value, color) ->
                            Box(Modifier.weight(1f).fillMaxHeight((value.toFloat() / peak).coerceAtLeast(0.01f)).clip(RoundedCornerShape(topStart = 4.dp, topEnd = 4.dp)).background(color))
                        }
                    }
                    Text(name, style = MaterialTheme.typography.labelSmall)
                }
            }
        }
        Text(tr(R.string.dark_spent_light_income), Modifier.padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Xs), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        runway?.let {
            CurodavSectionHeader(tr(R.string.at_this_pace))
            Text(tr(R.string.your_money_outside_credit_cards_covers, it, currency), Modifier.padding(horizontal = CurodavSpacing.Lg))
        }
        // The year's cards, the months and every tag are on the web's Insights.
        Box(Modifier.fillMaxWidth().padding(CurodavSpacing.Md), contentAlignment = Alignment.Center) { OpenOnWeb(model, "/finance/insights") }
    }
    }
    }
    limiting?.let { l -> LimitSheet(l, { limiting = null }) { model.purse.limit(it); limiting = null } }
}

/** One tag: what it cost, and a bar against its limit or, without one, against the largest tag. The words say it too, never the colour alone. */
@Composable
internal fun TagRow(tag: String, amount: Long, limit: MoneyLimit?, currency: String, most: Long, edit: (() -> Unit)?, remove: () -> Unit) {
    var menu by remember { mutableStateOf(false) }
    val near = if (limit == null) Ledger.Near.Fine else Ledger.near(amount, limit.amount)
    Row(Modifier.fillMaxWidth().padding(start = CurodavSpacing.Lg, end = if (edit == null) CurodavSpacing.Lg else CurodavSpacing.Xs), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f).padding(vertical = CurodavSpacing.Xs)) {
            Row {
                Text(tag, Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(if (limit == null) "${Amounts.text(amount)} $currency" else tr(R.string.of, Amounts.text(amount), Amounts.text(limit.amount), currency), style = MaterialTheme.typography.bodyMedium)
            }
            Box(Modifier.fillMaxWidth().height(8.dp).clip(CircleShape).background(MaterialTheme.colorScheme.surfaceContainerHighest)) {
                val part = (amount.toFloat() / (limit?.amount ?: most).coerceAtLeast(1)).coerceIn(0f, 1f)
                Box(Modifier.fillMaxWidth(part).fillMaxHeight().background(when (near) { Ledger.Near.Over -> MaterialTheme.colorScheme.error; Ledger.Near.Close -> amber(); else -> MaterialTheme.colorScheme.primary }))
            }
            if (limit != null && near == Ledger.Near.Over) Text(tr(R.string.over, Amounts.text(amount - limit.amount)), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error)
            else if (limit != null && near == Ledger.Near.Close) Text(tr(R.string.left, Amounts.text(limit.amount - amount)), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        if (edit != null) Box {
            IconButton({ menu = true }) { Icon(Icons.Filled.MoreVert, tr(R.string.limit_for, tag)) }
            DropdownMenu(menu, { menu = false }) {
                DropdownMenuItem({ Text(if (limit == null) tr(R.string.set_a_monthly_limit) else tr(R.string.change_the_limit)) }, { menu = false; edit() })
                if (limit != null) DropdownMenuItem({ Text(tr(R.string.remove_the_limit)) }, { menu = false; remove() })
            }
        }
    }
}

/** Neither theme colour means "nearly there", so amber is its own, light and dark. */
@Composable
private fun amber() = if (MaterialTheme.colorScheme.surface.luminance() > 0.5f) Color(0xFFB26A00) else Color(0xFFFFB95C)

@Composable
private fun LimitSheet(limit: MoneyLimit, close: () -> Unit, save: (MoneyLimit) -> Unit) {
    var typed by rememberSaveable(limit.tag) { mutableStateOf(if (limit.amount > 0) Amounts.typed(limit.amount) else "") }
    val amount = Amounts.signed(typed)
    CurodavSheet(tr(R.string.limit_for, limit.tag), close) {
        OutlinedTextField(typed, { typed = it.take(12) }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.in_a_month, limit.currency)) }, singleLine = true,
            isError = typed.isNotBlank() && (amount == null || amount <= 0), keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
        CurodavButton(tr(R.string.done), { save(limit.copy(amount = amount ?: 0)) }, Modifier.fillMaxWidth(), enabled = amount != null && amount > 0)
    }
}
