/** One article in a list, drawn as what its feed is: an article, a picture, an episode, a video or a whole post. */
package org.curodav.feeds

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.BookmarkBorder
import androidx.compose.material.icons.filled.PlayCircle
import androidx.compose.material.icons.filled.RssFeed
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import coil3.ImageLoader
import coil3.compose.AsyncImage
import kotlinx.coroutines.delay
import org.curodav.design.CurodavSpacing
import org.curodav.design.tr
import org.curodav.feeds.data.Blocks
import org.curodav.feeds.data.Format
import org.curodav.feeds.data.Kind
import org.curodav.feeds.data.Kinds
import org.curodav.feeds.data.Marks
import org.curodav.sdk.api.FeedItem
import org.curodav.sdk.api.FeedSource

/** The loader of the feeds' pictures: from Curo with the token, kept on the phone so what was seen shows offline. */
val LocalPictures = staticCompositionLocalOf<ImageLoader?> { null }

/** A picture of Curo's; nothing is drawn without a loader (tests, before pairing). */
@Composable
fun ServerPicture(url: String, description: String?, modifier: Modifier, scale: ContentScale = ContentScale.Crop) {
    val loader = LocalPictures.current ?: return
    if (url.isEmpty()) return
    AsyncImage(url, description, loader, modifier, contentScale = scale)
}

@Composable
fun ItemRow(item: FeedItem, open: () -> Unit, save: () -> Unit, model: FeedsViewModel) {
    when (Kinds.of(item)) {
        Kind.Pictures -> if (item.pictures > 0) PictureRow(item, open, save, model) else TextRow(item, open, save, model)
        Kind.Videos -> VideoRow(item, open, save, model)
        Kind.Posts -> PostRow(item, open, save, model)
        else -> TextRow(item, open, save, model)
    }
}

@Composable
private fun SaveButton(item: FeedItem, save: () -> Unit) {
    val colors = MaterialTheme.colorScheme
    IconButton(save) {
        Icon(if (item.starred) Icons.Filled.Bookmark else Icons.Filled.BookmarkBorder, if (item.starred) tr(R.string.no_longer_saved) else tr(R.string.save_article),
            tint = if (item.starred) colors.primary else colors.onSurfaceVariant)
    }
}

@Composable
private fun Head(item: FeedItem, lines: Int = 2) {
    val colors = MaterialTheme.colorScheme
    Text(Format.head(item), fontWeight = if (Marks.quiet(item)) FontWeight.Normal else FontWeight.SemiBold, color = if (Marks.quiet(item)) colors.onSurfaceVariant else colors.onSurface,
        maxLines = lines, overflow = TextOverflow.Ellipsis)
}

@Composable
private fun Foot(item: FeedItem) = Text(listOf(item.source_title, Format.ago(item.published)).filter { it.isNotBlank() }.joinToString(" · "),
    style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)

/** An article or a text episode: its title, first lines and, when it carries one, its first picture small at the end. */
@Composable
private fun TextRow(item: FeedItem, open: () -> Unit, save: () -> Unit, model: FeedsViewModel) {
    Row(Modifier.fillMaxWidth().clickable(onClick = open).padding(start = CurodavSpacing.Lg, top = CurodavSpacing.Sm, bottom = CurodavSpacing.Sm), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Head(item)
            if (item.summary.isNotBlank()) Text(item.summary, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 2, overflow = TextOverflow.Ellipsis)
            Foot(item)
        }
        if (item.pictures > 0) ServerPicture(model.pictureUrl(item.uid, 0), null, Modifier.padding(start = CurodavSpacing.Sm).size(56.dp).clip(RoundedCornerShape(8.dp)))
        SaveButton(item, save)
    }
}

/** A picture feed's article: its first picture wide, the title under it. */
@Composable
private fun PictureRow(item: FeedItem, open: () -> Unit, save: () -> Unit, model: FeedsViewModel) {
    Column(Modifier.fillMaxWidth().clickable(onClick = open).padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Sm)) {
        Box(Modifier.fillMaxWidth().aspectRatio(4f / 3f).clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.surfaceVariant)) {
            ServerPicture(model.pictureUrl(item.uid, 0), item.title, Modifier.fillMaxSize())
            if (item.pictures > 1) Text("1/${item.pictures}", Modifier.align(Alignment.TopEnd).padding(CurodavSpacing.Sm).background(MaterialTheme.colorScheme.scrim.copy(alpha = 0.55f), RoundedCornerShape(8.dp))
                .padding(horizontal = 6.dp, vertical = 2.dp), color = androidx.compose.ui.graphics.Color.White, style = MaterialTheme.typography.labelSmall)
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f).padding(top = CurodavSpacing.Sm)) { Head(item, 1); Foot(item) }
            SaveButton(item, save)
        }
    }
}

/** A video: its picture and title; a tap opens its site (Curo has no video player). */
@Composable
private fun VideoRow(item: FeedItem, open: () -> Unit, save: () -> Unit, model: FeedsViewModel) {
    Row(Modifier.fillMaxWidth().clickable(onClick = open).padding(start = CurodavSpacing.Lg, top = CurodavSpacing.Sm, bottom = CurodavSpacing.Sm), verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.width(128.dp).aspectRatio(16f / 9f).clip(RoundedCornerShape(8.dp)).background(MaterialTheme.colorScheme.surfaceVariant), contentAlignment = Alignment.Center) {
            if (item.pictures > 0) ServerPicture(model.pictureUrl(item.uid, 0), null, Modifier.fillMaxSize())
            Icon(Icons.Filled.PlayCircle, tr(R.string.watch_on_the_site), tint = androidx.compose.ui.graphics.Color.White.copy(alpha = 0.9f))
        }
        Column(Modifier.weight(1f).padding(start = CurodavSpacing.Md), verticalArrangement = Arrangement.spacedBy(2.dp)) { Head(item, 3); Foot(item) }
        SaveButton(item, save)
    }
}

/** A post, whole, with its pictures; seen once it was on the screen a moment, as on the web. */
@Composable
private fun PostRow(item: FeedItem, open: () -> Unit, save: () -> Unit, model: FeedsViewModel) {
    if (!Marks.quiet(item)) LaunchedEffect(item.uid) { delay(1500); model.seen(item.uid) }
    Column(Modifier.fillMaxWidth().clickable(onClick = open).padding(start = CurodavSpacing.Lg, top = CurodavSpacing.Sm, bottom = CurodavSpacing.Sm)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                if (item.title.isNotBlank() && item.blocks.isEmpty()) Head(item, 3)
                Foot(item)
            }
            SaveButton(item, save)
        }
        Column(Modifier.padding(end = CurodavSpacing.Lg), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
            if (item.blocks.isNotEmpty()) BlockView(Blocks.read(item.blocks).filterNot { it is org.curodav.feeds.data.Block.Picture }, item.uid, model, compact = true)
            else if (item.summary.isNotBlank()) Text(item.summary, style = MaterialTheme.typography.bodyMedium, maxLines = 12, overflow = TextOverflow.Ellipsis)
            if (item.pictures > 0) Row(horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Xs)) {
                val shown = minOf(item.pictures.toInt(), 4)
                repeat(shown) { n ->
                    ServerPicture(model.pictureUrl(item.uid, n), null, Modifier.weight(1f).aspectRatio(if (shown == 1) 16f / 9f else 1f).clip(RoundedCornerShape(8.dp)))
                }
            }
        }
    }
}

/** A feed's picture, or the feeds sign when it has none. */
@Composable
fun FeedAvatar(source: FeedSource, model: FeedsViewModel, size: Dp = 36.dp) {
    Box(Modifier.size(size).clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.secondaryContainer), contentAlignment = Alignment.Center) {
        Icon(Icons.Filled.RssFeed, null, Modifier.size(size / 2), tint = MaterialTheme.colorScheme.onSecondaryContainer)
        if (source.has_picture) ServerPicture(model.pictureUrl(source.uid, -1), null, Modifier.fillMaxSize())
    }
}
