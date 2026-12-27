package org.curodav.design

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.QrCodeScanner
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions

/** Opens the camera for a QR code and hands over its text; `onScanned` answers false when the text is not what it needs. */
@Composable
fun CurodavScanButton(refused: String, enabled: Boolean = true, onScanned: (String) -> Boolean) {
    var wrong by rememberSaveable { mutableStateOf(false) }
    val scan = rememberLauncherForActivityResult(ScanContract()) { result -> result.contents?.let { wrong = !onScanned(it) } }
    Column {
        FilledTonalButton({
            wrong = false
            scan.launch(ScanOptions().setDesiredBarcodeFormats(ScanOptions.QR_CODE).setPrompt(tr(R.string.cd_point_the_camera_at_the_code_under_settings))
                .setBeepEnabled(false).setOrientationLocked(false))
        }, Modifier.fillMaxWidth(), enabled = enabled) {
            Icon(Icons.Filled.QrCodeScanner, null, Modifier.padding(end = CurodavSpacing.Sm).size(CurodavSpacing.Lg))
            Text(tr(R.string.cd_scan_qr_code))
        }
        if (wrong) Text(refused, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
    }
}
