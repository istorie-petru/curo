package org.curodav.purse

import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.test.core.app.ApplicationProvider
import com.github.takahirom.roborazzi.captureRoboImage
import java.io.File
import java.time.LocalDate
import kotlinx.serialization.json.Json
import org.curodav.design.Smoke
import org.curodav.purse.data.Kept
import org.curodav.sdk.api.Account as MoneyAccount
import org.curodav.sdk.api.FinanceOverview as MoneyOverview
import org.curodav.sdk.api.MonthlyLimit as MoneyLimit
import org.curodav.sdk.api.MoneyTag
import org.curodav.sdk.api.Transaction as Money
import org.junit.Rule
import org.junit.Test
import org.junit.rules.RuleChain
import org.junit.rules.TestRule
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** The three tabs and one account with a month of made-up money kept on the phone, as pictures under build/outputs/roborazzi. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w411dp-h891dp-xxhdpi")
class PurseShotsTest {
    private val compose = createAndroidComposeRule<MainActivity>()
    @get:Rule val rules: TestRule = RuleChain.outerRule { base, _ -> object : org.junit.runners.model.Statement() {
        override fun evaluate() { Smoke.connect(); keep(); base.evaluate() }
    } }.around(compose)

    private fun keep() {
        val today = LocalDate.now()
        fun day(n: Int) = today.withDayOfMonth(n.coerceAtMost(today.dayOfMonth)).toString()
        val accounts = listOf(MoneyAccount("bank", "BT current", "BT", "bank", "RON", 178_250), MoneyAccount("cash", "Wallet", "Cash", "cash", "RON", 21_000),
            MoneyAccount("save", "Rainy day", "Save", "savings", "RON", 950_000), MoneyAccount("card", "Revolut card", "Card", "credit_card", "RON", -41_590),
            MoneyAccount("eur", "Euro account", "EUR", "bank", "EUR", 32_000))
        val items = listOf(
            Money("t1", day(24), "Mega Image", "bank", type = "expense", amount = 18_745, tags = listOf("Food")),
            Money("t2", day(23), "Rainy day", "bank", "save", "transfer", 50_000),
            Money("t3", day(22), "Bookshop", "card", type = "expense", amount = 12_900, tags = listOf("Books")),
            Money("t4", day(20), "Lunch", "cash", type = "expense", amount = 4_500, tags = listOf("Food")),
            Money("t5", day(15), "Salary", "bank", type = "income", amount = 520_000),
            Money("t6", day(12), "Balance correction", "cash", type = "adjustment", amount = -1_200),
            Money("t7", day(10), "To euros", "bank", "eur", "transfer", 49_800, to_amount = 10_000),
            Money("t8", day(3), "Rent", "bank", type = "expense", amount = 150_000, tags = listOf("Home")))
        val kept = Kept(MoneyOverview("RON", today.toString(), accounts, listOf(MoneyTag("Food"), MoneyTag("Books"), MoneyTag("Home"))), items, today.minusMonths(12).withDayOfMonth(1).toString(),
            System.currentTimeMillis(), setOf("finance", "finance.limits", "finance.accounts", "finance.to_amount"), listOf(MoneyLimit("Food", "RON", 80_000), MoneyLimit("Books", "RON", 10_000)),
            arrives = mapOf("t7" to 10_000L))
        val dir = ApplicationProvider.getApplicationContext<android.content.Context>().filesDir
        File(dir, "ledger.json").writeText(Json.encodeToString(Kept.serializer(), kept))
    }

    @Test fun tabsAndOneAccount() {
        compose.mainClock.autoAdvance = false
        fun settle() { repeat(10) { compose.mainClock.advanceTimeBy(100) } }
        fun shot(name: String) { settle(); compose.onRoot().captureRoboImage("build/outputs/roborazzi/purse-$name.png") }
        shot("transactions")
        compose.onAllNodes(hasText(TestTabs.accounts))[0].performClick(); shot("accounts")
        compose.onAllNodes(hasText("BT current"))[0].performClick(); shot("account")
        compose.activityRule.scenario.onActivity { it.onBackPressedDispatcher.onBackPressed() }; settle()
        compose.onAllNodes(hasText(TestTabs.insights))[0].performClick(); shot("insights")
    }
}

private object TestTabs { const val accounts = "Accounts"; const val insights = "Insights" }
