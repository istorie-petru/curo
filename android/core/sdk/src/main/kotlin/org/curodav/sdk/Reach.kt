package org.curodav.sdk

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * The one way every app learns the server cannot be reached: no network, a timeout, an unknown name, a tunnel or proxy that answers
 * 502, 503, 504 or 520 to 530 for a server that is down, or a web page where the app expects JSON (Cloudflare's own pages). It is an
 * [java.io.IOException], so every place that already treats a lost connection as offline treats these the same way.
 */
class ServerUnreachable(val status: Int = 0) : java.io.IOException(CALM_UNREACHABLE)

const val CALM_UNREACHABLE = "Server can't be reached"

object Reach {
    /** The answers of a proxy or tunnel standing in for a server that is down; the server itself never sends these. */
    fun unreachableStatus(code: Int) = code in 502..504 || code in 520..530

    /** A web page where JSON was expected: a tunnel's or captive portal's page, never the server's own answer. */
    fun isPage(contentType: String?) = contentType?.substringBefore(';')?.trim()?.lowercase() in setOf("text/html", "application/xhtml+xml")

    /** Paths that hand back a file as it is, so a web page there may be the file itself. */
    fun servesFiles(path: String) = path.contains("/api/v1/files/content")

    /** Whether an answer stands for a server that cannot be reached. */
    fun unreachable(code: Int, contentType: String?, path: String) = unreachableStatus(code) || (isPage(contentType) && !servesFiles(path))
}

/**
 * Whether this app's server answered the last time anyone asked, for the whole process: the status strip of every app shows the
 * calm offline line from it, also while pages are read from the kept answers ([ResponseCache]).
 */
object ServerReach {
    private val _unreachable = MutableStateFlow(false)
    val unreachable: StateFlow<Boolean> = _unreachable.asStateFlow()
    /** Counts every answer the server really gave, so a page can retry on the first one after a quiet spell. */
    private val _answers = MutableStateFlow(0L)
    val answers: StateFlow<Long> = _answers.asStateFlow()

    fun answered() { _unreachable.value = false; _answers.value = _answers.value + 1 }
    fun lost() { _unreachable.value = true }
}

/** The one short line a person sees for a failure: never an HTTP code, an exception's text or a web page. */
fun calmText(e: Throwable, fallback: String = "Something went wrong"): String = when {
    e is java.io.IOException -> CALM_UNREACHABLE
    e is ApiException && e.status == 401 -> "The server did not accept the token"
    e is ApiException -> serverSays(e.message.orEmpty()) ?: fallback
    else -> fallback
}

/** The server's own short reason from a JSON error (`message`, `detail` or `error`), when it gave one in words. */
fun serverSays(body: String): String? {
    if (Reach.isPage(if (body.trimStart().startsWith("<")) "text/html" else null)) return null
    val found = Regex("\"(?:message|detail)\"\\s*:\\s*\"([^\"]{1,160})\"").find(body)?.groupValues?.get(1) ?: return null
    // A machine word like "not_found" says nothing to a person.
    return found.takeIf { it.contains(' ') }
}
