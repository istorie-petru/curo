package org.curodav.sdk

/*
 * Reading only what changed. A server listing CHANGES_SINCE takes `since` (the `cursor` of the last answer) on the picture
 * collection, the song index and the library, and answers with `partial` true, the changed and new entries in `items`, and
 * `removed`: the keys of entries gone. A cursor it cannot answer from (too old, a rebuilt index) gets the whole list with
 * `partial` false. Without the feature the calls are never made: the apps read the whole list as before. The calls are
 * [art], [trackIndex] and [mediaCatalogue] with `since`; the typed api (api/ApiCalls.kt) has the same from the contract.
 */

/** The server feature behind the `since` reads, as [serverFeatures] names it. */
const val CHANGES_SINCE = "changes.since"

object Deltas {
    /** The kept list with the changes laid over it: changed entries in place, new ones at the front, removed ones gone. */
    fun <T, K> merge(kept: List<T>, changed: List<T>, removed: kotlin.collections.Collection<K>, key: (T) -> K): List<T> {
        val gone = removed.toSet()
        val fresh = changed.associateBy(key)
        val known = kept.map(key).toSet()
        return changed.filter { key(it) !in known && key(it) !in gone } + kept.filter { key(it) !in gone }.map { fresh[key(it)] ?: it }
    }
}
