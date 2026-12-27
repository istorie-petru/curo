package org.curodav.sound.music

import android.media.AudioFormat
import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import java.io.File
import java.nio.ByteOrder
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.log10
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.tan

/**
 * Even loudness: every song played at one level, the level streaming services use. The server measures each song and
 * sends the gain with the song list; the phone measures a kept song itself only when the server has not (yet).
 * A quiet song is lifted only as far as its own peak allows, so nothing distorts. Same rules as the server's
 * music_loudness.py.
 */
object Loudness {
    const val TARGET = -14.0
    private const val REPLAYGAIN_REFERENCE = -18.0
    private const val HEADROOM = 1.0

    fun gain(loudness: Double, peak: Double?): Double {
        val wanted = TARGET - loudness
        return if (wanted > 0) min(wanted, max(0.0, -(peak ?: 0.0) - HEADROOM)) else wanted
    }

    /** A file's ReplayGain tags (gain in dB, peak as a share of full scale), as a gain towards [TARGET]. */
    fun fromTags(trackGain: Double, peak: Double?): Double =
        gain(REPLAYGAIN_REFERENCE - trackGain, peak?.takeIf { it > 0 }?.let { 20 * log10(it) })

    /**
     * Measures a kept file the EBU R 128 way (K-weighted, gated, integrated), with its sample peak: (LUFS, dBFS), or null
     * when the file cannot be read. Takes a few seconds; call it off the main thread.
     */
    fun measure(file: File): Pair<Double, Double>? = runCatching { decode(file) }.getOrNull()

    private fun decode(file: File): Pair<Double, Double>? {
        val extractor = MediaExtractor()
        extractor.setDataSource(file.path)
        val index = (0 until extractor.trackCount).firstOrNull { extractor.getTrackFormat(it).getString(MediaFormat.KEY_MIME)?.startsWith("audio/") == true }
            ?: run { extractor.release(); return null }
        extractor.selectTrack(index)
        val input = extractor.getTrackFormat(index)
        val codec = MediaCodec.createDecoderByType(input.getString(MediaFormat.KEY_MIME)!!)
        codec.configure(input, null, null, 0)
        codec.start()
        var meter: Meter? = null
        val info = MediaCodec.BufferInfo()
        var inputDone = false
        try {
            while (true) {
                if (!inputDone) {
                    val i = codec.dequeueInputBuffer(10_000)
                    if (i >= 0) {
                        val size = extractor.readSampleData(codec.getInputBuffer(i)!!, 0)
                        if (size < 0) { codec.queueInputBuffer(i, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM); inputDone = true }
                        else { codec.queueInputBuffer(i, 0, size, extractor.sampleTime, 0); extractor.advance() }
                    }
                }
                val o = codec.dequeueOutputBuffer(info, 10_000)
                if (o >= 0) {
                    val out = codec.getOutputBuffer(o)!!.order(ByteOrder.nativeOrder())
                    out.position(info.offset); out.limit(info.offset + info.size)
                    val format = codec.outputFormat
                    val m = meter ?: Meter(format.getInteger(MediaFormat.KEY_SAMPLE_RATE), format.getInteger(MediaFormat.KEY_CHANNEL_COUNT)).also { meter = it }
                    val float = format.containsKey(MediaFormat.KEY_PCM_ENCODING) && format.getInteger(MediaFormat.KEY_PCM_ENCODING) == AudioFormat.ENCODING_PCM_FLOAT
                    if (float) { val f = out.asFloatBuffer(); while (f.hasRemaining()) m.add(f.get().toDouble()) }
                    else { val s = out.asShortBuffer(); while (s.hasRemaining()) m.add(s.get() / 32768.0) }
                    codec.releaseOutputBuffer(o, false)
                    if (info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0) break
                }
            }
        } finally {
            codec.stop(); codec.release(); extractor.release()
        }
        return meter?.result()
    }

    /** ITU-R BS.1770: two filters per channel, 400 ms blocks every 100 ms, gated at -70 LUFS and 10 LU under the mean. */
    private class Meter(rate: Int, private val channels: Int) {
        private val shelf: DoubleArray
        private val highPass: DoubleArray
        private val state = Array(channels) { DoubleArray(8) }
        private val step = rate / 10
        private var channel = 0
        private var inStep = 0
        private val sums = DoubleArray(channels)
        private val parts = ArrayList<Double>() // each 100 ms: the channels' mean squares added up
        private var peak = 0.0

        init {
            // The filters' coefficients for any sample rate, as libebur128 works them out.
            var k = tan(PI * 1681.974450955533 / rate)
            val q1 = 0.7071752369554196
            val vh = 10.0.pow(3.999843853973347 / 20)
            val vb = vh.pow(0.4996667741545416)
            var a0 = 1 + k / q1 + k * k
            shelf = doubleArrayOf((vh + vb * k / q1 + k * k) / a0, 2 * (k * k - vh) / a0, (vh - vb * k / q1 + k * k) / a0, 2 * (k * k - 1) / a0, (1 - k / q1 + k * k) / a0)
            k = tan(PI * 38.13547087602444 / rate)
            val q2 = 0.5003270373238773
            a0 = 1 + k / q2 + k * k
            highPass = doubleArrayOf(1.0, -2.0, 1.0, 2 * (k * k - 1) / a0, (1 - k / q2 + k * k) / a0)
        }

        fun add(sample: Double) {
            peak = max(peak, abs(sample))
            val s = state[channel]
            var y = shelf[0] * sample + shelf[1] * s[0] + shelf[2] * s[1] - shelf[3] * s[2] - shelf[4] * s[3]
            s[1] = s[0]; s[0] = sample; s[3] = s[2]; s[2] = y
            val x = y
            y = highPass[0] * x + highPass[1] * s[4] + highPass[2] * s[5] - highPass[3] * s[6] - highPass[4] * s[7]
            s[5] = s[4]; s[4] = x; s[7] = s[6]; s[6] = y
            sums[channel] += y * y
            channel = (channel + 1) % channels
            if (channel == 0 && ++inStep == step) {
                parts.add(sums.sum() / step); sums.fill(0.0); inStep = 0
            }
        }

        fun result(): Pair<Double, Double>? {
            val blocks = (0..parts.size - 4).map { (parts[it] + parts[it + 1] + parts[it + 2] + parts[it + 3]) / 4 }
            fun lufs(power: Double) = -0.691 + 10 * log10(power)
            val loud = blocks.filter { it > 0 && lufs(it) > -70 }
            if (loud.isEmpty() || peak <= 0) return null
            val relative = lufs(loud.average()) - 10
            val kept = loud.filter { lufs(it) > relative }
            return lufs(kept.average()) to 20 * log10(peak)
        }
    }
}
