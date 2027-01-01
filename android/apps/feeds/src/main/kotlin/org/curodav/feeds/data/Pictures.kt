package org.curodav.feeds.data

/** Pictures of the feeds always come through Curo (feedItemPicture, feedPicture), so the sites never see the phone. */
object Pictures {
    private fun part(text: String) = java.net.URLEncoder.encode(text, "UTF-8").replace("+", "%20")

    /** The nth picture of an article, or the feed's own picture when [n] is below 0. */
    fun url(server: String, uid: String, n: Int): String {
        val base = server.trimEnd('/') + "/api/v1/feeds/"
        return if (n < 0) base + part(uid) + "/picture" else base + "items/" + part(uid) + "/pictures/" + n
    }

    /** The file ending a picture's bytes call for, for handing it to another app. */
    fun extension(data: ByteArray): String = when {
        data.size > 3 && data[0] == 0x89.toByte() && data[1] == 0x50.toByte() -> "png"
        data.size > 3 && data[0] == 0x47.toByte() && data[1] == 0x49.toByte() -> "gif"
        data.size > 12 && data[0] == 0x52.toByte() && data[8] == 0x57.toByte() -> "webp"
        else -> "jpg"
    }
}
