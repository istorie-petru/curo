package org.curodav.design

import java.io.File
import javax.xml.parsers.DocumentBuilderFactory
import org.w3c.dom.Element

/**
 * The apps' words for plain unit tests, which have no Android resources: read from the module's own strings.xml and
 * design-system's. A test that checks a text calls `TestWords.speak(R.string::class.java, R.plurals::class.java)` first,
 * with "values-ro" to check the Romanian.
 */
object TestWords {
    fun speak(vararg ids: Class<*>, folder: String = "values") {
        val words = mutableMapOf<String, Map<String, String>>()
        val here = File("src/main/res/$folder/strings.xml")
        val shared = generateSequence(File("").absoluteFile) { it.parentFile }.map { File(it, "design-system/src/main/res/$folder/strings.xml") }.firstOrNull { it.exists() }
        listOfNotNull(shared, here.takeIf { it.exists() }).forEach { file ->
            val root = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(file).documentElement
            (0 until root.childNodes.length).mapNotNull { root.childNodes.item(it) as? Element }.forEach { e ->
                val items = e.getElementsByTagName("item")
                words[e.getAttribute("name")] = if (items.length == 0) mapOf("" to plain(e.textContent))
                    else (0 until items.length).map { items.item(it) as Element }.associate { it.getAttribute("quantity") to plain(it.textContent) }
            }
        }
        val names = (ids.toList() + R.string::class.java + R.plurals::class.java).flatMap { c -> c.fields.map { it.getInt(null) to it.name } }.toMap()
        CurodavWords.testing = { id, count, args ->
            val forms = words.getValue(names.getValue(id))
            val text = if (count == null) forms.getValue("") else forms[quantity(count, folder)] ?: forms.getValue("other")
            if (args.isEmpty()) text else text.format(*args)
        }
    }

    /** Android's own rules for the two languages: Romanian says "de" from 20 on, except 101 to 119 and the like. */
    private fun quantity(n: Int, folder: String) = when {
        n == 1 -> "one"
        folder.endsWith("ro") && (n == 0 || n % 100 in 1..19) -> "few"
        else -> "other"
    }

    private fun plain(text: String) = text.removeSurrounding("\"").replace("\\'", "'").replace("\\\"", "\"")
}
