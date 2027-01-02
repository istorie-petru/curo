package org.curodav.sound.music

import android.content.Context
import androidx.media3.common.util.UnstableApi
import androidx.media3.database.StandaloneDatabaseProvider
import androidx.media3.datasource.DataSource
import androidx.media3.datasource.cache.CacheDataSource
import androidx.media3.datasource.cache.LeastRecentlyUsedCacheEvictor
import androidx.media3.datasource.cache.SimpleCache
import java.io.File

/**
 * Streamed songs are kept on the phone as they play (QA-13), so a replay, a seek back or the next time through an album
 * is not downloaded again. Only what comes over the network passes through it; songs downloaded for offline and files on
 * the phone are read as they are. The least recently played go first once it holds [LIMIT_BYTES]; it lives in the app's
 * cache folder, which Android may empty when space runs low.
 */
@UnstableApi
object SongCache {
    const val LIMIT_BYTES = 512L * 1024 * 1024

    @Volatile private var cache: SimpleCache? = null

    /** One cache for the whole process: a folder can have only one SimpleCache open at a time. */
    fun get(context: Context): SimpleCache = cache ?: synchronized(this) {
        cache ?: SimpleCache(File(context.applicationContext.cacheDir, "songs"), LeastRecentlyUsedCacheEvictor(LIMIT_BYTES),
            StandaloneDatabaseProvider(context.applicationContext)).also { cache = it }
    }

    /** What reads from the network: the kept copy when there is one, else the server, keeping what it sends. */
    fun over(context: Context, network: DataSource.Factory): DataSource.Factory =
        CacheDataSource.Factory().setCache(get(context)).setUpstreamDataSourceFactory(network)
            .setFlags(CacheDataSource.FLAG_IGNORE_CACHE_ON_ERROR)
}
