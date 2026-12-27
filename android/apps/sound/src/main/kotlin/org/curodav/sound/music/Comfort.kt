package org.curodav.sound.music

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.database.ContentObserver
import android.media.AudioDeviceCallback
import android.media.AudioDeviceInfo
import android.media.AudioManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import kotlin.math.pow
import androidx.core.content.ContextCompat

/**
 * Watches the phone's media volume and its headphones for the player: [onVolume] hears the new media volume, [onHeadphones] hears
 * headphones or a Bluetooth speaker arriving. Going away is not watched here: the player already hears it as "audio becoming noisy".
 */
class Comfort(context: Context, private val onVolume: (Int) -> Unit, private val onHeadphones: () -> Unit, private val onRoute: () -> Unit = {}) {
    private val audio = context.getSystemService(AudioManager::class.java)
    private val resolver = context.contentResolver
    private val main = Handler(Looper.getMainLooper())
    private var last = audio.getStreamVolume(AudioManager.STREAM_MUSIC)
    /** Devices already there when the watch starts are not news; Android names them all once on registering. */
    private var ready = false

    private val app = context.applicationContext

    private fun read() {
        val now = audio.getStreamVolume(AudioManager.STREAM_MUSIC)
        if (now != last) { last = now; onVolume(now) }
    }

    // Android has no public notice for the volume. The volume keys send an unlisted broadcast at once; the system settings
    // change too, a moment later, and catch what the broadcast misses. Either way the volume is read again.
    private val volume = object : ContentObserver(main) {
        override fun onChange(selfChange: Boolean) = read()
    }
    private val keys = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) = read()
    }

    private val devices = object : AudioDeviceCallback() {
        override fun onAudioDevicesAdded(added: Array<out AudioDeviceInfo>) {
            if (ready && added.any { it.isSink && it.type in HEADPHONES }) onHeadphones()
            if (ready) onRoute()
        }
        override fun onAudioDevicesRemoved(removed: Array<out AudioDeviceInfo>) { if (ready) onRoute() }
    }

    /**
     * Sound's own share of the volume on [VolumeCurve]: Android's present step, compared with the curve, for the device
     * the sound goes to. 1 when Android does not say its steps (before Android 9, or a Bluetooth device that sets its own
     * volume), at 0, and at the top step.
     */
    fun share(): Float {
        if (Build.VERSION.SDK_INT < 28) return 1f
        val max = audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
        val step = audio.getStreamVolume(AudioManager.STREAM_MUSIC)
        if (step <= 0 || step >= max) return 1f
        val outputs = audio.getDevices(AudioManager.GET_DEVICES_OUTPUTS).map { it.type }
        val device = outputs.firstOrNull { it in HEADPHONES } ?: AudioDeviceInfo.TYPE_BUILTIN_SPEAKER
        val db = runCatching { audio.getStreamVolumeDb(AudioManager.STREAM_MUSIC, step, device) - audio.getStreamVolumeDb(AudioManager.STREAM_MUSIC, max, device) }
            .getOrNull() ?: return 1f
        if (!db.isFinite() || db > -0.01f) return 1f
        return VolumeCurve.share(step.toDouble() / max, db.toDouble()).toFloat()
    }

    fun start() {
        resolver.registerContentObserver(Settings.System.CONTENT_URI, true, volume)
        ContextCompat.registerReceiver(app, keys, IntentFilter("android.media.VOLUME_CHANGED_ACTION"), ContextCompat.RECEIVER_NOT_EXPORTED)
        audio.registerAudioDeviceCallback(devices, main)
        main.post { ready = true }
    }

    fun stop() {
        resolver.unregisterContentObserver(volume)
        runCatching { app.unregisterReceiver(keys) }
        audio.unregisterAudioDeviceCallback(devices)
    }

    companion object {
        private val HEADPHONES = buildSet {
            addAll(listOf(AudioDeviceInfo.TYPE_WIRED_HEADSET, AudioDeviceInfo.TYPE_WIRED_HEADPHONES, AudioDeviceInfo.TYPE_BLUETOOTH_A2DP,
                AudioDeviceInfo.TYPE_USB_HEADSET, AudioDeviceInfo.TYPE_HEARING_AID))
            if (Build.VERSION.SDK_INT >= 31) addAll(listOf(AudioDeviceInfo.TYPE_BLE_HEADSET, AudioDeviceInfo.TYPE_BLE_SPEAKER))
        }
    }
}

/**
 * The volume keys on a tan curve (István, 2026-12-22): the loudness of a step, from silence to full, rises like tan x
 * between 0 and [THETA] (a little under pi/2), over [RANGE] decibels. Low steps stay quiet and close together, the top
 * step is full volume. Sound can only turn a step down, so where Android's own step is already quieter, it is left alone.
 */
object VolumeCurve {
    const val RANGE = 40.0
    const val THETA = 1.2

    /** The step's loudness on the curve, in dB under full volume; [place] runs from 0 (silent) to 1 (the top step). */
    fun decibels(place: Double): Double = -RANGE * (1 - kotlin.math.tan(THETA * place) / kotlin.math.tan(THETA))

    /** Sound's share of the volume at [place], when Android's own step is [android] dB under full volume. */
    fun share(place: Double, android: Double): Double = 10.0.pow(minOf(0.0, decibels(place) - android) / 20)
}
