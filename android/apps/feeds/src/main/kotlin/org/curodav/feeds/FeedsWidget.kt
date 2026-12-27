package org.curodav.feeds

import androidx.glance.layout.width
import androidx.glance.appwidget.action.actionRunCallback
import androidx.glance.appwidget.action.ActionCallback
import androidx.glance.action.actionParametersOf
import androidx.glance.action.ActionParameters
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.runtime.getValue
import androidx.compose.runtime.collectAsState
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.glance.GlanceId
import androidx.glance.GlanceModifier
import androidx.glance.GlanceTheme
import androidx.glance.action.Action
import androidx.glance.action.clickable
import androidx.glance.appwidget.GlanceAppWidget
import androidx.glance.appwidget.GlanceAppWidgetReceiver
import androidx.glance.appwidget.SizeMode
import androidx.glance.appwidget.action.actionStartActivity
import androidx.glance.appwidget.provideContent
import androidx.glance.appwidget.updateAll
import androidx.glance.layout.Alignment
import androidx.glance.layout.Column
import androidx.glance.layout.Row
import androidx.glance.layout.Spacer
import androidx.glance.layout.fillMaxSize
import androidx.glance.layout.fillMaxWidth
import androidx.glance.layout.height
import androidx.glance.layout.padding
import androidx.glance.text.FontWeight
import androidx.glance.text.Text
import androidx.glance.text.TextStyle
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import org.curodav.design.CurodavApp
import org.curodav.design.CurodavWidgetTheme
import org.curodav.design.WidgetEmpty
import org.curodav.design.WidgetLine
import org.curodav.design.WidgetPanel
import org.curodav.design.WidgetSizes
import org.curodav.design.WidgetStep
import org.curodav.design.WidgetTitle
import org.curodav.design.tr
import org.curodav.design.widgetStep
import org.curodav.feeds.data.FeedsStore
import org.curodav.feeds.data.Format
import org.curodav.sdk.ConnectionStore
import org.curodav.sdk.api.FeedItem

private fun app(context: Context): Action = actionStartActivity(Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))

/** An article opens in the app's reader, which marks it seen. */
private fun article(context: Context, item: FeedItem): Action = actionStartActivity(
    Intent(context, MainActivity::class.java).setAction(Intent.ACTION_VIEW).setData(Uri.parse("$ITEM_LINK${item.uid}")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))

/** The address a widget opens an article with. */
const val ITEM_LINK = "curo-feeds://item/"

/**
 * Unread articles: the count when tiny, the newest headline in a line, then the newest unread ones with their source
 * and age, as many as the size holds. Articles marked high come first. It reads the copy kept on the phone, with the
 * changes made here and not sent yet already counted.
 */
class FeedsWidget : GlanceAppWidget() {
    override val sizeMode = SizeMode.Responsive(WidgetSizes.all)

    override suspend fun provideGlance(context: Context, id: GlanceId) {
        val connected = ConnectionStore(context).load() != null
        provideContent {
            // Collected here: a widget still on screen draws again without passing through the lines above.
            val state by FeedsStore.get(context).state.collectAsState()
            val unread = remember(state) { state.items.filter { !org.curodav.feeds.data.Marks.quiet(it) }.sortedWith(compareByDescending<FeedItem> { it.importance == "high" }.thenByDescending { it.published }) }
            CurodavWidgetTheme(CurodavApp.Feeds) { WidgetPanel(app(context)) { Content(context, connected, unread) } }
        }
    }

    @Composable
    private fun Content(context: Context, connected: Boolean, unread: List<FeedItem>) {
        if (!connected) { WidgetEmpty(tr(R.string.open_curodav_feeds_to_connect)); return }
        val step = widgetStep()
        val count = if (unread.size == 1) tr(R.string.n_1_unread) else tr(R.string.unread_2, unread.size)
        when (step) {
            WidgetStep.Tiny -> Column(GlanceModifier.fillMaxSize(), verticalAlignment = Alignment.CenterVertically, horizontalAlignment = Alignment.CenterHorizontally) {
                Text("${unread.size}", style = TextStyle(color = GlanceTheme.colors.primary, fontSize = 18.sp, fontWeight = FontWeight.Bold))
                WidgetLine(tr(R.string.tiny_unread), secondary = true, size = 11.sp)
            }
            WidgetStep.Wide, WidgetStep.Long -> Column(GlanceModifier.fillMaxSize(), verticalAlignment = Alignment.CenterVertically) {
                WidgetTitle(count)
                WidgetLine(unread.firstOrNull()?.title?.ifBlank { null } ?: tr(R.string.all_caught_up), secondary = unread.isEmpty())
            }
            else -> Column(GlanceModifier.fillMaxSize()) {
                WidgetTitle(if (unread.isEmpty()) tr(R.string.feeds) else tr(R.string.feeds_2, count))
                Spacer(GlanceModifier.height(4.dp))
                if (unread.isEmpty()) WidgetLine(tr(R.string.all_caught_up), secondary = true)
                val rows = when (step) { WidgetStep.Small, WidgetStep.Medium -> 2; WidgetStep.Tall -> 3; else -> 5 }
                // Two lines each: the headline, then where it is from and how old it is.
                unread.take(rows).forEach { item ->
                    Row(GlanceModifier.fillMaxWidth().padding(vertical = 3.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(GlanceModifier.defaultWeight().clickable(article(context, item))) {
                            WidgetLine(item.title.ifBlank { item.link })
                            WidgetLine(listOf(item.source_title, Format.ago(item.published)).filter { it.isNotBlank() }.joinToString(" · "), secondary = true, size = 11.sp)
                        }
                        Spacer(GlanceModifier.width(6.dp))
                        org.curodav.design.WidgetIconButton(R.drawable.widget_done, tr(R.string.mark_read), actionRunCallback<MarkRead>(actionParametersOf(MarkRead.Uid to item.uid)), filled = false, size = 28.dp)
                    }
                }
                if (unread.size > rows) WidgetLine(tr(R.string.and_more, unread.size - rows), secondary = true, size = 11.sp)
            }
        }
    }

    companion object {
        fun refresh(context: Context) {
            val app = context.applicationContext
            CoroutineScope(Dispatchers.Default).launch { runCatching { FeedsWidget().updateAll(app) } }
        }
    }
}

/** Marks an article read from the home screen: gone from the widget at once, and sent now or with the next refresh. */
class MarkRead : ActionCallback {
    override suspend fun onAction(context: Context, glanceId: GlanceId, parameters: ActionParameters) {
        val uid = parameters[Uid] ?: return
        val store = FeedsStore.get(context)
        store.mark(uid, seen = true)
        FeedsWidget().updateAll(context)
        val client = FeedsStore.client(context) ?: return
        try { store.sync(client) } catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e } finally { client.close() }
    }

    companion object { val Uid = ActionParameters.Key<String>("uid") }
}

class FeedsWidgetReceiver : GlanceAppWidgetReceiver() { override val glanceAppWidget: GlanceAppWidget = FeedsWidget() }
