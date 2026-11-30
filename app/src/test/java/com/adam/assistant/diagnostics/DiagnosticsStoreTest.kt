package com.adam.assistant.diagnostics

import java.io.File
import java.nio.file.Files
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class DiagnosticsStoreTest {

    private fun tempDir(): File = Files.createTempDirectory("adam-diag").toFile()

    private fun report(end: EndReason = EndReason.ENDPOINT_SILENCE) = CaptureReport(
        kind = CaptureKind.SHORT_COMMAND,
        source = AudioSourceChoice.MIC,
        endReason = end,
        sampleRate = WavIo.CANONICAL_SAMPLE_RATE,
        channels = WavIo.CANONICAL_CHANNELS,
        totalSamples = 1_600,
        durationMs = 100,
        speechDetected = true,
        peak = 2_000,
        rms = 500,
        wavPath = null
    )

    @Test
    fun saveListAndDeleteRoundTrip() {
        val dir = tempDir()
        val store = DiagnosticsStore(dir)
        store.save("short", ShortArray(1_600), report())
        store.save("long", ShortArray(3_200), report(EndReason.HARD_CAP))

        val clips = store.list()
        assertEquals(2, clips.size)
        assertEquals("long", clips[0].name) // sorted by name
        assertEquals(1_600 * 2 + 44, store.list().first { it.name == "short" }.sizeBytes)
        assertTrue(store.totalBytes() > 0)
        assertTrue(clips[0].report!!.isFile)
        assertTrue(clips[0].report!!.readText().contains("HARD_CAP"))

        assertTrue(store.delete("short"))
        assertEquals(1, store.list().size)
        assertFalse(store.delete("does-not-exist"))
        assertEquals(1, store.deleteAll())
        assertEquals(0, store.list().size)
        dir.deleteRecursively()
    }

    @Test
    fun namesAreSanitised() {
        val dir = tempDir()
        val store = DiagnosticsStore(dir)
        store.save("../evil clip", ShortArray(16), report())
        val clip = store.list().single()
        assertFalse(clip.name.contains(".."))
        assertFalse(clip.name.contains("/"))
        assertTrue(clip.wav.canonicalPath.startsWith(dir.canonicalPath))
        dir.deleteRecursively()
    }

    @Test
    fun reportSummaryHasNoTranscript() {
        val summary = report().summary()
        assertTrue(summary.contains("end=ENDPOINT_SILENCE"))
        assertNull(summary.toRegex().find("\\{\"text\""))
    }
}
