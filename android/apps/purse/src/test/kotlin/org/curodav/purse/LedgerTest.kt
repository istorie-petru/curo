package org.curodav.purse

import java.time.LocalDate
import java.time.YearMonth
import org.curodav.design.TestWords
import org.curodav.purse.data.Amounts
import org.curodav.purse.data.Kept
import org.curodav.purse.data.Ledger
import org.curodav.purse.data.Op
import org.curodav.purse.data.Waiting
import org.curodav.sdk.api.Transaction as Money
import org.curodav.sdk.api.Account as MoneyAccount
import org.curodav.sdk.api.MonthlyLimit as MoneyLimit
import org.curodav.sdk.api.FinanceOverview as MoneyOverview
import org.curodav.sdk.api.MoneyAccountBody as NewMoneyAccount
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class LedgerTest {
    init { TestWords.speak(R.string::class.java, R.plurals::class.java) }

    private val accounts = listOf(MoneyAccount("bank", currency = "RON", balance = 10_000), MoneyAccount("save", type = "savings", currency = "RON", balance = 50_000),
        MoneyAccount("eur", currency = "EUR", balance = 100))
    private fun spend(uid: String, amount: Long, date: String = "2026-12-03", account: String = "bank", vararg tags: String) =
        Money(uid, date, account_uid = account, type = "expense", amount = amount, tags = tags.toList())
    private fun kept(vararg items: Money) = Kept(MoneyOverview(accounts = accounts), items.toList())

    @Test fun `waiting changes move balances once, and refused ones not at all`() {
        val base = kept(spend("a", 1_000))
        val ops = listOf(Op("1", Op.Kind.Add, spend("b", 500)), Op("2", Op.Kind.Change, spend("a", 1_500)), Op("3", Op.Kind.Add, spend("c", 9_999), problem = "no"),
            Op("4", Op.Kind.Add, Money("t", "2026-12-03", account_uid = "bank", to_account_uid = "save", type = "transfer", amount = 200)))
        assertEquals(listOf(10_000L - 500 - 500 - 200, 50_200L, 100L), Ledger.accounts(base, ops).map { it.balance })
        assertEquals(10_000L + 1_000, Ledger.accounts(base, listOf(Op("5", Op.Kind.Delete, spend("a", 1_000)))).first().balance)
    }

    @Test fun `adding, changing and deleting before anything is sent leaves nothing`() {
        val ops = listOf(Op("1", Op.Kind.Add, spend("b", 5)), Op("2", Op.Kind.Change, spend("b", 6)), Op("3", Op.Kind.Delete, spend("b", 6)))
        assertEquals(emptyList<Money>(), Ledger.items(emptyList(), ops))
    }

    @Test fun `transfers are neither spending nor income, and currencies stay apart`() {
        val items = listOf(spend("a", 100), spend("e", 7, account = "eur"), Money("i", "2026-12-01", account_uid = "bank", type = "income", amount = 900),
            Money("t", "2026-12-02", account_uid = "bank", to_account_uid = "save", type = "transfer", amount = 300))
        val month = Ledger.month(items, accounts, YearMonth.of(2026, 12))
        assertEquals(Ledger.Totals(100, 900), month["RON"]); assertEquals(Ledger.Totals(7, 0), month["EUR"])
    }

    @Test fun `a transaction counts under its first tag only`() {
        val items = listOf(spend("a", 100, tags = arrayOf("food", "home")), spend("b", 40))
        assertEquals(listOf("food" to 100L, "Untagged" to 40L), Ledger.byTag(items, accounts, "RON", LocalDate.of(2026, 12, 1), LocalDate.of(2026, 12, 31)))
    }

    @Test fun `runway only while more goes out than comes in`() {
        val months = listOf(YearMonth.of(2026, 11), YearMonth.of(2026, 12))
        val spent = listOf(spend("a", 20_000, "2026-11-04"), spend("b", 20_000, "2026-12-04"))
        assertEquals(3.0, Ledger.runway(spent, accounts, "RON", months)!!, 0.01)
        assertNull(Ledger.runway(spent + Money("i", "2026-12-01", account_uid = "bank", type = "income", amount = 90_000), accounts, "RON", months))
    }

    @Test fun `the keypad keeps a sensible amount`() {
        assertEquals("42.50", "42.509".fold("") { t, c -> Amounts.key(t, c) })
        assertEquals(4250L, Amounts.minor("42.5")); assertEquals(50L, Amounts.minor("0.5")); assertEquals("0.", Amounts.key("", '.')); assertEquals("7", Amounts.key("0", '7'))
        assertEquals("-1,234.05", Amounts.text(-123405)); assertEquals("12", Amounts.typed(1200)); assertEquals("0.05", Amounts.typed(5))
    }

    @Test fun `a deletion hides the entry at once, but is only sent when its undo has passed`() {
        val refused = Op("r", Op.Kind.Change, spend("a", 1_500), problem = "no")
        val other = Op("o", Op.Kind.Add, spend("b", 500))
        val ops = Waiting.delete(listOf(refused, other), Op("d", Op.Kind.Delete, spend("a", 1_000)))
        assertEquals(listOf("b"), Ledger.items(listOf(spend("a", 1_000)), ops).map { it.uid })
        assertEquals("o", Waiting.next(ops, emptySet())?.id)
        assertNull(Waiting.next(ops, setOf("o")))
        assertEquals("d", Waiting.next(Waiting.release(ops, "d"), setOf("o"))?.id)
        // Undo brings the refused change back too; once let go there is nothing to take back.
        assertEquals(setOf("o", "r"), Waiting.undo(ops, "d", listOf(refused))!!.map { it.id }.toSet())
        assertNull(Waiting.undo(Waiting.release(ops), "d", listOf(refused)))
    }

    @Test fun `a transfer between two currencies takes one amount and brings the other`() {
        val move = Money("t", "2026-12-03", account_uid = "bank", to_account_uid = "eur", type = "transfer", amount = 500)
        val ops = listOf(Op("1", Op.Kind.Add, move, arrives = 100))
        assertEquals(listOf(9_500L, 50_000L, 200L), Ledger.accounts(kept(), ops).map { it.balance })
        // Read back from the server it moves nothing twice, and deleting it puts both back.
        val read = kept(move).copy(arrives = mapOf("t" to 100L))
        assertEquals(listOf(10_500L, 50_000L, 0L), Ledger.accounts(read, listOf(Op("2", Op.Kind.Delete, move))).map { it.balance })
        assertEquals(emptyMap<String, Long>(), Ledger.arrivals(read.arrives, listOf(Op("3", Op.Kind.Change, move.copy(to_account_uid = "save")))))
    }

    @Test fun `an account made here holds money before the server knows it, and only once after`() {
        val op = Op.of("1", NewMoneyAccount("new", "Wallet", "cash", "RON", opening_balance = 2_000, opening_date = "2026-12-01"))
        val spent = Op("2", Op.Kind.Add, spend("a", 500, account = "new"))
        assertEquals(1_500L, Ledger.accounts(kept(), listOf(op, spent)).last().balance)
        val read = Kept(MoneyOverview(accounts = accounts + MoneyAccount("new", "Wallet", balance = 2_000)))
        assertEquals(listOf("bank", "save", "eur", "new"), Ledger.accounts(read, listOf(op)).map { it.uid })
        assertEquals(3, Ledger.accounts(kept(), listOf(op.copy(problem = "taken"))).size)
        assertEquals(emptyList<Money>(), Ledger.items(emptyList(), listOf(op)))
    }

    @Test fun `a limit counts every expense with its tag this month, and is amber from 80 percent`() {
        val food = MoneyLimit("food", "RON", 1_000)
        val items = listOf(spend("a", 500, tags = arrayOf("home", "food")), spend("b", 300, tags = arrayOf("food")), spend("c", 900, "2026-11-30", tags = arrayOf("food")), spend("d", 900, account = "eur", tags = arrayOf("food")))
        assertEquals(800L, Ledger.against(food, items, accounts, YearMonth.of(2026, 12)))
        assertEquals(listOf(Ledger.Near.Fine, Ledger.Near.Close, Ledger.Near.Close, Ledger.Near.Over), listOf(799L, 800L, 1_000L, 1_001L).map { Ledger.near(it, 1_000) })
        val changed = Op.of("1", food.copy(amount = 5), gone = false)
        assertEquals(listOf(5L), Ledger.limits(listOf(food), listOf(changed)).map { it.amount })
        assertEquals(emptyList<MoneyLimit>(), Ledger.limits(listOf(food), listOf(changed, Op.of("2", food, gone = true))))
    }

    @Test fun `a typed balance may be below zero`() {
        assertEquals(listOf(0L, -125_050L, 1_200L, null, null), listOf("", "-1250,50", "12", "1.2.3", "abc").map { Amounts.signed(it) })
    }

    @Test fun `a month keeps income, expenses and transfers apart, and only the first two count`() {
        val items = listOf(spend("a", 1_000), Money("b", "2026-12-04", account_uid = "bank", type = "income", amount = 5_000),
            Money("c", "2026-12-05", account_uid = "bank", to_account_uid = "save", type = "transfer", amount = 2_000),
            Money("d", "2026-12-06", account_uid = "bank", type = "adjustment", amount = -300), spend("e", 700, "2026-11-30"), spend("f", 50, account = "eur"))
        val month = Ledger.sections(items, accounts, YearMonth.of(2026, 12), "RON")
        assertEquals(listOf("RON", "EUR"), month.map { it.currency })
        val ron = month[0]
        assertEquals(listOf("b"), ron.income.map { it.uid })
        assertEquals(listOf("a"), ron.expenses.map { it.uid })
        assertEquals(listOf("c", "d"), ron.transfers.map { it.uid })
        assertEquals(4_000, ron.left)
        assertEquals(2_000, ron.savings)
        // The main currency stays, even in a month with nothing in it.
        assertEquals(listOf("RON"), Ledger.sections(emptyList(), accounts, YearMonth.of(2026, 12), "RON").map { it.currency })
    }

    @Test fun `an account's lines count back from today's balance`() {
        val items = listOf(spend("new", 1_000, "2026-12-05"), Money("in", "2026-12-04", account_uid = "save", to_account_uid = "bank", type = "transfer", amount = 3_000),
            spend("other", 99, account = "eur"), Money("fix", "2026-12-01", account_uid = "bank", type = "adjustment", amount = -500))
        val lines = Ledger.running("bank", items, emptyMap(), 10_000)
        assertEquals(listOf("new", "in", "fix"), lines.map { it.money.uid })
        assertEquals(listOf(-1_000L, 3_000L, -500L), lines.map { it.effect })
        assertEquals(listOf(10_000L, 11_000L, 8_000L), lines.map { it.after })
        assertEquals(1_500, Ledger.change("bank", items, emptyMap(), YearMonth.of(2026, 12)))
    }

    @Test fun `accounts are grouped as on the web, closed ones last`() {
        val all = accounts + MoneyAccount("card", type = "credit_card", currency = "RON") + MoneyAccount("old", type = "cash", currency = "RON")
        assertEquals(listOf(Ledger.Group.Everyday to listOf("bank", "eur"), Ledger.Group.Savings to listOf("save"), Ledger.Group.Credit to listOf("card"), Ledger.Group.Closed to listOf("old")),
            Ledger.groups(all, setOf("old")).map { (g, list) -> g to list.map { it.uid } })
    }
}
