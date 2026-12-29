package org.curodav.sdk

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class PairingTest {
    @Test fun aLinkAsksFirstAndNamesTheServer() = assertEquals(
        PairingLink.Ask("https://curodav.example"), pairingLink(null, "curo://pair?url=https%3A%2F%2Fcurodav.example&token=cdv_a", "sound"))
    @Test fun aConnectedAppRefusesALink() {
        val now = Connection("https://curodav.example", "cdv_a")
        assertEquals(PairingLink.Refuse, pairingLink(now, "curo://pair?url=https%3A%2F%2Fother.example&token=cdv_b", "sound"))
        assertNull(pairingLink(now, "https://other.example", "sound"))
    }
    @Test fun readsThePairingLink() = assertEquals(
        Connection("http://192.168.1.5:8000", "cdv_a-B_9"),
        pairingConnection("curo://pair?url=http%3A%2F%2F192.168.1.5%3A8000&token=cdv_a-B_9"),
    )

    @Test fun refusesAnythingElse() {
        assertNull(pairingConnection("https://example.org"))
        assertNull(pairingConnection("curo://pair?url=file%3A%2F%2F%2Fx&token=cdv_a"))
        assertNull(pairingConnection("curo://pair?url=https%3A%2F%2Fx&token="))
        assertNull(pairingConnection("curo://pair?url=%zz&token=cdv_a"))
    }

    @Test fun aLinkForAllAppsGivesEachAppOnlyItsOwnToken() {
        val link = "curo://pair-all?url=https%3A%2F%2Fcurodav.example&files=cdv_f&notes=cdv_n&sound=cdv_s"
        assertEquals(Connection("https://curodav.example", "cdv_n"), pairingConnection(link, "notes"))
        assertNull(pairingConnection(link, "pineart"))
        assertEquals(mapOf("files" to "cdv_f", "notes" to "cdv_n", "sound" to "cdv_s"), pairingTokens(link))
        assertEquals(Connection("http://192.168.1.5:8000", "cdv_a"), pairingConnection("curo://pair?url=http%3A%2F%2F192.168.1.5%3A8000&token=cdv_a", "notes"))
        assertEquals(emptyMap<String, String>(), pairingTokens("curo://pair?url=x&token=cdv_a"))
    }

    // Art and Movie were missing here (István 2026-12-29): Android hid them, so Connect all never handed them their token.
    @Test fun everyAppIsVisibleToTheOthers() {
        val root = generateSequence(java.io.File("").absoluteFile) { it.parentFile }.first { java.io.File(it, "apps").isDirectory && java.io.File(it, "core").isDirectory }
        val ids = java.io.File(root, "apps").listFiles()!!.mapNotNull { java.io.File(it, "build.gradle.kts").takeIf(java.io.File::exists) }
            .flatMap { Regex("""applicationId = "(org\.curo\.[a-z]+)"""").findAll(it.readText()).map { m -> m.groupValues[1] }.toList() }.toSet()
        val listed = Regex("""<package android:name="([^"]+)"""").findAll(java.io.File(root, "core/sdk/src/main/AndroidManifest.xml").readText()).map { it.groupValues[1] }.toSet()
        assert(ids.containsAll(setOf("org.curo.pineart", "org.curo.finn"))) { ids }
        assertEquals(ids, listed)
    }
}
