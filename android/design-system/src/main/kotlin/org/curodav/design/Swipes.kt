package org.curodav.design

import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.positionChangeIgnoreConsumed
import androidx.compose.ui.input.pointer.util.VelocityTracker
import androidx.compose.ui.input.pointer.util.addPointerInputChange
import kotlin.math.abs
import kotlin.math.sign

enum class SwipeAxis { Side, UpDown }

/**
 * The rules every swipe of the apps follows (the player's next/previous song, pulling the player down, the mini player up), so a
 * swipe works without having to be exact:
 * - one gesture, two directions: the way the finger first moves (side or up/down) decides, and a slanted swipe still counts;
 * - a short flick is enough: a quick swipe counts however short, a slow one once it has gone [far].
 */
object CurodavSwipe {
    /** 1 or -1 when the swipe counts (the sign of its direction), 0 when it springs back. [fast] is in pixels a second. */
    fun commits(distance: Float, velocity: Float, far: Float, fast: Float): Int = when {
        abs(velocity) >= fast && (distance == 0f || sign(velocity) == sign(distance)) -> sign(velocity).toInt()
        abs(distance) >= far -> sign(distance).toInt()
        else -> 0
    }

    /** The axis a movement belongs to; going sideways must be clearly sideways, since up/down swipes are the ones made in a hurry. */
    fun axis(total: Offset): SwipeAxis = if (abs(total.x) > abs(total.y) * 1.2f) SwipeAxis.Side else SwipeAxis.UpDown
}

/**
 * One detector for the swipes of a surface. [axes] are the ones it answers; a movement along another is left to others (a list's
 * scroll). [onMove] lets the content follow the finger; [onEnd] gets the distance along the axis and its speed in pixels a second.
 * A child that takes the finger itself (a seek bar) keeps it.
 */
@Composable
fun Modifier.curodavSwipe(
    axes: Set<SwipeAxis>, onMove: (SwipeAxis, Float) -> Unit = { _, _ -> }, onCancel: () -> Unit = {},
    onEnd: (axis: SwipeAxis, distance: Float, velocity: Float) -> Unit,
): Modifier {
    val move by rememberUpdatedState(onMove)
    val end by rememberUpdatedState(onEnd)
    val cancel by rememberUpdatedState(onCancel)
    return pointerInput(axes) {
        awaitEachGesture {
            val down = awaitFirstDown(requireUnconsumed = false)
            val tracker = VelocityTracker().apply { addPointerInputChange(down) }
            var total = Offset.Zero
            var axis: SwipeAxis? = null
            var ended = false
            while (true) {
                val change = awaitPointerEvent().changes.firstOrNull { it.id == down.id } ?: break
                if (axis == null && change.isConsumed && change.pressed) break  // a seek bar or a list took it
                // The lifting event counts too: it can carry the last stretch of a quick flick, and the batched points of a
                // fast move go into the speed (a plain position per event reads a flick as slower and shorter than it was).
                val delta = change.positionChangeIgnoreConsumed()
                total += delta
                tracker.addPointerInputChange(change)
                if (axis == null && total.getDistance() > viewConfiguration.touchSlop) {
                    val found = CurodavSwipe.axis(total)
                    if (found !in axes) break
                    axis = found
                    move(found, if (found == SwipeAxis.Side) total.x else total.y)
                    change.consume()
                } else if (axis != null) {
                    change.consume()
                    move(axis, if (axis == SwipeAxis.Side) delta.x else delta.y)
                }
                if (!change.pressed) { ended = true; break }
            }
            val held = axis ?: return@awaitEachGesture
            if (!ended) { cancel(); return@awaitEachGesture }
            val speed = tracker.calculateVelocity()
            end(held, if (held == SwipeAxis.Side) total.x else total.y, if (held == SwipeAxis.Side) speed.x else speed.y)
        }
    }
}
