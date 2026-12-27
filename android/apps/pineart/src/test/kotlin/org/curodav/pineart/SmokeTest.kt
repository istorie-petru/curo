package org.curodav.pineart

import androidx.compose.ui.test.junit4.createAndroidComposeRule
import org.curodav.design.Smoke
import org.junit.Rule
import org.junit.Test
import org.junit.rules.RuleChain
import org.junit.rules.TestRule
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** Opens the app, taps every tab, goes back: on the JVM, no phone or emulator. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35])
class SmokeTest {
    private val compose = createAndroidComposeRule<MainActivity>()
    @get:Rule val rules: TestRule = RuleChain.outerRule { base, _ -> object : org.junit.runners.model.Statement() { override fun evaluate() { Smoke.connect(); base.evaluate() } } }.around(compose)

    @Test fun everyTabOpensAndBackWorks() = Smoke.walk(compose, "pineart")
}
