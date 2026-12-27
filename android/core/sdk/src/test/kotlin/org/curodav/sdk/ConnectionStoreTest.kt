package org.curodav.sdk

import android.content.Context
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/** The token kept encrypted, an older plain one moved over, and nobody signed out when the Keystore fails (AN-10). */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class ConnectionStoreTest {
    private val context: Context = org.robolectric.RuntimeEnvironment.getApplication()
    private val prefs get() = context.getSharedPreferences(ConnectionStore.FILE, Context.MODE_PRIVATE)

    /** Reversible and plainly not the token, like the Keystore's answer. */
    private val working = object : ConnectionStore.Lock {
        override fun seal(text: String) = "sealed:" + text.reversed()
        override fun open(sealed: String) = sealed.removePrefix("sealed:").reversed()
    }
    private val broken = object : ConnectionStore.Lock {
        override fun seal(text: String): String = throw java.security.KeyStoreException("no keystore")
        override fun open(sealed: String): String = throw javax.crypto.AEADBadTagException("bad")
    }
    /** Seals, but what it seals does not read back. */
    private val garbling = object : ConnectionStore.Lock {
        override fun seal(text: String) = "x"
        override fun open(sealed: String) = "something else"
    }

    @Before fun empty() { prefs.edit().clear().commit() }

    @Test fun `a saved token is kept only encrypted and reads back`() {
        ConnectionStore(context, working).save(Connection("https://home.example", "cdv_secret"))
        assertNull(prefs.getString(ConnectionStore.PLAIN, null))
        assertTrue(prefs.getString(ConnectionStore.SEALED, null)!!.startsWith("sealed:"))
        assertEquals(Connection("https://home.example", "cdv_secret"), ConnectionStore(context, working).load())
    }

    @Test fun `a plain token from an older version is moved over at its first read`() {
        prefs.edit().putString("url", "https://home.example").putString(ConnectionStore.PLAIN, "cdv_old").commit()
        assertEquals("cdv_old", ConnectionStore(context, working).load()?.token)
        assertNull(prefs.getString(ConnectionStore.PLAIN, null))
        assertEquals("cdv_old", ConnectionStore(context, working).load()?.token)
    }

    @Test fun `with no keystore the plain token stays and is used`() {
        prefs.edit().putString("url", "https://home.example").putString(ConnectionStore.PLAIN, "cdv_old").commit()
        assertEquals("cdv_old", ConnectionStore(context, broken).load()?.token)
        assertEquals("cdv_old", prefs.getString(ConnectionStore.PLAIN, null))
        ConnectionStore(context, broken).save(Connection("https://home.example", "cdv_new"))
        assertEquals("cdv_new", ConnectionStore(context, broken).load()?.token)
    }

    @Test fun `a seal that does not read back keeps the plain copy`() {
        ConnectionStore(context, garbling).save(Connection("https://home.example", "cdv_new"))
        assertEquals("cdv_new", prefs.getString(ConnectionStore.PLAIN, null))
        assertNull(prefs.getString(ConnectionStore.SEALED, null))
        assertEquals("cdv_new", ConnectionStore(context, garbling).load()?.token)
    }

    @Test fun `an encrypted token that cannot be opened falls back to a plain copy still kept`() {
        prefs.edit().putString("url", "https://home.example").putString(ConnectionStore.PLAIN, "cdv_old").putString(ConnectionStore.SEALED, "sealed:unreadable").commit()
        assertEquals("cdv_old", ConnectionStore(context, broken).load()?.token)
        assertNotNull(prefs.getString(ConnectionStore.PLAIN, null))
    }

    @Test fun `an unreadable encrypted copy is made anew from the plain one`() {
        prefs.edit().putString("url", "https://home.example").putString(ConnectionStore.PLAIN, "cdv_old").putString(ConnectionStore.SEALED, "sealed:x\u0000broken").commit()
        val unreadableOnce = object : ConnectionStore.Lock {
            override fun seal(text: String) = working.seal(text)
            override fun open(sealed: String) = if (sealed.contains("broken")) throw javax.crypto.AEADBadTagException("bad") else working.open(sealed)
        }
        assertEquals("cdv_old", ConnectionStore(context, unreadableOnce).load()?.token)
        assertNull(prefs.getString(ConnectionStore.PLAIN, null))
        assertEquals("cdv_old", ConnectionStore(context, unreadableOnce).load()?.token)
    }

    @Test fun `signing out leaves nothing`() {
        ConnectionStore(context, working).save(Connection("https://home.example", "cdv_secret"))
        ConnectionStore(context, working).clear()
        assertNull(ConnectionStore(context, working).load())
    }
}
