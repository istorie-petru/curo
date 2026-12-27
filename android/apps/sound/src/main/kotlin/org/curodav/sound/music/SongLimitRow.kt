package org.curodav.sound.music

import androidx.compose.foundation.layout.Box
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import org.curodav.design.CurodavValueRow
import org.curodav.design.tr
import org.curodav.sound.R

/** "Keep at most N songs on this phone": one row, its choices in a small menu. */
@Composable
fun SongLimitRow(limit: Int, onPick: (Int) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        CurodavValueRow(tr(R.string.keep_at_most), SongLimit.name(limit)) { open = true }
        DropdownMenu(open, { open = false }) {
            SongLimit.choices.forEach { c -> DropdownMenuItem({ Text(SongLimit.name(c)) }, { open = false; onPick(c) }) }
        }
    }
}
