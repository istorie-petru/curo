package org.curodav.mini.tasks

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import org.curodav.design.tr
import org.curodav.mini.R

enum class AgendaView(val days: Int) {
    Schedule(60), ThreeDays(3), Week(7), Month(31), FourWeeks(28);

    val label get() = tr(when (this) { Schedule -> R.string.list; ThreeDays -> R.string.three_days; Week -> R.string.view_week; Month -> R.string.month; FourWeeks -> R.string.four_weeks })
}

data class AppSettings(val sundayFirst: Boolean = false, val defaultView: AgendaView = AgendaView.Schedule)

class SettingsStore(context: Context) {
    private val prefs = context.getSharedPreferences("settings_tasks", Context.MODE_PRIVATE)
    private val state = MutableStateFlow(AppSettings(
        prefs.getBoolean("sunday", false),
        runCatching { AgendaView.valueOf(prefs.getString("view", "Schedule")!!) }.getOrDefault(AgendaView.Schedule)))
    val flow = state.asStateFlow()

    fun update(change: (AppSettings) -> AppSettings) {
        val next = change(state.value)
        state.value = next
        prefs.edit().putBoolean("sunday", next.sundayFirst).putString("view", next.defaultView.name).apply()
    }
}
