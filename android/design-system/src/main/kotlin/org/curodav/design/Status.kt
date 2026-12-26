package org.curodav.design

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CloudOff
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.ErrorOutline
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.PhoneAndroid
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SnackbarDuration
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.SnackbarResult
import androidx.compose.material3.SnackbarVisuals
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.platform.LocalContext
import android.os.Handler
import android.os.Looper
import kotlinx.coroutines.delay
import org.curodav.sdk.ServerReach
import androidx.compose.runtime.Stable
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch

/** The calm line of every app while its server cannot be reached; never an HTTP code, an exception or a web page. */
val CALM_OFFLINE get() = tr(R.string.cd_offline_showing_saved)

/**
 * The one connection strip of every app, at the bottom of the screen above the navigation bar: the server out of reach with Retry,
 * changes waiting to be sent, and a thin line while syncing. It is square, full width and the same everywhere. It also shows while
 * pages come from the answers the phone kept ([ServerReach]), and while it shows it asks again by itself: at once when the phone
 * gets a network back, and every so often while the network is there but the server is not (a tunnel that is down).
 */
@Composable
fun CurodavStatusStrip(offline: Boolean, modifier: Modifier = Modifier, syncing: Boolean = false, waiting: Int = 0,
                       offlineText: String = CALM_OFFLINE, onRetry: (() -> Unit)? = null,
                       offlineAction: Pair<String, () -> Unit>? = null, note: String? = null) {
    val unreachable by ServerReach.unreachable.collectAsState()
    val away = offline || unreachable
    if (away && onRetry != null) RetryWhileAway(onRetry)
    Column(modifier.fillMaxWidth()) {
        CurodavReveal(syncing && !away) { LinearProgressIndicator(Modifier.fillMaxWidth()) }
        CurodavReveal(away) {
            StripLine(Icons.Filled.CloudOff, offlineText, MaterialTheme.colorScheme.tertiaryContainer, MaterialTheme.colorScheme.onTertiaryContainer,
                onRetry?.let { tr(R.string.cd_retry) to it }, offlineAction)
        }
        // One quiet line of the app's own, such as a limit reached; it never asks anything.
        CurodavReveal(note != null) {
            StripLine(Icons.Filled.Info, note.orEmpty(), MaterialTheme.colorScheme.surfaceVariant, MaterialTheme.colorScheme.onSurfaceVariant, null)
        }
        CurodavReveal(waiting > 0) {
            StripLine(Icons.Filled.PhoneAndroid, trn(R.plurals.cd_changes_waiting_to_send, waiting),
                MaterialTheme.colorScheme.secondaryContainer, MaterialTheme.colorScheme.onSecondaryContainer, null)
        }
    }
}

/** Asks again while the server is away: when the phone's network comes back, and after 15 s, 30 s, 1, 2 and then every 5 minutes. */
@Composable
fun RetryWhileAway(onRetry: () -> Unit) {
    val context = LocalContext.current
    val retry by rememberUpdatedState(onRetry)
    DisposableEffect(Unit) {
        // The callback also tells of the network the phone has now; only one that comes back after being lost asks again.
        var lost = false
        val stop = watchNetwork(context) { online ->
            if (!online) lost = true else if (lost) { lost = false; Handler(Looper.getMainLooper()).postDelayed({ retry() }, 1_000) }
        }
        onDispose(stop)
    }
    LaunchedEffect(Unit) {
        for (wait in Backoff.waits()) { delay(wait); retry() }
    }
}

/** The pure timing of [RetryWhileAway]. */
object Backoff {
    fun waits(): Sequence<Long> = sequenceOf(15_000L, 30_000L, 60_000L, 120_000L) + generateSequence { 300_000L }
}

@Composable
private fun StripLine(icon: ImageVector, text: String, container: Color, content: Color, action: Pair<String, () -> Unit>?,
                      other: Pair<String, () -> Unit>? = null) {
    Row(Modifier.fillMaxWidth().heightIn(min = 40.dp).background(container).padding(start = CurodavSpacing.Lg, end = CurodavSpacing.Xs),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Md)) {
        Icon(icon, null, Modifier.size(18.dp), tint = content)
        Text(text, Modifier.weight(1f).padding(vertical = CurodavSpacing.Sm), style = MaterialTheme.typography.bodySmall, color = content)
        other?.let { (label, run) -> TextButton(run) { Text(label, color = content) } }
        action?.let { (label, run) -> TextButton(run) { Text(label, color = content) } }
    }
}

/** Info goes after a moment, Undo stays longer, Ask and Error stay until answered or closed. */
enum class AlertKind { Info, Undo, Ask, Error }

/** One on-screen alert: a short line, maybe one action. */
data class CurodavAlert(val text: String, val kind: AlertKind = AlertKind.Info, val action: String? = null, val onAction: (() -> Unit)? = null,
                        val onDismiss: (() -> Unit)? = null)

private class AlertVisuals(val alert: CurodavAlert) : SnackbarVisuals {
    override val message = alert.text
    override val actionLabel = alert.action
    override val withDismissAction = alert.kind == AlertKind.Error || alert.kind == AlertKind.Ask
    override val duration = when (alert.kind) { AlertKind.Info -> SnackbarDuration.Short; AlertKind.Undo -> SnackbarDuration.Long; else -> SnackbarDuration.Indefinite }
}

/** The alerts of an app: they queue one after another instead of replacing each other. */
@Stable
class CurodavAlerts internal constructor(val host: SnackbarHostState, private val scope: CoroutineScope) {
    fun show(alert: CurodavAlert) {
        scope.launch {
            when (host.showSnackbar(AlertVisuals(alert))) {
                SnackbarResult.ActionPerformed -> alert.onAction?.invoke()
                SnackbarResult.Dismissed -> alert.onDismiss?.invoke()
            }
        }
    }
    fun show(text: String) = show(CurodavAlert(text))
}

@Composable
fun rememberCurodavAlerts(): CurodavAlerts {
    val scope = rememberCoroutineScope()
    return remember(scope) { CurodavAlerts(SnackbarHostState(), scope) }
}

/** Where the alerts appear; info and undo are dark bars, an error uses the error colours and stays until closed. */
@Composable
fun CurodavAlertHost(alerts: CurodavAlerts, modifier: Modifier = Modifier) {
    SnackbarHost(alerts.host, modifier) { data ->
        val alert = (data.visuals as? AlertVisuals)?.alert ?: CurodavAlert(data.visuals.message)
        CurodavAlertBar(alert, onAction = { data.performAction() }, onDismiss = { data.dismiss() })
    }
}

/** The look of an alert, also for an app that times its alerts itself. */
@Composable
fun CurodavAlertBar(alert: CurodavAlert, onAction: () -> Unit, onDismiss: () -> Unit, modifier: Modifier = Modifier) {
    val error = alert.kind == AlertKind.Error
    val container = if (error) MaterialTheme.colorScheme.errorContainer else MaterialTheme.colorScheme.inverseSurface
    val content = if (error) MaterialTheme.colorScheme.onErrorContainer else MaterialTheme.colorScheme.inverseOnSurface
    val accent = if (error) MaterialTheme.colorScheme.onErrorContainer else MaterialTheme.colorScheme.inversePrimary
    Surface(modifier.padding(CurodavSpacing.Md).fillMaxWidth(), shape = MaterialTheme.shapes.small, color = container, contentColor = content, shadowElevation = 6.dp) {
        Row(Modifier.heightIn(min = 48.dp).padding(start = CurodavSpacing.Lg, end = CurodavSpacing.Xs), verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
            if (error) Icon(Icons.Filled.ErrorOutline, null, Modifier.size(20.dp))
            Text(alert.text, Modifier.weight(1f).padding(vertical = CurodavSpacing.Md), style = MaterialTheme.typography.bodyMedium)
            alert.action?.let { TextButton(onAction) { Text(it, color = accent) } }
            if (error || alert.kind == AlertKind.Ask) IconButton(onDismiss) { Icon(Icons.Filled.Close, tr(R.string.cd_close)) }
        }
    }
}
