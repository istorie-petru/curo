package org.curodav.design

import android.os.LocaleList
import android.os.Build
import android.app.LocaleManager
import android.app.Activity
import android.content.ContentProvider
import android.content.ContentValues
import android.content.Context
import android.content.res.Configuration
import android.net.Uri
import android.view.ContextThemeWrapper
import androidx.annotation.PluralsRes
import androidx.annotation.StringRes
import java.time.DayOfWeek
import java.time.Month
import java.time.format.DateTimeFormatter
import java.time.format.TextStyle
import java.time.temporal.TemporalAccessor
import java.util.Locale
import org.curodav.sdk.CALM_UNREACHABLE

/*
 * The words of every app (AN-2): English in `values/strings.xml`, Romanian in `values-ro`, as on the web. The language is
 * the account's, like the theme, until this phone chooses its own in Settings, Appearance. A server that does not say which
 * leaves the apps in English, the web's own default.
 *
 * `tr` works anywhere: in a page, a widget, a notification or a background job, none of which share one Context. It reads
 * the language at each call, so never keep its answer in a top-level `val`; write `val x get() = tr(...)`.
 */

/** The languages the apps speak, each under its own name. */
val CurodavLanguages = listOf("en" to "English", "ro" to "Română")

object CurodavWords {
    @Volatile private var app: Context? = null
    @Volatile private var spoken: Pair<String, Context>? = null

    /** Stands in for the resources in plain unit tests, which have no Android. */
    @Volatile var testing: ((id: Int, count: Int?, args: Array<out Any?>) -> String)? = null

    internal fun start(context: Context) { app = context.applicationContext ?: context }

    /** The phone's own choice, else the account's, else English. */
    fun language(prefs: CurodavPrefs): String =
        listOf(prefs.language, prefs.accountLanguage).firstOrNull { chosen -> CurodavLanguages.any { it.first == chosen } } ?: "en"

    /** What dates and names of days are written in. */
    val locale: Locale get() = app?.let { Locale.forLanguageTag(language(CurodavSettingsStore.get(it))) } ?: Locale.ENGLISH

    /** A date in the apps' language. Romanian writes days and months small; a heading that starts with one gets its capital. */
    fun date(date: TemporalAccessor, pattern: String): String =
        DateTimeFormatter.ofPattern(pattern, locale).format(date).replaceFirstChar { it.titlecase(locale) }
    fun day(day: DayOfWeek, style: TextStyle = TextStyle.FULL): String = day.getDisplayName(style, locale).replaceFirstChar { it.titlecase(locale) }
    fun month(month: Month, style: TextStyle = TextStyle.FULL): String = month.getDisplayName(style, locale).replaceFirstChar { it.titlecase(locale) }

    /** Called from an activity's attachBaseContext, so Android's own parts of it (the date picker, a text field's menu) follow too. */
    fun dress(activity: ContextThemeWrapper, base: Context) = activity.applyOverrideConfiguration(only(language(CurodavSettingsStore.get(base))))

    /**
     * Makes the open page again in another language. recreate() keeps the window, and from Android 15 on a kept window puts grey
     * bars around the page, so there Android is told the app's language, which makes it open the page anew by itself.
     */
    internal fun redraw(activity: Activity, language: String) {
        if (Build.VERSION.SDK_INT < 35) return activity.recreate()
        val phone = activity.getSystemService(LocaleManager::class.java)
        val wanted = LocaleList.forLanguageTags(language)
        if (phone.applicationLocales == wanted) activity.recreate() else phone.applicationLocales = wanted
    }

    /** Only the language is named, so everything else still follows the phone. */
    private fun only(language: String) = Configuration().apply { setLocale(Locale.forLanguageTag(language)) }

    private fun context(): Context {
        val base = checkNotNull(app) { "CurodavWords was asked before the app started" }
        val language = language(CurodavSettingsStore.get(base))
        spoken?.let { (known, context) -> if (known == language) return context }
        return base.createConfigurationContext(only(language)).also { spoken = language to it }
    }

    internal fun text(id: Int, args: Array<out Any?>): String =
        testing?.invoke(id, null, args) ?: context().resources.let { if (args.isEmpty()) it.getString(id) else it.getString(id, *args) }

    internal fun count(id: Int, n: Int, args: Array<out Any?>): String =
        testing?.invoke(id, n, args) ?: context().resources.getQuantityString(id, n, *args)
}

/** A text of the app in the language it speaks now. */
fun tr(@StringRes id: Int, vararg args: Any?): String = CurodavWords.text(id, args)

/** A text that counts: "1 task", "2 tasks", "20 de sarcini". The number is the first thing it is given unless others are named. */
fun trn(@PluralsRes id: Int, n: Int, vararg args: Any?): String = CurodavWords.count(id, n, if (args.isEmpty()) arrayOf(n) else args)

/** The name of a colour the web gives by its id, such as `teal`. */
fun colourName(id: String): String = when (id) {
    "red" -> tr(R.string.cd_colour_red)
    "orange" -> tr(R.string.cd_colour_orange)
    "amber" -> tr(R.string.cd_colour_amber)
    "yellow" -> tr(R.string.cd_colour_yellow)
    "green" -> tr(R.string.cd_colour_green)
    "teal" -> tr(R.string.cd_colour_teal)
    "sky" -> tr(R.string.cd_colour_sky)
    "blue" -> tr(R.string.cd_colour_blue)
    "indigo" -> tr(R.string.cd_colour_indigo)
    "purple" -> tr(R.string.cd_colour_purple)
    "pink" -> tr(R.string.cd_colour_pink)
    "brown" -> tr(R.string.cd_colour_brown)
    "slate" -> tr(R.string.cd_colour_slate)
    else -> id.replaceFirstChar { it.uppercase() }
}

/** "Server can't be reached", in the apps' language. */
val CALM_AWAY get() = tr(R.string.cd_server_cant_be_reached)

/** The SDK's one short line for a failure, in the apps' language; the server's own words stay as it sent them. */
fun calmWords(e: Throwable, fallback: String = ""): String = when (val said = org.curodav.sdk.calmText(e, "")) {
    "" -> fallback.ifEmpty { tr(R.string.cd_something_went_wrong) }
    CALM_UNREACHABLE -> CALM_AWAY
    "The server did not accept the token" -> tr(R.string.cd_the_server_did_not_accept_the_token)
    else -> said
}

/** Android makes this before anything else of the app, so the words are there for the first widget or notification. */
class CurodavWordsStart : ContentProvider() {
    override fun onCreate(): Boolean { context?.let(CurodavWords::start); return true }
    override fun query(uri: Uri, projection: Array<out String>?, selection: String?, selectionArgs: Array<out String>?, sortOrder: String?) = null
    override fun getType(uri: Uri) = null
    override fun insert(uri: Uri, values: ContentValues?) = null
    override fun delete(uri: Uri, selection: String?, selectionArgs: Array<out String>?) = 0
    override fun update(uri: Uri, values: ContentValues?, selection: String?, selectionArgs: Array<out String>?) = 0
}
