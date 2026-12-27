/** The money rules, free of Android: what waits on the phone laid over what the server said, and the sums the screens show. */
package org.curodav.purse.data

import java.time.LocalDate
import java.time.YearMonth
import kotlinx.serialization.Serializable
import org.curodav.design.tr
import org.curodav.purse.R
import org.curodav.sdk.api.Transaction as Money
import org.curodav.sdk.api.Account as MoneyAccount
import org.curodav.sdk.api.MonthlyLimit as MoneyLimit
import org.curodav.sdk.api.FinanceOverview as MoneyOverview
import org.curodav.sdk.api.MoneyAccountBody as NewMoneyAccount

/** A change not yet on the server. `id` tells one from another; `problem` is why the server refused it; `held` is a deletion that can still be undone. */
@Serializable
data class Op(val id: String, val kind: Kind, val money: Money, val problem: String = "", val held: Boolean = false,
              /** What a transfer between two currencies arrives as. */ val arrives: Long? = null,
              /** The new account, or the limit set or taken away; `money` then only carries the uid the change goes by and its words. */
              val account: NewMoneyAccount? = null, val limit: MoneyLimit? = null) {
    @Serializable
    enum class Kind { Add, Change, Delete, Account, Limit, NoLimit }
    val entry get() = account == null && limit == null

    companion object {
        fun of(id: String, account: NewMoneyAccount) = Op(id, Kind.Account, Money(account.uid, description = tr(R.string.account_2, account.name)), account = account)
        /** One limit is one change, whatever it is set to: the last word goes. */
        fun of(id: String, limit: MoneyLimit, gone: Boolean) = Op(id, if (gone) Kind.NoLimit else Kind.Limit, Money("limit:${limit.currency}:${limit.tag}", description = tr(R.string.limit_for, limit.tag)), limit = limit)
    }
}

/** What the phone keeps: the server's last word, from `since` on. */
@Serializable
data class Kept(val overview: MoneyOverview = MoneyOverview(), val items: List<Money> = emptyList(), val since: String = "", val read: Long = 0,
                /** Of server 5.9.0 and newer: what it can do, the limits, the closed accounts, and what each transfer between currencies arrives as. */
                val features: Set<String> = emptySet(), val limits: List<MoneyLimit> = emptyList(), val closed: Set<String> = emptySet(), val arrives: Map<String, Long> = emptyMap())

/** The pure rules of the waiting changes. */
object Waiting {
    /** What goes to the server next: neither refused, still undoable, nor already taken. */
    fun next(ops: List<Op>, sent: Set<String>): Op? = ops.firstOrNull { it.problem.isEmpty() && !it.held && it.id !in sent }

    /** The queue with a deletion that waits for its Undo to pass; a refused change of the same entry goes with it. */
    fun delete(ops: List<Op>, op: Op): List<Op> = ops.filterNot { it.money.uid == op.money.uid && it.problem.isNotEmpty() } + op.copy(held = true)

    /** Takes a held deletion back, with the refused changes it had pushed out; null when it was already let go. */
    fun undo(ops: List<Op>, id: String, dropped: List<Op>): List<Op>? = if (ops.none { it.id == id && it.held }) null else ops.filterNot { it.id == id } + dropped

    fun release(ops: List<Op>, id: String? = null): List<Op> = ops.map { if (it.held && (id == null || it.id == id)) it.copy(held = false) else it }
}

object Ledger {
    /** The change a transaction makes to one account, as the server counts it. */
    fun effect(account: String, m: Money, arrives: Long? = null): Long = when {
        m.type == "income" && m.account_uid == account -> m.amount
        m.type == "expense" && m.account_uid == account -> -m.amount
        m.type == "transfer" && m.account_uid == account -> -m.amount
        m.type == "transfer" && m.to_account_uid == account -> arrives ?: m.amount
        // A balance correction carries its own sign.
        m.type == "adjustment" && m.account_uid == account -> m.amount
        else -> 0
    }

    /** The transactions as they will be once the waiting changes are in, newest first. Refused changes are left out. */
    fun items(kept: List<Money>, ops: List<Op>): List<Money> {
        val map = LinkedHashMap<String, Money>()
        kept.forEach { map[it.uid] = it }
        ops.filter { it.problem.isEmpty() && it.entry }.forEach { op ->
            if (op.kind == Op.Kind.Delete) map.remove(op.money.uid) else map[op.money.uid] = op.money
        }
        return map.values.sortedWith(compareByDescending<Money> { it.date }.thenByDescending { it.created_at ?: "~" })
    }

    /** The server's balances, moved by what is still waiting. */
    fun accounts(kept: Kept, ops: List<Op>): List<MoneyAccount> {
        if (ops.none { it.problem.isEmpty() }) return kept.overview.accounts
        val after = items(kept.items, ops)
        val arrives = arrivals(kept.arrives, ops)
        return named(kept, ops).map { a -> a.copy(balance = a.balance + after.sumOf { effect(a.uid, it, arrives[it.uid]) } - kept.items.sumOf { effect(a.uid, it, kept.arrives[it.uid]) }) }
    }

    /** The server's accounts and those made here that it does not have yet, with the balances they were read or made with. */
    fun named(kept: Kept, ops: List<Op>): List<MoneyAccount> {
        val known = kept.overview.accounts.map { it.uid }.toSet()
        return kept.overview.accounts + ops.filter { it.problem.isEmpty() }.mapNotNull { it.account }.filter { it.uid !in known }
            .map { MoneyAccount(it.uid, it.name, it.abbreviation.orEmpty().ifBlank { it.name }, it.type, it.currency.orEmpty(), balance = it.opening_balance ?: 0, opening_date = it.opening_date.orEmpty()) }
    }

    /** What each transfer between two currencies arrives as, with the waiting changes in. */
    fun arrivals(kept: Map<String, Long>, ops: List<Op>): Map<String, Long> {
        val map = kept.toMutableMap()
        ops.filter { it.problem.isEmpty() && it.entry }.forEach { op ->
            val a = op.arrives
            if (a == null || op.kind == Op.Kind.Delete) map.remove(op.money.uid) else map[op.money.uid] = a
        }
        return map
    }

    fun limits(kept: List<MoneyLimit>, ops: List<Op>): List<MoneyLimit> {
        val map = LinkedHashMap<Pair<String, String>, MoneyLimit>()
        kept.forEach { map[it.tag to it.currency] = it }
        ops.filter { it.problem.isEmpty() }.forEach { op -> op.limit?.let { if (op.kind == Op.Kind.NoLimit) map.remove(it.tag to it.currency) else map[it.tag to it.currency] = it } }
        return map.values.toList()
    }

    /** What counts against a tag's limit: every expense with the tag, also where another tag comes first, as on the web. */
    fun against(limit: MoneyLimit, items: List<Money>, accounts: List<MoneyAccount>, month: YearMonth): Long {
        val mine = accounts.filter { it.currency == limit.currency }.map { it.uid }.toSet()
        return items.filter { it.type == "expense" && it.account_uid in mine && limit.tag in it.tags && it.date.take(7) == month.toString() }.sumOf { it.amount }
    }

    /** One currency's month, as the web lays it out: income and expenses count; transfers and balance corrections are shown, never counted. */
    data class Section(val currency: String, val income: List<Money>, val expenses: List<Money>, val transfers: List<Money>, val savings: Long) {
        val incomeTotal get() = income.sumOf { it.amount }
        val expensesTotal get() = expenses.sumOf { it.amount }
        val left get() = incomeTotal - expensesTotal
    }

    /** The month's blocks, one per currency, the main currency first even when empty. Savings is what went into savings accounts less
     *  what came out; a transfer between two currencies is neither. */
    fun sections(items: List<Money>, accounts: List<MoneyAccount>, month: YearMonth, main: String = ""): List<Section> {
        val byUid = accounts.associateBy { it.uid }
        val mine = items.filter { it.date.take(7) == month.toString() }
        val currencies = (listOf(main).filter { it.isNotEmpty() } + mine.mapNotNull { byUid[it.account_uid]?.currency }).distinct()
        return currencies.map { c ->
            val list = mine.filter { byUid[it.account_uid]?.currency == c }
            val moves = list.filter { it.type != "income" && it.type != "expense" }
            val savings = moves.filter { it.type == "transfer" && byUid[it.to_account_uid]?.currency == c }.sumOf { t ->
                (if (byUid[t.to_account_uid]?.type == "savings") t.amount else 0) - (if (byUid[t.account_uid]?.type == "savings") t.amount else 0)
            }
            Section(c, list.filter { it.type == "income" }, list.filter { it.type == "expense" }, moves, savings)
        }
    }

    /** What the month did to one account: in less out, transfers and corrections included. */
    fun change(account: String, items: List<Money>, arrives: Map<String, Long>, month: YearMonth): Long =
        items.filter { it.date.take(7) == month.toString() }.sumOf { effect(account, it, arrives[it.uid]) }

    /** What the open accounts of one currency held at the end of each month (today for this one), counted back from today's balances. */
    fun trend(accounts: List<MoneyAccount>, items: List<Money>, arrives: Map<String, Long>, months: List<YearMonth>): List<Long> {
        val now = accounts.sumOf { it.balance }
        return months.map { m ->
            val end = m.atEndOfMonth().toString()
            if (m >= YearMonth.now()) now else now - items.filter { it.date > end }.sumOf { t -> accounts.sumOf { effect(it.uid, t, arrives[t.uid]) } }
        }
    }

    data class Line(val money: Money, val effect: Long, val after: Long)

    /** One account's transactions, newest first, each with the balance it left, counted back from today's [balance]. */
    fun running(account: String, items: List<Money>, arrives: Map<String, Long>, balance: Long): List<Line> {
        var after = balance
        return items.filter { it.account_uid == account || it.to_account_uid == account }.map { m ->
            val e = effect(account, m, arrives[m.uid])
            Line(m, e, after).also { after -= e }
        }
    }

    /** The accounts as the web groups them: Everyday (bank, cash), Savings, Credit; closed ones last, on their own. */
    enum class Group { Everyday, Savings, Credit, Closed }

    fun groups(accounts: List<MoneyAccount>, closed: Set<String>): List<Pair<Group, List<MoneyAccount>>> = accounts.groupBy { a ->
        when { a.uid in closed || a.closed -> Group.Closed; a.type == "savings" -> Group.Savings; a.type == "credit_card" -> Group.Credit; else -> Group.Everyday }
    }.toSortedMap().toList()

    enum class Near { Fine, Close, Over }

    /** Close from 80 % of the limit on; at the limit itself nothing is over yet. */
    fun near(spent: Long, limit: Long): Near = when { spent > limit -> Near.Over; spent * 100 >= limit * 80 -> Near.Close; else -> Near.Fine }

    data class Totals(val spent: Long = 0, val income: Long = 0)

    /** Spending and income per currency between two days; transfers are neither. */
    fun totals(items: List<Money>, accounts: List<MoneyAccount>, from: LocalDate, to: LocalDate): Map<String, Totals> {
        val currency = accounts.associate { it.uid to it.currency }
        return items.filter { it.type != "transfer" && it.date >= from.toString() && it.date <= to.toString() }
            .groupBy { currency[it.account_uid].orEmpty() }.filterKeys { it.isNotEmpty() }
            .mapValues { (_, list) -> Totals(list.filter { it.type == "expense" }.sumOf { it.amount }, list.filter { it.type == "income" }.sumOf { it.amount }) }
    }

    fun month(items: List<Money>, accounts: List<MoneyAccount>, month: YearMonth) = totals(items, accounts, month.atDay(1), month.atEndOfMonth())

    /** Spending by tag, largest first. A transaction counts once, under its first tag, so the parts add up to the whole. */
    fun byTag(items: List<Money>, accounts: List<MoneyAccount>, currency: String, from: LocalDate, to: LocalDate): List<Pair<String, Long>> {
        val mine = accounts.filter { it.currency == currency }.map { it.uid }.toSet()
        return items.filter { it.type == "expense" && it.account_uid in mine && it.date >= from.toString() && it.date <= to.toString() }
            .groupBy { it.tags.firstOrNull() ?: "Untagged" }.map { (tag, list) -> tag to list.sumOf { it.amount } }.sortedByDescending { it.second }
    }

    /** How many months the money outside credit cards covers at the usual spending, or null when more comes in than goes out. */
    fun runway(items: List<Money>, accounts: List<MoneyAccount>, currency: String, months: List<YearMonth>): Double? {
        val flow = months.map { month(items, accounts, it)[currency] ?: Totals() }
        val spent = flow.map { it.spent }.filter { it > 0 }
        val cash = accounts.filter { it.currency == currency && it.type != "credit_card" }.sumOf { it.balance }
        if (spent.isEmpty() || cash <= 0 || flow.sumOf { it.income - it.spent } >= 0) return null
        return Math.round(cash * 10.0 / spent.average()) / 10.0
    }

    /** The tags used the last time the same note was written. */
    fun tagsFor(items: List<Money>, note: String): List<String> {
        val wanted = note.trim()
        if (wanted.length < 2) return emptyList()
        return items.firstOrNull { it.description.trim().equals(wanted, true) && it.tags.isNotEmpty() }?.tags.orEmpty()
    }
}

object Amounts {
    /** "1,234.50"; the minus stays in front. */
    fun text(minor: Long): String {
        val sign = if (minor < 0) "-" else ""
        val n = Math.abs(minor)
        return sign + "%,d.%02d".format(java.util.Locale.ENGLISH, n / 100, n % 100)
    }

    /** What the keypad holds after one more key: digits, one dot, two decimals, nine digits before it. */
    fun key(typed: String, key: Char): String = when {
        key == '<' -> typed.dropLast(1)
        key == '.' -> if ('.' in typed) typed else typed.ifEmpty { "0" } + "."
        !key.isDigit() -> typed
        '.' in typed -> if (typed.substringAfter('.').length >= 2) typed else typed + key
        typed == "0" -> key.toString()
        typed.length >= 9 -> typed
        else -> typed + key
    }

    fun minor(typed: String): Long {
        val whole = typed.substringBefore('.').ifEmpty { "0" }.toLongOrNull() ?: return 0
        val cents = typed.substringAfter('.', "").padEnd(2, '0').take(2).toLongOrNull() ?: 0
        return whole * 100 + cents
    }

    /** A typed amount that may be below zero, with a dot or a comma; empty is 0, anything else null. */
    fun signed(typed: String): Long? {
        val t = typed.trim().replace(',', '.').replace('\u2212', '-')
        if (t.isEmpty()) return 0
        if (!Regex("-?\\d{1,9}(\\.\\d{0,2})?").matches(t)) return null
        return minor(t.removePrefix("-")) * if (t.startsWith("-")) -1 else 1
    }

    /** The keypad text of a stored amount. */
    fun typed(minor: Long): String = if (minor % 100 == 0L) "${minor / 100}" else "%d.%02d".format(minor / 100, minor % 100)
}
