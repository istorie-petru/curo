package org.curodav.design

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.ScaffoldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.painter.Painter
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.Dp

/*
 * The screens every Curodav app has in the same shape: connecting to the server, About, and the App part of Settings
 * (appearance, server, about, sign out). Each app passes its name, its mark and what it alone adds, so a fix here reaches all of them.
 */

/** Who an app is: its whole name ("Curosound", "Curodav Mini"), the colour and glyph of its launcher icon, and the libraries it is built with. */
class CurodavAppIdentity(val name: String, val background: Color, val foreground: Painter, val builtWith: String = "Kotlin, Jetpack Compose, Material 3, Ktor (Apache 2.0)") {
    val fullName get() = name
}

/** The app's mark on its squircle, the size of the About and Connect screens unless told otherwise. */
@Composable
fun CurodavAppMark(app: CurodavAppIdentity, size: Dp = CurodavSpacing.Xl * 3) = CurodavBrandMark(app.background, app.foreground, size)

/**
 * Pairing with a server: scan the code from Settings > Connections, or type the address and token. [onScanned] answers whether the
 * text was a pairing for this app; [before] is a step the user must take first, such as switching a module on.
 */
@Composable
fun CurodavConnectScreen(app: CurodavAppIdentity, connecting: Boolean, message: String?, startUrl: String, onScanned: (String) -> Boolean,
                         onConnect: (url: String, token: String) -> Unit, before: String = "") {
    var url by rememberSaveable { mutableStateOf(startUrl) }
    var token by rememberSaveable { mutableStateOf("") }
    Scaffold { pad ->
        Column(Modifier.padding(pad).verticalScroll(rememberScrollState()).padding(CurodavSpacing.Xl), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Md)) {
            CurodavAppMark(app)
            Text(tr(R.string.cd_connect_to_curodav), style = MaterialTheme.typography.headlineMedium)
            Text((if (before.isBlank()) tr(R.string.cd_connect_how) else tr(R.string.cd_connect_how_after, before)) + " " +
                tr(R.string.cd_scan_the_code_open_its_link_on_this_phone, app.name), color = MaterialTheme.colorScheme.onSurfaceVariant)
            CurodavScanButton(tr(R.string.cd_that_code_does_not_connect, app.fullName), !connecting, onScanned)
            OutlinedTextField(url, { url = it }, label = { Text(tr(R.string.cd_server_address)) }, modifier = Modifier.fillMaxWidth(), singleLine = true)
            OutlinedTextField(token, { token = it.trim() }, label = { Text(tr(R.string.cd_access_token)) }, modifier = Modifier.fillMaxWidth(), singleLine = true)
            CurodavButton(tr(R.string.cd_connect), { onConnect(org.curodav.sdk.serverAddress(url), token) }, enabled = token.isNotEmpty() && url.isNotBlank() && !connecting)
            message?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        }
    }
}

/** The periods every statistics page offers. */
val CurodavStatPeriods get() = listOf("week" to tr(R.string.cd_week), "month" to tr(R.string.cd_month), "year" to tr(R.string.cd_year), "all" to tr(R.string.cd_all_time))

/** An app's statistics page (Sound, Plack): its year-in-review card, the period chips, then the app's own numbers.
 *  Until [ready] it shows the loading line instead of an empty page. */
@Composable
fun CurodavStatisticsScreen(back: () -> Unit, recap: String, onRecap: () -> Unit, period: String, onPeriod: (String) -> Unit, ready: Boolean,
                            edgeToEdge: Boolean = true, content: @Composable ColumnScope.() -> Unit) {
    Scaffold(topBar = { CurodavTopBar(tr(R.string.cd_statistics), onBack = back) }, contentWindowInsets = if (edgeToEdge) WindowInsets(0) else ScaffoldDefaults.contentWindowInsets) { pad ->
        Column(Modifier.padding(pad).fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = CurodavSpacing.Lg),
            verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Md)) {
            CurodavRecapCard(recap, onRecap)
            CurodavChoices(tr(R.string.cd_period), CurodavStatPeriods, period, onPeriod)
            if (ready) content() else CurodavLoading(Modifier.fillMaxWidth().padding(CurodavSpacing.Xl))
        }
    }
}

/** One row of a "top" list on a statistics page: the name, and its count or time at the end. */
@Composable
fun CurodavRankRow(name: String, value: String, onClick: (() -> Unit)? = null) {
    androidx.compose.foundation.layout.Row(Modifier.fillMaxWidth().then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier).padding(vertical = CurodavSpacing.Sm)) {
        Text(name, Modifier.weight(1f))
        Text(value, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}
