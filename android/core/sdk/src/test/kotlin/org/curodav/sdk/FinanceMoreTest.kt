package org.curodav.sdk

import io.ktor.client.engine.mock.MockEngine
import io.ktor.client.engine.mock.respond
import io.ktor.client.engine.mock.toByteArray
import io.ktor.http.HttpHeaders
import io.ktor.http.headersOf
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.curodav.sdk.api.MoneyAccountBody
import org.curodav.sdk.api.MoneyBody
import org.curodav.sdk.api.MonthlyLimit
import org.curodav.sdk.api.api

class FinanceMoreTest {
    private val sent = mutableListOf<String>()
    private fun client(answer: String) = CurodavClient(Connection("http://s", "t"), MockEngine { r ->
        sent += "${r.method.value} ${r.url.encodedPath}${if (r.url.encodedQuery.isEmpty()) "" else "?" + r.url.encodedQuery} ${String(r.body.toByteArray())}".trim()
        respond(answer, headers = headersOf(HttpHeaders.ContentType, "application/json"))
    })

    @Test fun `the overview brings limits and closed accounts, and an older server none`() = runTest {
        val book = client("""{"currency":"RON","accounts":[{"uid":"a","closed":true,"balance":5},{"uid":"b"}],"limits":[{"tag":"food","currency":"RON","amount":300}],"scheduled":[]}""").api.financeOverview()
        assertEquals(listOf("a"), book.accounts.filter { it.closed }.map { it.uid }); assertEquals(listOf(MonthlyLimit("food", "RON", 300)), book.limits); assertEquals(5L, book.accounts.first().balance)
        assertTrue(client("""{"currency":"RON","accounts":[]}""").api.financeOverview().limits.isEmpty())
    }

    @Test fun `a transfer keeps what arrives, both ways`() = runTest {
        val c = client("""{"items":[{"uid":"t","type":"transfer","amount":100,"to_account_uid":"b","to_amount":20},{"uid":"e","amount":7,"to_amount":null}],"next":null}""")
        val all = c.api.financeTransactions(since = "2026-01-01").items
        assertEquals(listOf(20L, null), all.map { it.to_amount })
        val t = all.first()
        c.api.financeAdd(MoneyBody(date = t.date, type = t.type, amount = t.amount, account_uid = t.account_uid, uid = t.uid, to_account_uid = t.to_account_uid, to_amount = t.to_amount))
        assertTrue(sent.last(), "\"to_amount\":20" in sent.last())
    }

    @Test fun `a tag with spaces and slashes keeps its place in the address`() = runTest {
        client("""{"tag":"a b/c"}""").api.financeDeleteLimit("a b/c", "RON")
        assertTrue(sent.last(), sent.last().endsWith("/finance/limits/a%20b%2Fc?currency=RON"))
        client("{}").api.financeAddAccount(MoneyAccountBody("u", "Visa", "credit_card", "RON", opening_balance = -500, opening_date = "2026-12-21"))
        assertTrue(sent.last(), "\"opening_balance\":-500" in sent.last())
    }
}
