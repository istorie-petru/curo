package org.curodav.design

import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.PressInteraction
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.focus.focusProperties
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp

/**
 * The one search field of every Curodav app: a Material 3 pill with the magnifier, a clear button while there is text, and
 * `trailing` for a filter button where a page has filters. Callers give only the outer padding.
 */
@Composable
fun CurodavSearchBar(
    query: String, onQuery: (String) -> Unit, hint: String, modifier: Modifier = Modifier, focus: FocusRequester? = null,
    onSearch: (() -> Unit)? = null, clear: () -> Unit = { onQuery("") }, canClear: Boolean = query.isNotEmpty(), trailing: @Composable RowScope.() -> Unit = {},
) {
    val keyboard = LocalFocusManager.current
    // The field takes focus only when it is touched (or the caller asks through `focus`): when a sheet or a dialog closes, Compose
    // hands focus back to the first field it finds, and the keyboard used to pop up over the page.
    val touches = remember { MutableInteractionSource() }
    var touched by remember { mutableStateOf(false) }
    LaunchedEffect(touches) { touches.interactions.collect { if (it is PressInteraction.Press) touched = true } }
    Surface(modifier.fillMaxWidth().heightIn(min = 56.dp), shape = CircleShape, color = MaterialTheme.colorScheme.surfaceContainerHigh) {
        Row(Modifier.heightIn(min = 56.dp).padding(end = CurodavSpacing.Xs), verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Filled.Search, null, Modifier.padding(start = CurodavSpacing.Lg, end = CurodavSpacing.Md).size(24.dp), tint = MaterialTheme.colorScheme.onSurfaceVariant)
            BasicTextField(query, onQuery, Modifier.weight(1f).then(if (focus != null) Modifier.focusRequester(focus) else Modifier)
                .focusProperties { canFocus = touched || focus != null }.onFocusChanged { if (!it.isFocused) touched = false }
                .semantics { contentDescription = hint }, interactionSource = touches,
                singleLine = true, textStyle = MaterialTheme.typography.bodyLarge.copy(color = MaterialTheme.colorScheme.onSurface),
                cursorBrush = SolidColor(MaterialTheme.colorScheme.primary), keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                keyboardActions = KeyboardActions(onSearch = { onSearch?.invoke(); keyboard.clearFocus() }),
                decorationBox = { field ->
                    if (query.isEmpty()) Text(hint, color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodyLarge, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    field()
                })
            if (canClear) IconButton(clear) { Icon(Icons.Filled.Close, tr(R.string.cd_clear_the_search)) }
            trailing()
        }
    }
}
