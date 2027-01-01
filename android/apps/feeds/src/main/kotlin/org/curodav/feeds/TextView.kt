/** The whole text of an article, drawn block by block from the server's safe tree (data/Blocks.kt); never as markup. */
package org.curodav.feeds

import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withLink
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import org.curodav.design.CurodavSpacing
import org.curodav.feeds.data.Block
import org.curodav.feeds.data.Span

/** [compact]: a post in the timeline, smaller type and at most a dozen lines a paragraph. */
@Composable
fun BlockView(blocks: List<Block>, uid: String, model: FeedsViewModel, compact: Boolean = false) {
    Column(verticalArrangement = Arrangement.spacedBy(if (compact) CurodavSpacing.Xs else CurodavSpacing.Md)) {
        blocks.forEach { OneBlock(it, uid, model, compact) }
    }
}

@Composable
private fun OneBlock(block: Block, uid: String, model: FeedsViewModel, compact: Boolean) {
    val colors = MaterialTheme.colorScheme
    val body = if (compact) MaterialTheme.typography.bodyMedium else MaterialTheme.typography.bodyLarge
    when (block) {
        is Block.Para -> Text(annotated(block.text), style = body, maxLines = if (compact) 12 else Int.MAX_VALUE, overflow = TextOverflow.Ellipsis)
        is Block.Heading -> Text(annotated(block.text), style = when (block.level) { 2 -> MaterialTheme.typography.titleLarge; 3 -> MaterialTheme.typography.titleMedium; else -> MaterialTheme.typography.titleSmall })
        is Block.Quote -> Row {
            Box(Modifier.width(3.dp).heightIn(min = 24.dp).background(colors.outlineVariant))
            Column(Modifier.padding(start = CurodavSpacing.Md)) { BlockView(block.blocks, uid, model, compact) }
        }
        is Block.Items -> Column(verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Xs)) {
            block.items.forEachIndexed { n, item ->
                Row {
                    Text(if (block.ordered) "${n + 1}." else "•", style = body, modifier = Modifier.width(24.dp))
                    Column(Modifier.weight(1f)) { BlockView(item, uid, model, compact) }
                }
            }
        }
        is Block.Code -> Text(block.text, Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)).background(colors.surfaceVariant).horizontalScroll(rememberScrollState()).padding(CurodavSpacing.Md),
            style = TextStyle(fontFamily = FontFamily.Monospace, fontSize = MaterialTheme.typography.bodySmall.fontSize), softWrap = false)
        is Block.Picture -> if (block.n >= 0) ServerPicture(model.pictureUrl(uid, block.n), block.alt.ifBlank { null },
            Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)), ContentScale.FillWidth)
        is Block.Caption -> Text(annotated(block.text), style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant)
        is Block.Table -> Column(Modifier.horizontalScroll(rememberScrollState())) {
            block.rows.forEach { row ->
                Row {
                    row.forEach { cell -> Text(annotated(cell), Modifier.width(140.dp).padding(end = CurodavSpacing.Sm, bottom = CurodavSpacing.Xs), style = MaterialTheme.typography.bodySmall) }
                }
                HorizontalDivider()
            }
        }
        Block.Rule -> HorizontalDivider(Modifier.padding(vertical = CurodavSpacing.Sm))
    }
}

/** Spans with their looks; a link opens in the browser (the text is the server's, the address only http or https). */
@Composable
private fun annotated(spans: List<Span>): AnnotatedString {
    val link = TextLinkStyles(SpanStyle(color = MaterialTheme.colorScheme.primary, textDecoration = TextDecoration.Underline))
    return buildAnnotatedString {
        spans.forEach { s ->
            val style = SpanStyle(fontWeight = if (s.strong) FontWeight.SemiBold else null, fontStyle = if (s.em) FontStyle.Italic else null,
                fontFamily = if (s.code) FontFamily.Monospace else null, textDecoration = if (s.struck) TextDecoration.LineThrough else null,
                fontSize = if (s.small) 0.75.em else androidx.compose.ui.unit.TextUnit.Unspecified)
            if (s.link.isNotEmpty()) withLink(LinkAnnotation.Url(s.link, link)) { withStyle(style) { append(s.text) } }
            else withStyle(style) { append(s.text) }
        }
    }
}
