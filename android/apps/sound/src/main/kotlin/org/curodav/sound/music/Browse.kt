package org.curodav.sound.music

import org.curodav.design.CurodavPage
import org.curodav.design.CurodavSheet
import org.curodav.design.CurodavSearchBar
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.material3.AssistChip
import androidx.compose.material.icons.filled.History
import androidx.compose.ui.platform.LocalContext
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.automirrored.filled.PlaylistAdd
import androidx.compose.material.icons.automirrored.filled.QueueMusic
import androidx.compose.material.icons.automirrored.filled.Sort
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Album
import androidx.compose.material.icons.filled.Category
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.DownloadDone
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.MusicNote
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Shuffle
import androidx.compose.material.icons.outlined.Timer
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Button
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.material.icons.filled.Pause
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.runtime.derivedStateOf
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.media3.common.util.UnstableApi
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavSpacing
import org.curodav.design.curodavPress
import org.curodav.design.tr
import org.curodav.sdk.Rules
import org.curodav.sdk.Track
import org.curodav.sdk.playlistPictureUrl
import org.curodav.sound.LocalCovers
import org.curodav.sound.R

/** The header's search on every main page; Search types it in place, the other pages open Search. */
internal val SEARCH_HINT get() = tr(R.string.search_hint)

internal val NO_MUSIC get() = tr(R.string.no_music)

/** Search: artists, albums and songs together, or one kind alone. */
@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@UnstableApi
@Composable
fun SearchPage(state: MusicState, model: MusicViewModel, current: String?) {
    var query by rememberSaveable { mutableStateOf("") }
    var kind by rememberSaveable { mutableStateOf("All") }
    val open = LocalOpen.current
    val found = remember(state.tracks, query) { Music.search(state.tracks, query) }
    val context = LocalContext.current
    val kept = remember { context.getSharedPreferences("searches", android.content.Context.MODE_PRIVATE) }
    var recent by remember { mutableStateOf(kept.getString("recent", "").orEmpty().split('\n').filter { it.isNotBlank() }) }
    fun keepSearches(next: List<String>) { recent = next; kept.edit().putString("recent", next.joinToString("\n")).apply() }
    // A search is remembered when something it found is used.
    fun used() { val q = query.trim(); if (q.isNotEmpty()) keepSearches((listOf(q) + recent.filterNot { it.equals(q, true) }).take(6)) }
    val genres = remember(state.tracks) { Music.genres(state.tracks).filter { it.title != tr(R.string.no_genre) }.sortedByDescending { it.tracks.size }.take(12) }
    Column(Modifier.fillMaxSize()) {
        org.curodav.design.CurodavHeader(query, { query = it }, SEARCH_HINT, chips = {
            listOf("All" to tr(R.string.all), "Artists" to tr(R.string.artists), "Albums" to tr(R.string.albums), "Songs" to tr(R.string.songs_2)).forEach { (id, name) -> org.curodav.design.CurodavChip(name, kind == id) { kind = id } }
        })
        CurodavPage(state.page, model::refresh, tr(R.string.your_music)) {
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PageEnd) {
            if (query.isNotBlank() && found.empty) item { CurodavEmpty(tr(R.string.nothing_matches), Modifier.fillMaxWidth()) }
            if (query.isBlank()) {
                if (recent.isNotEmpty()) {
                    item { SectionTitle(tr(R.string.recent_searches)) }
                    items(recent, key = { "recent:$it" }) { q ->
                        Line(q, "", { query = q }, { Icon(Icons.Filled.History, null, tint = MaterialTheme.colorScheme.onSurfaceVariant) },
                            trailing = { IconButton({ keepSearches(recent - q) }) { Icon(Icons.Filled.Close, tr(R.string.forget, q)) } })
                    }
                }
                if (genres.isNotEmpty()) {
                    item { SectionTitle(tr(R.string.genres)) }
                    item {
                        FlowRow(Modifier.padding(horizontal = CurodavSpacing.Lg), horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                            genres.forEach { g -> AssistChip({ open(g.key) }, { Text(g.title) }) }
                        }
                    }
                }
                return@LazyColumn
            }
            val all = kind == "All"
            fun some(size: Int, few: Int) = if (all) minOf(size, few) else size
            if (all || kind == "Artists") {
                if (all && found.artists.isNotEmpty()) item { SectionTitle(tr(R.string.artists), if (found.artists.size > 3) ({ kind = "Artists" }) else null) }
                items(found.artists.take(some(found.artists.size, 3)), key = { it.key }) { g ->
                    Line(g.title, tr(R.string.artist), { used(); open(g.key) }, { ArtistArt(g.title, g.tracks, Modifier.size(48.dp), 120) })
                }
            }
            if (all || kind == "Albums") {
                if (all && found.albums.isNotEmpty()) item { SectionTitle(tr(R.string.albums), if (found.albums.size > 3) ({ kind = "Albums" }) else null) }
                items(found.albums.take(some(found.albums.size, 3)), key = { it.key }) { g ->
                    Line(g.title, listOf(g.subtitle, Music.year(g)).filter { it.isNotEmpty() }.joinToString(" · "), { used(); open(g.key) }, { Art(g.cover, Modifier.size(48.dp), 120) })
                }
            }
            if (all || kind == "Songs") {
                if (all && found.songs.isNotEmpty()) item { SectionTitle(tr(R.string.songs_2), if (found.songs.size > 5) ({ kind = "Songs" }) else null) }
                val songs = found.songs.take(some(found.songs.size, 5))
                itemsIndexed(songs, key = { _, t -> t.path }) { i, t -> SongRow(t, model, t.path == current, { used(); model.player.play(found.songs.map { it.path }, i) }) }
            }
        }
        }
    }
}

/** The library: the ways into the music. */
@OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)
@Composable
fun LibraryPage(state: MusicState, model: MusicViewModel, all: (String) -> Unit, search: () -> Unit) {
    val artists = remember(state.tracks) { state.tracks.map(Music::owner).distinct().size }
    val albums = remember(state.tracks) { Music.albums(state.tracks).size }
    val genres = remember(state.tracks) { state.tracks.map { it.genre.ifBlank { tr(R.string.no_genre) } }.distinct().size }
    val kept = remember(state.files, state.tracks) { state.tracks.count { model.store.kept(it) } }
    Column(Modifier.fillMaxSize()) {
    org.curodav.design.CurodavHeader(SEARCH_HINT, search)
    CurodavPage(state.page, model::refresh, tr(R.string.your_music)) {
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = CurodavSpacing.Xl * 2)) {
            val rows: List<Pair<Triple<String, String, ImageVector>, String>> = listOf(
                Triple(tr(R.string.artists), "$artists", Icons.Filled.Mic) to "artists", Triple(tr(R.string.albums), "$albums", Icons.Filled.Album) to "albums",
                Triple(tr(R.string.songs_2), "${state.tracks.size}", Icons.Filled.MusicNote) to "songs",
                Triple(tr(R.string.playlists), "${state.playlists.items.size}", Icons.AutoMirrored.Filled.QueueMusic) to "playlists",
                Triple(tr(R.string.favourites), "${state.tracks.count { it.favourite }}", Icons.Filled.Favorite) to "favourites",
                Triple(tr(R.string.genres), "$genres", Icons.Filled.Category) to "genres", Triple(tr(R.string.folders), "", Icons.Filled.Folder) to "folders",
                Triple(tr(R.string.on_this_phone), if (kept == 1) tr(R.string.n_1_song) else tr(R.string.songs, kept), Icons.Filled.Download) to "kept")
            items(rows) { (row, key) ->
                Line(row.first, row.second, { all(key) }, {
                    Box(Modifier.size(48.dp).clip(MaterialTheme.shapes.medium).background(MaterialTheme.colorScheme.surfaceContainer), contentAlignment = Alignment.Center) {
                        Icon(row.third, null, tint = MaterialTheme.colorScheme.primary)
                    }
                }, trailing = { Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, Modifier.padding(end = CurodavSpacing.Md), tint = MaterialTheme.colorScheme.onSurfaceVariant) })
            }
        }
    }
    }
}

/** A page of covers with its own search and order: the artist and the album browsers. */
@Composable
private fun Wall(title: String, groups: List<Music.Group>, round: Boolean, orders: List<Pair<String, (List<Music.Group>) -> List<Music.Group>>>, back: () -> Unit) {
    var searching by rememberSaveable { mutableStateOf(false) }
    var query by rememberSaveable { mutableStateOf("") }
    var order by rememberSaveable { mutableStateOf(0) }
    var menu by remember { mutableStateOf(false) }
    val open = LocalOpen.current
    val shown = remember(groups, query, order) { orders[order].second(groups.filter { query.isBlank() || it.title.contains(query.trim(), true) || !round && it.subtitle.contains(query.trim(), true) }) }
    Column(Modifier.fillMaxSize()) {
        PageTitle(title, back) {
            IconButton({ searching = !searching; if (!searching) query = "" }) { Icon(if (searching) Icons.Filled.Close else Icons.Filled.Search, if (searching) tr(R.string.close_search) else tr(R.string.search)) }
            Box {
                IconButton({ menu = true }) { Icon(Icons.AutoMirrored.Filled.Sort, tr(R.string.order)) }
                DropdownMenu(menu, { menu = false }) { orders.forEachIndexed { i, o -> DropdownMenuItem({ Text(o.first, color = if (i == order) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface) }, { order = i; menu = false }) } }
            }
        }
        if (searching) CurodavSearchBar(query, { query = it }, tr(R.string.find), Modifier.padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Sm))
        if (shown.isEmpty()) { if (groups.isEmpty()) CurodavEmpty(Icons.Filled.MusicNote, NO_MUSIC) else CurodavEmpty(tr(R.string.nothing_matches), Modifier.fillMaxWidth()) }
        else LazyVerticalGrid(GridCells.Adaptive(if (round) 100.dp else 148.dp), Modifier.fillMaxSize(),
            contentPadding = PaddingValues(start = CurodavSpacing.Lg, end = CurodavSpacing.Lg, top = CurodavSpacing.Sm, bottom = CurodavSpacing.Xl * 2),
            horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Lg)) {
            items(shown, key = { it.key }) { g -> Tile(g, round = round) { open(g.key) } }
        }
    }
}

@Composable
fun ArtistsPage(state: MusicState, back: () -> Unit) {
    val artists = remember(state.tracks) { Music.artists(state.tracks) }
    Wall(tr(R.string.artists), artists, true, listOf<Pair<String, (List<Music.Group>) -> List<Music.Group>>>(tr(R.string.name) to { it }, tr(R.string.most_songs) to { l -> l.sortedByDescending { it.tracks.size } }), back)
}

@Composable
fun AlbumsPage(state: MusicState, back: () -> Unit, newest: Boolean = false) {
    val albums = remember(state.tracks) { Music.albums(state.tracks) }
    val orders = listOf<Pair<String, (List<Music.Group>) -> List<Music.Group>>>(tr(R.string.title) to { it }, tr(R.string.artist) to { l -> l.sortedBy { it.subtitle.lowercase() } },
        tr(R.string.newest_added) to { l -> l.sortedByDescending { g -> g.tracks.maxOf { it.added_at } } }, tr(R.string.year) to { l -> l.sortedByDescending { Music.year(it) } })
    Wall(if (newest) tr(R.string.new_in_your_library) else tr(R.string.albums), albums, false, if (newest) listOf(orders[2], orders[0], orders[1], orders[3]) else orders, back)
}

/** An artist: albums first, then singles. */
@UnstableApi
@Composable
fun ArtistPage(name: String, state: MusicState, model: MusicViewModel, current: String?, back: () -> Unit) {
    val (albums, singles) = remember(state.tracks, name) { Music.releases(state.tracks, name) }
    val all = remember(albums, singles) { (albums + singles).flatMap { it.tracks } }
    val open = LocalOpen.current
    var adding by remember { mutableStateOf(false) }
    val list = rememberLazyListState()
    val away by remember { derivedStateOf { list.firstVisibleItemIndex > 0 } }
    Column(Modifier.fillMaxSize()) {
        PageTitle(if (away) name else "", back)
        LazyColumn(Modifier.fillMaxSize(), list, contentPadding = PageEnd) {
            item {
                // Play starts with their most played songs, as on the web (István 2026-12-26); Shuffle takes them all.
                PageHead(name, { ArtistArt(name, all, it, 500) }, all, model, state,
                    facts = listOf(if (all.size == 1) tr(R.string.n_1_song) else tr(R.string.songs, all.size), (albums.size + singles.size).let { n -> if (n == 1) tr(R.string.n_1_album) else tr(R.string.albums_2, n) }),
                    order = remember(all) { Music.popular(all) }) {
                    IconButton({ adding = true }, enabled = all.isNotEmpty()) { Icon(Icons.AutoMirrored.Filled.PlaylistAdd, tr(R.string.add_all_to_a_playlist)) }
                }
            }
            if (albums.isNotEmpty()) { item { SectionTitle(tr(R.string.albums)) }; item { Shelf(albums, subtitle = { Music.year(it) }) } }
            if (singles.isNotEmpty()) {
                item { SectionTitle(tr(R.string.singles)) }
                items(singles, key = { it.key }) { g ->
                    Line(g.title, listOf(if (g.tracks.size == 1) tr(R.string.single) else tr(R.string.songs, g.tracks.size), Music.year(g)).filter { it.isNotEmpty() }.joinToString(" · "),
                        { if (g.tracks.size == 1) model.player.play(listOf(g.tracks[0].path)) else open(g.key) }, { Art(g.cover, Modifier.size(48.dp), 120) },
                        current = g.tracks.any { it.path == current },
                        trailing = { IconButton({ open(g.key) }) { Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, tr(R.string.open, g.title)) } })
                }
            }
        }
    }
    if (adding) AddToPlaylist(model, all.map { it.path }) { adding = false }
}

/** An album, a genre or a collection made from listening: its cover, what to do with it, and the songs. */
@UnstableApi
@Composable
fun GroupPage(key: String, state: MusicState, model: MusicViewModel, current: String?, back: () -> Unit) {
    val collection = if (key.startsWith("collection:")) state.playlists.collections.firstOrNull { it.key == key.removePrefix("collection:") } else null
    val group = if (collection == null) remember(state.tracks, key) { Music.group(state.tracks, key) } else null
    val tracks = collection?.let { Music.named(state.tracks, it.tracks) } ?: group?.tracks.orEmpty()
    val album = key.startsWith("album:")
    val title = collection?.shown ?: group?.title.orEmpty()
    val open = LocalOpen.current
    var adding by remember { mutableStateOf(false) }
    val list = rememberLazyListState()
    val away by remember { derivedStateOf { list.firstVisibleItemIndex > 0 } }
    // The cover and its line, then the play row: above the songs on a phone, beside them on a wide screen.
    val header: @Composable () -> Unit = {
        PageHead(title, {
            if (collection != null) MixArt(collection.name, collection.key, tracks, it, 700, MaterialTheme.shapes.large)
            else Art(group?.cover ?: tracks.firstOrNull { it.has_cover }, it, 700, MaterialTheme.shapes.large)
        }, tracks, model, state,
            link = group?.takeIf { album }?.let { g -> g.subtitle to { open("artist:${g.subtitle}") } },
            facts = listOf(group?.takeIf { album }?.let(Music::year).orEmpty(), if (tracks.size == 1) tr(R.string.n_1_song) else tr(R.string.songs, tracks.size),
                tr(R.string.min, (tracks.sumOf { it.duration } / 60).toInt()), collection?.let { if (it.key == WEEKLY) tr(R.string.new_each_monday) else tr(R.string.counted_from, it.since) }.orEmpty())) {
            IconButton({ adding = true }, enabled = tracks.isNotEmpty()) { Icon(Icons.AutoMirrored.Filled.PlaylistAdd, tr(R.string.add_all_to_a_playlist)) }
            if (collection != null) TextButton({ model.create(collection.name, collection.tracks) }) { Text(tr(R.string.save)) }
        }
    }
    Column(Modifier.fillMaxSize()) {
        androidx.compose.foundation.layout.BoxWithConstraints(Modifier.fillMaxSize()) {
            val split = maxWidth >= 720.dp
            Column(Modifier.fillMaxSize()) {
                PageTitle(if (away && !split) title else "", back)
                androidx.compose.foundation.layout.Row(Modifier.fillMaxSize()) {
                    if (split) Column(Modifier.width(320.dp).fillMaxHeight().padding(top = CurodavSpacing.Lg)) { header() }
                    LazyColumn(Modifier.weight(1f).fillMaxHeight(), list, contentPadding = PageEnd) {
                        if (!split) item { header() }
                        itemsIndexed(tracks, key = { _, t -> t.path }) { i, t ->
                            SongRow(t, model, t.path == current, { model.player.play(tracks.map { it.path }, i) }, number = if (album) t.track.takeIf { it > 0 }?.toString() ?: "·" else null)
                        }
                    }
                }
            }
        }
    }
    if (adding) AddToPlaylist(model, tracks.map { it.path }) { adding = false }
}

/**
 * The top of an artist, album, genre, mix or playlist page, one look for all (István 2026-12-26): the picture (round for an
 * artist), the name, a few words about it, one quiet line (a link such as the album's artist first), then the play row.
 */
@UnstableApi
@Composable
fun PageHead(title: String, picture: @Composable (Modifier) -> Unit, tracks: List<Track>, model: MusicViewModel, state: MusicState,
             link: Pair<String, () -> Unit>? = null, facts: List<String> = emptyList(), about: String = "", order: List<Track> = tracks,
             actions: @Composable () -> Unit = {}) {
    Column(Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg), horizontalAlignment = Alignment.CenterHorizontally) {
        picture(Modifier.width(HeadPicture))
        Text(title, Modifier.padding(top = CurodavSpacing.Lg), style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold,
            textAlign = TextAlign.Center, maxLines = 2, overflow = TextOverflow.Ellipsis)
        if (about.isNotBlank()) Text(about, Modifier.padding(top = CurodavSpacing.Xs), style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant, textAlign = TextAlign.Center, maxLines = 3, overflow = TextOverflow.Ellipsis)
        val line = facts.filter { it.isNotEmpty() }.joinToString(" · ")
        Row(Modifier.padding(top = CurodavSpacing.Xs), verticalAlignment = Alignment.CenterVertically) {
            if (link != null) Text(link.first, Modifier.weight(1f, fill = false).clickable(onClick = link.second), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.primary, maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (line.isNotEmpty()) Text(if (link != null) " · $line" else line, style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
    PlayBar(tracks, model, state, order, actions)
}

private val HeadPicture = 176.dp

/**
 * The row under a header: keep on the phone and other actions at the start, shuffle and play at the end. While what plays came
 * from this page, the big button pauses and goes on instead of starting again.
 */
@UnstableApi
@Composable
fun PlayBar(tracks: List<Track>, model: MusicViewModel, state: MusicState, order: List<Track> = tracks, actions: @Composable () -> Unit = {}) {
    val paths = remember(tracks) { tracks.map { it.path } }
    val playing by model.player.playing.collectAsState()
    val here = remember(playing.queue, playing.path, paths) { Music.playsFrom(playing.queue, playing.path, paths.toSet()) }
    Row(Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Md, vertical = CurodavSpacing.Sm), verticalAlignment = Alignment.CenterVertically) {
        val kept = remember(state.files, paths) { tracks.isNotEmpty() && tracks.all { model.store.kept(it) } }
        IconButton(onClick = { if (kept) model.askRemove(tracks) else model.download(tracks) }, enabled = tracks.isNotEmpty()) {
            Icon(if (kept) Icons.Filled.DownloadDone else Icons.Filled.Download, if (kept) tr(R.string.remove_from_this_phone_2) else tr(R.string.keep_on_this_phone))
        }
        actions()
        if (state.downloading > 0) Text(tr(R.string.left, state.downloading), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Spacer(Modifier.weight(1f))
        IconButton({ model.player.play(paths, shuffle = true) }, enabled = paths.isNotEmpty()) { Icon(Icons.Filled.Shuffle, tr(R.string.shuffle), tint = MaterialTheme.colorScheme.primary) }
        val pause = here && playing.playing
        FilledIconButton({ if (here) model.player.toggle() else model.player.play(order.map { it.path }) }, Modifier.size(52.dp), enabled = paths.isNotEmpty()) {
            Icon(if (pause) Icons.Filled.Pause else Icons.Filled.PlayArrow, if (pause) tr(R.string.pause) else tr(R.string.play), Modifier.size(28.dp))
        }
    }
}

/** A list of songs: all of them, the favourites, or those on the phone. */
@UnstableApi
@Composable
fun SongsPage(kind: String, state: MusicState, model: MusicViewModel, current: String?, back: () -> Unit) {
    val songs = remember(state.tracks, kind, state.files) {
        state.tracks.filter { when (kind) { "favourites" -> it.favourite; "kept" -> model.store.kept(it); else -> true } }.sortedBy { it.title.lowercase() }
    }
    Column(Modifier.fillMaxSize()) {
        PageTitle(when (kind) { "favourites" -> tr(R.string.favourites); "kept" -> tr(R.string.on_this_phone); else -> tr(R.string.songs_2) }, back)
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PageEnd) {
            if (songs.isEmpty()) item {
                when (kind) {
                    "favourites" -> CurodavEmpty(Icons.Filled.Favorite, tr(R.string.songs_you_mark_with_a_heart_show_here))
                    "kept" -> CurodavEmpty(Icons.Filled.Download, tr(R.string.songs_kept_on_this_phone_play_without_the))
                    else -> CurodavEmpty(Icons.Filled.MusicNote, NO_MUSIC)
                }
            } else item { PlayBar(songs, model, state) }
            itemsIndexed(songs, key = { _, t -> t.path }) { i, t -> SongRow(t, model, t.path == current, { model.player.play(songs.map { it.path }, i) }) }
        }
    }
}

@Composable
fun GenresPage(state: MusicState, back: () -> Unit) {
    val genres = remember(state.tracks) { Music.genres(state.tracks) }
    val open = LocalOpen.current
    Column(Modifier.fillMaxSize()) {
        PageTitle(tr(R.string.genres), back)
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PageEnd) {
            items(genres, key = { it.key }) { g -> Line(g.title, g.subtitle, { open(g.key) }, { Art(g.cover, Modifier.size(48.dp), 120) }) }
        }
    }
}

/** The music folder, one level at a time. */
@UnstableApi
@Composable
fun FolderPage(path: String, state: MusicState, model: MusicViewModel, current: String?, back: () -> Unit) {
    val (folders, songs) = remember(state.tracks, path) { Music.inFolder(state.tracks, path) }
    val open = LocalOpen.current
    val under = remember(state.tracks, path) { state.tracks.filter { path.isEmpty() || it.path.startsWith("$path/") }.sortedBy { it.path.lowercase() } }
    Column(Modifier.fillMaxSize()) {
        PageTitle(path.substringAfterLast('/').ifEmpty { tr(R.string.folders) }, back)
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PageEnd) {
            if (under.isEmpty()) item { CurodavEmpty(Icons.Filled.MusicNote, NO_MUSIC) } else item { PlayBar(under, model, state) }
            items(folders, key = { it.key }) { f ->
                Line(f.title, f.subtitle, { open(f.key) }, {
                    Box(Modifier.size(48.dp).clip(MaterialTheme.shapes.medium).background(MaterialTheme.colorScheme.surfaceContainer), contentAlignment = Alignment.Center) {
                        Icon(Icons.Filled.Folder, null, tint = MaterialTheme.colorScheme.primary)
                    }
                })
            }
            itemsIndexed(songs, key = { _, t -> t.path }) { i, t -> SongRow(t, model, t.path == current, { model.player.play(songs.map { it.path }, i) }) }
        }
    }
}

/** The playlists, then what listening made. */
@UnstableApi
@Composable
fun PlaylistsPage(state: MusicState, model: MusicViewModel, back: (() -> Unit)? = null, search: (() -> Unit)? = null) {
    var making by remember { mutableStateOf<String?>(null) }
    val open = LocalOpen.current
    val covers = LocalCovers.current
    LaunchedEffect(Unit) { model.refreshCollections() }
    val byPath = remember(state.tracks) { state.tracks.associateBy { it.path } }
    fun first(paths: List<String>) = paths.firstNotNullOfOrNull { p -> byPath[p]?.takeIf { it.has_cover } }
    @Composable
    fun cell(name: String, songs: String, cover: Track?, picture: String?, key: String, mix: List<Track>? = null, art: String = name) {
        Column(Modifier.curodavPress { open(key) }) {
            if (mix != null) MixArt(art, key.removePrefix("collection:"), mix, Modifier.fillMaxWidth(), 400, MaterialTheme.shapes.large)
            else Art(cover, Modifier.fillMaxWidth(), 400, MaterialTheme.shapes.large, picture)
            Text(name, Modifier.padding(top = 8.dp), style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(songs, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)
        }
    }
    Column(Modifier.fillMaxSize()) {
        // As a tab it has the shared header; opened from the Library it is a page with Back.
        if (search != null) org.curodav.design.CurodavHeader(SEARCH_HINT, search, actions = { IconButton({ making = "choose" }) { Icon(Icons.Filled.Add, tr(R.string.new_playlist)) } })
        else PageTitle(tr(R.string.playlists), back) { IconButton({ making = "choose" }) { Icon(Icons.Filled.Add, tr(R.string.new_playlist)) } }
        CurodavPage(state.page, model::refresh, tr(R.string.your_playlists)) {
        LazyVerticalGrid(GridCells.Adaptive(148.dp), Modifier.fillMaxSize(),
            contentPadding = PaddingValues(start = CurodavSpacing.Lg, end = CurodavSpacing.Lg, top = CurodavSpacing.Sm, bottom = CurodavSpacing.Xl * 2),
            horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Lg)) {
            if (state.playlists.items.isEmpty() && state.playlists.collections.isEmpty()) item(span = { GridItemSpan(maxLineSpan) }) {
                CurodavEmpty(Icons.AutoMirrored.Filled.QueueMusic, tr(R.string.playlists_you_make_show_here), action = tr(R.string.new_playlist)) { making = "choose" }
            }
            items(state.playlists.items, key = { it.uid }) { p ->
                cell(p.name, tr(R.string.songs, p.tracks.size) + if (p.rules != null) tr(R.string.by_rules) else "", first(p.tracks),
                    p.picture.takeIf { it.isNotEmpty() }?.let { covers?.client?.playlistPictureUrl(p) }, "playlist:${p.uid}")
            }
            if (state.playlists.live.isNotEmpty()) item(span = { GridItemSpan(maxLineSpan) }) { Text(tr(R.string.from_your_listening), style = MaterialTheme.typography.titleMedium) }
            items(state.playlists.live, key = { it.key }) { c -> cell(c.shown, tr(R.string.songs, c.tracks.size), null, null, "collection:${c.key}", c.tracks.mapNotNull { byPath[it] }, c.name) }
            // Tops kept when their month or year ended: below the playlists, apart from them (István 2026-12-27).
            if (state.playlists.past.isNotEmpty()) item(span = { GridItemSpan(maxLineSpan) }) { Text(tr(R.string.past_tops), style = MaterialTheme.typography.titleMedium) }
            items(state.playlists.past, key = { it.key }) { c -> cell(c.name, tr(R.string.songs, c.tracks.size), null, null, "collection:${c.key}", c.tracks.mapNotNull { byPath[it] }) }
        }
        }
    }
    when (making) {
        "choose" -> CurodavSheet(tr(R.string.new_playlist), { making = null }) {
            Button({ making = "manual" }, Modifier.fillMaxWidth()) { Text(tr(R.string.choose_songs_yourself)) }
            OutlinedButton({ making = "smart" }, Modifier.fillMaxWidth()) { Text(tr(R.string.fill_it_by_rules)) }
            Spacer(Modifier.height(CurodavSpacing.Xl))
        }
        "manual" -> NameDialog(tr(R.string.new_playlist), "", { making = null }) { model.create(it); making = null }
        "smart" -> RulesSheet(tr(R.string.new_smart_playlist), "", Rules(), { making = null }) { name, rules -> model.create(name, rules = rules); making = null }
    }
}
