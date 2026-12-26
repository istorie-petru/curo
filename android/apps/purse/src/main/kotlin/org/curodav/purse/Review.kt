/** Purse Receipts: the year (or month) in money as a keepsake PDF, counted on the phone from the entries it keeps. */
package org.curodav.purse

import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import java.time.LocalDate
import java.time.Month
import java.time.temporal.ChronoUnit
import java.util.Locale
import org.curodav.design.CurodavWords
import org.curodav.design.CurodavWrappedScreen
import org.curodav.design.WrapChart
import org.curodav.design.WrapFigure
import org.curodav.design.WrapMoment
import org.curodav.design.WrapRow
import org.curodav.design.Wrapped
import org.curodav.design.tr
import org.curodav.design.trn
import org.curodav.purse.data.Amounts
import org.curodav.purse.data.Ledger
import org.curodav.purse.data.PurseState

@Composable
fun PurseReview(state: PurseState, close: () -> Unit) {
    var period by rememberSaveable { mutableStateOf("year") }
    val today = LocalDate.now()
    val month = CurodavWords.month(today.month)
    val wrapped = remember(state.kept, state.ops, period) {
        purseWrapped(state, if (period == "year") today.withDayOfYear(1) else today.withDayOfMonth(1), today, if (period == "year") "${today.year}" else month, period == "year")
    }
    CurodavWrappedScreen(tr(R.string.purse_receipts), listOf("year" to "${today.year}", "month" to month), period, { period = it }, wrapped, true, close)
}

/** Whole units, for the large figures. */
private fun tagged(tag: String) = if (tag == "Untagged") tr(R.string.untagged) else tag
private fun round(minor: Long) = "%,d".format(Locale.ENGLISH, (minor + 50) / 100)

/** Only the main currency is told, since amounts of different currencies are never added. */
private fun purseWrapped(state: PurseState, from: LocalDate, today: LocalDate, period: String, byMonth: Boolean): Wrapped? {
    val accounts = state.accounts
    val inside = state.items.filter { it.date >= from.toString() && it.date <= today.toString() && it.type != "transfer" }
    val currency = state.kept.overview.currency.takeIf { c -> inside.any { m -> accounts.any { it.uid == m.account_uid && it.currency == c } } }
        ?: accounts.firstOrNull { a -> inside.any { it.account_uid == a.uid } }?.currency ?: return null
    val mine = accounts.filter { it.currency == currency }.map { it.uid }.toSet()
    val list = inside.filter { it.account_uid in mine }
    val spent = list.filter { it.type == "expense" }
    val total = Ledger.totals(list, accounts, from, today)[currency] ?: Ledger.Totals()
    if (spent.isEmpty() && total.income == 0L) return null
    fun money(v: Long) = "${Amounts.text(v)} $currency"
    val tags = Ledger.byTag(list, accounts, currency, from, today)
    val places = spent.filter { it.description.isNotBlank() }.groupBy { it.description.trim().lowercase() }
        .map { e -> Triple(e.value.first().description.trim(), e.value.size, e.value.sumOf { it.amount }) }.sortedByDescending { it.third }
    val months = spent.groupBy { it.date.substring(5, 7).toInt() }.mapValues { e -> e.value.sumOf { it.amount } }.entries.sortedByDescending { it.value }
    fun month(m: Int) = CurodavWords.month(Month.of(m))
    val biggest = spent.maxByOrNull { it.amount }
    val saved = total.income - total.spent
    val first = tags.firstOrNull()?.first.orEmpty().lowercase()
    val (persona, why) = when {
        total.income > 0 && saved * 5 >= total.income -> tr(R.string.the_squirrel) to tr(R.string.you_kept_of_what_came_in_winter_does_not, saved * 100 / total.income)
        total.income > 0 && saved < 0 -> tr(R.string.the_big_spender) to tr(R.string.more_went_out_than_came_in_the_economy)
        first in setOf("food", "groceries", "restaurants", "mancare", "mâncare") -> tr(R.string.the_gourmet) to tr(R.string.food_tops_your_bill_a_refined_palate_or_a)
        first in setOf("home", "rent", "house", "casa", "casă", "chirie") -> tr(R.string.the_homebody) to tr(R.string.home_is_where_most_of_the_money_is)
        else -> tr(R.string.the_bookkeeper) to tr(R.string.every_leu_accounted_for_auditors_would_weep)
    }
    val days = ChronoUnit.DAYS.between(from, today) + 1
    return Wrapped(
        product = tr(R.string.purse_receipts), period = period, color = 0xFF00594F.toInt(),
        headline = WrapFigure(round(total.spent), tr(R.string.that_left_your_pocket, currency)), persona = persona, personaLine = why,
        numbersTitle = tr(R.string.the_damage),
        figures = listOf(
            WrapFigure("${spent.size}", tr(R.string.times_you_paid_up)),
            WrapFigure(round(total.income), tr(R.string.that_came_in, currency)),
            WrapFigure(round(Math.abs(saved)), if (saved >= 0) tr(R.string.that_stayed_with_you, currency) else tr(R.string.over_what_came_in, currency)),
            WrapFigure(round(if (spent.isEmpty()) 0 else total.spent / spent.size), tr(R.string.in_a_typical_payment, currency)),
            WrapFigure(round(total.spent / days), tr(R.string.a_day_rain_or_shine, currency)),
            WrapFigure("${days - spent.map { it.date }.distinct().size}", tr(R.string.days_without_spending_a_thing)),
        ),
        moments = listOfNotNull(
            biggest?.let { WrapMoment(tr(R.string.the_showstopper), it.description.ifBlank { it.tags.firstOrNull() ?: tr(R.string.one_payment) }, tr(R.string.on_a_moment_of_silence, money(it.amount), shortDay(it.date))) },
            tags.firstOrNull()?.let { WrapMoment(tr(R.string.your_moneys_favourite), tagged(it.first), tr(R.string.went_its_way, money(it.second))) },
            places.filterNot { it.first.equals(biggest?.description?.trim(), true) }.maxByOrNull { it.second }?.takeIf { it.second > 1 }?.let { WrapMoment(tr(R.string.your_regular), it.first, tr(R.string.they_probably_know_your_order, trn(R.plurals.n_visits, it.second))) },
        ),
        chartsTitle = tr(R.string.itemised),
        charts = listOf(
            WrapChart(tr(R.string.by_tag_in, currency), tags.take(5).map { WrapRow(tagged(it.first), Amounts.text(it.second), it.second.toDouble()) }),
            WrapChart(tr(R.string.where_the_receipts_came_from), places.take(5).map { WrapRow(it.first, "${Amounts.text(it.third)} · ${it.second}×", it.third.toDouble()) }),
            WrapChart(tr(R.string.dearest_months), if (byMonth) months.take(5).map { WrapRow(month(it.key), Amounts.text(it.value), it.value.toDouble()) } else emptyList()),
        ),
        signOff = tr(R.string.total_for_thank_you_for_your_custom_no, period, money(total.spent)),
    )
}
