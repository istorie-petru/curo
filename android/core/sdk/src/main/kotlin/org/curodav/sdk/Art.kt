package org.curodav.sdk

import org.curodav.sdk.api.ArtItem

/*
 * Art's calls and types are the generated client's (`client.api.artCollection()`, org.curodav.sdk.api.ArtItem and the rest).
 * What stays here are the addresses the picture loader fetches, which are no calls (Art, the phone's Pineart, Curo 6).
 */

/** `size` 480 for walls, 1600 for the screen, 0 for the original. `version` keeps a changed file out of the cache. */
fun CurodavClient.artImageUrl(uid: String, version: String, size: Int) = url("media/art/items/$uid/image") + "?size=$size&v=$version"

fun CurodavClient.pictureUrl(picture: ArtItem, size: Int) = artImageUrl(picture.uid, picture.version, size)
