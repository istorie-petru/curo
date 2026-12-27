package org.curodav.pineart

import org.curodav.design.Smoke
import org.curodav.design.WidgetShots
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** Every widget of the app drawn at each size, connected to a server that never answers: on the JVM, no phone. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35])
class WidgetShotsTest {
    @Before fun connect() = Smoke.connect()

    @Test fun picture() = WidgetShots.shoot(PictureWidget(), "pineart-picture")
    @Test fun mosaic() = WidgetShots.shoot(MosaicWidget(), "pineart-mosaic")
}
