package org.curodav.mini

import androidx.activity.ComponentActivity
import androidx.compose.foundation.layout.Column
import androidx.compose.material3.Button
import androidx.compose.material3.Text
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.focus.FocusDirection
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.test.assertIsFocused
import androidx.compose.ui.test.assertIsNotFocused
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import org.curodav.design.CurodavSearchBar
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** The shared search field takes focus only when touched: focus handed back after a sheet closes must not open the keyboard. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35])
class SearchFocusTest {
    @get:Rule val compose = createAndroidComposeRule<ComponentActivity>()

    @Test fun focusPassedAroundSkipsTheFieldButATapTakesIt() {
        compose.setContent {
            var query by remember { mutableStateOf("") }
            val focus = LocalFocusManager.current
            Column {
                CurodavSearchBar(query, { query = it }, "Find")
                Button({ focus.moveFocus(FocusDirection.Enter); focus.moveFocus(FocusDirection.Next) }) { Text("Pass focus") }
            }
        }
        compose.onNodeWithText("Pass focus").performClick()
        compose.onNodeWithContentDescription("Find").assertIsNotFocused()
        compose.onNodeWithContentDescription("Find").performClick()
        compose.onNodeWithContentDescription("Find").assertIsFocused()
    }
}
