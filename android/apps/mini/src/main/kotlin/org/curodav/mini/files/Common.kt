package org.curodav.mini.files

import androidx.compose.runtime.remember
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Text
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AudioFile
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Description
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.Image
import androidx.compose.material.icons.filled.InsertDriveFile
import androidx.compose.material.icons.filled.Movie
import androidx.compose.material.icons.filled.MusicNote
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import org.curodav.design.CurodavListRow
import org.curodav.design.Kind
import org.curodav.design.TonalIcon
import org.curodav.design.kindColors
import org.curodav.sdk.FileItem
import org.curodav.mini.notes.data.Paths
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.EditNote
import androidx.compose.material.icons.filled.LocalLibrary
import androidx.compose.material.icons.filled.MenuBook
import androidx.compose.material.icons.filled.PhoneAndroid
import androidx.compose.material.icons.filled.PhotoLibrary
import androidx.compose.runtime.staticCompositionLocalOf
import org.curodav.design.tr
import org.curodav.mini.R

internal fun ext(item: FileItem) = item.name.substringAfterLast('.', "").lowercase()
internal fun isImage(item: FileItem) = !item.isFolder && ext(item) in FilesViewModel.IMAGES

/** Where a folder is, as Curo's Explorer names it: α for the place of one's own files (and the old Home), then the folders inside. */
internal fun placeName(folder: String): String {
    val alpha = org.curodav.mini.notes.data.Paths.ROOT
    val inside = when {
        folder == alpha || folder.startsWith("$alpha/") -> folder.removePrefix(alpha)
        folder == "Home" || folder.startsWith("Home/") -> folder.removePrefix("Home")
        // A device's volume reads as its name, the way the chips name it.
        folder.startsWith("Volumes/") -> return folder.removePrefix("Volumes/").replace("/", " / ")
        else -> return folder.ifEmpty { "/" }
    }.trim('/')
    return if (inside.isEmpty()) ALPHA else "$ALPHA / " + inside.replace("/", " / ")
}

/** A collection or a folder straight inside Home: drawn as on the Explore tiles. */
private fun isArea(item: FileItem) = item.isFolder && item.path.count { it == '/' } == 1 && (item.path.startsWith("Collections/") || item.path.startsWith("Home/"))

internal fun kindOf(item: FileItem): Kind = when {
    isArea(item) -> areaKind(item.name)
    item.isFolder -> Kind.Folder
    isImage(item) -> Kind.Picture
    ext(item) in setOf("mp3", "flac", "ogg", "opus", "m4a", "wav", "mp4", "mkv", "webm", "mov") -> Kind.Media
    ext(item) in setOf("pdf", "txt", "md", "doc", "docx", "odt", "epub", "tex", "csv") -> Kind.Document
    else -> Kind.Other
}

/** A Markdown file under Collections/Notes: a note, opened in Notes. */
internal fun isNote(item: FileItem) = !item.isFolder && item.path.startsWith(Paths.ROOT + "/") && ext(item) == "md"

/** Opens a note file in Notes; false when no note of the phone's copy is that file. Given by the shell, which owns both parts. */
/** The search over tasks, events and contacts on the phone, and how a found one opens; Mini's shell provides it. */
class Everything(val find: (String) -> List<org.curodav.mini.Hit>, val open: (org.curodav.mini.Hit) -> Unit)
val LocalEverything = staticCompositionLocalOf { Everything({ emptyList() }, {}) }

/** Notebook as a place of Explorer (Curo 6): its notes, this week's journal page, and a note written in one tap. Null while the
 *  Notebook plugin is off. */
class Notebook(val open: () -> Unit, val journal: () -> Unit, val write: () -> Unit)
val LocalNotebook = staticCompositionLocalOf<Notebook?> { null }

val LocalNoteOpener = staticCompositionLocalOf<(FileItem) -> Boolean> { { false } }

/** How a row names itself: a note by its title, anything else by its file name. */
internal fun shownName(item: FileItem) = if (isNote(item)) item.name.dropLast(3) else item.name

internal fun iconFor(item: FileItem): ImageVector = when {
    isNote(item) -> Icons.Filled.EditNote
    isArea(item) -> areaIcon(item.name)
    item.isFolder -> Icons.Filled.Folder
    isImage(item) -> Icons.Filled.Image
    ext(item) in setOf("mp3", "flac", "ogg", "opus", "m4a", "wav") -> Icons.Filled.AudioFile
    ext(item) in setOf("mp4", "mkv", "webm", "mov") -> Icons.Filled.Movie
    ext(item) in setOf("pdf", "txt", "md", "doc", "docx", "odt", "epub", "tex", "csv") -> Icons.Filled.Description
    else -> Icons.Filled.InsertDriveFile
}

internal fun areaIcon(name: String): ImageVector = when (name.lowercase()) {
    "notes" -> Icons.Filled.EditNote
    "books" -> Icons.Filled.MenuBook
    "library" -> Icons.Filled.LocalLibrary
    "photos" -> Icons.Filled.PhotoLibrary
    "templates" -> Icons.Filled.ContentCopy
    "documents" -> Icons.Filled.Description
    "pictures" -> Icons.Filled.Image
    "music" -> Icons.Filled.MusicNote
    "videos" -> Icons.Filled.Movie
    "downloads" -> Icons.Filled.Download
    else -> Icons.Filled.Folder
}

internal fun areaKind(name: String): Kind = when (name.lowercase()) {
    "documents", "notes", "templates" -> Kind.Document
    "pictures", "photos" -> Kind.Picture
    "books", "library" -> Kind.Other
    "music", "videos" -> Kind.Media
    "downloads" -> Kind.Other
    else -> Kind.Folder
}

internal fun sizeText(n: Long): String = when {
    n < 1024 -> "$n B"
    n < 1024 * 1024 -> "%.1f KB".format(n / 1024.0)
    n < 1024L * 1024 * 1024 -> "%.1f MB".format(n / 1024.0 / 1024.0)
    else -> "%.1f GB".format(n / 1024.0 / 1024.0 / 1024.0)
}

/** The picture of a file when it has one, else a tinted tile with its icon; a check mark when selected. */
@Composable
internal fun FileThumb(item: FileItem, model: FilesViewModel, size: Dp = 56.dp, corner: Dp = 16.dp, selected: Boolean = false) {
    val bmp by produceState(model.cachedThumbnail(item), item.path) { if (value == null) value = model.thumbnail(item) }
    val (container, tint) = kindColors(kindOf(item))
    val shape = RoundedCornerShape(corner)
    val b = bmp
    if (selected) TonalIcon(Icons.Filled.Check, size = size, shape = shape, container = MaterialTheme.colorScheme.primary, tint = MaterialTheme.colorScheme.onPrimary)
    else if (b != null) Image(b, null, Modifier.size(size).clip(shape), contentScale = ContentScale.Crop)
    else TonalIcon(iconFor(item), size = size, shape = shape, container = container, tint = tint)
}

/** A file or folder row. Long-press starts selection; while selecting, a tap toggles. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
internal fun FileRow(
    item: FileItem, marks: RowMarks, model: FilesViewModel, settings: AppSettings, onMenu: (FileItem) -> Unit,
    showFolder: Boolean = false, onOpen: (FileItem) -> Unit,
) {
    val (selecting, selected, saved) = marks
    val detail = remember(item, marks, settings.showDetails, showFolder) {
        buildList {
            val folder = item.path.substringBeforeLast('/', "")
            if (isNote(item)) add(tr(R.string.note) + (Paths.label(folder)?.let { tr(R.string.in_place, it) } ?: ""))
            else if (item.isFolder) Paths.role(item.path)?.let(::add)
            if (showFolder && !isNote(item)) add(placeName(folder))
            if (settings.showDetails) { if (!item.isFolder) add(sizeText(item.size)); if (!showFolder && item.modified.length >= 10) add(item.modified.take(10)) }
            if (saved) add(tr(R.string.saved_on_this_device))
            if (marks.waiting) add(tr(R.string.waiting_to_be_sent))
        }.joinToString(" · ")
    }
    // A table row, as an explorer's: small icon, the name on one line, then size and date in their columns (István 2026-12-27).
    val scheme = MaterialTheme.colorScheme
    val extra = remember(item, marks, showFolder) {
        buildList {
            val folder = item.path.substringBeforeLast('/', "")
            if (showFolder) add(placeName(folder))
            if (saved) add(tr(R.string.saved_on_this_device))
            if (marks.waiting) add(tr(R.string.waiting_to_be_sent))
        }.joinToString(" · ")
    }
    Row(Modifier.fillMaxWidth().background(if (selected) scheme.secondaryContainer else Color.Transparent)
        .combinedClickable(onClick = { if (selecting) model.toggleSelect(item.path) else onOpen(item) }, onLongClick = { model.toggleSelect(item.path) })
        .heightIn(min = 44.dp).padding(start = 16.dp, end = if (selecting) 16.dp else 0.dp),
        verticalAlignment = Alignment.CenterVertically) {
        FileThumb(item, model, size = 28.dp, corner = 6.dp, selected = selected)
        Column(Modifier.weight(1f).padding(horizontal = 12.dp, vertical = 6.dp)) {
            Text(shownName(item), style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (extra.isNotEmpty()) Text(extra, style = MaterialTheme.typography.labelSmall, color = scheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        if (settings.showDetails) {
            Text(if (item.isFolder) "" else sizeText(item.size), Modifier.width(SIZE_COLUMN), style = MaterialTheme.typography.labelMedium, color = scheme.onSurfaceVariant, textAlign = TextAlign.End, maxLines = 1)
            Text(shortDate(item.modified), Modifier.width(DATE_COLUMN), style = MaterialTheme.typography.labelMedium, color = scheme.onSurfaceVariant, textAlign = TextAlign.End, maxLines = 1)
        }
        if (!selecting) IconButton(onClick = { onMenu(item) }, Modifier.size(40.dp)) { Icon(Icons.Filled.MoreVert, tr(R.string.actions_for, item.name), Modifier.size(20.dp), tint = scheme.onSurfaceVariant) }
    }
}

internal val SIZE_COLUMN = 64.dp
internal val DATE_COLUMN = 64.dp

/** A file's date in its column: day and month this year, the year alone before. */
internal fun shortDate(modified: String, today: java.time.LocalDate = java.time.LocalDate.now()): String {
    val d = runCatching { java.time.LocalDate.parse(modified.take(10)) }.getOrNull() ?: return ""
    return if (d.year == today.year) org.curodav.design.CurodavWords.date(d, "d MMM") else "${d.year}"
}

/** The table's head over a folder's rows. */
@Composable
internal fun FileTableHead(settings: AppSettings) {
    val style = MaterialTheme.typography.labelSmall
    val c = MaterialTheme.colorScheme.onSurfaceVariant
    Row(Modifier.fillMaxWidth().padding(start = 56.dp, end = 40.dp, top = 4.dp, bottom = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(tr(R.string.name), Modifier.weight(1f), style = style, color = c)
        if (settings.showDetails) {
            Text(tr(R.string.size), Modifier.width(SIZE_COLUMN), style = style, color = c, textAlign = TextAlign.End)
            Text(tr(R.string.date), Modifier.width(DATE_COLUMN), style = style, color = c, textAlign = TextAlign.End)
        }
    }
    androidx.compose.material3.HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
}
