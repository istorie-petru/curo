/** One article in the quiet reader: its whole text as the server reads it (the feed's own, or its page fetched once by Curo), Next
 *  episode for text episodes, and its site one tap away. The phone never fetches the page itself, so the site never sees it. */
package org.curodav.feeds

import android.content.Intent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.BookmarkBorder
import androidx.compose.material.icons.filled.MarkEmailRead
import androidx.compose.material.icons.filled.MarkEmailUnread
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import kotlinx.coroutines.CancellationException
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavTopBar
import org.curodav.design.tr
import org.curodav.feeds.data.Block
import org.curodav.feeds.data.Blocks
import org.curodav.feeds.data.FeedsState
import org.curodav.feeds.data.Format
import org.curodav.feeds.data.Kind
import org.curodav.feeds.data.Kinds
import org.curodav.sdk.api.FeedItem
import org.curodav.sdk.api.api

/** What the reader shows under the title. */
sealed interface ReaderText {
    data object Loading : ReaderText
    data class Done(val blocks: List<Block>) : ReaderText
    /** The whole text did not come; the summary shows, with Try again and Read on the site. */
    data class Failed(val why: String) : ReaderText
    /** The server cannot send whole texts (older than feeds.kinds): the summary and the site. */
    data object Summary : ReaderText
}

@Composable
fun ReaderScreen(item: FeedItem?, state: FeedsState, model: FeedsViewModel) {
    val context = LocalContext.current
    if (item == null) { LaunchedEffect(Unit) { model.back() }; return }
    var tries by remember(item.uid) { mutableIntStateOf(0) }
    var text by remember(item.uid) { mutableStateOf<ReaderText>(when {
        item.blocks.isNotEmpty() -> ReaderText.Done(Blocks.read(item.blocks))
        state.can("feeds.kinds") -> ReaderText.Loading
        else -> ReaderText.Summary
    }) }
    LaunchedEffect(item.uid, tries) {
        if (text != ReaderText.Loading) return@LaunchedEffect
        text = try { ReaderText.Done(Blocks.read(model.ask { it.api.feedItemText(item.uid) }.blocks)) } catch (e: Exception) {
            if (e is CancellationException) throw e
            ReaderText.Failed(if (e is java.io.IOException) tr(R.string.the_whole_text_needs_the_server) else tr(R.string.the_whole_text_did_not_come))
        }
    }
    Scaffold(topBar = {
        CurodavTopBar("", onBack = model::back) {
            IconButton({ model.mark(item.uid, starred = !item.starred) }) {
                Icon(if (item.starred) Icons.Filled.Bookmark else Icons.Filled.BookmarkBorder, if (item.starred) tr(R.string.no_longer_saved) else tr(R.string.save_article))
            }
            // Opening only made it seen; read is set here by hand (Curocast's one rule), and marking unread makes it call again.
            if (item.read) IconButton({ model.mark(item.uid, read = false); model.back() }) { Icon(Icons.Filled.MarkEmailUnread, tr(R.string.mark_unread)) }
            else IconButton({ model.mark(item.uid, read = true); model.back() }) { Icon(Icons.Filled.MarkEmailRead, tr(R.string.mark_read)) }
            IconButton({ context.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, item.link), null)) }) { Icon(Icons.Filled.Share, tr(R.string.share)) }
            IconButton({ openPage(context, item.link) }) { Icon(Icons.AutoMirrored.Filled.OpenInNew, tr(R.string.read_on_the_site)) }
        }
    }, contentWindowInsets = WindowInsets(0)) { pad ->
        Column(Modifier.padding(pad).fillMaxSize().verticalScroll(rememberScrollState()).padding(CurodavSpacing.Lg), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Md)) {
            // The keyword above the title; the feed's name is already in the line under it.
            if (item.keyword.isNotBlank()) Text(item.keyword, style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.primary)
            if (item.title.isNotBlank()) Text(item.title, style = MaterialTheme.typography.headlineSmall)
            Text(listOf(item.source_title, item.author, Format.ago(item.published)).filter { it.isNotBlank() }.joinToString(" · "), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            when (val t = text) {
                is ReaderText.Done -> BlockView(t.blocks, item.uid, model)
                ReaderText.Loading -> {
                    if (item.summary.isNotBlank()) Text(item.summary, style = MaterialTheme.typography.bodyLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Text(tr(R.string.loading_the_whole_text), color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                is ReaderText.Failed -> {
                    if (item.summary.isNotBlank()) Text(item.summary, style = MaterialTheme.typography.bodyLarge)
                    Text(t.why, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                        CurodavButton(tr(R.string.try_again), { text = ReaderText.Loading; tries++ })
                        if (item.link.isNotBlank()) CurodavButton(tr(R.string.read_on_the_site), { openPage(context, item.link) })
                    }
                }
                ReaderText.Summary -> {
                    if (item.summary.isNotBlank()) Text(item.summary, style = MaterialTheme.typography.bodyLarge)
                    if (item.link.isNotBlank()) CurodavButton(tr(R.string.read_on_the_site), { openPage(context, item.link) })
                }
            }
            if (Kinds.of(item) == Kind.Episodes) {
                val next = Kinds.neighbours(state.items, item).second
                if (next != null) CurodavButton(tr(R.string.next_episode), { model.mark(item.uid, read = true); model.swap(if (Kinds.opens(next) == org.curodav.feeds.data.Opens.Pages && state.can("feeds.kinds")) Screen.Pages(next.uid) else Screen.Reader(next.uid)) }, Modifier.fillMaxWidth())
            }
        }
    }
}
