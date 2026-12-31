package org.curodav.design

import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/*
 * This app's own release (D52): each app has its own number and is released only when it changed, RELEASE.WEB plus a city,
 * such as Music "5.6.0.0 Ephesus" beside Mini "4.6.0.0 Delphi". The root build fills it from release.properties and
 * release-names.txt into the manifest; this file reads it back, checks GitHub once a day for a newer APK of this app, and
 * asks the server which version it runs.
 */

/** A version as written in a tag or a versionName: "6.5.5.0", "v6.5.5.0". Release is the first number, web the other three. */
data class CurodavVersion(val release: Int, val web: List<Int>) : Comparable<CurodavVersion> {
    val text get() = (listOf(release) + web).joinToString(".")
    val webText get() = web.joinToString(".")
    override fun compareTo(other: CurodavVersion): Int {
        if (release != other.release) return release.compareTo(other.release)
        for (i in 0 until maxOf(web.size, other.web.size)) {
            val a = web.getOrElse(i) { 0 }; val b = other.web.getOrElse(i) { 0 }
            if (a != b) return a.compareTo(b)
        }
        return 0
    }

    companion object {
        /** Reads "android-v1.6.0.0", "v6.5.5.0" or "6.5.5.0 Focșani"; null for anything else, such as the server's own tags in the
         *  same repository ("v6.26.1228", three parts). */
        fun parse(text: String): CurodavVersion? {
            val parts = text.trim().removePrefix("android-").removePrefix("v").substringBefore(' ').split('.')
            if (parts.size != 4) return null
            val numbers = parts.map { it.toIntOrNull() ?: return null }
            return CurodavVersion(numbers[0], numbers.drop(1))
        }

        /** A plain server version, "5.5.0"; a development build ("6.0.0-dev") counts as the version it leads to. */
        fun web(text: String): List<Int>? = text.trim().removePrefix("v").substringBefore('-').split('.').takeIf { it.size == 3 }?.map { it.toIntOrNull() ?: return null }

        /** True when [server] ("5.6.0") is at least [needed] ("5.5.0"). Unknown versions count as fine. */
        fun serverIsEnough(server: String, needed: String): Boolean {
            val s = web(server) ?: return true; val n = web(needed) ?: return true
            for (i in 0..2) if (s[i] != n[i]) return s[i] > n[i]
            return true
        }
    }
}

/** This app's release, read from its own manifest. [app] is its key, the one in its APK's name (curo-<app>-<version>.apk). */
class CurodavRelease(val version: String, val build: Long, val codeName: String, val web: String, val minServer: String, val released: String,
                     val app: String = "") {
    /** "6.5.5.0 Focșani". */
    val title get() = if (codeName.isBlank()) version else "$version $codeName"

    companion object {
        fun of(context: Context): CurodavRelease {
            val pm = context.packageManager
            val info = runCatching { pm.getPackageInfo(context.packageName, 0) }.getOrNull()
            val meta = runCatching {
                if (Build.VERSION.SDK_INT >= 33) pm.getApplicationInfo(context.packageName, PackageManager.ApplicationInfoFlags.of(PackageManager.GET_META_DATA.toLong())).metaData
                else @Suppress("DEPRECATION") pm.getApplicationInfo(context.packageName, PackageManager.GET_META_DATA).metaData
            }.getOrNull()
            // A number such as the release "6" comes back as an Int, so read every value as text.
            fun meta(key: String) = meta?.get(key)?.toString().orEmpty()
            val build = if (info == null) 0L else if (Build.VERSION.SDK_INT >= 28) info.longVersionCode else @Suppress("DEPRECATION") info.versionCode.toLong()
            return CurodavRelease(info?.versionName.orEmpty(), build, meta("org.curodav.codename"), meta("org.curodav.web"),
                meta("org.curodav.minserver"), meta("org.curodav.released"), meta("org.curodav.app"))
        }
    }
}

/** What GitHub says about this app's newest APK: its version, the release's title, and the link to the APK. */
data class CurodavUpdate(val version: CurodavVersion, val title: String, val link: String)

object CurodavUpdates {
    // Web releases, every app's own releases and the shared ones before D52 sit in one list: 100 reaches far enough back.
    private const val RELEASES = "https://api.github.com/repos/istorie-petru/curodesk/releases?per_page=100"
    private const val DAY = 24L * 60 * 60 * 1000

    /** The version in an APK's name when it is [app]'s ("curo-sound-5.6.0.0.apk" for sound), else null. A test or unsigned
     *  build ("-debug", "-unsigned") and another app's APK ("curo-finn-…" is not plack's) never count. */
    fun apkVersion(name: String, app: String): CurodavVersion? {
        if (app.isBlank()) return null
        val version = name.removePrefix("curo-$app-").takeIf { it != name && name.endsWith(".apk") }?.removeSuffix(".apk") ?: return null
        return if (version.all { it.isDigit() || it == '.' }) CurodavVersion.parse(version) else null
    }

    /** A published release as the update check reads it: its title, page and attached files (name to download link). */
    data class Published(val title: String, val page: String, val assets: List<Pair<String, String>>)

    /** This app's newest APK among [releases], whatever release carries it: its own (android-sound-v5.6.0.0) or one that
     *  held every app's (android-v4.6.0.0, before D52). Releases without an APK of this app are skipped. */
    fun newest(releases: List<Published>, app: String): CurodavUpdate? = releases.flatMap { r ->
        r.assets.mapNotNull { (name, url) -> apkVersion(name, app)?.let { CurodavUpdate(it, r.title.ifBlank { it.text }, url.ifBlank { r.page }) } }
    }.maxByOrNull { it.version }

    /** Reads GitHub's JSON list of releases, leaving out drafts and pre-releases. */
    fun published(json: String): List<Published> {
        val list = runCatching { JSONArray(json) }.getOrNull() ?: return emptyList()
        return (0 until list.length()).mapNotNull { i ->
            val r = list.optJSONObject(i) ?: return@mapNotNull null
            if (r.optBoolean("draft") || r.optBoolean("prerelease")) return@mapNotNull null
            val assets = r.optJSONArray("assets") ?: JSONArray()
            Published(r.optString("name"), r.optString("html_url"),
                (0 until assets.length()).map { assets.getJSONObject(it) }.map { it.optString("name") to it.optString("browser_download_url") })
        }
    }

    /** This app's newest APK if it is newer than the installed one, asking GitHub at most once a day (the answer is kept
     *  between). The app is the one in this APK's manifest; [app] is only a fallback for a build without it. */
    suspend fun check(context: Context, app: String, force: Boolean = false): CurodavUpdate? = withContext(Dispatchers.IO) {
        val prefs = context.getSharedPreferences("curodav_updates", Context.MODE_PRIVATE)
        val now = System.currentTimeMillis()
        val json = if (!force && now - prefs.getLong("at", 0) < DAY) prefs.getString("json", null) else null
        val body = json ?: runCatching {
            (URL(RELEASES).openConnection() as HttpURLConnection).run {
                connectTimeout = 8000; readTimeout = 8000
                setRequestProperty("Accept", "application/vnd.github+json")
                try { inputStream.bufferedReader().readText() } finally { disconnect() }
            }
        }.getOrNull()?.also { prefs.edit().putString("json", it).putLong("at", now).apply() }
        val release = CurodavRelease.of(context)
        val mine = CurodavVersion.parse(release.version) ?: return@withContext null
        body?.let { newest(published(it), release.app.ifBlank { app }) }?.takeIf { it.version > mine }
    }

    /** When GitHub last answered (milliseconds), or 0 when it never has. */
    fun lastChecked(context: Context): Long = context.getSharedPreferences("curodav_updates", Context.MODE_PRIVATE)
        .let { if (it.getString("json", null) != null) it.getLong("at", 0) else 0L }

    /** The server's own version from /health ("5.5.0"), or empty when it does not say. */
    suspend fun serverVersion(baseUrl: String, context: Context? = null): String = withContext(Dispatchers.IO) {
        if (baseUrl.isBlank()) return@withContext ""
        val asked = runCatching {
            (URL(baseUrl.trimEnd('/') + "/health").openConnection() as HttpURLConnection).run {
                connectTimeout = 6000; readTimeout = 6000
                try { JSONObject(inputStream.bufferedReader().readText()).optString("version") } finally { disconnect() }
            }
        }.getOrDefault("")
        // Without an answer the last known version stays shown.
        if (asked.isEmpty()) return@withContext knownServerVersion(context, baseUrl)
        servers[baseUrl] = asked
        context?.getSharedPreferences("curodav_updates", Context.MODE_PRIVATE)?.edit()?.putString("server:$baseUrl", asked)?.apply()
        asked
    }

    private val servers = java.util.concurrent.ConcurrentHashMap<String, String>()

    /** The server's version as last seen, for the first frame of Settings and About (a quick read of the phone's settings). */
    fun knownServerVersion(context: Context?, baseUrl: String): String =
        servers[baseUrl] ?: context?.getSharedPreferences("curodav_updates", Context.MODE_PRIVATE)?.getString("server:$baseUrl", null)?.also { servers[baseUrl] = it }.orEmpty()
}
