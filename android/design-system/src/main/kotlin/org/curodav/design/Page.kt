package org.curodav.design

import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import org.curodav.sdk.ServerReach

/** What a page can show: its list, or why there is none yet. */
enum class CurodavPageState { Ready, Loading, Away, Problem }

/**
 * What a main page knows of its list. [has]: something was read from the server, now or on an earlier day, also when it is an empty
 * list. [problem]: what the server refused, in words for a person; a server that cannot be reached is [offline] and no problem.
 */
data class CurodavPageData(val has: Boolean, val refreshing: Boolean = false, val offline: Boolean = false, val problem: String? = null) {
    /** Once anything was read it stays on show; before that the page says what is going on. */
    fun state(unreachable: Boolean = false): CurodavPageState = when {
        has -> CurodavPageState.Ready
        problem != null -> CurodavPageState.Problem
        offline || unreachable -> CurodavPageState.Away
        else -> CurodavPageState.Loading
    }

    /** What the strip says while the server is away: only a phone that saved something shows it. */
    val offlineText get() = if (has) CALM_OFFLINE else CALM_AWAY
}

/**
 * Every main list page (AN-7): pulling down reads again, and before the first read it shows that it is loading, that the server is
 * away, or what the server refused with Try again. [content] is the page itself, a list that scrolls. [what] is the list in the
 * person's words, such as "Your music". The turning wheel is only for a pull; a refresh by itself is the strip's thin line.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CurodavPage(data: CurodavPageData, onRefresh: () -> Unit, what: String, modifier: Modifier = Modifier.fillMaxSize(), content: @Composable BoxScope.() -> Unit) {
    val unreachable by ServerReach.unreachable.collectAsState()
    var pulled by remember { mutableStateOf(false) }
    LaunchedEffect(data.refreshing) { if (!data.refreshing) pulled = false }
    PullToRefreshBox(pulled && data.refreshing, { pulled = true; onRefresh() }, modifier) {
        when (val state = data.state(unreachable)) {
            CurodavPageState.Ready -> content()
            // Inside a list, so that pulling works here too.
            else -> LazyColumn(Modifier.fillMaxSize()) {
                item {
                    val whole = Modifier.fillParentMaxSize()
                    when (state) {
                        CurodavPageState.Problem -> CurodavError(data.problem.orEmpty(), onRefresh, whole)
                        CurodavPageState.Away -> CurodavEmpty(tr(R.string.cd_will_show_here_once_the_server_answers, what), whole)
                        else -> CurodavLoading(whole)
                    }
                }
            }
        }
    }
}
