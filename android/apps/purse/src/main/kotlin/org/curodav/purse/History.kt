/** Every entry of the last year, day by day, with a search and the kinds. */
package org.curodav.purse

import androidx.compose.material.icons.automirrored.filled.ReceiptLong
import org.curodav.design.CurodavChip
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import java.time.LocalDate
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavPage
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavWords
import org.curodav.design.tr
import org.curodav.purse.data.Amounts
import org.curodav.purse.data.PurseState

private fun heading(iso: String): String = runCatching {
    val date = LocalDate.parse(iso)
    when (date) {
        LocalDate.now() -> tr(R.string.today)
        LocalDate.now().minusDays(1) -> tr(R.string.yesterday)
        else -> CurodavWords.date(date, if (date.year == LocalDate.now().year) "EEE d MMM" else "d MMM yyyy")
    }
}.getOrDefault(iso)

/** History's search; Home's and Insights' search pill opens it. */
val SEARCH_HINT get() = tr(R.string.search_hint)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun HistoryTab(state: PurseState, model: PurseViewModel) {
    var query by rememberSaveable { mutableStateOf("") }
    var type by rememberSaveable { mutableStateOf("") }
    var account by rememberSaveable { mutableStateOf("") }
    val accounts = state.named
    val found = remember(state.kept, state.ops, query, type, account) {
        val needle = query.trim().lowercase()
        state.items.filter { m ->
            (type.isEmpty() || m.type == type) && (account.isEmpty() || m.account_uid == account || m.to_account_uid == account) &&
                (needle.isEmpty() || needle in m.description.lowercase() || m.tags.any { needle in it.lowercase() } || needle in Amounts.text(m.amount))
        }
    }
    val days = remember(found) { found.groupBy { it.date }.toList() }
    Column(Modifier.fillMaxSize()) {
        org.curodav.design.CurodavHeader(query, { query = it }, SEARCH_HINT, chips = {
            listOf("" to tr(R.string.all), "expense" to tr(R.string.spent), "income" to tr(R.string.income), "transfer" to tr(R.string.transfers)).forEach { (key, name) -> CurodavChip(name, type == key) { type = key } }
            if (accounts.size > 1) accounts.forEach { a -> CurodavChip(a.short, account == a.uid) { account = if (account == a.uid) "" else a.uid } }
        })
        CurodavPage(state.page.copy(has = state.page.has || state.items.isNotEmpty()), model::refresh, tr(R.string.your_money)) {
            LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = CurodavSpacing.Xl * 4)) {
                if (days.isEmpty()) item { if (state.items.isEmpty()) CurodavEmpty(Icons.AutoMirrored.Filled.ReceiptLong, tr(R.string.what_you_spend_and_earn_shows_here)) else CurodavEmpty(tr(R.string.nothing_matches), Modifier.fillMaxWidth()) }
                days.forEach { (date, list) ->
                    item(key = "d-$date") { CurodavSectionHeader(heading(date)) }
                    items(list, key = { it.uid }) { m -> MoneyRow(m, state) { model.show(Screen.Entry(m)) } }
                }
                // The phone keeps a year; the rest is one tap away, also when a search finds nothing here.
                if (state.items.isNotEmpty()) item { Box(Modifier.fillMaxWidth().padding(CurodavSpacing.Md), contentAlignment = Alignment.Center) { OpenOnWeb(model, "/finance/transactions") } }
            }
        }
    }
}
