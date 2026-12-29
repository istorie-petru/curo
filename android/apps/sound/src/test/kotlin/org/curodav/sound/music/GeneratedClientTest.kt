package org.curodav.sound.music

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import org.curodav.sdk.Rules
import org.curodav.sdk.api.MusicPlaylists
import org.curodav.sdk.api.MusicTracks
import org.curodav.sdk.api.PlaylistBody
import org.curodav.sdk.body
import org.curodav.sdk.kept
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Test

/** The generated client's answers become what Sound keeps, and its bodies send what the hand-written calls sent. */
class GeneratedClientTest {
    private val json = Json { ignoreUnknownKeys = true; coerceInputValues = true }
    private fun sent(body: PlaylistBody) = json.parseToJsonElement(json.encodeToString(PlaylistBody.serializer(), body)).jsonObject

    @Test fun `an emptied description is sent as cleared, what is not changed is left out`() {
        val body = sent(Waiting.body(JsonObject(mapOf("description" to JsonPrimitive("")))))
        assertEquals(setOf("description"), body.keys)
        assertEquals("\"\"", body["description"].toString())
    }

    @Test fun `rules send only what is set, sorted by the newest when no order is given`() {
        val body = json.parseToJsonElement(json.encodeToString(org.curodav.sdk.api.MusicRulesBody.serializer(), Rules(genre = "Jazz", year_from = 1990).body())).jsonObject
        assertEquals(setOf("genre", "year_from", "order"), body.keys)
        assertEquals("\"recently_added\"", body["order"].toString())
        assertEquals("1990", body["year_from"].toString())
    }

    @Test fun `the server's answer becomes what Sound keeps, unset rules and an unplayed song as not set`() {
        val tracks = json.decodeFromString(MusicTracks.serializer(), """{"items":[{"uid":"t-7","path":"a.flac","title":"A","plays":3,"last_played":null,"gain":-2.5},
            {"uid":"t-8","path":"b.flac","last_played":"2026-12-20"}],"moved":{"o.flac":"a.flac"},"artist_pictures":{"X":5},"cursor":"c"}""").kept()
        assertEquals("t-7", tracks.items[0].ref)
        assertNull(tracks.items[0].last_played)
        assertEquals("2026-12-20", tracks.items[1].last_played)
        assertEquals(-2.5, tracks.items[0].gain!!, 0.0)
        assertEquals(mapOf("o.flac" to "a.flac"), tracks.moved)
        val lists = json.decodeFromString(MusicPlaylists.serializer(), """{"items":[{"uid":"p","name":"Mine","rules":null,"tracks":["a.flac"]},
            {"uid":"s","name":"Jazz","rules":{"genre":"Jazz","year_from":null,"favourite":false,"limit":50,"order":"title"}}]}""").kept()
        assertNull(lists.items[0].rules)
        assertEquals(Rules(genre = "Jazz", order = "title", limit = 50), lists.items[1].rules)
        assertFalse(lists.items[1].rules!!.favourite == false)
    }
}
