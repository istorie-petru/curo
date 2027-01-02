package org.curodav.sound.music

import android.net.Uri
import androidx.media3.common.C
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.BaseDataSource
import androidx.media3.datasource.DataSource
import androidx.media3.datasource.DataSpec
import androidx.test.core.app.ApplicationProvider
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/** QA-13: a streamed song played a second time comes from the phone, not the server. */
@UnstableApi
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class SongCacheTest {
    private val song = ByteArray(40_000) { (it % 251).toByte() }
    private var fetched = 0

    /** The server: sends the song and counts how often it was asked. */
    private inner class Server : BaseDataSource(true) {
        private var uri: Uri? = null
        private var at = 0
        private var left = 0
        override fun open(dataSpec: DataSpec): Long {
            fetched++
            uri = dataSpec.uri
            at = dataSpec.position.toInt()
            left = song.size - at
            return left.toLong()
        }
        override fun read(buffer: ByteArray, offset: Int, length: Int): Int {
            if (left == 0) return C.RESULT_END_OF_INPUT
            val n = minOf(length, left)
            System.arraycopy(song, at, buffer, offset, n)
            at += n; left -= n
            return n
        }
        override fun getUri(): Uri? = uri
        override fun close() { uri = null }
    }

    private fun play(source: DataSource.Factory): ByteArray {
        val reading = source.createDataSource()
        reading.open(DataSpec(Uri.parse("https://curo.example/api/v1/media/music/tracks/t1/stream")))
        val out = java.io.ByteArrayOutputStream()
        val buffer = ByteArray(8192)
        while (true) {
            val n = reading.read(buffer, 0, buffer.size)
            if (n == C.RESULT_END_OF_INPUT) break
            out.write(buffer, 0, n)
        }
        reading.close()
        return out.toByteArray()
    }

    @Test fun aSongPlayedTwiceIsFetchedFromTheServerOnce() {
        val source = SongCache.over(ApplicationProvider.getApplicationContext(), DataSource.Factory { Server() })
        assertArrayEquals(song, play(source))
        assertArrayEquals(song, play(source))
        assertEquals(1, fetched)
    }
}
