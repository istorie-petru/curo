package org.curodav.feeds.data

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull

/**
 * The whole text of an article as the server sends it (plugins/curocast/fulltext.py): a safe tree, never markup. A node is a string or
 * [tag, {attributes}, [children]]. Here it becomes blocks the reader draws one by one; tags it does not know give up their text.
 */
sealed interface Block {
    data class Para(val text: List<Span>) : Block
    data class Heading(val level: Int, val text: List<Span>) : Block
    data class Quote(val blocks: List<Block>) : Block
    data class Items(val ordered: Boolean, val items: List<List<Block>>) : Block
    data class Code(val text: String) : Block
    /** A picture: its number in the article's own list, sent by feedItemPicture. */
    data class Picture(val n: Int, val alt: String) : Block
    data class Caption(val text: List<Span>) : Block
    data class Table(val rows: List<List<List<Span>>>) : Block
    data object Rule : Block
}

/** A piece of text and how it looks; [link] is an http(s) address. */
data class Span(val text: String, val strong: Boolean = false, val em: Boolean = false, val code: Boolean = false, val struck: Boolean = false,
                val link: String = "", val small: Boolean = false)

object Blocks {
    private val inline = setOf("em", "strong", "code", "a", "s", "sup", "sub", "br")
    private val space = Regex("\\s+")

    fun read(tree: List<JsonElement>): List<Block> = blocks(tree)

    /** The words of a tree, for a post's line in a list. */
    fun plain(tree: List<JsonElement>): String = space.replace(tree.joinToString(" ") { text(it) }, " ").trim()

    private fun text(node: JsonElement): String = when (node) {
        is JsonPrimitive -> node.contentOrNull.orEmpty()
        is JsonArray -> if (tag(node) == "br") "\n" else kids(node).joinToString("") { text(it) }
        else -> ""
    }

    private fun tag(node: JsonArray): String = (node.getOrNull(0) as? JsonPrimitive)?.contentOrNull.orEmpty()
    private fun attrs(node: JsonArray): JsonObject = node.getOrNull(1) as? JsonObject ?: JsonObject(emptyMap())
    private fun kids(node: JsonArray): List<JsonElement> = (node.getOrNull(2) as? JsonArray).orEmpty()
    private fun attr(node: JsonArray, key: String): String = (attrs(node)[key] as? JsonPrimitive)?.contentOrNull.orEmpty()

    private fun blocks(nodes: List<JsonElement>): List<Block> {
        val out = mutableListOf<Block>()
        val loose = mutableListOf<JsonElement>()
        fun flush() {
            val spans = spans(loose)
            if (spans.any { it.text.isNotBlank() }) out += Block.Para(trim(spans))
            out.addAll(pictures(loose))
            loose.clear()
        }
        for (node in nodes) {
            val tag = (node as? JsonArray)?.let { tag(it) }
            if (node is JsonPrimitive || tag in inline) { loose += node; continue }
            if (node !is JsonArray) continue
            flush()
            when (tag) {
                "p" -> {
                    spans(kids(node)).takeIf { s -> s.any { it.text.isNotBlank() } }?.let { out += Block.Para(trim(it)) }
                    out.addAll(pictures(kids(node)))
                }
                "h2", "h3", "h4" -> out += Block.Heading(tag.drop(1).toInt(), trim(spans(kids(node))))
                "blockquote" -> out += Block.Quote(blocks(kids(node)))
                "ul", "ol" -> out += Block.Items(tag == "ol", kids(node).filterIsInstance<JsonArray>().filter { tag(it) == "li" }.map { blocks(kids(it)) })
                "li", "dd", "dt", "figure", "thead", "tbody" -> out += blocks(kids(node))
                "dl" -> out += blocks(kids(node))
                "figcaption" -> out += Block.Caption(trim(spans(kids(node))))
                "pre" -> out += Block.Code(kids(node).joinToString("") { text(it) }.trimEnd())
                "img" -> out += picture(node)
                "hr" -> out += Block.Rule
                "table" -> out += Block.Table(rows(node))
                else -> out += blocks(kids(node))
            }
        }
        flush()
        return out
    }

    private fun picture(node: JsonArray): Block.Picture = Block.Picture((attrs(node)["n"] as? JsonPrimitive)?.intOrNull ?: -1, attr(node, "alt"))

    private fun pictures(nodes: List<JsonElement>): List<Block> =
        nodes.filterIsInstance<JsonArray>().flatMap { if (tag(it) == "img") listOf(picture(it)) else pictures(kids(it)) }

    private fun rows(table: JsonArray): List<List<List<Span>>> = kids(table).filterIsInstance<JsonArray>().flatMap { part ->
        when (tag(part)) {
            "tr" -> listOf(part)
            "thead", "tbody" -> kids(part).filterIsInstance<JsonArray>().filter { tag(it) == "tr" }
            else -> emptyList()
        }
    }.map { row -> kids(row).filterIsInstance<JsonArray>().filter { tag(it) in setOf("td", "th") }.map { cell -> trim(spans(kids(cell), Span("", strong = tag(cell) == "th"))) } }

    /** Inline pieces, each with the looks of the tags around it; a picture inside a paragraph is left to [pictures]. */
    private fun spans(nodes: List<JsonElement>, look: Span = Span("")): List<Span> = nodes.flatMap { node ->
        when (node) {
            is JsonPrimitive -> listOf(look.copy(text = space.replace(node.contentOrNull.orEmpty(), " ")))
            is JsonArray -> when (tag(node)) {
                "br" -> listOf(look.copy(text = "\n"))
                "img" -> emptyList()
                "strong" -> spans(kids(node), look.copy(strong = true))
                "em" -> spans(kids(node), look.copy(em = true))
                "code" -> spans(kids(node), look.copy(code = true))
                "s" -> spans(kids(node), look.copy(struck = true))
                "sup", "sub" -> spans(kids(node), look.copy(small = true))
                "a" -> spans(kids(node), look.copy(link = attr(node, "href").takeIf { it.startsWith("https://") || it.startsWith("http://") }.orEmpty()))
                else -> spans(kids(node), look)
            }
            else -> emptyList()
        }
    }.filter { it.text.isNotEmpty() }

    /** No space at the start or end of a block, and none around a line break. */
    private fun trim(spans: List<Span>): List<Span> {
        if (spans.isEmpty()) return spans
        val out = spans.toMutableList()
        out[0] = out[0].copy(text = out[0].text.trimStart())
        out[out.size - 1] = out.last().copy(text = out.last().text.trimEnd())
        return out.filter { it.text.isNotEmpty() }
    }
}
