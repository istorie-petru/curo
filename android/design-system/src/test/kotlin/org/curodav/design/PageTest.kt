package org.curodav.design

import org.curodav.sdk.CALM_UNREACHABLE
import org.junit.Assert.assertEquals
import org.junit.Test

class PageTest {
    init { TestWords.speak() }

    @Test fun `what was read stays on show whatever happens to the server`() {
        assertEquals(CurodavPageState.Ready, CurodavPageData(true, offline = true, problem = "no").state(unreachable = true))
        assertEquals(CALM_OFFLINE, CurodavPageData(true).offlineText)
    }

    @Test fun `before the first read the page says why it is empty`() {
        assertEquals(CurodavPageState.Loading, CurodavPageData(false).state())
        assertEquals(CurodavPageState.Away, CurodavPageData(false, offline = true).state())
        assertEquals(CurodavPageState.Away, CurodavPageData(false).state(unreachable = true))
        assertEquals(CurodavPageState.Problem, CurodavPageData(false, problem = "no").state())
        assertEquals(CALM_UNREACHABLE, CurodavPageData(false).offlineText)
    }
}
