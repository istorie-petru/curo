package org.curodav.sdk

import org.junit.Assert.assertEquals
import org.junit.Test

class DeltasTest {
    private data class Row(val key: String, val v: Int)

    @Test fun `changes land in place, new ones come first and removed ones go`() {
        val kept = listOf(Row("a", 1), Row("b", 1), Row("c", 1))
        val merged = Deltas.merge(kept, listOf(Row("b", 2), Row("d", 1)), listOf("c"), Row::key)
        assertEquals(listOf(Row("d", 1), Row("a", 1), Row("b", 2)), merged)
    }

    @Test fun `an entry both changed and removed is gone`() {
        assertEquals(listOf(Row("a", 1)), Deltas.merge(listOf(Row("a", 1)), listOf(Row("x", 1)), listOf("x"), Row::key))
    }

    @Test fun `no changes keep the list as it was`() {
        val kept = listOf(Row("a", 1), Row("b", 1))
        assertEquals(kept, Deltas.merge(kept, emptyList(), emptyList<String>(), Row::key))
    }
}
