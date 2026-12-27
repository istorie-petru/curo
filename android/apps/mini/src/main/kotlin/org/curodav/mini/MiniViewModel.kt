package org.curodav.mini

import android.app.Application
import android.content.Context
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import java.io.IOException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import org.curodav.design.ThemeMode
import org.curodav.design.tr
import org.curodav.sdk.ApiException
import org.curodav.sdk.Connection
import org.curodav.sdk.ConnectionStore
import org.curodav.sdk.CurodavClient
import org.curodav.sdk.habits
import org.curodav.sdk.notebookIndex
import org.curodav.sdk.pluginsOn

/**
 * The Curo plugins and parts that are on (`habits`, `contacts`, `notebook`, `academic`...), read from the server; null until read, or
 * when the server does not say, which shows everything. Mini hides what the web hides; the data stays and still syncs.
 */
object MiniPlugins {
    val on = MutableStateFlow<Set<String>?>(null)
    fun shows(part: String): Boolean = on.value?.contains(part) ?: true
}

/** The bottom bar. */
enum class Place {
    Today, Tasks, Notes, Files, More;

    /** The name shown; the enum's own is what the phone keeps. Files is Explorer (Curo 6): Notes live inside it, not on the bar. */
    val label get() = tr(when (this) { Today -> R.string.today; Tasks -> R.string.tasks; Notes -> R.string.notebook; Files -> R.string.explorer; More -> R.string.more })

    /** The bar's place this one sits under: Notes are a place of Explorer. */
    val onBar get() = if (this == Notes) Files else this
}

/** Screens above More. */
enum class MorePage { Contacts, Trash, Changes, Settings, Statistics, About }

data class Appearance(val theme: ThemeMode = ThemeMode.System, val dynamicColor: Boolean = false)

class AppearanceStore(context: Context) {
    private val prefs = context.getSharedPreferences("settings", Context.MODE_PRIVATE)
    private val state = MutableStateFlow(Appearance(
        runCatching { ThemeMode.valueOf(prefs.getString("theme", "System")!!) }.getOrDefault(ThemeMode.System), prefs.getBoolean("dynamic", false)))
    val flow = state.asStateFlow()

    fun update(change: (Appearance) -> Appearance) {
        val next = change(state.value)
        state.value = next
        prefs.edit().putString("theme", next.theme.name).putBoolean("dynamic", next.dynamicColor).apply()
    }
}

/** Something another app shared, waiting for the choice of where it goes. */
data class Incoming(val text: String = "", val files: List<Uri> = emptyList(), val pictures: Boolean = false)

data class MiniState(
    val connection: Connection? = null,
    val place: Place = Place.Today,
    val page: MorePage? = null,
    /** Where a page opened from the account card returns to. */
    val from: Place = Place.Today,
    val connecting: Boolean = false,
    val message: String? = null,
    val incoming: Incoming? = null,
)

/** The one connection of the app and where the user is. Each part keeps its own screens and data. */
class MiniViewModel(app: Application) : AndroidViewModel(app) {
    private val connections = ConnectionStore(app)
    val appearance = AppearanceStore(app)
    private val _state = MutableStateFlow(MiniState(connection = connections.load()))
    val state = _state.asStateFlow()

    init { readPlugins() }

    /** Asks the server which plugins are on; its kept answer stands in while it is away. */
    fun readPlugins() {
        val connection = _state.value.connection ?: return
        viewModelScope.launch {
            val client = CurodavClient(connection)
            try { client.pluginsOn()?.let { MiniPlugins.on.value = it } } finally { client.close() }
        }
    }

    /** The server is asked for each part before the connection is kept, so a token that is not for Mini says so at once. */
    fun connect(connection: Connection, ready: (Connection) -> Unit) {
        if (_state.value.connecting) return
        val client = CurodavClient(connection)
        viewModelScope.launch {
            _state.update { it.copy(connecting = true, message = null) }
            try {
                client.habits()
                // A part switched off on the server answers 404 and stays empty here.
                for (ask in listOf<suspend () -> Unit>({ client.notebookIndex() }, { client.listFiles("") }))
                    try { ask() } catch (e: ApiException) { if (e.status != 404) throw e }
                connections.save(connection)
                ready(connection)
                _state.update { it.copy(connection = connection, connecting = false, place = Place.Today) }
                readPlugins()
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                _state.update { it.copy(connecting = false, message = explain(e)) }
            } finally {
                client.close()
            }
        }
    }

    fun disconnected() { connections.clear(); _state.value = MiniState() }
    fun go(place: Place) = _state.update { it.copy(place = place, page = null) }
    fun open(page: MorePage?) = _state.update { it.copy(page = page) }
    /** A page of the account card (Contacts, Trash, Settings…): it opens over the current tab and back returns there. */
    fun page(page: MorePage) = _state.update { it.copy(from = if (it.place == Place.More) it.from else it.place, place = Place.More, page = page) }
    fun closePage() = _state.update { it.copy(place = it.from, page = null) }
    fun say(message: String) = _state.update { it.copy(message = message) }
    fun clearMessage() = _state.update { it.copy(message = null) }
    fun receive(incoming: Incoming?) = _state.update { it.copy(incoming = incoming) }

    private fun explain(e: Exception): String = when {
        e is ApiException && e.status == 401 -> tr(R.string.the_server_did_not_accept_the_token)
        e is ApiException && e.status == 403 -> tr(R.string.this_token_is_not_for_curodav_mini_make_a)
        e is ApiException && e.status == 404 -> tr(R.string.nothing_of_curodav_was_found_at_this)
        e is IOException -> org.curodav.design.CALM_AWAY
        else -> org.curodav.design.calmWords(e)
    }
}
