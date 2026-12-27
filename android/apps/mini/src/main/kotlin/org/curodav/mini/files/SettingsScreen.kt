package org.curodav.mini.files

import androidx.compose.runtime.collectAsState

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Scaffold
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import org.curodav.design.CurodavChoiceDialog
import org.curodav.design.CurodavConfirmDialog
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSwitchRow
import org.curodav.design.CurodavTopBar
import org.curodav.design.CurodavValueRow
import org.curodav.design.tr
import org.curodav.design.trn
import org.curodav.mini.R

private enum class Pick { Sort, View }

/** The files rows of the app's settings. */
@Composable
fun FilesSettings(model: FilesViewModel) {
    val state by model.state.collectAsState()
    val settings by model.settings.collectAsState()
    var pick by remember { mutableStateOf<Pick?>(null) }
    var confirm by remember { mutableStateOf(false) }
    androidx.compose.runtime.LaunchedEffect(Unit) { model.refreshSaved() }
    CurodavSectionHeader(tr(R.string.files))
    CurodavValueRow(tr(R.string.sort_by), settings.sortBy.label + if (settings.descending) tr(R.string.descending) else "") { pick = Pick.Sort }
    CurodavSwitchRow(tr(R.string.descending_order), settings.descending, { v -> model.updateSettings { it.copy(descending = v) } })
    CurodavValueRow(tr(R.string.folder_view), settings.view.label + if (settings.view == ViewMode.Auto) tr(R.string.pictures_as_a_grid) else "") { pick = Pick.View }
    CurodavSwitchRow(tr(R.string.show_sizes_and_dates), settings.showDetails, { v -> model.updateSettings { it.copy(showDetails = v) } })
    CurodavSwitchRow(tr(R.string.send_waiting_uploads_on_mobile_data), settings.uploadOnMobile, { v -> model.updateSettings { it.copy(uploadOnMobile = v) } }, tr(R.string.off_they_wait_for_wi_fi))
    CurodavValueRow(tr(R.string.files_saved_on_this_phone), tr(R.string.including_folder_lists, trn(R.plurals.n_files, state.saved.size), sizeText(state.cacheBytes))) { confirm = true }
    when (pick) {
        Pick.View -> CurodavChoiceDialog(tr(R.string.folder_view), ViewMode.entries.map { it to it.label }, settings.view, { v -> model.updateSettings { it.copy(view = v) } }, { pick = null })
        Pick.Sort -> CurodavChoiceDialog(tr(R.string.sort_by), SortBy.entries.map { it to it.label }, settings.sortBy, { v -> model.updateSettings { it.copy(sortBy = v) } }, { pick = null })
        null -> {}
    }
    if (confirm) CurodavConfirmDialog(tr(R.string.remove_saved_copies), tr(R.string.files_you_kept_on_this_device_and_the_saved), tr(R.string.remove),
        onConfirm = { model.clearDeviceCopies(); confirm = false }, onDismiss = { confirm = false }, danger = true)
}
