package org.curodav.feeds

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import java.io.IOException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import org.curodav.design.tr
import org.curodav.feeds.data.FeedsStore
import org.curodav.sdk.ApiException
import org.curodav.sdk.Connection
import org.curodav.sdk.ConnectionStore
import org.curodav.sdk.CurodavClient
import org.curodav.sdk.api.FeedBody
import org.curodav.sdk.api.NewFeedBody
import org.curodav.sdk.api.api
import org.curodav.feeds.data.Links

enum class Tab { Articles, Feeds, Links }
enum class Show { Unread, Starred, All }

sealed interface Screen {
    /** An article open in the reader. */
    data class Reader(val uid: String) : Screen
    data object Settings : Screen
    data object About : Screen
}

data class Shell(val connection: Connection? = null, val tab: Tab = Tab.Articles, val screens: List<Screen> = emptyList(), val show: Show = Show.Unread,
                 /** Only the articles of this source, or of this keyword group when `group` is set. */
                 val source: String = "", val group: String = "", val query: String = "", val connecting: Boolean = false, val message: String? = null,
                 /** A source or link change is on its way to the server. */
                 val working: Boolean = false,
                 /** Why the server refused the last source or link change, shown in its sheet (a snackbar would sit under the sheet). */
                 val refused: String? = null)

class FeedsViewModel(app: Application) : AndroidViewModel(app) {
    private val connections = ConnectionStore(app)
    val settings = Settings.get(app)
    val store = FeedsStore.get(app)
    private val _shell = MutableStateFlow(Shell(connection = connections.load()))
    val shell = _shell.asStateFlow()
    val state = store.state

    init { if (_shell.value.connection != null) DigestWorker.start(app) }

    /** The server is asked before the connection is kept, so a wrong token says so at once. */
    fun connect(connection: Connection) {
        if (_shell.value.connecting) return
        val client = CurodavClient(connection)
        viewModelScope.launch {
            _shell.update { it.copy(connecting = true, message = null) }
            try {
                client.api.listFeeds()
                connections.save(connection)
                _shell.update { it.copy(connection = connection, connecting = false) }
                DigestWorker.start(getApplication())
                refresh()
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                _shell.update { it.copy(connecting = false, message = explain(e)) }
            } finally { client.close() }
        }
    }

    /** Also picks up a connection another Curodav app passed on while this one was closed. */
    fun came() {
        val kept = connections.load()
        if (kept != _shell.value.connection) _shell.update { it.copy(connection = kept) }
        if (kept != null) { DigestWorker.start(getApplication()); refresh() }
    }

    fun refresh() {
        val c = connections.load() ?: return
        viewModelScope.launch {
            val client = CurodavClient(c)
            try { store.sync(client) } catch (e: Exception) {
                if (e is CancellationException) throw e
                // Before the first read the page itself says it.
                if (state.value.page.has) say(explain(e))
            } finally { client.close() }
        }
    }

    /** The article opens and is seen: it stops calling for attention, yet stays unread until marked read (Curocast's one rule). */
    fun open(uid: String) {
        if (state.value.items.firstOrNull { it.uid == uid }?.let { org.curodav.feeds.data.Marks.quiet(it) } != true) store.mark(uid, seen = true)
        _shell.update { it.copy(screens = it.screens + Screen.Reader(uid)) }
        pushMarks()
    }

    fun mark(uid: String, read: Boolean? = null, starred: Boolean? = null) { store.mark(uid, read, starred); pushMarks() }

    private fun pushMarks() {
        val c = connections.load() ?: return
        viewModelScope.launch {
            val client = CurodavClient(c)
            try { store.sync(client) } catch (_: Exception) {} finally { client.close() }
        }
    }

    fun markAllRead() {
        val c = connections.load() ?: return
        val s = _shell.value
        viewModelScope.launch {
            val client = CurodavClient(c)
            try {
                store.sync(client)
                if (s.group.isEmpty()) store.markAllRead(client, s.source)
                else state.value.kept.sources.filter { it.keyword == s.group }.forEach { store.markAllRead(client, it.uid) }
                say(tr(R.string.marked_read))
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                say(if (e is IOException) tr(R.string.marking_everything_read_needs_the_server) else explain(e))
            } finally { client.close() }
        }
    }

    /** A page shared from the browser. */
    fun share(text: String) {
        val url = Regex("https?://\\S+").find(text)?.value ?: return say(tr(R.string.that_is_not_a_web_address))
        store.share(url)
        say(tr(R.string.saving_the_link))
        refresh()
    }

    /** Follows a feed, or the feed a page points to. */
    fun addSource(address: String, keyword: String, importance: String, done: () -> Unit) =
        change(tr(R.string.following), done) { it.api.addFeed(NewFeedBody(url = address.trim(), keyword = keyword.trim(), importance = importance)) }

    fun changeSource(uid: String, title: String, keyword: String, importance: String, done: () -> Unit) =
        change(tr(R.string.saved), done) { it.api.changeFeed(uid, FeedBody(title = title.trim(), keyword = keyword.trim(), importance = importance)) }

    fun deleteSource(uid: String, done: () -> Unit) = change(tr(R.string.no_longer_followed), done) {
        it.api.deleteFeed(uid)
        if (_shell.value.source == uid) _shell.update { s -> s.copy(source = "") }
    }

    /** A new link; without the server only its address waits on the phone, like a shared page. */
    fun addLink(address: String, title: String, keywords: List<String>, note: String, done: () -> Unit) =
        change(tr(R.string.saved), done, offline = { store.share(address.trim()); done(); say(tr(R.string.saved_on_this_phone_sent_when_the_server)) }) {
            it.api.createLink(Links.body(address.trim(), title.trim(), keywords, note.trim(), new = true))
        }

    fun changeLink(uid: String, address: String, title: String, keywords: List<String>, note: String, done: () -> Unit) =
        change(tr(R.string.saved), done) { it.api.changeLink(uid, Links.body(address.trim(), title.trim(), keywords, note.trim())) }

    fun deleteLink(uid: String, done: () -> Unit) = change(tr(R.string.deleted), done) { it.api.deleteLink(uid) }

    /** One change to sources or links: it needs the server, and the lists are read again after it. */
    private fun change(said: String, done: () -> Unit, offline: (() -> Unit)? = null, run: suspend (CurodavClient) -> Unit) {
        val c = connections.load() ?: return
        if (_shell.value.working) return
        _shell.update { it.copy(working = true, refused = null) }
        viewModelScope.launch {
            val client = CurodavClient(c)
            try {
                run(client)
                done()
                say(said)
                store.sync(client)
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                if (e is IOException && offline != null) offline()
                else _shell.update { it.copy(refused = if (e is IOException) tr(R.string.changing_feeds_and_links_needs_the_server) else explain(e)) }
            } finally { client.close(); _shell.update { it.copy(working = false) } }
        }
    }

    fun disconnect() { DigestWorker.stop(getApplication()); connections.clear(); store.clear(); _shell.value = Shell() }
    fun tab(tab: Tab) = _shell.update { it.copy(tab = tab, screens = emptyList()) }
    fun show(show: Show) = _shell.update { it.copy(show = show) }
    fun search(query: String) = _shell.update { it.copy(query = query) }
    /** Opens the articles of one source, or of one keyword group. */
    fun filter(source: String = "", group: String = "") = _shell.update { it.copy(tab = Tab.Articles, screens = emptyList(), source = source, group = group, show = Show.All) }
    fun push(screen: Screen) = _shell.update { it.copy(screens = it.screens + screen) }
    fun back() = _shell.update { if (it.screens.isNotEmpty()) it.copy(screens = it.screens.dropLast(1)) else if (it.source.isNotEmpty() || it.group.isNotEmpty()) it.copy(source = "", group = "") else it.copy(tab = Tab.Articles) }
    fun say(message: String) = _shell.update { it.copy(message = message) }
    fun clearMessage() = _shell.update { it.copy(message = null) }
    fun clearRefused() = _shell.update { it.copy(refused = null) }
}

/** A failure in words for a person. */
internal fun explain(e: Exception): String = when {
    e is ApiException && e.status == 401 -> tr(R.string.the_server_did_not_accept_the_token)
    e is ApiException && e.status == 403 -> tr(R.string.this_token_is_not_for_feeds_make_a_new_code)
    e is ApiException && e.status in setOf(409, 422) -> serverSays(e.message.orEmpty()) ?: tr(R.string.the_server_refused_that)
    e is ApiException && e.status == 404 -> tr(R.string.the_server_is_older_than_the_app)
    e is IOException -> org.curodav.design.CALM_AWAY
    else -> org.curodav.design.calmWords(e)
}

/** The sentence in a refusal's `{"detail": {"message": …}}`. */
internal fun serverSays(body: String): String? = Regex("\"message\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"").find(body)?.groupValues?.get(1)?.replace("\\\"", "\"")
