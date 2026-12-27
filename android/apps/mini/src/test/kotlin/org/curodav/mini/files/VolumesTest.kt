package org.curodav.mini.files

import org.curodav.sdk.FileItem
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class VolumesTest {
    @Test fun alphaComesFirstThenEachDeviceFolderLettered() {
        val found = volumesOf(listOf(FileItem("Laptop", "Volumes/Laptop", "folder"), FileItem("notes.txt", "Volumes/notes.txt", "file"), FileItem("Phone", "Volumes/Phone", "folder")))
        assertEquals(listOf("Alpha", "Beta Laptop", "Gamma Phone"), found.map { it.label })
        assertEquals("Collections/Notes", found.first().path)
    }

    @Test fun aVolumeHoldsItsFoldersAndAlphaHoldsTemplates() {
        val (alpha, laptop) = volumesOf(listOf(FileItem("Laptop", "Volumes/Laptop", "folder")))
        assertTrue(laptop.holds("Volumes/Laptop/Facultate"))
        assertFalse(laptop.holds("Volumes/Laptops"))
        assertTrue(alpha.holds("Templates/Fișă"))
        assertFalse(alpha.holds("Collections/Books"))
    }
}
