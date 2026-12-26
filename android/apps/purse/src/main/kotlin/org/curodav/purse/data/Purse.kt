/** The one place the app's money lives on the phone: the kept copy, the waiting changes, and sending them. */
package org.curodav.purse.data

import android.content.Context
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.io.File
import java.time.LocalDate
import java.util.UUID
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import org.curodav.design.tr
import org.curodav.purse.R
import org.curodav.purse.refreshWidgets
import org.curodav.sdk.ApiException
import org.curodav.sdk.ConnectionStore
import org.curodav.sdk.CurodavClient
import org.curodav.sdk.KeptDefaults
import org.curodav.sdk.api.MoneyBody
import org.curodav.sdk.api.MoneyLimitBody
import org.curodav.sdk.api.api
import org.curodav.sdk.api.Transaction as Money
import org.curodav.sdk.api.MonthlyLimit as MoneyLimit
import org.curodav.sdk.api.MoneyAccountBody as NewMoneyAccount
import org.curodav.sdk.serverFeatures

data class PurseState(val kept: Kept = Kept(), val ops: List<Op> = emptyList(), val syncing: Boolean = false, val offline: Boolean = false,
                      /** Why the server refused the last read, in words. */ val problem: String? = null) {
    val items get() = Ledger.items(kept.items, ops)
    val accounts get() = Ledger.accounts(kept, ops)
    /** The accounts by name, cheap enough for every row of a list; the balances are those last read. */
    val named by lazy { Ledger.named(kept, ops) }
    val arrives by lazy { Ledger.arrivals(kept.arrives, ops) }
    val limits get() = Ledger.limits(kept.limits, ops)
    fun can(feature: String) = feature in kept.features
    val waiting get() = ops.count { it.problem.isEmpty() && !it.held }
    val page get() = org.curodav.design.CurodavPageData(kept.read > 0, syncing, offline, problem)
    val refused get() = ops.filter { it.problem.isNotEmpty() }
    /** The newest tags and accounts used, for the add screen. */
    val lastAccount get() = items.firstOrNull { it.type == "expense" }?.account_uid
}

/** The older version's types left out an expense's type and a bank account's; those are put back before its copies are read. */
private val OLDER = listOf(KeptDefaults.Rule("items/*", "type" to "expense"), KeptDefaults.Rule("overview/accounts/*", "type" to "bank"),
    KeptDefaults.Rule("*/money", "type" to "expense"))

internal fun readKept(json: Json, text: String): Kept = json.decodeFromJsonElement(Kept.serializer(), KeptDefaults.fill(json.parseToJsonElement(text), OLDER))
internal fun readOps(json: Json, text: String): List<Op> = json.decodeFromJsonElement(ListSerializer(Op.serializer()), KeptDefaults.fill(json.parseToJsonElement(text), OLDER))

/** A transaction as sent: every field, so a change replaces the whole of it, as the server's change expects. */
internal fun body(m: Money, arrives: Long?) = MoneyBody(date = m.date, type = m.type, amount = m.amount, account_uid = m.account_uid, uid = m.uid,
    to_account_uid = m.to_account_uid, to_amount = arrives, description = m.description, tags = m.tags)

class Purse private constructor(private val context: Context) {
    private val json = Json { ignoreUnknownKeys = true }
    private val cache = File(context.filesDir, "ledger.json")
    private val queue = File(context.filesDir, "pending.json")
    private val network = Mutex()
    private val _state = MutableStateFlow(PurseState(
        runCatching { readKept(json, cache.readText()) }.getOrDefault(Kept()),
        runCatching { readOps(json, queue.readText()) }.getOrDefault(emptyList())
            // The Undo of a deletion went with the closed app.
            .let { Waiting.release(it) }))
    val state = _state.asStateFlow()

    /** Written before anything else happens, so a change survives the app being closed. */
    @Synchronized
    private fun ops(change: (List<Op>) -> List<Op>) {
        val next = change(_state.value.ops)
        val part = File(queue.path + ".part")
        part.writeText(json.encodeToString(ListSerializer(Op.serializer()), next))
        part.renameTo(queue)
        _state.update { it.copy(ops = next) }
    }

    private fun queue(kind: Op.Kind, money: Money, arrives: Long? = null) {
        ops { now ->
            // A refused change is replaced by what the user does next with the same entry.
            val refused = now.any { it.money.uid == money.uid && it.problem.isNotEmpty() }
            val onServer = _state.value.kept.items.any { it.uid == money.uid }
            val rest = if (refused) now.filterNot { it.money.uid == money.uid } else now
            rest + Op(UUID.randomUUID().toString(), if (refused && !onServer && kind == Op.Kind.Change) Op.Kind.Add else kind, money, arrives = arrives)
        }
        refreshWidgets(context)
        sendLater()
    }

    /** `arrives`: what a transfer between two currencies puts into the other account. */
    fun add(money: Money, arrives: Long? = null) = queue(Op.Kind.Add, money, arrives)
    fun change(money: Money, arrives: Long? = null) = queue(Op.Kind.Change, money, arrives)

    private fun put(op: Op) {
        // A refused one, and a waiting limit of the same tag, give way to what was asked last.
        ops { now -> now.filterNot { it.money.uid == op.money.uid && it.id !in sent } + op }
        refreshWidgets(context)
        sendLater()
    }

    fun limit(limit: MoneyLimit) = put(Op.of(UUID.randomUUID().toString(), limit, gone = false))
    fun noLimit(limit: MoneyLimit) = put(Op.of(UUID.randomUUID().toString(), limit, gone = true))

    /** Makes the account and tries to send it: what the server says against it, or null. Without the server it waits like any change. */
    suspend fun open(account: NewMoneyAccount): String? {
        val op = Op.of(UUID.randomUUID().toString(), account)
        put(op)
        try { sync() } catch (e: Exception) { if (e is CancellationException) throw e }
        val problem = _state.value.ops.firstOrNull { it.id == op.id }?.problem.orEmpty()
        if (problem.isEmpty()) return null
        // Said where it is written, so it does not wait on Home as a refused change too.
        forget(op)
        return problem.substringAfter(": ")
    }

    /** Hides the entry at once; the server hears of it after [release]. The answer takes it back. */
    fun delete(money: Money): Deletion {
        val op = Op(UUID.randomUUID().toString(), Op.Kind.Delete, money, arrives = _state.value.arrives[money.uid])
        val dropped = _state.value.ops.filter { it.money.uid == money.uid && it.problem.isNotEmpty() }
        ops { Waiting.delete(it, op) }
        refreshWidgets(context)
        return Deletion(op, dropped)
    }

    class Deletion internal constructor(internal val op: Op, internal val dropped: List<Op>)

    fun undo(deletion: Deletion) {
        var late = false
        ops { now -> Waiting.undo(now, deletion.op.id, deletion.dropped) ?: now.also { late = true } }
        // Already let go: the same entry is written down again.
        if (late) add(deletion.op.money, deletion.op.arrives) else refreshWidgets(context)
    }

    /** Lets a deletion, or every one, go to the server: its Undo has passed. */
    fun release(deletion: Deletion? = null) {
        if (_state.value.ops.none { it.held && (deletion == null || it.id == deletion.op.id) }) return
        ops { Waiting.release(it, deletion?.op?.id) }
        sendLater()
    }

    /** Puts a discarded change back, as it was, refusal and all. */
    fun restore(op: Op) { ops { now -> if (now.any { it.id == op.id }) now else now + op }; refreshWidgets(context) }

    fun forget(op: Op) { ops { now -> now.filterNot { it.id == op.id } }; refreshWidgets(context) }

    /** Sends even when the app is closed, as soon as there is a network. */
    private fun sendLater() {
        val work = OneTimeWorkRequestBuilder<SendWorker>().setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()).build()
        WorkManager.getInstance(context).enqueueUniqueWork("send", ExistingWorkPolicy.APPEND_OR_REPLACE, work)
    }

    /** Sends what waits, then reads the server. Returns false when the server could not be reached. */
    suspend fun sync(): Boolean = network.withLock {
        val connection = ConnectionStore(context).load() ?: return true
        val client = CurodavClient(connection)
        _state.update { it.copy(syncing = true) }
        try {
            val features = features(client)
            send(client, features)
            val since = LocalDate.now().minusMonths(12).withDayOfMonth(1).toString()
            val overview = client.api.financeOverview()
            val entries = transactions(client, since)
            val kept = Kept(overview, entries, since, System.currentTimeMillis(), features, overview.limits, overview.accounts.filter { it.closed }.map { it.uid }.toSet(),
                entries.mapNotNull { e -> e.to_amount?.let { e.uid to it } }.toMap())
            withContext(Dispatchers.IO) { cache.writeText(json.encodeToString(Kept.serializer(), kept)) }
            _state.update { it.copy(kept = kept, offline = false, problem = null) }
            // What arrived is now part of the kept copy.
            ops { now -> now.filterNot { it.id in sent }.also { sent.clear() } }
            refreshWidgets(context)
            true
        } catch (e: Exception) {
            if (e is CancellationException) throw e
            _state.update { it.copy(offline = e is java.io.IOException, problem = if (e is java.io.IOException) null else explain(e)) }
            if (e is java.io.IOException) false else throw e
        } finally {
            _state.update { it.copy(syncing = false) }
            client.close()
        }
    }

    /** Every transaction dated [since] or later, newest first, page after page. */
    private suspend fun transactions(client: CurodavClient, since: String): List<Money> {
        val all = mutableListOf<Money>()
        var offset = 0L
        repeat(200) {
            val page = client.api.financeTransactions(since = since, offset = offset)
            all += page.items
            offset = page.next ?: return all
        }
        return all
    }

    /** Changes the server has taken, kept in the queue until the copy that holds them has been read. */
    private val sent = mutableSetOf<String>()

    /** A server older than the list of features simply has none of them. */
    private suspend fun features(client: CurodavClient): Set<String> =
        try { client.serverFeatures() } catch (e: ApiException) { if (e.status >= 500 || e.status == 401) throw e else emptySet() }

    private suspend fun send(client: CurodavClient, features: Set<String>) {
        val arrivals = "finance.to_amount" in features
        while (true) {
            val op = Waiting.next(_state.value.ops, sent) ?: return
            try {
                when (op.kind) {
                    Op.Kind.Add -> client.api.financeAdd(body(op.money, op.arrives.takeIf { arrivals }))
                    Op.Kind.Change -> client.api.financeChange(op.money.uid, body(op.money, op.arrives.takeIf { arrivals }))
                    Op.Kind.Delete -> client.api.financeDelete(op.money.uid)
                    Op.Kind.Account -> op.account?.let { client.api.financeAddAccount(it) }
                    Op.Kind.Limit -> op.limit?.let { client.api.financeSetLimit(MoneyLimitBody(tag = it.tag, amount = it.amount, currency = it.currency)) }
                    Op.Kind.NoLimit -> op.limit?.let { client.api.financeDeleteLimit(it.tag, it.currency) }
                }
                sent += op.id
            } catch (e: ApiException) {
                // The server's own troubles and a lost token are tried again later; a refused entry is shown to the user.
                if (e.status >= 500 || e.status == 401 || e.status == 403 || e.status == 429) throw e
                ops { now -> now.map { if (it.id == op.id) it.copy(problem = reason(e)) else it } }
            }
        }
    }

    fun clear() {
        WorkManager.getInstance(context).cancelAllWork()
        cache.delete(); queue.delete(); sent.clear()
        _state.value = PurseState()
        refreshWidgets(context)
    }

    companion object {
        fun reason(e: ApiException): String = Regex("\"message\"\\s*:\\s*\"([^\"]+)\"").find(e.message.orEmpty())?.groupValues?.get(1) ?: tr(R.string.the_server_refused_it)

        fun explain(e: Exception): String = when {
            e is ApiException && e.status == 401 -> tr(R.string.the_server_did_not_accept_the_token)
            e is ApiException && e.status == 403 -> tr(R.string.this_token_is_not_for_purse_make_a_new_code)
            e is ApiException && e.status == 404 -> tr(R.string.finance_is_off_on_the_server_or_the_server)
            e is ApiException -> reason(e)
            else -> org.curodav.design.calmWords(e)
        }

        @Volatile private var one: Purse? = null
        fun get(context: Context): Purse = one ?: synchronized(this) { one ?: Purse(context.applicationContext).also { one = it } }
    }
}

class SendWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result = try {
        if (Purse.get(applicationContext).sync()) Result.success() else Result.retry()
    } catch (e: Exception) {
        if (e is CancellationException) throw e
        Result.failure()
    }
}
