package org.curodav.sdk

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import android.util.Log
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * Keeps the server address and token on the device (private app storage). The token is kept encrypted with a key that lives in
 * the phone's Android Keystore and never leaves it (AN-10). A token kept plain by an older version is encrypted at its first
 * read, and the plain copy goes only once the encrypted one has been read back. Nothing here ever signs the person out:
 * when the Keystore fails, the plain copy is kept and used, and the failure is kept for Settings > Logs.
 */
class ConnectionStore(private val context: Context, private val lock: Lock = Lock.keystore) {
    private val prefs = context.getSharedPreferences(FILE, Context.MODE_PRIVATE)

    fun load(): Connection? {
        val url = prefs.getString("url", null) ?: return null
        val plain = prefs.getString(PLAIN, null)
        val sealed = prefs.getString(SEALED, null)
        if (sealed != null) {
            // Read once per process: the Keystore is asked again only when the kept token changes.
            val token = opened?.takeIf { it.first == sealed }?.second ?: attempt("read") { lock.open(sealed) }?.also { opened = sealed to it }
            if (token != null) { if (plain != null) prefs.edit().remove(PLAIN).apply(); return Connection(url, token) }
            // An encrypted copy that cannot be opened while the plain one is still kept: the plain one is used and encrypted anew.
            plain ?: return null
            prefs.edit().remove(SEALED).commit()
            seal(plain)
            return Connection(url, plain)
        }
        plain ?: return null
        seal(plain)
        return Connection(url, plain)
    }

    fun save(connection: Connection) {
        // The plain copy is written first and taken away only when the encrypted one reads back the same.
        prefs.edit().putString("url", connection.baseUrl).putString(PLAIN, connection.token).remove(SEALED).commit()
        seal(connection.token)
    }

    /** Signing out also drops the answers kept for reading offline. */
    fun clear() { prefs.edit().clear().apply(); ResponseCache.shared?.clear() }

    private fun seal(token: String) {
        val sealed = attempt("write") { lock.seal(token) } ?: return
        prefs.edit().putString(SEALED, sealed).commit()
        if (attempt("check") { lock.open(sealed) } == token) prefs.edit().remove(PLAIN).commit()
        else prefs.edit().remove(SEALED).commit()
    }

    private fun <T> attempt(what: String, block: () -> T): T? = try { block() } catch (e: Exception) {
        runCatching { Log.w("Curo", "The sign-in token could not be ${what}: the plain copy stays in use", e) }
        // Kept for Settings > Logs once per start, not at every read.
        if (!warned) { warned = true; CrashCatcher.keep(context, IllegalStateException("Keystore token $what failed; the plain copy stays in use", e)) }
        null
    }

    /** What encrypts the token: the Android Keystore on a phone; tests give their own. */
    interface Lock {
        fun seal(text: String): String
        fun open(sealed: String): String

        companion object {
            val keystore: Lock = KeystoreLock
        }
    }

    /** AES-GCM with a key made in the Android Keystore for this app, kept there and never exported. */
    private object KeystoreLock : Lock {
        private const val ALIAS = "curodav_token"

        private fun key(): SecretKey {
            val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
            (store.getKey(ALIAS, null) as? SecretKey)?.let { return it }
            return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").apply {
                init(KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).setKeySize(256).build())
            }.generateKey()
        }

        override fun seal(text: String): String {
            val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE, key()) }
            return Base64.encodeToString(cipher.iv + cipher.doFinal(text.toByteArray()), Base64.NO_WRAP)
        }

        override fun open(sealed: String): String {
            val bytes = Base64.decode(sealed, Base64.NO_WRAP)
            val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, bytes, 0, 12)) }
            return String(cipher.doFinal(bytes, 12, bytes.size - 12))
        }
    }

    companion object {
        /** The file and keys; the shared theme listens on [FILE] for a new sign-in. */
        const val FILE = "curodav_connection"
        const val PLAIN = "token"
        const val SEALED = "token_sealed"
        @Volatile private var opened: Pair<String, String>? = null
        @Volatile private var warned = false
    }
}
