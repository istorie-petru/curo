/** The picture viewer (picture feeds: swipe between an article's pictures, pinch or double tap to zoom, Save to Art when Art is on) and
 *  the scroll reader (episodes that carry their pages: one long strip that keeps its place, zooms from 50% to 300% and reads the
 *  episode once its end is reached, which also counts it in Tracker when the feed is listed there). */
package org.curodav.feeds

import android.content.Intent
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.calculatePan
import androidx.compose.foundation.gestures.calculateZoom
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.BookmarkBorder
import androidx.compose.material.icons.filled.Palette
import androidx.compose.material.icons.filled.Remove
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.positionChanged
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.dp
import coil3.compose.SubcomposeAsyncImage
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.FlowPreview
import kotlinx.coroutines.flow.debounce
import kotlinx.coroutines.flow.distinctUntilChanged
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavSpacing
import org.curodav.design.ReaderBottom
import org.curodav.design.ReaderColors
import org.curodav.design.ReaderTop
import org.curodav.design.ReaderWindow
import org.curodav.design.tr
import org.curodav.feeds.data.FeedsState
import org.curodav.feeds.data.Kinds
import org.curodav.feeds.data.Opens
import org.curodav.sdk.api.FeedItem
import org.curodav.sdk.api.api

/** Art is there to take a picture: the plugin is on and its app is on this phone. */
@Composable
private fun artHere(state: FeedsState): Boolean {
    val context = LocalContext.current
    return remember(state.kept.plugins) {
        "pineart" in state.kept.plugins && runCatching { context.packageManager.getPackageInfo(ART, 0) }.isSuccess
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun PicturesScreen(item: FeedItem?, start: Int, state: FeedsState, model: FeedsViewModel) {
    val context = LocalContext.current
    if (item == null || item.pictures <= 0) { LaunchedEffect(Unit) { model.back() }; return }
    val count = item.pictures.toInt()
    val pager = rememberPagerState(initialPage = start.coerceIn(0, count - 1)) { count }
    var chrome by remember { mutableStateOf(true) }
    var zoomed by remember { mutableStateOf(false) }
    val art = artHere(state)
    ReaderWindow(chrome, keepOn = false, brightness = -1f, lightPage = false, volumeKeys = false) { }
    Box(Modifier.fillMaxSize().background(Color.Black)) {
        HorizontalPager(pager, Modifier.fillMaxSize(), userScrollEnabled = !zoomed, key = { it }) { n ->
            Zoomable(onTap = { chrome = !chrome }, onZoomed = { if (pager.currentPage == n) zoomed = it }) {
                Page(model.pictureUrl(item.uid, n), item.title, item.link, ContentScale.Fit, Modifier.fillMaxSize())
            }
        }
        ReaderTop(chrome, item.title.ifBlank { item.source_title }, if (count > 1) "${pager.currentPage + 1} / $count" else item.source_title, model::back) {
            IconButton({ model.mark(item.uid, starred = !item.starred) }) {
                Icon(if (item.starred) Icons.Filled.Bookmark else Icons.Filled.BookmarkBorder, if (item.starred) tr(R.string.no_longer_saved) else tr(R.string.save_article))
            }
            if (art) IconButton({ model.saveToArt(context, item.uid, pager.currentPage) }) { Icon(Icons.Filled.Palette, tr(R.string.save_to_art)) }
            IconButton({ context.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, item.link), null)) }) { Icon(Icons.Filled.Share, tr(R.string.share)) }
            if (item.link.isNotBlank()) IconButton({ openPage(context, item.link) }) { Icon(Icons.AutoMirrored.Filled.OpenInNew, tr(R.string.read_on_the_site)) }
        }
        ReaderBottom(chrome) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(item.source_title, Modifier.weight(1f), style = MaterialTheme.typography.bodySmall)
                if (item.read) TextButton({ model.mark(item.uid, read = false); model.back() }) { Text(tr(R.string.mark_unread), color = ReaderColors.onScrim) }
                else TextButton({ model.mark(item.uid, read = true); model.back() }) { Text(tr(R.string.mark_read), color = ReaderColors.onScrim) }
            }
        }
    }
}

/** One picture that a pinch or a double tap zooms; while it is at its own size a swipe turns to the next one. */
@Composable
private fun Zoomable(onTap: () -> Unit, onZoomed: (Boolean) -> Unit, content: @Composable () -> Unit) {
    var zoom by remember { mutableFloatStateOf(1f) }
    var shift by remember { mutableStateOf(Offset.Zero) }
    val zoomed by rememberUpdatedState(onZoomed)
    fun set(z: Float, s: Offset) { zoom = z; shift = s; zoomed(z > 1.01f) }
    BoxWithConstraints(Modifier.fillMaxSize()
        .pointerInput(Unit) { detectTapGestures(onTap = { onTap() }, onDoubleTap = { set(if (zoom > 1.01f) 1f else 2.5f, Offset.Zero) }) }
        .pointerInput(Unit) {
            awaitEachGesture {
                awaitFirstDown(requireUnconsumed = false)
                do {
                    val event = awaitPointerEvent()
                    val fingers = event.changes.count { it.pressed }
                    // Two fingers zoom; one finger moves the picture only while it is zoomed, else the pager has the swipe.
                    if (fingers >= 2 || zoom > 1.01f) {
                        val z = (zoom * event.calculateZoom()).coerceIn(1f, 6f)
                        val pan = event.calculatePan()
                        val x = size.width * (z - 1) / 2
                        val y = size.height * (z - 1) / 2
                        set(z, Offset((shift.x + pan.x).coerceIn(-x, x), (shift.y + pan.y).coerceIn(-y, y)))
                        event.changes.forEach { if (it.positionChanged()) it.consume() }
                    }
                } while (event.changes.any { it.pressed })
            }
        }) {
        Box(Modifier.fillMaxSize().graphicsLayer(scaleX = zoom, scaleY = zoom, translationX = shift.x, translationY = shift.y)) { content() }
    }
}

/** A picture of an article, with Try again (and the episode on its site) when it did not come. */
@Composable
private fun Page(url: String, title: String, link: String, scale: ContentScale, modifier: Modifier) {
    val loader = LocalPictures.current ?: return
    val context = LocalContext.current
    var tries by remember(url) { mutableIntStateOf(0) }
    SubcomposeAsyncImage(if (tries == 0) url else "$url?try=$tries", title.ifBlank { null }, loader, modifier, contentScale = scale,
        loading = { Box(Modifier.fillMaxWidth().heightIn(min = 320.dp)) },
        error = {
            Column(Modifier.fillMaxWidth().heightIn(min = 240.dp).padding(CurodavSpacing.Lg), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm, Alignment.CenterVertically),
                horizontalAlignment = Alignment.CenterHorizontally) {
                Text(tr(R.string.the_picture_did_not_come), color = ReaderColors.onScrim)
                Row(horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                    CurodavButton(tr(R.string.try_again), { tries++ })
                    if (link.isNotBlank()) CurodavButton(tr(R.string.read_on_the_site), { openPage(context, link) })
                }
            }
        })
}

/** What the scroll reader knows of its episode once the server answered; until then the phone's own copy stands in. */
private data class Episode(val pictures: Int, val previous: String, val next: String, val place: Double)

@OptIn(FlowPreview::class)
@Composable
fun PagesScreen(item: FeedItem?, state: FeedsState, model: FeedsViewModel) {
    val context = LocalContext.current
    if (item == null || item.pictures <= 0) { LaunchedEffect(Unit) { model.back() }; return }
    val (before, after) = remember(item.uid, state.items) { Kinds.neighbours(state.items, item) }
    var episode by remember(item.uid) { mutableStateOf<Episode?>(null) }
    LaunchedEffect(item.uid) {
        episode = try { model.ask { it.api.feedEpisode(item.uid) }.let { Episode(it.pictures.toInt(), it.previous, it.next, it.place) } }
            catch (e: Exception) { if (e is CancellationException) throw e; Episode(item.pictures.toInt(), before?.uid.orEmpty(), after?.uid.orEmpty(), 0.0) }
    }
    val shown = episode ?: return Box(Modifier.fillMaxSize().background(Color.Black))
    val count = shown.pictures.coerceAtLeast(1)
    var chrome by remember { mutableStateOf(true) }
    var zoom by remember { mutableFloatStateOf(1f) }
    val list = rememberLazyListState()
    val height = with(LocalDensity.current) { 600.dp.toPx() }
    fun placeNow() = Kinds.place(list.firstVisibleItemIndex, list.layoutInfo.visibleItemsInfo.firstOrNull()?.let { if (it.size > 0) list.firstVisibleItemScrollOffset.toFloat() / it.size else 0f } ?: 0f, count)
    // The kept place first; then each stop is reported a few seconds later, and the last one when the reader closes.
    LaunchedEffect(item.uid) {
        val (page, into) = Kinds.startAt(shown.place, count)
        if (page > 0 || into > 0f) list.scrollToItem(page, (into * height).toInt())
        snapshotFlow { placeNow() }.distinctUntilChanged().debounce(3000).collect { model.place(item.uid, it) }
    }
    DisposableEffect(item.uid) { onDispose { if (list.firstVisibleItemIndex > 0 || list.firstVisibleItemScrollOffset > 0) model.place(item.uid, placeNow()) } }
    // Reaching the end reads the episode (and counts it in Tracker when its feed is listed there), once.
    LaunchedEffect(item.uid) {
        snapshotFlow { list.layoutInfo.visibleItemsInfo.lastOrNull()?.index ?: -1 }.collect { last -> if (last >= count && !item.read) model.mark(item.uid, read = true) }
    }
    // Scrolling on hides the bars, as on the web.
    LaunchedEffect(item.uid) { snapshotFlow { list.isScrollInProgress && list.firstVisibleItemIndex > 0 }.collect { if (it) chrome = false } }
    ReaderWindow(chrome, keepOn = true, brightness = -1f, lightPage = false, volumeKeys = false) { }
    fun open(uid: String) {
        val other = state.items.firstOrNull { it.uid == uid } ?: return
        model.swap(if (Kinds.opens(other) == Opens.Pages) Screen.Pages(uid) else Screen.Reader(uid))
    }
    BoxWithConstraints(Modifier.fillMaxSize().background(Color.Black)
        .pointerInput(Unit) { detectTapGestures(onTap = { chrome = !chrome }) }
        .pointerInput(Unit) {
            awaitEachGesture {
                awaitFirstDown(requireUnconsumed = false)
                do {
                    val event = awaitPointerEvent()
                    // Only two fingers zoom; one finger scrolls the strip.
                    if (event.changes.count { it.pressed } >= 2) {
                        zoom = (zoom * event.calculateZoom()).coerceIn(Kinds.zooms.first(), Kinds.zooms.last())
                        event.changes.forEach { if (it.positionChanged()) it.consume() }
                    }
                } while (event.changes.any { it.pressed })
            }
        }) {
        val width = maxWidth * zoom
        Box(Modifier.fillMaxSize().then(if (zoom > 1f) Modifier.horizontalScroll(rememberScrollState()) else Modifier), contentAlignment = Alignment.TopCenter) {
            LazyColumn(Modifier.width(width).fillMaxSize(), state = list) {
                items(count) { n -> Page(model.pictureUrl(item.uid, n), item.title, item.link, ContentScale.FillWidth, Modifier.fillMaxWidth()) }
                item {
                    Column(Modifier.fillMaxWidth().padding(CurodavSpacing.Lg), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm), horizontalAlignment = Alignment.CenterHorizontally) {
                        Text(item.title, color = ReaderColors.onScrim, style = MaterialTheme.typography.titleMedium)
                        val next = shown.next.takeIf { uid -> state.items.any { it.uid == uid } }
                        if (next != null) CurodavButton(tr(R.string.next_episode), { open(next) }, Modifier.fillMaxWidth())
                        else Text(tr(R.string.the_newest_episode), color = ReaderColors.onScrim)
                    }
                }
            }
        }
        ReaderTop(chrome, item.title, item.source_title, model::back) {
            IconButton({ zoom = Kinds.zoomStep(zoom, -1) }) { Icon(Icons.Filled.Remove, tr(R.string.zoom_out)) }
            TextButton({ zoom = 1f }) { Text("${(zoom * 100).toInt()}%", color = ReaderColors.onScrim) }
            IconButton({ zoom = Kinds.zoomStep(zoom, 1) }) { Icon(Icons.Filled.Add, tr(R.string.zoom_in)) }
            IconButton({ model.mark(item.uid, starred = !item.starred) }) {
                Icon(if (item.starred) Icons.Filled.Bookmark else Icons.Filled.BookmarkBorder, if (item.starred) tr(R.string.no_longer_saved) else tr(R.string.save_article))
            }
            if (item.link.isNotBlank()) IconButton({ openPage(context, item.link) }) { Icon(Icons.AutoMirrored.Filled.OpenInNew, tr(R.string.read_on_the_site)) }
        }
        ReaderBottom(chrome) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                val previous = shown.previous.takeIf { uid -> state.items.any { it.uid == uid } }
                TextButton({ previous?.let(::open) }, enabled = previous != null) { Text(tr(R.string.previous_episode), color = if (previous != null) ReaderColors.onScrim else ReaderColors.onScrim.copy(alpha = 0.4f)) }
                Text("${(placeNow() * 100).toInt()}%", Modifier.weight(1f), color = ReaderColors.onScrim, style = MaterialTheme.typography.bodySmall, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
                val next = shown.next.takeIf { uid -> state.items.any { it.uid == uid } }
                TextButton({ next?.let(::open) }, enabled = next != null) { Text(tr(R.string.next_episode), color = if (next != null) ReaderColors.onScrim else ReaderColors.onScrim.copy(alpha = 0.4f)) }
            }
        }
    }
}
