package org.curodav.design

import android.content.Context
import android.widget.Toast
import org.curodav.sdk.Connection
import org.curodav.sdk.Pairing
import org.curodav.sdk.pairingConnection

/**
 * This app's connection from a scanned or pasted pairing link. A link for every app also connects the other Curodav apps on
 * the phone (each gets only its own token), and the person is told how many, so they need not pair each one.
 */
fun pairAll(context: Context, link: String): Connection? {
    val own = pairingConnection(link, Pairing.appKey(context)) ?: return null
    val others = Pairing.handOff(context, link)
    if (others > 0) Toast.makeText(context, trn(R.plurals.cd_also_connected_apps, others), Toast.LENGTH_LONG).show()
    return own
}
