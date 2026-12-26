package org.curodav.mini.files

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import org.curodav.design.tr
import org.curodav.mini.R

enum class ViewMode {
    Auto, List, Grid;

    val label get() = tr(when (this) { Auto -> R.string.automatic; List -> R.string.list; Grid -> R.string.grid })
}

enum class SortBy {
    Name, Modified, Size;

    val label get() = tr(when (this) { Name -> R.string.name; Modified -> R.string.last_changed; Size -> R.string.size })
}

data class AppSettings(
    val sortBy: SortBy = SortBy.Name,
    val descending: Boolean = false,
    val view: ViewMode = ViewMode.Auto,
    val showDetails: Boolean = true,
    /** Waiting uploads are sent on Wi-Fi only, unless this is on. */
    val uploadOnMobile: Boolean = false,
)

/** Device preferences, kept in private app storage. */
class SettingsStore(context: Context) {
    private val prefs = context.getSharedPreferences("settings_files", Context.MODE_PRIVATE)
    private val _flow = MutableStateFlow(read())
    val flow: StateFlow<AppSettings> = _flow.asStateFlow()

    private fun read() = AppSettings(
        sortBy = runCatching { SortBy.valueOf(prefs.getString("sort", "")!!) }.getOrDefault(SortBy.Name),
        descending = prefs.getBoolean("descending", false),
        view = runCatching { ViewMode.valueOf(prefs.getString("view", "")!!) }.getOrDefault(ViewMode.Auto),
        showDetails = prefs.getBoolean("details", true),
        uploadOnMobile = prefs.getBoolean("upload_mobile", false),
    )

    fun update(change: (AppSettings) -> AppSettings) {
        val s = change(_flow.value)
        prefs.edit().putString("sort", s.sortBy.name)
            .putBoolean("descending", s.descending).putString("view", s.view.name).putBoolean("details", s.showDetails).putBoolean("upload_mobile", s.uploadOnMobile).apply()
        _flow.value = s
    }
}
