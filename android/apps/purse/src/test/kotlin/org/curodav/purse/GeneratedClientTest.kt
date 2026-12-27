package org.curodav.purse

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.curodav.purse.data.body
import org.curodav.purse.data.readKept
import org.curodav.purse.data.readOps
import org.curodav.sdk.api.MoneyBody
import org.curodav.sdk.api.Transaction as Money
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Test

/** The generated client's bodies send what the hand-written calls sent, and what the older version kept still reads. */
class GeneratedClientTest {
    private val json = Json { ignoreUnknownKeys = true; coerceInputValues = true }
    private fun sent(body: MoneyBody) = json.parseToJsonElement(json.encodeToString(MoneyBody.serializer(), body)).jsonObject

    @Test fun `a changed transaction is sent whole, an emptied note as cleared and no transfer target left out`() {
        val body = sent(body(Money("t", "2026-12-03", "", "bank", null, "expense", 1_250), null))
        assertEquals("\"\"", body["description"].toString())
        assertEquals("[]", body["tags"].toString())
        assertEquals(setOf("date", "type", "amount", "account_uid", "uid", "description", "tags"), body.keys)
        assertFalse("to_account_uid" in body)
    }

    @Test fun `what a transfer between currencies arrives as is sent when given`() {
        val body = sent(body(Money("t", "2026-12-03", account_uid = "bank", to_account_uid = "eur", type = "transfer", amount = 500), 100))
        assertEquals("100", body["to_amount"].toString())
        assertEquals("\"eur\"", body["to_account_uid"].toString())
    }

    @Test fun `what the older version kept reads, with its left-out defaults put back`() {
        val kept = readKept(json, """{"overview":{"currency":"RON","accounts":[{"uid":"bank","name":"Bank","currency":"RON","balance":10000},{"uid":"c","type":"cash"}]},
            "items":[{"uid":"a","date":"2026-12-01","account_uid":"bank","amount":100},{"uid":"i","type":"income","amount":900}],"since":"2025-12-01","read":5,
            "features":["finance.limits"],"limits":[{"tag":"food","currency":"RON","amount":1000}],"closed":["c"],"arrives":{"t":100}}""")
        assertEquals(listOf("bank", "cash"), kept.overview.accounts.map { it.type })
        assertEquals(listOf("expense", "income"), kept.items.map { it.type })
        assertEquals(1000L, kept.limits.single().amount)
        assertEquals(setOf("c"), kept.closed)
        val ops = readOps(json, """[{"id":"1","kind":"Add","money":{"uid":"x","date":"2026-12-02","account_uid":"bank","amount":40}},
            {"id":"2","kind":"Account","money":{"uid":"w"},"account":{"uid":"w","name":"Wallet","type":"cash","currency":"RON","opening_balance":2000}}]""")
        assertEquals("expense", ops[0].money.type)
        assertEquals(2000L, ops[1].account?.opening_balance)
    }
}
