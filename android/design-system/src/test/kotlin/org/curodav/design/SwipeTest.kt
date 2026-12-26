package org.curodav.design

import androidx.compose.ui.geometry.Offset
import org.junit.Assert.assertEquals
import org.junit.Test

class SwipeTest {
    @Test fun aQuickFlickCountsHoweverShort() = assertEquals(-1, CurodavSwipe.commits(-20f, -1500f, far = 200f, fast = 1000f))
    @Test fun aSlowSwipeCountsOnceItWentFar() = assertEquals(1, CurodavSwipe.commits(250f, 100f, far = 200f, fast = 1000f))
    @Test fun aShortSlowSwipeSpringsBack() = assertEquals(0, CurodavSwipe.commits(80f, 300f, far = 200f, fast = 1000f))
    @Test fun aFlickBackCancelsTheWayItCame() = assertEquals(0, CurodavSwipe.commits(150f, -1500f, far = 200f, fast = 1000f))
    @Test fun aSlantedSwipeDownStaysDown() = assertEquals(SwipeAxis.UpDown, CurodavSwipe.axis(Offset(40f, 45f)))
    @Test fun aClearlySidewaysSwipeIsSideways() = assertEquals(SwipeAxis.Side, CurodavSwipe.axis(Offset(60f, 20f)))
}
