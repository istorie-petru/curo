package org.curodav.sdk

import kotlinx.serialization.Serializable
import org.curodav.sdk.api.api

/**
 * The user's one profile, owned by the server. `avatar` and `banner` are the pictures' versions, empty when there is none.
 * `theme` ("nord") and `accent` ("#88c0d0") are the web's look, which the apps follow; empty from a server that does not send them.
 */
@Serializable
data class Profile(val name: String = "", val bio: String = "", val avatar: String = "", val banner: String = "",
                   val theme: String = "", val accent: String = "")

suspend fun CurodavClient.profile(): Profile = reshape(api.profile(), org.curodav.sdk.api.Profile.serializer(), Profile.serializer())

/** `kind` is "avatar" or "banner". */
suspend fun CurodavClient.profilePicture(kind: String, version: String): ByteArray = api.profilePicture(kind, version)

/** Name and picture for a settings page; null when the server cannot be reached or is too old to say. */
suspend fun Connection.person(): Pair<String, ByteArray?>? {
    val client = CurodavClient(this)
    return try {
        val mine = client.profile()
        mine.name to mine.avatar.takeIf { it.isNotEmpty() }?.let { runCatching { client.profilePicture("avatar", it) }.getOrNull() }
    } catch (e: kotlinx.coroutines.CancellationException) {
        throw e
    } catch (e: Exception) {
        null
    } finally {
        client.close()
    }
}
