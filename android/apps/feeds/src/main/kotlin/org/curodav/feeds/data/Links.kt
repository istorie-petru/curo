package org.curodav.feeds.data

import org.curodav.sdk.api.LinkBody

object Links {
    /**
     * A link's fields as sent. The server keeps a field left out and takes "" as cleared, so an emptied title or note goes
     * as "", and an emptied keyword list as []. A new link with no title
     * leaves it out, so the server takes the page's own.
     */
    fun body(address: String, title: String, keywords: List<String>, note: String, new: Boolean = false) =
        LinkBody(url = address, title = title.takeUnless { new && it.isEmpty() }, note = note, keywords = keywords)
}
