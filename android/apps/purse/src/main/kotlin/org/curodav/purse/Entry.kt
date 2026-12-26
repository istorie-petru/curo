/** Writing down money: the amount first on a large keypad, then as much or as little else as wanted. */
package org.curodav.purse

import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Backspace
import androidx.compose.material.icons.filled.AccountBalanceWallet
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import java.time.LocalDate
import java.util.UUID
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavChoiceDialog
import org.curodav.design.CurodavDateDialog
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavSegments
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavTopBar
import org.curodav.design.tr
import org.curodav.purse.data.Amounts
import org.curodav.purse.data.Ledger
import org.curodav.purse.data.PurseState
import org.curodav.sdk.api.Transaction as Money

@Composable
fun EntryScreen(editing: Money?, state: PurseState, model: PurseViewModel, kind: String = "expense", startAccount: String? = null) {
    // A closed account takes nothing new, but an entry already in it keeps it.
    val accounts = state.named.filter { it.uid !in state.kept.closed || it.uid == editing?.account_uid || it.uid == editing?.to_account_uid }
    val correction = editing?.type == "adjustment"
    var type by rememberSaveable { mutableStateOf(editing?.type ?: kind) }
    var typed by rememberSaveable { mutableStateOf(editing?.let { Amounts.typed(Math.abs(it.amount)) } ?: "") }
    // What a transfer between two currencies arrives as, and which of its two amounts the keypad writes.
    var arrives by rememberSaveable { mutableStateOf(editing?.let { state.arrives[it.uid] }?.let(Amounts::typed) ?: "") }
    var second by rememberSaveable { mutableStateOf(false) }
    var less by rememberSaveable { mutableStateOf((editing?.amount ?: 0) < 0) }
    var from by rememberSaveable { mutableStateOf(editing?.account_uid ?: startAccount ?: state.lastAccount.orEmpty()) }
    var to by rememberSaveable { mutableStateOf(editing?.to_account_uid.orEmpty()) }
    var date by rememberSaveable { mutableStateOf(editing?.date ?: LocalDate.now().toString()) }
    var note by rememberSaveable { mutableStateOf(editing?.description.orEmpty()) }
    var tags by rememberSaveable { mutableStateOf(editing?.tags ?: emptyList()) }
    var picked by rememberSaveable { mutableStateOf(editing != null) }
    var choosing by remember { mutableStateOf("") }
    var dating by remember { mutableStateOf(false) }
    val account = accounts.firstOrNull { it.uid == from } ?: accounts.firstOrNull()
    // Between two currencies only where the server keeps what arrives.
    val targets = accounts.filter { it.uid != account?.uid && (it.currency == account?.currency || state.can("finance.to_amount") || it.uid == editing?.to_account_uid) }
    val target = targets.firstOrNull { it.uid == to } ?: targets.firstOrNull { it.currency == account?.currency } ?: targets.firstOrNull()
    val across = type == "transfer" && target != null && target.currency != account?.currency
    val amount = Amounts.minor(typed)
    val early = account != null && date < account.opening_date
    val ready = amount > 0 && account != null && !early && (type != "transfer" || target != null) && (!across || Amounts.minor(arrives) > 0)
    val haptic = LocalHapticFeedback.current
    Scaffold(topBar = {
        CurodavTopBar(if (editing == null) tr(R.string.new_entry) else tr(R.string.edit_entry), onBack = model::back) {
            if (editing != null) IconButton({ model.delete(editing) }) { Icon(Icons.Filled.Delete, tr(R.string.delete)) }
        }
    }) { pad ->
        if (account == null) { CurodavEmpty(Icons.Filled.AccountBalanceWallet, tr(R.string.an_entry_needs_an_account_first), Modifier.padding(pad).fillMaxWidth(), tr(R.string.to_home)) { model.back(); model.tab(Tab.Accounts) }; return@Scaffold }
        Column(Modifier.padding(pad).fillMaxSize().imePadding()) {
            Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(horizontal = CurodavSpacing.Lg), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                if (correction) TextButton({ less = !less }) { Text(if (less) tr(R.string.balance_correction_takes_away) else tr(R.string.balance_correction_adds)) }
                else CurodavSegments(listOf("expense" to tr(R.string.expense), "income" to tr(R.string.income), "transfer" to tr(R.string.transfer)), type, { type = it })
                val writing = across && second
                // Side by side, so both stay above the keypad on a small phone.
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Amount((if (correction && less) "-" else "") + typed.ifEmpty { "0" } + " " + account.currency, !writing, amount == 0L, if (across) tr(R.string.leaves, account.short) else null, Modifier.weight(1f)) { second = false }
                    if (across) Amount(arrives.ifEmpty { "0" } + " " + target?.currency.orEmpty(), writing, Amounts.minor(arrives) == 0L, tr(R.string.arrives_in, target?.short.orEmpty()), Modifier.weight(1f)) { second = true }
                }
                if (type != "transfer" && state.kept.overview.tags.isNotEmpty()) Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                    // The picked tags lead, so what is chosen is always in sight.
                    val names = (tags + state.kept.overview.tags.map { it.name }).distinct()
                    names.forEach { name -> FilterChip(name in tags, { picked = true; tags = if (name in tags) tags - name else tags + name }, { Text(name) }) }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                    TextButton({ choosing = "from" }) { Text("${if (type == "income") tr(R.string.to) else tr(R.string.from)}: ${account.short} ▾") }
                    if (type == "transfer") TextButton({ choosing = "to" }, enabled = targets.isNotEmpty()) { Text(tr(R.string.to_2, target?.short ?: tr(R.string.no_other_account, account.currency))) }
                    TextButton({ dating = true }) { Text("${if (date == LocalDate.now().toString()) tr(R.string.today) else shortDay(date)} ▾") }
                }
                if (early) Text(tr(R.string.starts_on, account.name, shortDay(account.opening_date)), color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
                OutlinedTextField(note, { next ->
                    note = next.take(500)
                    // A shop written before brings its tags, unless the tags were chosen by hand.
                    if (!picked) tags = Ledger.tagsFor(state.items, next)
                }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.note_or_shop_name)) }, singleLine = true)
            }
            Column(Modifier.padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Sm), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Xs)) {
                listOf("123", "456", "789", ".0<").forEach { row ->
                    Row(horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Xs)) {
                        row.forEach { key ->
                            Surface(Modifier.weight(1f).height(54.dp).clickable { haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); if (across && second) arrives = Amounts.key(arrives, key) else typed = Amounts.key(typed, key) }
                                .semantics { if (key == '<') contentDescription = tr(R.string.erase) }, shape = MaterialTheme.shapes.large, color = MaterialTheme.colorScheme.surfaceContainerHigh) {
                                Column(verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally) {
                                    if (key == '<') Icon(Icons.AutoMirrored.Filled.Backspace, null) else Text(key.toString(), style = MaterialTheme.typography.headlineSmall)
                                }
                            }
                        }
                    }
                }
                CurodavButton(tr(R.string.save), {
                    val entry = Money(editing?.uid ?: UUID.randomUUID().toString(), date, note.trim(), account.uid, if (type == "transfer") target?.uid else null, type, if (correction && less) -amount else amount,
                        tags = if (type == "transfer") emptyList() else tags, created_at = editing?.created_at)
                    if (editing == null) model.purse.add(entry, if (across) Amounts.minor(arrives) else null) else model.purse.change(entry, if (across) Amounts.minor(arrives) else null)
                    haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                    model.back()
                    model.say(if (editing == null) tr(R.string.saved, Amounts.text(amount), account.currency) else tr(R.string.changed))
                    model.refresh()
                }, Modifier.fillMaxWidth().padding(top = CurodavSpacing.Xs), enabled = ready)
            }
        }
    }
    if (choosing.isNotEmpty()) {
        val list = if (choosing == "to") targets else accounts
        CurodavChoiceDialog(tr(R.string.account), list.map { it.uid to "${it.name} (${it.currency})" }, (if (choosing == "to") target?.uid else account?.uid).orEmpty(),
            { if (choosing == "to") to = it else from = it }, { choosing = "" })
    }
    if (dating) CurodavDateDialog(LocalDate.parse(date), { date = it.toString() }) { dating = false }
}

/** An amount being written; of two, the one the keypad writes is coloured and the other can be tapped. */
@Composable
private fun Amount(text: String, active: Boolean, zero: Boolean, what: String?, modifier: Modifier, pick: () -> Unit) {
    Column(modifier.clickable(enabled = !active, onClick = pick).padding(vertical = CurodavSpacing.Md), horizontalAlignment = Alignment.CenterHorizontally) {
        if (what != null) Text(what, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.labelMedium, color = if (active) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant)
        Text(text, style = if (what == null) MaterialTheme.typography.displayMedium else MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold, textAlign = TextAlign.Center, maxLines = 1,
            color = if (zero || !active) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.onSurface)
    }
}
