package org.curodav.design

import androidx.activity.ComponentActivity
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.junit4.AndroidComposeTestRule
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.rules.ActivityScenarioRule
import com.github.takahirom.roborazzi.captureRoboImage
import org.curodav.sdk.Connection
import org.curodav.sdk.ConnectionStore
import org.junit.Assert.assertTrue

/**
 * One walk through an app on the JVM (Robolectric): it opens connected to a server that never answers, every tab of the bottom
 * bar is tapped, then Back. Each tab's page is kept as a picture under build/outputs/roborazzi, so a change of look can be seen.
 */
object Smoke {
    /** A server address where nothing listens: the app shows what it keeps, or its calm away page. */
    fun connect() {
        // Robolectric starts no content providers, and the apps' words start from one.
        org.robolectric.Robolectric.setupContentProvider(CurodavWordsStart::class.java, "smoke.words")
        // Nor the start-up one that readies WorkManager: jobs run at once, on the test's thread.
        val context = ApplicationProvider.getApplicationContext<android.content.Context>()
        runCatching { androidx.work.WorkManager.initialize(context, androidx.work.Configuration.Builder().setExecutor(java.util.concurrent.Executors.newSingleThreadExecutor()).build()) }
        ConnectionStore(ApplicationProvider.getApplicationContext()).save(Connection("http://127.0.0.1:9", "cdv_smoke"))
    }

    private val tab = SemanticsMatcher.expectValue(SemanticsProperties.Role, Role.Tab)

    fun <A : ComponentActivity> walk(rule: AndroidComposeTestRule<ActivityScenarioRule<A>, A>, app: String, least: Int = 2) {
        // The clock moves only when told: loading spinners and timers never let the page go idle otherwise.
        rule.mainClock.autoAdvance = false
        fun settle() { repeat(10) { rule.mainClock.advanceTimeBy(100) } }
        settle()
        val count = rule.onAllNodes(tab, useUnmergedTree = true).fetchSemanticsNodes().size
        assertTrue("$app shows at least $least tabs, found $count", count >= least)
        for (i in 0 until count) {
            rule.onAllNodes(tab, useUnmergedTree = true)[i].performClick()
            settle()
            rule.onRoot().captureRoboImage("build/outputs/roborazzi/$app-tab-$i.png")
        }
        rule.activityRule.scenario.onActivity { it.onBackPressedDispatcher.onBackPressed() }
        settle()
    }
}
