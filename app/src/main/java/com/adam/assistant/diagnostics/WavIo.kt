package com.adam.assistant.diagnostics

import java.io.File
import java.io.IOException
import java.io.RandomAccessFile

/**
 * Canonical PCM audio I/O for capture diagnostics (Task 8).
 *
 * Canonical form: RIFF/WAVE, PCM (format 1), 16-bit little-endian, 16 kHz,
 * mono. [writeWav] always writes that form. [readWav] parses arbitrary PCM16
 * WAV files (any rate and channel count; unknown chunks are skipped) so the
 * fixture set can exercise stereo, downmix and resample paths.
 *
 * Pure Kotlin (no Android types) so the whole matrix is JVM-testable.
 */
object WavIo {

    const val CANONICAL_SAMPLE_RATE = 16_000
    const val CANONICAL_CHANNELS = 1
    const val BITS_PER_SAMPLE = 16

    data class WavAudio(
        val sampleRate: Int,
        val channels: Int,
        val samples: ShortArray
    ) {
        val frameCount: Int get() = if (channels > 0) samples.size / channels else 0
        val durationMs: Long get() = if (sampleRate > 0) frameCount * 1000L / sampleRate else 0L

        // ShortArray is a reference type; data-class equals on arrays is
        // identity-based, so compare explicitly for tests.
        override fun equals(other: Any?): Boolean {
            if (this === other) return true
            if (other !is WavAudio) return false
            return sampleRate == other.sampleRate &&
                channels == other.channels &&
                samples.contentEquals(other.samples)
        }

        override fun hashCode(): Int =
            (sampleRate * 31 + channels) * 31 + samples.contentHashCode()
    }

    /** Thrown for non-PCM, non-16-bit, truncated or non-RIFF input. */
    class WavFormatException(message: String) : IOException(message)

    /** Writes a canonical (or explicitly sized) PCM16 WAV. */
    fun writeWav(
        file: File,
        samples: ShortArray,
        sampleRate: Int = CANONICAL_SAMPLE_RATE,
        channels: Int = CANONICAL_CHANNELS
    ) {
        require(sampleRate > 0) { "sampleRate must be > 0" }
        require(channels > 0) { "channels must be > 0" }
        file.parentFile?.mkdirs()
        val dataBytes = samples.size * 2
        val byteRate = sampleRate * channels * BITS_PER_SAMPLE / 8
        val blockAlign = channels * BITS_PER_SAMPLE / 8
        RandomAccessFile(file, "rw").use { raf ->
            raf.setLength(0)
            raf.write(ascii("RIFF"))
            raf.write(le32(36 + dataBytes))
            raf.write(ascii("WAVE"))
            raf.write(ascii("fmt "))
            raf.write(le32(16))
            raf.write(le16(1)) // PCM
            raf.write(le16(channels))
            raf.write(le32(sampleRate))
            raf.write(le32(byteRate))
            raf.write(le16(blockAlign))
            raf.write(le16(BITS_PER_SAMPLE))
            raf.write(ascii("data"))
            raf.write(le32(dataBytes))
            for (s in samples) {
                raf.write(s.toInt() and 0xFF)
                raf.write(s.toInt() shr 8 and 0xFF)
            }
        }
    }

    /** Parses a PCM16 WAV. Rejects non-PCM, non-16-bit and truncated files. */
    fun readWav(file: File): WavAudio {
        val bytes = file.readBytes()
        if (bytes.size < 44) {
            throw WavFormatException("File too small for a WAV header (${bytes.size} bytes)")
        }
        if (!bytes.matchesAscii(0, "RIFF") || !bytes.matchesAscii(8, "WAVE")) {
            throw WavFormatException("Not a RIFF/WAVE file")
        }
        var pos = 12
        var sampleRate = 0
        var channels = 0
        var format = 0
        var bits = 0
        var dataOffset = -1
        var dataSize = 0
        while (pos + 8 <= bytes.size) {
            val id = String(bytes, pos, 4, Charsets.US_ASCII)
            val size = le32(bytes, pos + 4)
            val body = pos + 8
            if (size < 0 || body + size > bytes.size) {
                throw WavFormatException("Chunk '$id' overruns the file")
            }
            when (id) {
                "fmt " -> {
                    if (size < 16) throw WavFormatException("Short fmt chunk ($size)")
                    format = le16(bytes, body)
                    channels = le16(bytes, body + 2)
                    sampleRate = le32(bytes, body + 4)
                    bits = le16(bytes, body + 14)
                }
                "data" -> {
                    dataOffset = body
                    dataSize = size
                }
                // 'LIST', 'fact', 'bext', padding … ignored.
            }
            pos = body + size + (size and 1)
        }
        if (dataOffset < 0) throw WavFormatException("No data chunk")
        if (format != 1) throw WavFormatException("Not PCM (format=$format)")
        if (bits != BITS_PER_SAMPLE) throw WavFormatException("Unsupported bit depth ($bits)")
        if (channels <= 0) throw WavFormatException("Invalid channel count ($channels)")
        if (sampleRate <= 0) throw WavFormatException("Invalid sample rate ($sampleRate)")
        val frames = dataSize / 2
        val samples = ShortArray(frames)
        for (i in 0 until frames) {
            val lo = bytes[dataOffset + i * 2].toInt() and 0xFF
            val hi = bytes[dataOffset + i * 2 + 1].toInt()
            samples[i] = ((hi shl 8) or lo).toShort()
        }
        return WavAudio(sampleRate, channels, samples)
    }

    fun pcm16ToFloat(samples: ShortArray): FloatArray =
        FloatArray(samples.size) { (samples[it] / 32768f).coerceIn(-1f, 1f) }

    fun floatToPcm16(floats: FloatArray): ShortArray =
        ShortArray(floats.size) { (floats[it].coerceIn(-1f, 1f) * 32767f).toInt().toShort() }

    /** Averages interleaved channels into mono. */
    fun downmixToMono(samples: ShortArray, channels: Int): ShortArray {
        require(channels > 1) { "downmix needs > 1 channel" }
        val frames = samples.size / channels
        val out = ShortArray(frames)
        for (f in 0 until frames) {
            var sum = 0
            for (c in 0 until channels) sum += samples[f * channels + c]
            out[f] = (sum / channels).toShort()
        }
        return out
    }

    /** Linear-interpolation resample. Input is treated as mono. */
    fun resampleLinear(samples: ShortArray, fromRate: Int, toRate: Int): ShortArray {
        require(fromRate > 0 && toRate > 0) { "rates must be > 0" }
        if (fromRate == toRate || samples.isEmpty()) return samples
        val outLen = (samples.size.toLong() * toRate / fromRate).toInt().coerceAtLeast(1)
        val out = ShortArray(outLen)
        val step = fromRate.toDouble() / toRate.toDouble()
        for (i in 0 until outLen) {
            val srcPos = i * step
            val i0 = srcPos.toInt().coerceIn(0, samples.size - 1)
            val i1 = (i0 + 1).coerceAtMost(samples.size - 1)
            val frac = srcPos - i0
            val v = samples[i0] * (1 - frac) + samples[i1] * frac
            out[i] = v.toInt().coerceIn(-32768, 32767).toShort()
        }
        return out
    }

    /** Downmix then resample any PCM16 input to canonical 16 kHz mono. */
    fun canonicalize(samples: ShortArray, srcRate: Int, srcChannels: Int): ShortArray {
        val mono = if (srcChannels > 1) downmixToMono(samples, srcChannels) else samples
        return if (srcRate != CANONICAL_SAMPLE_RATE) {
            resampleLinear(mono, srcRate, CANONICAL_SAMPLE_RATE)
        } else {
            mono
        }
    }

    // ── helpers ──────────────────────────────────────────────────────────────

    private fun ascii(s: String) = s.toByteArray(Charsets.US_ASCII)

    private fun le16(v: Int) = byteArrayOf((v and 0xFF).toByte(), (v shr 8 and 0xFF).toByte())

    private fun le32(v: Int) = byteArrayOf(
        (v and 0xFF).toByte(),
        (v shr 8 and 0xFF).toByte(),
        (v shr 16 and 0xFF).toByte(),
        (v shr 24 and 0xFF).toByte()
    )

    private fun ByteArray.matchesAscii(offset: Int, expected: String): Boolean {
        if (offset + expected.length > size) return false
        for (i in expected.indices) {
            if (this[offset + i].toInt() and 0xFF != expected[i].code) return false
        }
        return true
    }

    private fun le16(b: ByteArray, i: Int): Int =
        (b[i].toInt() and 0xFF) or ((b[i + 1].toInt() and 0xFF) shl 8)

    private fun le32(b: ByteArray, i: Int): Int =
        (b[i].toInt() and 0xFF) or
            ((b[i + 1].toInt() and 0xFF) shl 8) or
            ((b[i + 2].toInt() and 0xFF) shl 16) or
            ((b[i + 3].toInt() and 0xFF) shl 24)
}
