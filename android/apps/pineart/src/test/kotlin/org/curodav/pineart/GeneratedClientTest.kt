package org.curodav.pineart

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.curodav.pineart.data.Logic
import org.curodav.sdk.api.ArtItemBody
import org.junit.Assert.assertEquals
import org.junit.Test

/** The generated client's bodies send what the hand-written calls sent, and a copy kept by the older version still reads. */
class GeneratedClientTest {
    private val json = Json { ignoreUnknownKeys = true; coerceInputValues = true }

    @Test fun `an emptied description, source or keyword list is sent as cleared`() {
        val body = json.parseToJsonElement(json.encodeToString(ArtItemBody.serializer(), ArtItemBody(title = "Sea", description = "", source_url = "", tags = emptyList()))).jsonObject
        assertEquals("\"\"", body["description"].toString())
        assertEquals("\"\"", body["source_url"].toString())
        assertEquals("[]", body["tags"].toString())
    }

    @Test fun `a copy kept by the older version still reads`() {
        val art = Logic.read(json, """{"items":[{"uid":"p","title":"Sea","width":800,"height":600,"tags":["blue"],"versions":[{"uid":"v"}]},{"uid":"q"}],
            "boards":[{"uid":"b","name":"Blue","query":["blue"]},{"uid":"c","name":"All","match_mode":"all"}],"keywords":[{"name":"blue","sensitive":false}],
            "links":[{"uid":"l","title":"Site"}],"profile":{"display_name":"Me","avatar":"p"},"trash":[{"uid":"t"}],"cursor":"x"}""")
        assertEquals(listOf(800L, 1L), art.items.map { it.width })
        assertEquals(1L, art.items.first().versions.single().height)
        assertEquals(listOf("any", "all"), art.boards.map { it.match_mode })
        assertEquals("Me", art.profile.display_name)
        assertEquals("p", art.profile.avatar)
        assertEquals(1L, art.trash.single().width)
        assertEquals("x", art.cursor)
    }
}
