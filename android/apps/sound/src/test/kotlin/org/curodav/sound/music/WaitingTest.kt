package org.curodav.sound.music

import org.curodav.sdk.Change
import org.curodav.sdk.Playlist
import org.curodav.sdk.Playlists
import org.curodav.sdk.Track
import org.junit.Assert.assertEquals
import org.junit.Test

/** AN-11: likes and playlist changes made offline show at once over the server's last lists. */
class WaitingTest {
    private fun change(kind: String, key: String, body: kotlinx.serialization.json.JsonObject = kotlinx.serialization.json.JsonObject(emptyMap())) = Change(key + kind, kind, key, body)

    @Test
    fun likesShowOverTheKeptList() {
        val server = listOf(Track(1, "a.flac"), Track(2, "b.flac", favourite = true))
        val shown = Waiting.tracks(server, listOf(change(Waiting.FAVOURITE, "a.flac", Waiting.favourite(true)), change(Waiting.FAVOURITE, "b.flac", Waiting.favourite(false))))
        assertEquals(listOf(true, false), shown.map { it.favourite })
    }

    @Test
    fun playlistChangesApplyInOrder() {
        val server = Playlists(listOf(Playlist("p1", "Road", tracks = listOf("a.flac")), Playlist("p2", "Old")))
        val waiting = listOf(
            change(Waiting.NEW, "p3", Waiting.playlist("Night", tracks = listOf("b.flac"))),
            change(Waiting.CHANGE, "p1", Waiting.playlist(tracks = listOf("a.flac", "c.flac"))),
            change(Waiting.DELETE, "p2"),
        )
        val shown = Waiting.playlists(server, waiting).items
        assertEquals(listOf("p1", "p3"), shown.map { it.uid })
        assertEquals("Road", shown[0].name)
        assertEquals(listOf("a.flac", "c.flac"), shown[0].tracks)
        assertEquals(listOf("b.flac"), shown[1].tracks)
        // Brought back before the removal was even sent: it shows again.
        assertEquals(listOf("p1", "p3", "p2"), Waiting.playlists(server, waiting + change(Waiting.RESTORE, "p2")).items.map { it.uid })
    }
}
