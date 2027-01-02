package org.curodav.plack

import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onRoot
import androidx.test.core.app.ApplicationProvider
import com.github.takahirom.roborazzi.captureRoboImage
import org.curodav.design.CurodavTheme
import org.curodav.design.Smoke
import org.curodav.design.ThemeMode
import org.curodav.sdk.BookFile
import org.curodav.sdk.MediaItem
import org.curodav.sdk.VideoFile
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/**
 * The pages D21 changed, drawn with a made-up library (no server): Browse with a series as one tile, Collections, a series
 * and a show laid out like albums. Each build draws its own app's pages (Curoread or Curofinn) under build/outputs/roborazzi.
 */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w411dp-h891dp-xxhdpi")
class PartShotsTest {
    @get:Rule val compose = createComposeRule()
    @Before fun connect() = Smoke.connect()

    private val epub = listOf(BookFile("e", "EPUB"))
    private val books = listOf(
        MediaItem("b1", "book", "Istorie și mit", authors = listOf("Lucian Boia"), files = epub, read_fraction = 0.42, read_at = "2026-12-20", status = "current"),
        MediaItem("b2", "book", "Marco Polo", authors = listOf("Laurence Bergreen"), files = epub, status = "finished"),
        MediaItem("m1", "manga", "Berserk 1", series = "Berserk", volume = "1", files = epub, status = "finished", read_fraction = 1.0),
        MediaItem("m2", "manga", "Berserk 2", series = "Berserk", volume = "2", files = epub, read_fraction = 0.3, read_at = "2026-12-24"),
        MediaItem("m3", "manga", "Berserk 4", series = "Berserk", volume = "4", files = epub),
        MediaItem("c1", "comic", "Maus", authors = listOf("Art Spiegelman"), files = epub),
        MediaItem("n1", "book", "No file yet"),
    )
    private val shows = listOf(
        MediaItem("t1", "tv", "Suits", verb = "watch", year = "2011", status = "current"),
        MediaItem("f1", "film", "Dune", verb = "watch", year = "2021"),
        MediaItem("a1", "anime", "Frieren", verb = "watch", year = "2023"),
    )
    private val episodes = (1..2).flatMap { s -> (1..4).map { e ->
        VideoFile(s * 10 + e, "episode", "", "Suits", s, e, duration = 2640.0, watched = s == 1, position = if (s == 2 && e == 1) 900.0 else 0.0, entry = "t1",
            uid = "v$s-$e") } }  // rows are keyed by uid (MG-4)

    private fun shoot(name: String, state: MediaState, dark: Boolean = false, page: @androidx.compose.runtime.Composable (MediaState, MediaViewModel) -> Unit) {
        val model = MediaViewModel(ApplicationProvider.getApplicationContext())
        compose.setContent { CurodavTheme(mode = if (dark) ThemeMode.Dark else ThemeMode.Light, app = Part.app) { page(state, model) } }
        compose.mainClock.advanceTimeBy(500)
        compose.onRoot().captureRoboImage("build/outputs/roborazzi/${Part.key}-$name.png")
    }

    private fun state() = if (Part.watches) MediaState(items = shows, read = true, withVideos = setOf("t1", "f1"), watched = setOf("t1"), videos = "t1" to episodes)
        else MediaState(items = books, read = true)

    @Test fun browse() = shoot("browse", state()) { s, m -> LibraryTab(s, m) }
    @Test fun browseDark() = shoot("browse-dark", state(), dark = true) { s, m -> LibraryTab(s, m) }
    @Test fun collections() = shoot("collections", state()) { s, m -> CollectionsTab(s, m) }
    @Test fun album() = if (Part.watches) shoot("show", state()) { s, m -> ShowScreen("t1", s, m) } else shoot("series", state()) { s, m -> SeriesScreen("Berserk", s, m) }
    @Test fun albumDark() = if (Part.watches) shoot("show-dark", state(), dark = true) { s, m -> ShowScreen("t1", s, m) } else shoot("series-dark", state(), dark = true) { s, m -> SeriesScreen("Berserk", s, m) }
    @Test fun home() = shoot("home", state()) { s, m -> HomeTab(s, m) }
}
