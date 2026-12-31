package org.curodav.design

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** Each app finds its own newest APK (D52), in its own release or in a shared one from before. */
class ReleaseTest {
    private fun rel(title: String, vararg apks: String) =
        CurodavUpdates.Published(title, "https://github.com/x/releases/$title", apks.map { it to "https://dl/$it" })

    private val releases = listOf(
        rel("Curodesk 6.26.1231"),                                                // a web release, no APKs
        rel("Music 5.6.0.0 Ephesus", "curo-sound-5.6.0.0.apk"),
        rel("4.6.0.0 Delphi", "curo-mini-4.6.0.0.apk", "curo-sound-4.6.0.0.apk", "curo-plack-4.6.0.0.apk", "curo-finn-4.6.0.0.apk"),
        rel("Library 6.6.0.0 Focșani", "curo-plack-6.6.0.0.apk"),
        rel("3.6.0.0 Callatis", "curo-mini-3.6.0.0.apk", "curo-plack-3.6.0.0-debug.apk"),
    )

    @Test fun eachAppGetsItsOwnNewest() {
        assertEquals("5.6.0.0", CurodavUpdates.newest(releases, "sound")?.version?.text)
        assertEquals("Music 5.6.0.0 Ephesus", CurodavUpdates.newest(releases, "sound")?.title)
        assertEquals("https://dl/curo-sound-5.6.0.0.apk", CurodavUpdates.newest(releases, "sound")?.link)
        // Mini did not change after the shared release 4: no newer Mini is offered because Music moved on.
        assertEquals("4.6.0.0", CurodavUpdates.newest(releases, "mini")?.version?.text)
        assertEquals("6.6.0.0", CurodavUpdates.newest(releases, "plack")?.version?.text)
        // Movies is plack's flavour but its own app: Library's release is not Movies' update.
        assertEquals("4.6.0.0", CurodavUpdates.newest(releases, "finn")?.version?.text)
        assertNull(CurodavUpdates.newest(releases, "purse"))
        assertNull(CurodavUpdates.newest(releases, ""))
    }

    @Test fun onlyThisAppsSignedApkCounts() {
        assertEquals("5.6.0.0", CurodavUpdates.apkVersion("curo-sound-5.6.0.0.apk", "sound")?.text)
        assertNull(CurodavUpdates.apkVersion("curo-sound-5.6.0.0-debug.apk", "sound"))
        assertNull(CurodavUpdates.apkVersion("curo-sound-5.6.0.0-unsigned.apk", "sound"))
        assertNull(CurodavUpdates.apkVersion("curo-finn-4.6.0.0.apk", "plack"))
        assertNull(CurodavUpdates.apkVersion("curo-sound-6.26.1231.apk", "sound"))  // three parts: not an app version
        assertNull(CurodavUpdates.apkVersion("curo-sound-5.6.0.0.zip", "sound"))
    }
}
