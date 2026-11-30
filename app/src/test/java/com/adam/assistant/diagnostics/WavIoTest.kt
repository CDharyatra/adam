package com.adam.assistant.diagnostics

import java.io.File
import java.nio.file.Files
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class WavIoTest {

    private fun tempDir(): File =
        Files.createTempDirectory("adam-wav").toFile()

    @Test
    fun roundTripPreservesSamples() {
        val dir = tempDir()
        val samples = ShortArray(1_000) { (it * 31 - 15_000).toShort() }
        val file = File(dir, "clip.wav")
        WavIo.writeWav(file, samples)
        val read = WavIo.readWav(file)
        assertEquals(WavIo.CANONICAL_SAMPLE_RATE, read.sampleRate)
        assertEquals(WavIo.CANONICAL_CHANNELS, read.channels)
        assertArrayEquals(samples, read.samples)
        assertEquals(1_000, read.frameCount)
        assertEquals(62, read.durationMs) // 1000 / 16000 ≈ 62 ms
        dir.deleteRecursively()
    }

    @Test
    fun headerIsCanonicalPcm16() {
        val dir = tempDir()
        val file = File(dir, "clip.wav")
        WavIo.writeWav(file, ShortArray(4))
        val b = file.readBytes()
        assertEquals("RIFF", String(b, 0, 4, Charsets.US_ASCII))
        assertEquals("WAVE", String(b, 8, 4, Charsets.US_ASCII))
        assertEquals("fmt ", String(b, 12, 4, Charsets.US_ASCII))
        assertEquals(16, le32(b, 16))                 // fmt chunk size
        assertEquals(1, le16(b, 20))                  // PCM
        assertEquals(1, le16(b, 22))                  // mono
        assertEquals(16_000, le32(b, 24))             // sample rate
        assertEquals(16_000 * 2, le32(b, 28))         // byte rate
        assertEquals(2, le16(b, 32))                  // block align
        assertEquals(16, le16(b, 34))                 // bits
        assertEquals("data", String(b, 36, 4, Charsets.US_ASCII))
        assertEquals(8, le32(b, 40))                  // 4 samples * 2 bytes
        assertEquals(44 + 8, b.size)
        dir.deleteRecursively()
    }

    @Test
    fun emptyClipIsAValidHeaderOnlyFile() {
        val dir = tempDir()
        val file = File(dir, "empty.wav")
        WavIo.writeWav(file, ShortArray(0))
        val read = WavIo.readWav(file)
        assertEquals(0, read.samples.size)
        assertEquals(0L, read.durationMs)
        dir.deleteRecursively()
    }

    @Test
    fun stereoDownmixAveragesChannels() {
        val dir = tempDir()
        val file = File(dir, "stereo.wav")
        // frames: (100,300) (200,400) -> mono (200,300)
        val interleaved = shortArrayOf(100, 300, 200, 400)
        WavIo.writeWav(file, interleaved, sampleRate = 16_000, channels = 2)
        val read = WavIo.readWav(file)
        assertEquals(2, read.channels)
        val mono = WavIo.downmixToMono(read.samples, read.channels)
        assertArrayEquals(shortArrayOf(200, 300), mono)
        dir.deleteRecursively()
    }

    @Test
    fun canonicalizeResamplesTo16kMono() {
        val dir = tempDir()
        val file = File(dir, "8k.wav")
        val samples = ShortArray(800) { (it * 10).toShort() } // 100 ms at 8 kHz
        WavIo.writeWav(file, samples, sampleRate = 8_000, channels = 1)
        val read = WavIo.readWav(file)
        val canon = WavIo.canonicalize(read.samples, read.sampleRate, read.channels)
        assertEquals(1_600, canon.size) // doubled to 16 kHz
        dir.deleteRecursively()
    }

    @Test
    fun extraChunksAreSkipped() {
        val dir = tempDir()
        val file = File(dir, "extra.wav")
        // Build a canonical WAV, then splice a zero-length LIST chunk after fmt.
        val base = File(dir, "base.wav")
        WavIo.writeWav(base, shortArrayOf(1, 2, 3, 4))
        val b = base.readBytes()
        val listChunk = "LIST".toByteArray(Charsets.US_ASCII) +
            byteArrayOf(4, 0, 0, 0) + "INFO".toByteArray(Charsets.US_ASCII)
        val out = b.copyOfRange(0, 36) + listChunk + b.copyOfRange(36, b.size)
        file.writeBytes(out)
        val read = WavIo.readWav(file)
        assertArrayEquals(shortArrayOf(1, 2, 3, 4), read.samples)
        dir.deleteRecursively()
    }

    @Test
    fun corruptAndTruncatedFilesAreRejected() {
        val dir = tempDir()
        val tiny = File(dir, "tiny.wav")
        tiny.writeBytes(ByteArray(10))
        assertThrows(WavIo.WavFormatException::class.java) { WavIo.readWav(tiny) }

        val notRiff = File(dir, "notriff.wav")
        notRiff.writeBytes("NOTAWAVFILE".toByteArray() + ByteArray(64))
        assertThrows(WavIo.WavFormatException::class.java) { WavIo.readWav(notRiff) }

        val truncated = File(dir, "trunc.wav")
        val base = File(dir, "base2.wav")
        WavIo.writeWav(base, ShortArray(100))
        val b = base.readBytes()
        truncated.writeBytes(b.copyOfRange(0, 60)) // header claims more data
        assertThrows(WavIo.WavFormatException::class.java) { WavIo.readWav(truncated) }

        val nonPcm = File(dir, "nonpcm.wav")
        val np = b.copyOf()
        np[20] = 3; np[21] = 0 // format = IEEE float
        nonPcm.writeBytes(np)
        assertThrows(WavIo.WavFormatException::class.java) { WavIo.readWav(nonPcm) }
        dir.deleteRecursively()
    }

    @Test
    fun floatRoundTripClamps() {
        val f = floatArrayOf(-2f, -0.5f, 0f, 0.5f, 2f)
        val pcm = WavIo.floatToPcm16(f)
        assertTrue(pcm[0] >= -32768 && pcm[0] <= 0)
        assertTrue(pcm.last() <= 32767)
        val back = WavIo.pcm16ToFloat(pcm)
        assertEquals(5, back.size)
        assertTrue(back[1] < 0f)
    }

    @Test
    fun knownToneRoundTripsByteExactly() {
        // A deterministic "known tone": one cycle of a sine at the canonical
        // rate, quantised to PCM16. The file must reproduce it exactly.
        val dir = tempDir()
        val file = File(dir, "tone.wav")
        val n = 160 // 10 ms
        val tone = ShortArray(n) {
            (kotlin.math.sin(2.0 * Math.PI * it / 16.0) * 12000).toInt().toShort()
        }
        WavIo.writeWav(file, tone)
        val read = WavIo.readWav(file)
        assertArrayEquals(tone, read.samples)
        dir.deleteRecursively()
    }

    @Test
    fun extremeSamplesSurviveRoundTrip() {
        val dir = tempDir()
        val file = File(dir, "extremes.wav")
        val samples = shortArrayOf(Short.MIN_VALUE, -1, 0, 1, Short.MAX_VALUE)
        WavIo.writeWav(file, samples)
        assertArrayEquals(samples, WavIo.readWav(file).samples)
        dir.deleteRecursively()
    }

    @Test
    fun metricsClassifySpeech() {
        val quiet = AudioMetrics.of(ShortArray(100) { 100 })
        assertEquals(false, quiet.speechDetected)
        val loud = AudioMetrics.of(shortArrayOf(0, 50, -2_000, 30))
        assertEquals(true, loud.speechDetected)
        assertEquals(2_000, loud.peak)
    }

    private fun le16(b: ByteArray, i: Int) =
        (b[i].toInt() and 0xFF) or ((b[i + 1].toInt() and 0xFF) shl 8)

    private fun le32(b: ByteArray, i: Int) =
        (b[i].toInt() and 0xFF) or
            ((b[i + 1].toInt() and 0xFF) shl 8) or
            ((b[i + 2].toInt() and 0xFF) shl 16) or
            ((b[i + 3].toInt() and 0xFF) shl 24)
}
