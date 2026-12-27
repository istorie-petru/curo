/** A new account, written on the phone. */
package org.curodav.purse

import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import java.time.LocalDate
import java.util.UUID
import kotlinx.coroutines.launch
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavChoices
import org.curodav.design.CurodavSheet
import org.curodav.design.tr
import org.curodav.purse.data.Amounts
import org.curodav.purse.data.PurseState
import org.curodav.sdk.api.MoneyAccountBody as NewMoneyAccount

/** The kinds and currencies the server knows. */
private val Kinds get() = listOf("bank" to tr(R.string.bank), "cash" to tr(R.string.cash), "savings" to tr(R.string.savings), "credit_card" to tr(R.string.credit_card))
private val Currencies = listOf("RON", "EUR", "USD", "GBP", "CHF", "CAD")

/** Name, kind, currency and what is in it today; Done is the only button. What the server says against it shows under the name. */
@Composable
fun NewAccountSheet(state: PurseState, model: PurseViewModel, close: () -> Unit) {
    val uid = rememberSaveable { UUID.randomUUID().toString() }
    var name by rememberSaveable { mutableStateOf("") }
    var kind by rememberSaveable { mutableStateOf("bank") }
    var currency by rememberSaveable { mutableStateOf(state.kept.overview.currency.takeIf { it in Currencies } ?: "RON") }
    var balance by rememberSaveable { mutableStateOf("") }
    var problem by remember { mutableStateOf("") }
    var saving by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val amount = Amounts.signed(balance)
    CurodavSheet(tr(R.string.new_account), { if (!saving) close() }) {
        OutlinedTextField(name, { name = it.take(80); problem = "" }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.name)) }, singleLine = true, isError = problem.isNotEmpty(),
            supportingText = if (problem.isEmpty()) null else ({ Text(problem) }), keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences))
        CurodavChoices(tr(R.string.kind), Kinds, kind) { kind = it }
        CurodavChoices(tr(R.string.currency), Currencies.map { it to it }, currency) { currency = it }
        OutlinedTextField(balance, { balance = it.take(14) }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.in_it_today, currency)) }, singleLine = true, isError = amount == null,
            supportingText = { Text(if (amount == null) tr(R.string.an_amount_such_as_1250_50) else if (kind == "credit_card") tr(R.string.what_you_owe_has_a_minus_in_front) else tr(R.string.empty_means_0), color = MaterialTheme.colorScheme.onSurfaceVariant) },
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Text))
        CurodavButton(tr(R.string.done), {
            val title = name.trim()
            if (state.named.any { it.name.equals(title, true) }) problem = tr(R.string.an_account_with_this_name_already_exists)
            else {
                saving = true
                scope.launch {
                    val said = model.purse.open(NewMoneyAccount(uid, title, kind, currency, opening_balance = amount ?: 0, opening_date = LocalDate.now().toString()))
                    saving = false
                    if (said == null) { close(); model.say(tr(R.string.added, title)) } else problem = said
                }
            }
        }, Modifier.fillMaxWidth(), enabled = name.isNotBlank() && amount != null && !saving)
    }
}
