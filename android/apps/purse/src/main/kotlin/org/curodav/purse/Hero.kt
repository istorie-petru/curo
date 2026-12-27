/** The pieces of Purse's coloured top panels and folding sections: the big number first, adding one tap away, then the lists that manage. */
package org.curodav.purse

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import org.curodav.design.CurodavButton
import org.curodav.design.CurodavSheet
import org.curodav.design.CurodavSpacing
import org.curodav.design.tr
import org.curodav.purse.data.Amounts
import org.curodav.purse.data.Ledger
import org.curodav.sdk.api.MonthlyLimit as MoneyLimit

/** The coloured top panel: the app's own colour, light words on it. */
@Composable
fun PurseHero(content: @Composable ColumnScope.() -> Unit) {
    Surface(Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg, vertical = CurodavSpacing.Xs), shape = MaterialTheme.shapes.extraLarge, color = MaterialTheme.colorScheme.primary,
        contentColor = MaterialTheme.colorScheme.onPrimary) {
        Column(Modifier.padding(horizontal = CurodavSpacing.Xl, vertical = CurodavSpacing.Lg), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm), content = content)
    }
}

/** A word in an outlined pill beside the big number, like "Left". */
@Composable
fun HeroTag(text: String) {
    val on = MaterialTheme.colorScheme.onPrimary
    Text(text, Modifier.border(1.5.dp, on.copy(alpha = 0.8f), MaterialTheme.shapes.small).padding(horizontal = CurodavSpacing.Sm, vertical = 2.dp), style = MaterialTheme.typography.labelLarge)
}

/** One add button on the panel: a light tile with its icon and word. */
@Composable
fun RowScope.HeroButton(icon: ImageVector, text: String, onClick: () -> Unit) {
    Surface(onClick, Modifier.weight(1f), shape = MaterialTheme.shapes.large, color = MaterialTheme.colorScheme.onPrimary.copy(alpha = 0.16f), contentColor = MaterialTheme.colorScheme.onPrimary) {
        Column(Modifier.padding(vertical = CurodavSpacing.Md), horizontalAlignment = Alignment.CenterHorizontally) {
            Icon(icon, null)
            Text(text, style = MaterialTheme.typography.labelLarge, maxLines = 1)
        }
    }
}

/** How much of the income is spent, with a mark where an even month would be today. */
@Composable
fun SpentBar(part: Float, today: Float?) {
    val on = MaterialTheme.colorScheme.onPrimary
    Column {
        BoxWithConstraints(Modifier.fillMaxWidth().height(if (today != null) 30.dp else 10.dp)) {
            if (today != null) Text(tr(R.string.today), Modifier.offset(x = (maxWidth * today - 20.dp).coerceIn(0.dp, maxWidth - 40.dp)), style = MaterialTheme.typography.labelSmall)
            Box(Modifier.align(Alignment.BottomStart).fillMaxWidth().height(10.dp).clip(CircleShape).background(on.copy(alpha = 0.22f))) {
                Box(Modifier.fillMaxWidth(part.coerceIn(0f, 1f)).fillMaxHeight().clip(CircleShape).background(if (part > 1f) MaterialTheme.colorScheme.errorContainer else on))
            }
            if (today != null) Box(Modifier.align(Alignment.BottomStart).offset(x = maxWidth * today - 1.dp, y = 3.dp).width(2.dp).height(16.dp).background(on))
        }
    }
}

/** A small line of what was held month by month, its last point today. */
@Composable
fun WorthLine(values: List<Long>) {
    val on = MaterialTheme.colorScheme.onPrimary
    Canvas(Modifier.fillMaxWidth().height(72.dp)) {
        if (values.size < 2) return@Canvas
        val low = values.min(); val high = values.max(); val span = (high - low).coerceAtLeast(1)
        val points = values.mapIndexed { i, v -> Offset(size.width * i / (values.size - 1), size.height - 8f - (size.height - 16f) * (v - low) / span) }
        val line = Path().apply { moveTo(points[0].x, points[0].y); points.drop(1).forEach { lineTo(it.x, it.y) } }
        val area = Path().apply { addPath(line); lineTo(size.width, size.height); lineTo(0f, size.height); close() }
        drawPath(area, on.copy(alpha = 0.18f))
        drawPath(line, on, style = Stroke(5f, cap = StrokeCap.Round))
        drawCircle(on, 9f, points.last())
        drawCircle(Color.Black.copy(alpha = 0.15f), 4f, points.last())
    }
}

/** A section that folds: its title, its total, and the arrow. */
@Composable
fun FoldHeader(title: String, total: String, open: Boolean, totalColor: Color = MaterialTheme.colorScheme.onSurface, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(start = CurodavSpacing.Lg, end = CurodavSpacing.Md, top = CurodavSpacing.Lg, bottom = CurodavSpacing.Sm),
        verticalAlignment = Alignment.CenterVertically) {
        Text(title, Modifier.weight(1f), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
        Text(total, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold, color = totalColor, maxLines = 1)
        Icon(if (open) Icons.Filled.ExpandLess else Icons.Filled.ExpandMore, null, Modifier.padding(start = CurodavSpacing.Sm))
    }
}

/** Neither theme colour means "nearly there", so amber is its own, light and dark. */
@Composable
fun nearColor() = if (MaterialTheme.colorScheme.surface.luminance() > 0.5f) Color(0xFFB26A00) else Color(0xFFFFB95C)

/** One monthly limit: the tag with what is left (or over), a bar, what was spent of it, and the pencil that changes it. */
@Composable
fun LimitRow(limit: MoneyLimit, spent: Long, edit: (() -> Unit)?) {
    val near = Ledger.near(spent, limit.amount)
    val colors = MaterialTheme.colorScheme
    Row(Modifier.fillMaxWidth().padding(start = CurodavSpacing.Lg, end = if (edit == null) CurodavSpacing.Lg else CurodavSpacing.Xs, top = CurodavSpacing.Xs, bottom = CurodavSpacing.Xs),
        verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Row {
                Text(limit.tag, Modifier.weight(1f), fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(if (near == Ledger.Near.Over) tr(R.string.over, Amounts.text(spent - limit.amount)) else tr(R.string.left, Amounts.text(limit.amount - spent)),
                    fontWeight = FontWeight.Medium, color = if (near == Ledger.Near.Over) colors.error else colors.onSurface)
            }
            Box(Modifier.padding(vertical = CurodavSpacing.Xs).fillMaxWidth().height(4.dp).clip(CircleShape).background(colors.surfaceContainerHighest)) {
                Box(Modifier.fillMaxWidth((spent.toFloat() / limit.amount.coerceAtLeast(1)).coerceIn(0f, 1f)).fillMaxHeight()
                    .background(when (near) { Ledger.Near.Over -> colors.error; Ledger.Near.Close -> nearColor(); else -> colors.primary }))
            }
            Text(tr(R.string.of, Amounts.text(spent), Amounts.text(limit.amount), limit.currency), style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant)
        }
        if (edit != null) IconButton(edit) { Icon(Icons.Filled.Edit, tr(R.string.change_the_limit), Modifier.size(20.dp), tint = colors.onSurfaceVariant) }
    }
}

/** A monthly limit, new or changed: the tag when new, the amount, Done; a set one can also be taken away. */
@Composable
fun LimitEditSheet(limit: MoneyLimit, tags: List<String>, close: () -> Unit, save: (MoneyLimit) -> Unit, remove: (() -> Unit)?) {
    var tag by rememberSaveable { mutableStateOf(limit.tag) }
    var typed by rememberSaveable { mutableStateOf(if (limit.amount > 0) Amounts.typed(limit.amount) else "") }
    val amount = Amounts.signed(typed)
    CurodavSheet(if (limit.tag.isEmpty()) tr(R.string.set_a_monthly_limit) else tr(R.string.limit_for, limit.tag), close) {
        if (limit.tag.isEmpty()) Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
            tags.forEach { name -> FilterChip(tag == name, { tag = name }, { Text(name) }) }
        }
        OutlinedTextField(typed, { typed = it.take(12) }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.in_a_month, limit.currency)) }, singleLine = true,
            isError = typed.isNotBlank() && (amount == null || amount <= 0), keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
        CurodavButton(tr(R.string.done), { save(limit.copy(tag = tag, amount = amount ?: 0)) }, Modifier.fillMaxWidth(), enabled = tag.isNotEmpty() && amount != null && amount > 0)
        if (remove != null) TextButton(remove, Modifier.fillMaxWidth()) { Text(tr(R.string.remove_the_limit), color = MaterialTheme.colorScheme.error) }
    }
}
