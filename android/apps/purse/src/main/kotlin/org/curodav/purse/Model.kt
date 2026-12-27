package org.curodav.purse

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import org.curodav.design.tr
import org.curodav.purse.data.Amounts
import org.curodav.purse.data.Purse
import org.curodav.sdk.Connection
import org.curodav.sdk.ConnectionStore
import org.curodav.sdk.CurodavClient
import org.curodav.sdk.api.api
import org.curodav.sdk.api.Transaction as Money

enum class Tab {
    Transactions, Accounts, Insights;

    val label get() = tr(when (this) { Transactions -> R.string.tab_transactions; Accounts -> R.string.tab_accounts; Insights -> R.string.tab_insights })
}

/** What a screen's composition and kept state live under: each opening of an entry is its own. */
internal fun screenKey(screens: List<Screen>): String = "${screens.size}:" + when (val screen = screens.last()) {
    is Screen.Entry -> "entry:${screen.editing?.uid.orEmpty()}:${screen.opened}"
    is Screen.Account -> "account:${screen.uid}"
    else -> screen.toString()
}

sealed interface Screen {
    /** A new transaction, or `editing` one; `account` is the one a new one starts from. [opened] tells one opening from the next, so a form never shows another one's fields. */
    data class Entry(val editing: Money? = null, val kind: String = "expense", val opened: Long = System.nanoTime(), val account: String? = null) : Screen
    /** One account: its balance and its transactions, each with the balance after it. */
    data class Account(val uid: String) : Screen
    data object Settings : Screen
    data object Review : Screen
    data object Statistics : Screen
    data object About : Screen
}

data class Shell(val connection: Connection? = null, val tab: Tab = Tab.Transactions, val screens: List<Screen> = emptyList(),
                 val connecting: Boolean = false, val message: String? = null, val undo: Undoable? = null, val locked: Boolean = false)

/** What the message at the bottom can take back, and what happens once it is gone. */
class Undoable(val undo: () -> Unit, val passed: () -> Unit)

class PurseViewModel(app: Application) : AndroidViewModel(app) {
    private val connections = ConnectionStore(app)
    val settings = Settings.get(app)
    val purse = Purse.get(app)
    private val _shell = MutableStateFlow(Shell(connection = connections.load(), locked = settings.flow.value.lock && org.curodav.design.hasScreenLock(app)))
    val shell = _shell.asStateFlow()
    val state = purse.state
    private var leftAt = 0L

    init { if (_shell.value.connection != null) DailyWorker.start(app) }

    /** The server is asked before the connection is kept, so a wrong token says so at once. */
    fun connect(connection: Connection) {
        if (_shell.value.connecting) return
        val client = CurodavClient(connection)
        viewModelScope.launch {
            _shell.update { it.copy(connecting = true, message = null) }
            try {
                client.api.financeOverview()
                connections.save(connection)
                _shell.update { it.copy(connection = connection, connecting = false) }
                DailyWorker.start(getApplication())
                refresh()
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                _shell.update { it.copy(connecting = false, message = Purse.explain(e)) }
            } finally { client.close() }
        }
    }

    /** Also picks up a connection another Curodav app passed on while this one was closed. */
    fun came() {
        val kept = connections.load()
        if (kept != _shell.value.connection) _shell.update { it.copy(connection = kept) }
        if (leftAt > 0 && settings.flow.value.lock && org.curodav.design.hasScreenLock(getApplication()) && android.os.SystemClock.elapsedRealtime() - leftAt > 30_000) _shell.update { it.copy(locked = true) }
        leftAt = 0
        if (kept != null) refresh()
    }

    fun left() { leftAt = android.os.SystemClock.elapsedRealtime(); purse.release() }
    fun unlocked() = _shell.update { it.copy(locked = false) }

    fun refresh() {
        viewModelScope.launch {
            try { purse.sync() } catch (e: Exception) {
                if (e is CancellationException) throw e
                // With nothing on show yet the page itself says why.
                if (state.value.page.has) say(Purse.explain(e))
            }
        }
    }

    fun disconnect() { connections.clear(); purse.clear(); _shell.value = Shell() }
    fun tab(tab: Tab) = _shell.update { it.copy(tab = tab, screens = emptyList()) }
    fun show(screen: Screen) = _shell.update { it.copy(screens = it.screens + screen) }
    /** The add widget and shortcut open one add screen, however often they are tapped. */
    fun adding(kind: String? = null) = _shell.update {
        // An entry being written stays as it is.
        if (it.screens.lastOrNull() is Screen.Entry) it else it.copy(screens = it.screens + Screen.Entry(kind = kind?.takeIf { k -> k in setOf("expense", "income", "transfer") } ?: "expense"))
    }
    fun back() = _shell.update { if (it.screens.isNotEmpty()) it.copy(screens = it.screens.dropLast(1)) else it.copy(tab = Tab.Transactions) }
    fun say(message: String, undo: Undoable? = null) = _shell.update { it.copy(message = message, undo = undo) }
    fun clearMessage() = _shell.update { it.copy(message = null, undo = null) }

    /** A change the server refused, let go at once, with Undo for a while instead of a question first. */
    fun discard(op: org.curodav.purse.data.Op) {
        purse.forget(op)
        say(tr(R.string.discarded), Undoable({ purse.restore(op) }) {})
    }

    /** "Set balance", as on the web: the difference to what the account holds now goes in as a balance correction dated today. */
    fun setBalance(account: org.curodav.sdk.api.Account, target: Long) {
        val difference = target - account.balance
        if (difference == 0L) { say(tr(R.string.balance_already_right)); return }
        purse.add(Money(java.util.UUID.randomUUID().toString(), java.time.LocalDate.now().toString(), "Balance correction", account.uid, null, "adjustment", difference))
        say(tr(R.string.balance_set, Amounts.text(target), account.currency))
        refresh()
    }

    /** Gone at once, with Undo for a while instead of a question first. */
    fun delete(money: Money) {
        val deletion = purse.delete(money)
        back()
        say(tr(R.string.deleted, money.description.ifBlank { Amounts.text(money.amount) }), Undoable({ purse.undo(deletion) }) { purse.release(deletion); refresh() })
    }
}
