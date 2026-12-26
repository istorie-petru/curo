package org.curodav.sound.music

import androidx.media3.common.C
import androidx.media3.common.audio.AudioProcessor
import androidx.media3.common.audio.BaseAudioProcessor
import androidx.media3.common.util.UnstableApi
import java.nio.ByteBuffer
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.pow
import kotlin.math.sin
import org.curodav.design.tr
import org.curodav.sound.R

/** Ten bands, in decibels. Kept apart from the audio code so settings and presets are easily tested. */
object Bands {
    val frequencies = listOf(31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)
    const val MAX = 12f
    val flat = List(10) { 0f }
    val presets get() = linkedMapOf(
        tr(R.string.flat) to flat,
        tr(R.string.bass) to listOf(6f, 5f, 4f, 2f, 0f, 0f, 0f, 0f, 0f, 0f),
        tr(R.string.treble) to listOf(0f, 0f, 0f, 0f, 0f, 1f, 2f, 4f, 5f, 6f),
        tr(R.string.voice) to listOf(-3f, -2f, -1f, 1f, 3f, 4f, 3f, 2f, 0f, -1f),
        tr(R.string.rock) to listOf(4f, 3f, 2f, 0f, -1f, 0f, 2f, 3f, 4f, 4f),
        tr(R.string.classical) to listOf(3f, 2f, 1f, 0f, 0f, 0f, -1f, 1f, 2f, 3f),
        tr(R.string.soft) to listOf(0f, 0f, 0f, 0f, 0f, -1f, -2f, -3f, -4f, -5f),
    )

    /** A peaking filter's coefficients (b0, b1, b2, a1, a2), from the Audio EQ Cookbook. */
    fun peaking(frequency: Double, rate: Int, gainDb: Float, q: Double = 1.41): DoubleArray {
        val a = 10.0.pow(gainDb / 40.0)
        val w = 2 * PI * frequency / rate
        val alpha = sin(w) / (2 * q)
        val a0 = 1 + alpha / a
        return doubleArrayOf((1 + alpha * a) / a0, -2 * cos(w) / a0, (1 - alpha * a) / a0, -2 * cos(w) / a0, (1 - alpha / a) / a0)
    }
}

/** The equaliser and even loudness inside the player, so they sound the same on every phone. Works on 16-bit sound; off when flat and level. */
@UnstableApi
class EqualizerProcessor : BaseAudioProcessor() {
    @Volatile private var gains: List<Float> = Bands.flat
    @Volatile private var changed = true
    private var filters: List<DoubleArray> = emptyList()
    private var state = Array(0) { Array(0) { DoubleArray(4) } }
    private var headroom = 1.0
    /** Even loudness: the song's own gain, as a share of full scale (above 1 lifts a quiet song). */
    @Volatile private var level = 1.0

    fun set(next: List<Float>) { gains = next; changed = true }
    fun level(decibels: Double) { level = 10.0.pow(decibels / 20.0) }

    override fun onConfigure(format: AudioProcessor.AudioFormat): AudioProcessor.AudioFormat =
        if (format.encoding == C.ENCODING_PCM_16BIT) format.also { changed = true } else AudioProcessor.AudioFormat.NOT_SET

    private fun build() {
        changed = false
        val rate = inputAudioFormat.sampleRate
        val now = gains
        filters = Bands.frequencies.mapIndexedNotNull { i, f -> now.getOrElse(i) { 0f }.takeIf { it != 0f && f < rate / 2 }?.let { Bands.peaking(f.toDouble(), rate, it) } }
        // Boosted bands are made room for, so loud passages do not clip.
        headroom = 10.0.pow(-(now.maxOrNull() ?: 0f).coerceAtLeast(0f) / 40.0)
        state = Array(inputAudioFormat.channelCount) { Array(filters.size) { DoubleArray(4) } }
    }

    override fun queueInput(input: ByteBuffer) {
        // The player offers empty buffers too, which may be this processor's own.
        if (!input.hasRemaining()) return
        if (changed || state.size != inputAudioFormat.channelCount) build()
        val out = replaceOutputBuffer(input.remaining())
        val level = level
        if (filters.isEmpty() && level == 1.0) { out.put(input); out.flip(); return }
        val channels = state.size
        var channel = 0
        while (input.remaining() >= 2) {
            var x = input.short.toDouble() * headroom * level
            for ((i, c) in filters.withIndex()) {
                val s = state[channel][i]
                val y = c[0] * x + c[1] * s[0] + c[2] * s[1] - c[3] * s[2] - c[4] * s[3]
                s[1] = s[0]; s[0] = x; s[3] = s[2]; s[2] = y
                x = y
            }
            out.putShort(x.coerceIn(-32768.0, 32767.0).toInt().toShort())
            channel = (channel + 1) % channels
        }
        out.flip()
    }

    override fun onFlush() { state.forEach { c -> c.forEach { it.fill(0.0) } } }
}
