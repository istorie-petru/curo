package org.curodav.design

import android.view.View
import android.widget.FrameLayout
import androidx.activity.ComponentActivity
import androidx.compose.ui.unit.DpSize
import androidx.compose.ui.unit.dp
import androidx.glance.appwidget.GlanceAppWidget
import androidx.glance.appwidget.compose
import com.github.takahirom.roborazzi.captureRoboImage
import kotlinx.coroutines.runBlocking
import org.robolectric.Robolectric

/**
 * A widget drawn as the home screen would draw it, at the sizes the apps step through (one cell, a wide strip, a square,
 * a tall panel), each kept as a picture under build/outputs/roborazzi. A widget that fails to draw at a size fails the test.
 */
object WidgetShots {
    val sizes = listOf("small" to DpSize(110.dp, 110.dp), "wide" to DpSize(250.dp, 110.dp), "square" to DpSize(250.dp, 250.dp), "tall" to DpSize(250.dp, 420.dp))

    fun shoot(widget: GlanceAppWidget, name: String) {
        val activity = Robolectric.buildActivity(ComponentActivity::class.java).setup().get()
        val density = activity.resources.displayMetrics.density
        sizes.forEach { (label, size) ->
            val views = runBlocking { widget.compose(activity, size = size) }
            val frame = FrameLayout(activity)
            activity.setContentView(frame)
            val drawn = views.apply(activity, frame)
            frame.addView(drawn, FrameLayout.LayoutParams((size.width.value * density).toInt(), (size.height.value * density).toInt()))
            frame.measure(View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED), View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED))
            frame.layout(0, 0, frame.measuredWidth, frame.measuredHeight)
            drawn.captureRoboImage("build/outputs/roborazzi/widget-$name-$label.png")
        }
    }
}
