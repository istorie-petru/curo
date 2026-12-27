/**
 * Home screen widgets: one picture that changes every half hour, and a mosaic of the newest ones. Both read the kept
 * collection, and neither ever shows a sensitive picture, whatever mode the app is in.
 */
package org.curodav.pineart

import android.appwidget.AppWidgetManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.ui.unit.dp
import androidx.glance.ColorFilter
import androidx.glance.GlanceId
import androidx.glance.GlanceModifier
import androidx.glance.GlanceTheme
import androidx.glance.Image
import androidx.glance.ImageProvider
import androidx.glance.action.Action
import androidx.glance.action.ActionParameters
import androidx.glance.action.clickable
import androidx.glance.appwidget.GlanceAppWidget
import androidx.glance.appwidget.GlanceAppWidgetManager
import androidx.glance.appwidget.GlanceAppWidgetReceiver
import androidx.glance.appwidget.SizeMode
import androidx.glance.appwidget.action.ActionCallback
import androidx.glance.appwidget.action.actionRunCallback
import androidx.glance.appwidget.action.actionStartActivity
import androidx.glance.appwidget.cornerRadius
import androidx.glance.appwidget.provideContent
import androidx.glance.appwidget.updateAll
import androidx.glance.background
import androidx.glance.currentState
import androidx.glance.layout.Alignment
import androidx.glance.layout.Box
import androidx.glance.layout.Column
import androidx.glance.layout.fillMaxHeight
import androidx.glance.layout.ContentScale
import androidx.glance.layout.Row
import androidx.glance.layout.fillMaxSize
import androidx.glance.layout.fillMaxWidth
import androidx.glance.layout.padding
import androidx.glance.layout.size
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.glance.appwidget.state.getAppWidgetState
import androidx.glance.appwidget.state.updateAppWidgetState
import androidx.glance.state.PreferencesGlanceStateDefinition
import coil3.request.ImageRequest
import coil3.request.SuccessResult
import coil3.request.allowHardware
import coil3.toBitmap
import java.io.File
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.json.Json
import org.curodav.design.CurodavWidgetTheme
import org.curodav.design.KeptPictures
import org.curodav.design.widgetCorners
import org.curodav.design.WidgetEmpty
import org.curodav.design.WidgetStep
import org.curodav.design.WidgetSizes
import org.curodav.design.tr
import org.curodav.design.widgetStep
import org.curodav.pineart.art.PINNED_SIZE
import org.curodav.pineart.data.Logic
import org.curodav.sdk.api.ArtCollection
import org.curodav.sdk.ConnectionStore
import org.curodav.sdk.CurodavClient
import org.curodav.sdk.api.api
import org.curodav.sdk.api.ArtItem as Picture
import org.curodav.sdk.pictureUrl

/** A tap on a picture opens it in the app. */
const val PICTURE_LINK = "curodav-pineart://picture/"

private val json = Json { ignoreUnknownKeys = true }
private const val STALE = 6 * 60 * 60_000L

/** The kept collection; one older than six hours is asked for again, so new pictures show without opening the app. */
suspend fun widgetArt(context: Context): ArtCollection? {
    val connection = ConnectionStore(context).load() ?: return null
    val cache = File(context.filesDir, "art.json")
    if (System.currentTimeMillis() - cache.lastModified() > STALE) {
        val client = CurodavClient(connection)
        try {
            withTimeoutOrNull(8_000) { client.api.artCollection(sensitive = false) }?.let { cache.writeText(json.encodeToString(ArtCollection.serializer(), Logic.keepable(it))) }
        } catch (e: Exception) {
            if (e is CancellationException) throw e
        } finally { client.close() }
    }
    return runCatching { org.curodav.pineart.data.Logic.read(json, cache.readText()) }.getOrDefault(ArtCollection())
}

/** The pictures a widget may show: everything, or one board's, never a sensitive one. */
fun widgetPictures(art: ArtCollection, board: String): List<Picture> {
    val chosen = art.boards.firstOrNull { it.uid == board }
    val byUid = art.items.associateBy { it.uid }
    val among = if (chosen == null) art.items else chosen.items.mapNotNull { byUid[it] }
    return Logic.visible(among, art.keywords, false)
}

/** The longest a widget waits for the server before it shows what the phone has. */
private const val PATIENCE = 6_000L

/** The pictures of one redraw: the copy on the phone first, the server only for what is missing, and not again once it kept silent. */
private class WidgetLoader(private val context: Context, private val client: CurodavClient) {
    private val loader = covers(context, client).loader
    private val store = KeptPictures(context, "covers")
    private var silent = false

    /** Kept for good at the grid's size, which is every picture once the copies are made. */
    fun onPhone(p: Picture) = store.isKept(client.pictureUrl(p, PINNED_SIZE))

    suspend fun kept(p: Picture, side: Int): Bitmap? =
        withContext(Dispatchers.IO) { store.find(client.pictureUrl(p, side), strict = false) }?.let { decode(it, side) }

    suspend fun server(p: Picture, side: Int): Bitmap? {
        if (silent) return null
        return withTimeoutOrNull(PATIENCE) { decode(client.pictureUrl(p, side), side) }.also { if (it == null) silent = true }
    }

    // Widgets cross into the launcher's process, which cannot take hardware bitmaps.
    private suspend fun decode(data: Any, side: Int): Bitmap? = try {
        (loader.execute(ImageRequest.Builder(context).data(data).size(side, side).allowHardware(false).build()) as? SuccessResult)?.image?.toBitmap()
    } catch (e: Exception) { if (e is CancellationException) throw e; null }
}

private suspend fun <T> loading(context: Context, run: suspend (WidgetLoader) -> T): T? {
    val client = CurodavClient(ConnectionStore(context).load() ?: return null)
    return try { run(WidgetLoader(context, client)) } finally { client.close() }
}

/** From [at] on, round the whole order, the first picture the phone has. */
fun <T> nextOnPhone(order: List<T>, at: Int, onPhone: (T) -> Boolean): T? = order.indices.asSequence().map { order[(at + it) % order.size] }.firstOrNull(onPhone)

/**
 * The picture widget draws every size at once. They share one load and one bitmap, so the picture is fetched once and
 * travels to the launcher once. A picture the phone has shows at once; one it lacks is asked for, and when the server
 * keeps silent the next one on the phone takes its place.
 */
private val single = Mutex()
private var last: Pair<String, Pair<Picture, Bitmap?>>? = null

private suspend fun single(context: Context, order: List<Picture>, at: Int): Pair<Picture, Bitmap?>? = single.withLock {
    val wanted = order.getOrNull(at) ?: return@withLock null
    val key = wanted.uid + wanted.version
    last?.takeIf { it.first == key }?.second ?: loading(context) { pictures ->
        val own = pictures.kept(wanted, SIDE) ?: pictures.server(wanted, SIDE)
        if (own != null) return@loading (wanted to own).also { last = key to it }
        val other = withContext(Dispatchers.IO) { nextOnPhone(order, at, pictures::onPhone) }
        // Not remembered: the wanted picture is asked for again at the next redraw.
        (other ?: wanted) to other?.let { pictures.kept(it, SIDE) }
    }
}

private const val SIDE = 600

private fun turnOf(turn: Int, count: Int) = if (count == 0) 0 else Math.floorMod(System.currentTimeMillis() / 1_800_000 + turn, count.toLong()).toInt()

private fun open(context: Context, uid: String): Action = actionStartActivity(
    Intent(context, MainActivity::class.java).setAction(Intent.ACTION_VIEW).setData(Uri.parse(PICTURE_LINK + uid)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))

private fun app(context: Context): Action = actionStartActivity(Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))

/** The board each picture widget shows; empty for the whole collection. */
object WidgetChoice {
    private fun prefs(context: Context) = context.getSharedPreferences("widgets", Context.MODE_PRIVATE)
    fun board(context: Context, widget: Int): String = prefs(context).getString("board:$widget", "").orEmpty()
    fun set(context: Context, widget: Int, board: String) = prefs(context).edit().putString("board:$widget", board).apply()
    fun forget(context: Context, widget: Int) = prefs(context).edit().remove("board:$widget").apply()
}

/** How many times "another one" was tapped; kept in the widget's own state so a tap redraws it. */
private val Turn = intPreferencesKey("turn")

class PictureWidget : GlanceAppWidget() {
    override val sizeMode = SizeMode.Responsive(WidgetSizes.all)
    override val stateDefinition = PreferencesGlanceStateDefinition

    override suspend fun provideGlance(context: Context, id: GlanceId) {
        val widget = GlanceAppWidgetManager(context).getAppWidgetId(id)
        val art = widgetArt(context)
        val pictures = art?.let { widgetPictures(it, WidgetChoice.board(context, widget)) }.orEmpty()
        // A fixed shuffle, so each half hour and each tap moves one step on.
        val order = pictures.shuffled(kotlin.random.Random(widget + 1L))
        // Ready before the first drawing, so the widget goes from one picture to the next and is never blank in between.
        val first = single(context, order, turnOf(getAppWidgetState(context, stateDefinition, id)[Turn] ?: 0, order.size))
        provideContent {
            val turn = currentState<Preferences>()[Turn] ?: 0
            val at = turnOf(turn, order.size)
            var shown by androidx.compose.runtime.remember { androidx.compose.runtime.mutableStateOf(first) }
            androidx.compose.runtime.LaunchedEffect(at, order.size) { shown = single(context, order, at) }
            CurodavWidgetTheme(org.curodav.design.CurodavApp.Pineart) { Content(context, art != null, order.size, shown) }
        }
    }

    @Composable
    private fun Content(context: Context, connected: Boolean, count: Int, shown: Pair<Picture, Bitmap?>?) {
        val base = GlanceModifier.fillMaxSize().background(GlanceTheme.colors.surfaceVariant).widgetCorners()
        Box(base.clickable(shown?.let { open(context, it.first.uid) } ?: app(context)), contentAlignment = Alignment.BottomEnd) {
            when {
                !connected -> WidgetEmpty(tr(R.string.open_curodav_pineart_to_connect))
                count == 0 -> WidgetEmpty(tr(R.string.no_pictures_to_show))
                shown?.second != null -> Image(ImageProvider(shown.second!!), shown.first.title.ifBlank { tr(R.string.picture) }, GlanceModifier.fillMaxSize().widgetCorners(), contentScale = ContentScale.Crop)
                shown != null -> WidgetEmpty(shown.first.title.ifBlank { tr(R.string.this_picture_needs_the_server_once) })
            }
            if (count > 1 && widgetStep() != WidgetStep.Tiny) Box(GlanceModifier.padding(8.dp).clickable(actionRunCallback<NextPicture>())) {
                Box(GlanceModifier.size(36.dp).background(GlanceTheme.colors.surface).cornerRadius(18.dp), contentAlignment = Alignment.Center) {
                    Image(ImageProvider(R.drawable.ic_widget_next), tr(R.string.another_picture), GlanceModifier.size(20.dp), colorFilter = ColorFilter.tint(GlanceTheme.colors.onSurface))
                }
            }
        }
    }
}

class NextPicture : ActionCallback {
    override suspend fun onAction(context: Context, glanceId: GlanceId, parameters: ActionParameters) {
        updateAppWidgetState(context, glanceId) { it[Turn] = (it[Turn] ?: 0) + 1 }
        PictureWidget().update(context, glanceId)
    }
}

/** The newest pictures, as many as the size holds. */
class MosaicWidget : GlanceAppWidget() {
    override val sizeMode = SizeMode.Responsive(WidgetSizes.all)

    override suspend fun provideGlance(context: Context, id: GlanceId) {
        val art = widgetArt(context)
        val newest = art?.let { widgetPictures(it, "") }.orEmpty().sortedByDescending { it.added_at }
        // The newest nine there is something to show for: one the phone lacks while the server is away gives its place to the next.
        val tiles = loading(context) { pictures ->
            buildList { for (p in newest.take(60)) { if (size == 9) break; (pictures.kept(p, 300) ?: pictures.server(p, 300))?.let { add(p to it) } } }
        }.orEmpty()
        provideContent { CurodavWidgetTheme(org.curodav.design.CurodavApp.Pineart) { Content(context, art != null, newest.isNotEmpty(), tiles) } }
    }

    @Composable
    private fun Content(context: Context, connected: Boolean, any: Boolean, tiles: List<Pair<Picture, Bitmap>>) {
        Box(GlanceModifier.fillMaxSize().background(GlanceTheme.colors.surface).widgetCorners().padding(6.dp).clickable(app(context))) {
            if (!connected) WidgetEmpty(tr(R.string.open_curodav_pineart_to_connect))
            else if (tiles.isEmpty()) WidgetEmpty(tr(if (any) R.string.pictures_show_when_the_server_answers else R.string.no_pictures_yet))
            else {
                val (columns, rows) = when (widgetStep()) {
                    WidgetStep.Tiny -> 1 to 1
                    WidgetStep.Wide -> 2 to 1
                    WidgetStep.Small -> 2 to 2
                    WidgetStep.Long -> 4 to 1
                    WidgetStep.Medium -> 4 to 2
                    WidgetStep.Tall -> 3 to 2
                    WidgetStep.Full -> 3 to 3
                }
                Column(GlanceModifier.fillMaxSize()) {
                    tiles.take(columns * rows).chunked(columns).forEach { line ->
                        Row(GlanceModifier.fillMaxWidth().defaultWeight()) {
                            line.forEach { (picture, bitmap) ->
                                Box(GlanceModifier.defaultWeight().fillMaxHeight().padding(2.dp).clickable(open(context, picture.uid))) {
                                    Image(ImageProvider(bitmap), picture.title.ifBlank { tr(R.string.picture) }, GlanceModifier.fillMaxSize().cornerRadius(14.dp), contentScale = ContentScale.Crop)
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

class PictureWidgetReceiver : GlanceAppWidgetReceiver() {
    override val glanceAppWidget: GlanceAppWidget = PictureWidget()
    override fun onDeleted(context: Context, appWidgetIds: IntArray) {
        super.onDeleted(context, appWidgetIds)
        appWidgetIds.forEach { WidgetChoice.forget(context, it) }
    }
}

class MosaicWidgetReceiver : GlanceAppWidgetReceiver() { override val glanceAppWidget: GlanceAppWidget = MosaicWidget() }

/** Redraws the widgets after the collection changed. */
fun refreshWidgets(context: Context) {
    val app = context.applicationContext
    val manager = AppWidgetManager.getInstance(app)
    if (listOf(PictureWidgetReceiver::class.java, MosaicWidgetReceiver::class.java).all { manager.getAppWidgetIds(ComponentName(app, it)).isEmpty() }) return
    CoroutineScope(Dispatchers.Default).launch { runCatching { PictureWidget().updateAll(app); MosaicWidget().updateAll(app) } }
}
