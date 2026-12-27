package org.curodav.mini.tasks

import org.curodav.sdk.api.api
import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import java.io.File
import java.io.IOException
import java.time.LocalDate
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.curodav.design.tr
import org.curodav.design.trn
import org.curodav.mini.R
import org.curodav.mini.tasks.data.Cache
import org.curodav.mini.tasks.data.Data
import org.curodav.mini.tasks.data.Dates
import org.curodav.mini.tasks.data.Op
import org.curodav.mini.tasks.data.Queue
import org.curodav.sdk.ApiException
import org.curodav.sdk.Connection
import org.curodav.sdk.ConnectionStore
import org.curodav.sdk.CurodavClient
import org.curodav.sdk.EventItem
import org.curodav.sdk.Habit
import org.curodav.sdk.TaskItem
import org.curodav.sdk.changeEvent
import org.curodav.sdk.changeHabit
import org.curodav.sdk.changeTask
import org.curodav.sdk.createEvent
import org.curodav.sdk.createHabit
import org.curodav.sdk.createTask
import org.curodav.sdk.deleteEvent
import org.curodav.sdk.deleteTask
import org.curodav.sdk.changeEventIn
import org.curodav.sdk.deleteEventIn
import org.curodav.sdk.serverFeatures
import org.curodav.sdk.deleteTaskSeen
import org.curodav.sdk.deleteEventSeen
import org.curodav.sdk.events
import org.curodav.sdk.habit
import org.curodav.sdk.habits
import org.curodav.sdk.pauseHabit
import org.curodav.sdk.resumeHabit
import org.curodav.sdk.setHabitDay
import org.curodav.sdk.spaces
import org.curodav.sdk.tasks

enum class Tab { Agenda, Tasks, Habits }

sealed interface Screen {
    /** A task being edited; an empty uid is a new one, started from `draft`. */
    data class Task(val uid: String, val draft: TaskItem? = null) : Screen
    data class Event(val uid: String, val draft: EventItem? = null) : Screen
    data class HabitDetail(val uid: String) : Screen
}

/** A message at the bottom, with Undo when it can be taken back. */
data class Notice(val text: String, val id: Long, val undo: (() -> Unit)? = null)

data class UiState(
    val connection: Connection? = null,
    val tab: Tab = Tab.Agenda,
    val screens: List<Screen> = emptyList(),
    /** What the server last said, and what waits to be sent to it. */
    val server: Data = Data(),
    val pending: List<Op> = emptyList(),
    /** Deleted here, waiting for Undo to pass. */
    val hidden: Set<String> = emptySet(),
    val syncing: Boolean = false,
    val saving: Boolean = false,
    val offline: Boolean = false,
    /** What the server refused at the last read. */
    val problem: String? = null,
    val notice: Notice? = null,
    /** The habit open in detail, with every day. */
    val fullHabit: Habit? = null,
    /** The quick-add sheet and what it starts with. */
    val adding: String? = null,
    /** The server takes repeats, reminders and a scope for repeating events (ITEM_REPEATS), so the forms offer them. */
    val repeats: Boolean = false,
) {
    /** The offline copy with the waiting changes shown over it. */
    val data: Data by lazy { Queue.overlay(server, pending) }
    val page get() = org.curodav.design.CurodavPageData(server.read > 0, syncing, offline, problem)
    val habit: Habit? by lazy { fullHabit?.let { Queue.habit(it, pending) } }
    val tasks get() = data.tasks.filter { it.uid !in hidden }
    val events get() = data.events.filter { it.uid !in hidden }
    val waitingEvents: Set<String> by lazy { Queue.waitingEvents(pending) }
}

private const val UNDO = 8000L

class TasksViewModel(app: Application) : AndroidViewModel(app) {
    private val connections = ConnectionStore(app)
    private val cache = Cache(File(app.filesDir, "cache.json"))
    val settings = SettingsStore(app)
    private var client: CurodavClient? = null
    private val _state = MutableStateFlow(UiState(connection = connections.load()))
    private val box = Pending.box(app)
    val state = _state.asStateFlow()
    private val deletions = mutableMapOf<String, Job>()
    private val writing = Mutex()
    private var notices = 0L
    /** Counts writes, so an older full read never undoes a newer change. */
    private var changes = 0

    /** Whether the offline copy was read into the state; it is read away from the screen's thread as the app opens. */
    @Volatile private var loaded = false

    /** Reads the offline copy now unless done, so that nothing is written over it before it was read. */
    private fun ensureLoaded() {
        if (loaded) return
        synchronized(this) {
            if (loaded) return
            val kept = cache.load()
            _state.update { if (it.server.read == 0L && it.server.tasks.isEmpty() && it.server.events.isEmpty()) it.copy(server = kept) else it }
            loaded = true
        }
    }

    init {
        viewModelScope.launch(Dispatchers.IO) { ensureLoaded() }
        _state.value.connection?.let { client = CurodavClient(it); PhoneReminders.start(app) }
        // A change sent in the background or from a widget shows here too.
        viewModelScope.launch {
            var refused = 0
            box.ops.collect { ops ->
                _state.update { it.copy(pending = ops, server = if (ops.size < it.pending.size) cache.load() else it.server) }
                val now = ops.count { it.problem.isNotEmpty() }
                if (now > refused) say(tr(R.string.a_change_was_not_sent_see_more_changes))
                refused = now
            }
        }
        refresh()
    }

    override fun onCleared() { client?.close() }

    /** The shell has checked the connection and kept it. */
    fun connected(connection: Connection) {
        client?.close(); client = CurodavClient(connection)
        PhoneReminders.start(getApplication())
        _state.value = UiState(connection = connection)
        cache.clear(); box.clear()
        refresh()
    }

    fun disconnect() {
        deletions.values.forEach { it.cancel() }; deletions.clear()
        client?.close(); client = null; cache.clear(); box.clear()
        _state.value = UiState()
        PhoneReminders.stop(getApplication())
        Widgets.refresh(getApplication())
    }

    /** Waiting changes: keep the phone's version after all, or let it go. */
    fun useMine(id: String) { box.force(id); refresh() }
    fun discard(id: String) { box.discard(id) }

    /** Reads everything; events for two months back and a year ahead, or further when a later date is looked at. */
    fun refresh(include: LocalDate? = null) {
        val c = client ?: return
        if (_state.value.syncing) return
        val today = LocalDate.now()
        var from = today.minusDays(62)
        var to = today.plusDays(400)
        Dates.date(_state.value.server.from)?.let { if (it < from) from = it }
        Dates.date(_state.value.server.to)?.let { if (it > to) to = it }
        if (include != null) { if (include < from) from = include.minusDays(62); if (include > to) to = include.plusDays(62) }
        viewModelScope.launch {
            _state.update { it.copy(syncing = true) }
            try {
                withContext(Dispatchers.IO) { Pending.send(getApplication(), c) }
                keep { cache.load() }
                val before = changes
                val read = withContext(Dispatchers.IO) { Data(c.tasks(), c.events(from.toString(), to.toString()), c.habits(), from.toString(), to.toString(), System.currentTimeMillis(), c.spaces(), blocks(c), academic(c),
                    runCatching { c.api.listTags().items.filter { it.color.isNotEmpty() }.associate { it.name to it.color } }.getOrDefault(emptyMap())) }
                if (before == changes) keep { read }
                _state.update { it.copy(syncing = false, offline = false, problem = null) }
                if (!_state.value.repeats) runCatching { org.curodav.sdk.ITEM_REPEATS in c.serverFeatures() }.onSuccess { on ->
                    _state.update { it.copy(repeats = on) }
                    PhoneReminders.setItemReminders(getApplication(), on)
                }
                remind(c)
                (_state.value.screens.lastOrNull() as? Screen.HabitDetail)?.let { loadHabit(it.uid) }
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                _state.update { it.copy(syncing = false, offline = e is IOException, problem = if (e is IOException) null else explain(e)) }
                // Before the first read the page itself says it.
                if (e !is IOException && _state.value.page.has) say(explain(e))
            }
        }
    }

    /** After every read the reminders are planned again, and the server hears that this phone makes them. */
    private fun remind(c: CurodavClient) {
        val app = getApplication<Application>()
        viewModelScope.launch(Dispatchers.IO) {
            runCatching { PhoneReminders.checkIn(app, c) }
            PhoneReminders.reschedule(app, Queue.overlay(_state.value.server, box.ops.value))
            Widgets.refresh(app)
        }
    }

    fun look(day: LocalDate) { if (!_state.value.data.covers(day)) refresh(day) }

    private fun keep(change: (Data) -> Data) {
        ensureLoaded()
        _state.update { it.copy(server = change(it.server)) }
        val data = _state.value.server
        viewModelScope.launch(Dispatchers.IO) { writing.withLock { cache.save(data) } }
    }

    // ---- Navigation and messages ----

    fun tab(tab: Tab) = _state.update { it.copy(tab = tab, screens = emptyList()) }
    fun show(screen: Screen) = _state.update { it.copy(screens = it.screens + screen) }
    fun back() = _state.update { it.copy(screens = it.screens.dropLast(1)) }
    fun add(text: String = "") = _state.update { it.copy(adding = text) }
    fun stopAdding() = _state.update { it.copy(adding = null) }

    fun say(text: String, undo: (() -> Unit)? = null) {
        val notice = Notice(text, ++notices, undo)
        _state.update { it.copy(notice = notice) }
        viewModelScope.launch { delay(if (undo != null) UNDO else 4000); _state.update { if (it.notice?.id == notice.id) it.copy(notice = null) else it } }
    }

    fun dismiss() = _state.update { it.copy(notice = null) }

    /** One write to the server; says why when it does not go through, and changes nothing then. */
    private fun write(failed: () -> Unit = {}, run: suspend (CurodavClient) -> Unit) {
        val c = client ?: return
        viewModelScope.launch {
            _state.update { it.copy(saving = true) }
            try {
                changes++
                run(c)
                changes++
                _state.update { it.copy(offline = false) }
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                _state.update { it.copy(offline = e is IOException) }
                failed()
                say(if (e is IOException) tr(R.string.you_are_offline_nothing_was_changed) else explain(e))
            } finally {
                _state.update { it.copy(saving = false) }
            }
        }
    }

    private fun put(task: TaskItem) = keep { d -> d.copy(tasks = if (d.tasks.any { it.uid == task.uid }) d.tasks.map { if (it.uid == task.uid) task else it } else d.tasks + task) }
    private fun put(event: EventItem) = keep { d -> d.copy(events = if (d.events.any { it.uid == event.uid }) d.events.map { if (it.uid == event.uid) event else it } else d.events + event) }

    // ---- Tasks and events ----

    /**
     * Writes a task or a habit day. Without a connection, or behind a change still waiting, it is queued on the phone
     * and shown at once.
     */
    private fun writeOrKeep(uid: String, direct: suspend (CurodavClient) -> Unit, queue: () -> Unit, done: (kept: Boolean) -> Unit) {
        val c = client ?: return
        viewModelScope.launch {
            _state.update { it.copy(saving = true) }
            try {
                if (uid.startsWith(Op.LOCAL) || box.waiting(uid) || _state.value.offline) {
                    queue(); done(true)
                    runCatching { withContext(Dispatchers.IO) { Pending.send(getApplication(), c) } }
                        .onSuccess { keep { cache.load() }; _state.update { it.copy(offline = false) } }
                        .onFailure { if (it is CancellationException) throw it }
                } else try {
                    changes++
                    direct(c)
                    changes++
                    done(false)
                } catch (e: IOException) {
                    _state.update { it.copy(offline = true) }
                    queue(); done(true)
                }
                PhoneReminders.reschedule(getApplication(), Queue.overlay(_state.value.server, box.ops.value))
                Widgets.refresh(getApplication())
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                say(explain(e))
            } finally {
                _state.update { it.copy(saving = false) }
            }
        }
    }

    private fun shown(uid: String) = _state.value.data.tasks.firstOrNull { it.uid == box.resolve(uid) }

    private fun status(task: TaskItem, status: String, undoable: Boolean) {
        val fields = JsonObject(mapOf("status" to kotlinx.serialization.json.JsonPrimitive(status)))
        val now = shown(task.uid) ?: task
        writeOrKeep(now.uid, { c -> put(c.changeTask(now.uid, fields)) }, { Pending.change(getApplication(), now, fields) }) {
            if (undoable) say(if (status == "done") tr(R.string.done_2, task.title) else tr(R.string.not_done_2, task.title)) { dismiss(); status(now, task.status, false) }
        }
    }

    fun tick(task: TaskItem) = status(task, if (task.finished) "active" else "done", true)
    fun tomorrow(task: TaskItem) {
        val before = JsonObject(buildMap {
            put("due_at", kotlinx.serialization.json.JsonPrimitive(task.due_at.orEmpty()))
            task.start_at?.let { put("start_at", kotlinx.serialization.json.JsonPrimitive(it)) }
        })
        saveTask(task.uid, toTomorrow(task)) { say(tr(R.string.moved_to_tomorrow, task.title)) { dismiss(); saveTask(task.uid, before) {} } }
    }

    fun complete(tasks: List<TaskItem>) = tasks.filter { !it.finished }.forEach { status(it, "done", false) }.also { say(tr(R.string.marked_done)) }

    fun saveTask(uid: String, fields: JsonObject, done: () -> Unit) {
        val task = if (uid.isEmpty()) null else shown(uid) ?: TaskItem(box.resolve(uid))
        writeOrKeep(task?.uid.orEmpty(), { c -> put(if (task == null) c.createTask(fields) else c.changeTask(task.uid, fields)) },
            { if (task == null) Pending.create(getApplication(), fields) else Pending.change(getApplication(), task, fields) }) { kept ->
            done()
            if (kept) say(tr(R.string.kept_on_this_phone_sent_when_the_server_is))
        }
    }

    private fun shownEvent(uid: String) = _state.value.data.events.firstOrNull { it.uid == box.resolve(uid) } ?: EventItem(box.resolve(uid))

    /** An event made or changed without a connection waits on the phone and is sent later; one also changed on the web waits for a choice. */
    fun saveEvent(uid: String, fields: JsonObject, done: () -> Unit) {
        val event = if (uid.isEmpty()) null else shownEvent(uid)
        writeOrKeep(event?.uid.orEmpty(), { c -> put(if (event == null) c.createEvent(fields) else c.changeEvent(event.uid, fields)) },
            { if (event == null) Pending.createEvent(getApplication(), fields) else Pending.changeEvent(getApplication(), event, fields) }) { kept ->
            done()
            if (kept) say(tr(R.string.kept_on_this_phone_sent_when_the_server_is))
        }
    }

    /**
     * A change to more than one date of a repeating event ([Scope.Following] or [Scope.All]). Many rows change on the server, so
     * it needs the connection and the agenda is read again after; one date alone goes through [saveEvent] like any change.
     */
    fun saveEventIn(uid: String, fields: JsonObject, scope: org.curodav.sdk.Scope, done: () -> Unit) {
        if (scope == org.curodav.sdk.Scope.This) return saveEvent(uid, fields, done)
        if (_state.value.offline || box.waiting(uid)) return say(tr(R.string.changing_more_dates_needs_the_server))
        val seen = _state.value.data.events.firstOrNull { it.uid == uid }?.updated_at
        write { c -> c.changeEventIn(uid, fields, scope, seen.takeIf { c.refusesOlder() }); done(); refresh() }
    }

    /** Deletes this date and the later ones, or the whole series; one date alone goes through [delete] with its Undo. */
    fun deleteEventIn(uid: String, scope: org.curodav.sdk.Scope) {
        if (scope == org.curodav.sdk.Scope.This) return delete(events = listOf(uid))
        if (_state.value.offline || box.waiting(uid)) return say(tr(R.string.changing_more_dates_needs_the_server))
        val seen = _state.value.data.events.firstOrNull { it.uid == uid }?.updated_at
        write { c -> c.deleteEventIn(uid, scope, seen.takeIf { c.refusesOlder() }); say(tr(R.string.deleted)); refresh() }
    }

    /** Hides the items at once and deletes them on the server only after Undo has passed. */
    fun delete(tasks: List<String> = emptyList(), events: List<String> = emptyList()) {
        if (tasks.isEmpty() && events.isEmpty()) return
        // A task that only the phone knows is simply forgotten.
        val (local, known) = tasks.partition { box.resolve(it).startsWith(Op.LOCAL) }
        local.forEach { box.drop(box.resolve(it)) }
        val (localEvents, knownEvents) = events.partition { box.resolve(it).startsWith(Op.LOCAL) }
        localEvents.forEach { box.drop(box.resolve(it)) }
        val gone = known.map { box.resolve(it) }
        val events = knownEvents.map { box.resolve(it) }
        val all = gone + events
        if (all.isEmpty()) return say(tr(R.string.deleted))
        _state.update { it.copy(hidden = it.hidden + all) }
        val job = viewModelScope.launch {
            delay(UNDO)
            write(failed = { _state.update { it.copy(hidden = it.hidden - all.toSet()) } }) { c ->
                // Each deletion names the copy it was made from, so one changed on the web meanwhile stays (409).
                val refuses = runCatching { c.refusesOlder() }.getOrDefault(false)
                val data = _state.value.data
                val kept = mutableSetOf<String>()
                suspend fun guarded(uid: String, delete: suspend () -> Unit) = try { delete() } catch (e: ApiException) { if (e.status == 409) kept += uid else throw e }
                gone.forEach { uid ->
                    val seen = data.tasks.firstOrNull { it.uid == uid }?.updated_at?.takeIf { refuses }
                    guarded(uid) { if (seen == null) c.deleteTask(uid) else c.deleteTaskSeen(uid, seen) }
                    if (uid !in kept) box.drop(uid)
                }
                // Without a connection the deletion waits on the phone like any other change.
                events.forEach { uid ->
                    val seen = data.events.firstOrNull { it.uid == uid }?.updated_at?.takeIf { refuses }
                    try { guarded(uid) { if (seen == null) c.deleteEvent(uid) else c.deleteEventSeen(uid, seen) }; if (uid !in kept) box.drop(uid) } catch (e: IOException) {
                        Pending.deleteEvent(getApplication(), data.events.firstOrNull { it.uid == uid } ?: EventItem(uid)); _state.update { it.copy(offline = true) }
                    }
                }
                keep { d -> d.copy(tasks = d.tasks.filter { it.uid !in gone || it.uid in kept }, events = d.events.filter { it.uid !in events || it.uid in kept }) }
                _state.update { it.copy(hidden = it.hidden - all.toSet()) }
                if (kept.isNotEmpty()) { say(tr(R.string.changed_on_the_web_so_not_deleted)); refresh() }
            }
        }
        deletions[all.first()] = job
        say(if (all.size == 1) tr(R.string.deleted) else trn(R.plurals.n_deleted, all.size)) {
            job.cancel(); deletions.remove(all.first())
            _state.update { it.copy(hidden = it.hidden - all.toSet(), notice = null) }
        }
    }

    // ---- Habits ----

    private fun put(habit: Habit) {
        keep { it.withHabit(habit) }
        _state.update { if (it.fullHabit?.uid == habit.uid) it.copy(fullHabit = habit) else it }
    }

    fun loadHabit(opened: String) {
        val uid = box.resolve(opened)
        _state.update { if (it.fullHabit?.uid != uid) it.copy(fullHabit = null) else it }
        val c = client ?: return
        // A habit still waiting to be sent has no page on the server yet.
        if (uid.startsWith(Op.LOCAL)) return
        viewModelScope.launch {
            try {
                val habit = c.habit(uid)
                _state.update { it.copy(fullHabit = habit) }
                put(habit)
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                _state.update { it.copy(offline = e is IOException) }
                if (e !is IOException) say(explain(e))
            }
        }
    }

    fun setDay(uid: String, date: String, value: Double?, note: String? = null, done: () -> Unit = {}) {
        val habit = _state.value.data.habits.firstOrNull { it.uid == uid }
        writeOrKeep(uid, { c -> put(c.setHabitDay(uid, date, value, note)) }, { Pending.day(getApplication(), habit, uid, date, value, note) }) { done() }
    }

    /** The habit's name on the server, once a habit made on the phone has been sent. */
    fun resolve(uid: String) = box.resolve(uid)

    private fun kept(kept: Boolean) { if (kept) say(tr(R.string.kept_on_this_phone_sent_when_the_server_is)) }

    fun createHabit(fields: JsonObject, done: () -> Unit) =
        writeOrKeep("", { c -> put(c.createHabit(fields)) }, { Pending.createHabit(getApplication(), fields) }) { done(); kept(it) }

    fun changeHabit(habit: Habit, vararg fields: Pair<String, JsonElement>) = JsonObject(fields.toMap()).let { sent ->
        writeOrKeep(habit.uid, { c -> c.changeHabit(habit.uid, sent)?.let(::put) }, { Pending.habit(getApplication(), Op.HABIT_CHANGE, habit, sent) }, ::kept)
    }

    /** Stops tracking it; Undo brings it back with all its days. */
    fun archiveHabit(habit: Habit) {
        // A habit that only the phone knows is simply forgotten.
        if (box.resolve(habit.uid).startsWith(Op.LOCAL)) { box.drop(habit.uid); return say(tr(R.string.removed, habit.title)) }
        val fields = JsonObject(mapOf("archived" to JsonPrimitive(true)))
        writeOrKeep(habit.uid, { c -> c.changeHabit(habit.uid, fields); keep { d -> d.copy(habits = d.habits.filter { it.uid != habit.uid }) } },
            { Pending.habit(getApplication(), Op.HABIT_CHANGE, habit, fields) }) {
            say(tr(R.string.archived_2, habit.title)) { dismiss(); changeHabit(habit, "archived" to JsonPrimitive(false)) }
        }
    }

    /** Paused from today to `end`, both included. */
    fun pauseHabit(habit: Habit, end: LocalDate) {
        if (end < LocalDate.now()) return say(tr(R.string.pick_today_or_a_later_day))
        val fields = JsonObject(mapOf("start" to JsonPrimitive(LocalDate.now().toString()), "end" to JsonPrimitive(end.toString())))
        writeOrKeep(habit.uid, { c -> put(c.pauseHabit(habit.uid, fields)) }, { Pending.habit(getApplication(), Op.HABIT_PAUSE, habit, fields) }, ::kept)
    }

    fun resumeHabit(habit: Habit) =
        writeOrKeep(habit.uid, { c -> put(c.resumeHabit(habit.uid)) }, { Pending.habit(getApplication(), Op.HABIT_RESUME, habit) }, ::kept)

    /** The one-tap check of today: done and not done, or one more for an amount. */
    fun check(habit: Habit) {
        val value = when { habit.is_avoid -> if (habit.today_value > 0) 0.0 else 1.0; habit.done_today -> 0.0; habit.is_quantity -> habit.target; else -> 1.0 }
        setDay(habit.uid, habit.today, value) {
            say(if (value == 0.0) tr(R.string.cleared, habit.title) else tr(R.string.logged, habit.title)) { dismiss(); setDay(habit.uid, habit.today, habit.today_value) }
        }
    }

    private fun explain(e: Exception): String = when {
        e is ApiException && e.status == 401 -> tr(R.string.the_server_did_not_accept_the_token)
        e is ApiException && e.status == 403 -> tr(R.string.the_token_may_not_do_this_pair_the_phone)
        e is ApiException && e.status == 404 -> tr(R.string.not_found_on_the_server_it_may_be_older)
        e is ApiException -> Regex("\"message\"\\s*:\\s*\"([^\"]+)\"").find(e.message.orEmpty())?.groupValues?.get(1) ?: tr(R.string.the_server_refused_the_change)
        e is IOException -> org.curodav.design.CALM_AWAY
        else -> org.curodav.design.calmWords(e)
    }
}
