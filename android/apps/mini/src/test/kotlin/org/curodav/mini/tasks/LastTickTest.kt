package org.curodav.mini.tasks

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class LastTickTest {
    @Test fun `undo is offered for ten seconds after a tick and not after the clock was set back`() {
        val tick = LastTick(false, "a", "Done: Buy milk", "active", 1_000)
        assertTrue(tick.shown(1_000))
        assertTrue(tick.shown(10_999))
        assertFalse(tick.shown(11_000))
        assertFalse(tick.shown(500))
    }
}
