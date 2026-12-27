package org.curodav.sdk

import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Test

class KeptDefaultsTest {
    @Test fun `missing fields get the old defaults, given ones stay`() {
        val old = Json.parseToJsonElement("""{"sources":[{"uid":"a"},{"uid":"b","importance":"high"}],"ops":[{"money":{"uid":"x"}}],"other":{"uid":"c"}}""")
        val filled = KeptDefaults.fill(old, listOf(KeptDefaults.Rule("sources/*", "importance" to "medium", "keep_limit" to 200), KeptDefaults.Rule("ops/*/money", "type" to "expense")))
        assertEquals("""{"sources":[{"importance":"medium","keep_limit":200,"uid":"a"},{"keep_limit":200,"uid":"b","importance":"high"}],"ops":[{"money":{"type":"expense","uid":"x"}}],"other":{"uid":"c"}}""", filled.toString())
    }
}
