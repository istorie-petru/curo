package org.curodav.mini.files

import java.io.File
import java.io.IOException
import kotlinx.coroutines.test.runTest
import org.curodav.design.TestWords
import org.curodav.mini.R
import org.curodav.sdk.ApiException
import org.curodav.sdk.FileItem
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class FileQueueTest {
    init { TestWords.speak(R.string::class.java, R.plurals::class.java) }

    private fun dir() = File.createTempFile("files-queue", "").also { it.delete() }
    private fun file(path: String, size: Long = 1, modified: String = "") = FileItem(path.substringAfterLast('/'), path, "file", size, modified, can_change = true)
    private fun folder(path: String, modified: String = "") = FileItem(path.substringAfterLast('/'), path, "folder", 0, modified, can_change = true)

    /** A small server: every change of a folder moves that folder's own time, as on a disk. */
    private inner class Fake(vararg items: FileItem) : FileServer {
        val files = (listOf(folder("Home/Documents", "d0")) + items).associateBy { it.path }.toMutableMap()
        val calls = mutableListOf<String>()
        var down = false
        private var clock = 0
        private fun up() { if (down) throw IOException("down") }
        private fun touch(path: String) { files[path]?.let { files[path] = it.copy(modified = "t${++clock}") } }
        private fun carry(from: String, to: String) {
            if (from !in files) throw ApiException(404, "gone")
            files.keys.filter { it == from || it.startsWith("$from/") }.forEach { old -> val now = to + old.removePrefix(from); files[now] = files.remove(old)!!.copy(path = now, name = now.substringAfterLast('/')) }
            touch(FileOps.parent(from)); touch(FileOps.parent(to))
        }
        override suspend fun list(folder: String): List<FileItem>? { up(); lists++; return if (folder != "Home" && folder !in files) null else files.values.filter { FileOps.parent(it.path) == folder } }
        override suspend fun newFolder(parent: String, name: String) { up(); calls += "mkdir $parent/$name"; files["$parent/$name"] = folder("$parent/$name", "t${++clock}"); touch(parent) }
        /** A server of 5.9.0: it follows a file to its new place, and refuses a change made from an older copy. */
        var refuses = false
        val moves = mutableMapOf<String, String>()
        var lists = 0
        private fun still(path: String, seen: String?) {
            if (seen == null) return
            val now = files[moves[path] ?: path] ?: return
            if (now.path != path || now.modified != seen)
                throw ApiException(409, """{"detail":{"error":"conflict","message":"changed","current":{"name":"${now.name}","path":"${now.path}","type":"${now.type}","size":${now.size},"modified":"${now.modified}"}}}""")
        }
        override suspend fun refusesOlder() = refuses
        override suspend fun rename(path: String, name: String, seen: String?) { up(); still(path, seen); if (FileOps.parent(path) + "/" + name in files) throw ApiException(422, "taken"); calls += "rename $path $name"; carry(path, FileOps.parent(path) + "/" + name) }
        override suspend fun move(path: String, to: String, seen: String?) { up(); still(path, seen); calls += "move $path $to"; carry(path, to + "/" + path.substringAfterLast('/')) }
        override suspend fun delete(path: String, seen: String?) { up(); still(path, seen); if (seen != null && path !in files) throw ApiException(404, "gone"); calls += "delete $path"; files.keys.removeAll { it == path || it.startsWith("$path/") }; touch(FileOps.parent(path)) }
        val texts = mutableMapOf<String, String>()
        override suspend fun write(path: String, text: String) { up(); calls += "write $path"; texts[path] = text; files[path] = files[path]!!.copy(size = text.toByteArray().size.toLong(), modified = "t${++clock}") }
        override suspend fun upload(folder: String, name: String, bytes: ByteArray, mime: String) { up(); calls += "upload $folder/$name ${bytes.size}"; files["$folder/$name"] = file("$folder/$name", bytes.size.toLong(), "t${++clock}"); touch(folder) }
    }

    private val docs = "Home/Documents"
    private fun delete(id: String, item: FileItem) = FileOp(id, FileOp.DELETE, item.path, size = item.size, itemType = item.type, modified = item.modified)

    @Test fun waitingChangesShowOverTheFolder() {
        val ops = listOf(
            FileOp("1", FileOp.MKDIR, "Home/Documents", "Conferinta"),
            FileOp("2", FileOp.UPLOAD, "Home/Documents", "a.txt", "s", size = 5),
            FileOp("3", FileOp.RENAME, "Home/Documents/old.txt", "new.txt"),
            FileOp("4", FileOp.DELETE, "Home/Documents/gone.txt"),
            FileOp("5", FileOp.MOVE, "Home/Documents/mv.txt", "Home/Documents/Taxe", itemType = "file"),
        )
        val server = listOf(file("Home/Documents/old.txt"), file("Home/Documents/gone.txt"), file("Home/Documents/mv.txt"), folder("Home/Documents/Taxe"))
        val here = FileOps.overlay("Home/Documents", server, ops).map { it.name }
        assertEquals(listOf("Taxe", "Conferinta", "a.txt", "new.txt"), here)
        // The moved file shows in its new folder, and is gone from the old one.
        val there = FileOps.overlay("Home/Documents/Taxe", emptyList(), ops).map { it.path }
        assertEquals(emptyList<String>(), there.filter { it != "Home/Documents/Taxe/mv.txt" })
        assertEquals(listOf("Home/Documents/Taxe/mv.txt"), there)
    }

    @Test fun anUploadWithATakenNameShowsAsKeptBoth() {
        val here = FileOps.overlay("Home/Documents", listOf(file("Home/Documents/a.txt")), listOf(FileOp("1", FileOp.UPLOAD, "Home/Documents", "a.txt", "s")))
        assertEquals(listOf("a.txt", "a (phone).txt"), here.map { it.name })
    }

    @Test fun changesAreSentInOrderAndTheStagedCopyGoes() = runTest {
        val dir = dir(); val q = FileQueue(dir)
        q.add(FileOp("1", FileOp.MKDIR, docs, "Work"))
        q.addUpload("$docs/Work", "plan.txt", "step one".toByteArray(), "text/plain")
        q.add(FileOp("3", FileOp.RENAME, "$docs/x.txt", "y.txt", modified = "m", size = 1))
        val server = Fake(file("$docs/x.txt", modified = "m"))
        assertEquals(3, q.send(server))
        assertEquals(listOf("mkdir $docs/Work", "upload $docs/Work/plan.txt 8", "rename $docs/x.txt y.txt"), server.calls)
        assertTrue(q.ops.value.isEmpty())
        assertEquals(0, File(dir, "staged").list()!!.size)
    }

    @Test fun nothingIsSentWithoutANetworkAndUploadsWaitForWifi() = runTest {
        val q = FileQueue(dir()); val x = file("$docs/x", modified = "m")
        q.add(FileOp("1", FileOp.MKDIR, docs, "Work"))
        q.addUpload(docs, "big.bin", ByteArray(3), "")
        q.add(delete("3", x))
        val server = Fake(x)
        assertEquals(2, q.send(server, uploads = { false }))
        assertEquals(listOf("mkdir $docs/Work", "delete $docs/x"), server.calls)
        assertEquals(listOf(FileOp.UPLOAD), q.ops.value.map { it.kind })
        server.down = true
        try { q.send(server); assertFalse("a down server must not look sent", true) } catch (e: IOException) { }
        assertEquals(1, q.ops.value.size)
        server.down = false
        assertEquals(1, q.send(server))
    }

    @Test fun anUploadNeverOverwritesAndWhatWasDoneToItFollows() = runTest {
        val q = FileQueue(dir()); val server = Fake(file("$docs/a.txt", 9, "m"))
        q.addUpload(docs, "a.txt", ByteArray(2), "")
        q.add(FileOp("2", FileOp.RENAME, "$docs/a.txt", "b.txt", size = 2))
        q.send(server)
        assertEquals(listOf("upload $docs/a (phone).txt 2", "rename $docs/a (phone).txt b.txt"), server.calls)
        assertEquals(9L, server.files.getValue("$docs/a.txt").size)
    }

    @Test fun phoneNamesKeepTheEndingAndCountOn() {
        assertEquals("a.txt", FileOps.phoneName("a.txt", emptySet()))
        assertEquals("a (phone 2).txt", FileOps.phoneName("a.txt", setOf("a.txt", "a (phone).txt")))
        assertEquals(".env (phone)", FileOps.phoneName(".env", setOf(".env")))
    }

    @Test fun aRenameOfSomethingMovedOnTheServerWaitsForAChoice() = runTest {
        val q = FileQueue(dir()); val server = Fake()
        q.add(FileOp("1", FileOp.RENAME, "$docs/a", "b", modified = "m", size = 1))
        q.add(FileOp("2", FileOp.MOVE, "$docs/b", "Home/Other", modified = "m", size = 1))
        q.send(server)
        assertTrue(server.calls.isEmpty())
        // The second change builds on the first, so it waits with it instead of failing on its own.
        assertEquals(listOf(FileOp.CLASH, ""), q.ops.value.map { it.why })
        assertEquals("", q.ops.value[1].problem)
        q.retry("1", force = true); q.send(server)
        assertEquals(FileOp.GONE, q.ops.value.first().why)
    }

    @Test fun aMoveOfSomethingDeletedOnTheServerWaitsAndTakenNamesAreNotOverwritten() {
        val move = FileOp("1", FileOp.MOVE, "$docs/a", "$docs/T", modified = "m", size = 1)
        assertEquals(FileOp.CLASH, (FileOps.check(move, emptyList(), emptyList()) as Verdict.Hold).why)
        assertEquals(FileOp.GONE, (FileOps.check(move, listOf(file("$docs/a")), null) as Verdict.Hold).why)
        assertEquals("", (FileOps.check(move, listOf(file("$docs/a")), listOf(file("$docs/T/a", 7, "z"))) as Verdict.Hold).why)
        assertEquals(Verdict.Send(move), FileOps.check(move, listOf(file("$docs/a")), emptyList()))
        // Already where it should be: the reply was lost, there is nothing to choose.
        assertEquals(Verdict.Done, FileOps.check(move, emptyList(), listOf(file("$docs/T/a", 1, "m"))))
    }

    @Test fun aFileChangedOnTheServerIsNotDeleted() = runTest {
        val q = FileQueue(dir()); val server = Fake(file("$docs/a", 5, "new"), file("$docs/b", 1, "m"))
        q.add(delete("1", file("$docs/a", 5, "old")))
        q.add(delete("2", file("$docs/b", 1, "m")))
        q.add(delete("3", file("$docs/gone", 1, "m")))
        q.send(server)
        assertEquals(listOf("delete $docs/b"), server.calls)
        assertEquals(listOf("1" to FileOp.KEPT), q.ops.value.map { it.id to it.why })
        assertEquals(1, FileOps.overlay(docs, listOf(file("$docs/a", 5, "new")), q.ops.value).size)
    }

    @Test fun thePhonesOwnUploadIntoAFolderIsNoReasonToKeepIt() = runTest {
        val q = FileQueue(dir()); val work = folder("$docs/Work", "w1"); val server = Fake(work)
        q.addUpload("$docs/Work", "a.txt", ByteArray(1), "")
        q.add(delete("2", work))
        q.send(server)
        assertEquals(listOf("upload $docs/Work/a.txt 1", "delete $docs/Work"), server.calls)
        assertTrue(q.ops.value.isEmpty())
    }

    @Test fun deletingAnUploadStillWaitingTakesItBack() {
        val dir = dir(); val q = FileQueue(dir)
        q.addUpload(docs, "a.txt", ByteArray(2), "")
        q.add(FileOp("2", FileOp.DELETE, "$docs/a.txt", size = 2, itemType = "file"))
        assertTrue(q.ops.value.isEmpty())
        assertEquals(0, File(dir, "staged").list()!!.size)
    }

    @Test fun discardingARenameKeepsWhatWasDoneAfterIt() {
        val ops = listOf(
            FileOp("1", FileOp.MOVE, "$docs/a", "$docs/T", modified = "m"),
            FileOp("2", FileOp.RENAME, "$docs/T/a", "b", modified = "m"),
            FileOp("3", FileOp.DELETE, "$docs/T/b", modified = "m"),
        )
        assertEquals(listOf("$docs/a", "$docs/b"), FileOps.discard(ops, "1").map { it.path })
    }

    @Test fun aFolderAlreadyThereIsDoneAndAFileOfThatNameIsNot() {
        val make = FileOp("1", FileOp.MKDIR, docs, "Work")
        assertEquals(Verdict.Done, FileOps.check(make, listOf(folder("$docs/Work"))))
        assertTrue(FileOps.check(make, listOf(file("$docs/Work"))) is Verdict.Hold)
        assertEquals(Verdict.Send(make), FileOps.check(make, emptyList()))
    }

    @Test fun aServerThatRefusesOlderCopiesIsNotReadFirst() = runTest {
        val q = FileQueue(dir()); val server = Fake(file("$docs/a", 5, "new"), file("$docs/b", 1, "m"), file("$docs/c", 1, "m")).apply { refuses = true }
        q.add(delete("1", file("$docs/a", 5, "old")))
        q.add(delete("2", file("$docs/b", 1, "m")))
        q.add(FileOp("3", FileOp.RENAME, "$docs/c", "d", modified = "m", size = 1))
        q.send(server)
        assertEquals(listOf("delete $docs/b", "rename $docs/c d"), server.calls)
        assertEquals(listOf("1" to FileOp.KEPT), q.ops.value.map { it.id to it.why })
        assertEquals(0, server.lists)
    }

    @Test fun aRenameGoesOnWhenOnlyTheTextChangedAndWaitsWhenTheFileMoved() = runTest {
        val q = FileQueue(dir()); val server = Fake(file("$docs/a", 9, "newer"), file("$docs/T/b", 1, "m")).apply { refuses = true; moves["$docs/b"] = "$docs/T/b" }
        q.add(FileOp("1", FileOp.RENAME, "$docs/a", "x", modified = "m", size = 1))
        q.add(FileOp("2", FileOp.RENAME, "$docs/b", "y", modified = "m", size = 1))
        q.send(server)
        assertEquals(listOf("rename $docs/a x"), server.calls)
        assertEquals(listOf("2" to FileOp.CLASH), q.ops.value.map { it.id to it.why })
    }

    @Test fun aRenameWhoseReplyWasLostIsDoneAndATakenNameSaysSo() = runTest {
        val q = FileQueue(dir()); val server = Fake(file("$docs/x", 1, "m"), file("$docs/c", 1, "m"), file("$docs/taken", 1, "t")).apply { refuses = true; moves["$docs/a"] = "$docs/x" }
        q.add(FileOp("1", FileOp.RENAME, "$docs/a", "x", modified = "m", size = 1))
        q.add(FileOp("2", FileOp.RENAME, "$docs/c", "taken", modified = "m", size = 1))
        q.send(server)
        assertTrue(server.calls.isEmpty())
        assertEquals(listOf("2" to "That name is taken on the server"), q.ops.value.map { it.id to it.problem })
    }

    @Test fun aFolderIsDeletedAfterThePhonesOwnUploadIntoIt() = runTest {
        val q = FileQueue(dir()); val work = folder("$docs/Work", "w1"); val server = Fake(work).apply { refuses = true }
        q.addUpload("$docs/Work", "a.txt", ByteArray(1), "")
        q.add(delete("2", work)); q.add(delete("3", file("$docs/gone", 1, "m")))
        q.send(server)
        assertEquals(listOf("upload $docs/Work/a.txt 1", "delete $docs/Work"), server.calls)
        assertTrue(q.ops.value.isEmpty())
    }

    @Test fun anEditedTextWaitsAndIsSentOverTheFileAsOpened() = runTest {
        val note = file("$docs/note.md", 3, "m1")
        val server = Fake(note); server.down = true
        val q = FileQueue(dir())
        q.addWrite(note, "one")
        q.addWrite(note, "two words")
        assertEquals("one waiting change per file", 1, q.ops.value.size)
        assertEquals("two words", q.waitingText(note.path))
        server.down = false
        assertEquals(1, q.send(server))
        assertEquals("two words", server.texts[note.path])
        assertTrue(q.ops.value.isEmpty())
    }

    @Test fun aTextChangedOnTheWebIsNotWrittenOver() = runTest {
        val note = file("$docs/note.md", 3, "m1")
        val server = Fake(note.copy(modified = "m2", size = 9))
        val q = FileQueue(dir())
        q.addWrite(note, "mine")
        assertEquals(0, q.send(server))
        assertEquals(FileOp.CLASH, q.ops.value.single().why)
        assertFalse(server.calls.any { it.startsWith("write") })
        // Keeping the phone's sends it over the web's.
        q.retry(q.ops.value.single().id, force = true)
        assertEquals(1, q.send(server))
        assertEquals("mine", server.texts[note.path])
    }

    @Test fun aDeletionAfterAnEditIsNotTakenForAWebChange() = runTest {
        val note = file("$docs/note.md", 3, "m1")
        val server = Fake(note); server.down = true
        val q = FileQueue(dir())
        q.addWrite(note, "edited")
        q.add(delete(q.id(), note))
        server.down = false
        assertEquals(2, q.send(server))
        assertFalse(note.path in server.files)
    }
}
