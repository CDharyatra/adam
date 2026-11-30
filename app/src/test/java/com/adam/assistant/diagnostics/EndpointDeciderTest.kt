package com.adam.assistant.diagnostics

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class EndpointDeciderTest {

    private val short = DiagnosticCaptureOptions.shortCommand()
    private val silence = DiagnosticCaptureOptions.genuineSilence()

    @Test
    fun keepsRecordingWhileNothingIsDue() {
        assertNull(
            EndpointDecider.decide(
                elapsedMs = 500, silentForMs = 0, heardSpeech = false,
                sampleCount = 8_000, manualStop = false, options = silence
            )
        )
    }

    @Test
    fun manualStopEndsImmediately() {
        assertEquals(
            EndReason.MANUAL_END,
            EndpointDecider.decide(
                elapsedMs = 600, silentForMs = 100, heardSpeech = true,
                sampleCount = 9_600, manualStop = true, options = short
            )
        )
    }

    @Test
    fun manualStopTooShortIsRejected() {
        assertEquals(
            EndReason.TOO_SHORT,
            EndpointDecider.decide(
                elapsedMs = 60, silentForMs = 0, heardSpeech = false,
                sampleCount = 400, manualStop = true, options = short
            )
        )
    }

    @Test
    fun endpointSilenceOnlyAfterSpeech() {
        // Speech heard, then >1.2 s quiet.
        assertEquals(
            EndReason.ENDPOINT_SILENCE,
            EndpointDecider.decide(
                elapsedMs = 3_000, silentForMs = 1_300, heardSpeech = true,
                sampleCount = 48_000, manualStop = false, options = short
            )
        )
        // Same quiet time but speech was never heard: not endpoint silence.
        assertNull(
            EndpointDecider.decide(
                elapsedMs = 3_000, silentForMs = 1_300, heardSpeech = false,
                sampleCount = 48_000, manualStop = false, options = silence
            )
        )
    }

    @Test
    fun genuineSilenceHitsNoSpeechTimeoutNotHardCap() {
        // No speech at all, past the 5 s no-speech timeout but well before the
        // 15 s hard cap: must be NO_SPEECH_TIMEOUT, never a 15 s decode.
        assertEquals(
            EndReason.NO_SPEECH_TIMEOUT,
            EndpointDecider.decide(
                elapsedMs = 5_200, silentForMs = 5_200, heardSpeech = false,
                sampleCount = 83_200, manualStop = false, options = silence
            )
        )
    }

    @Test
    fun hardCapWinsWhenSpeechNeverStopsAndNoTimeoutSet() {
        val longDictation = DiagnosticCaptureOptions.longDictation()
        assertEquals(
            EndReason.HARD_CAP,
            EndpointDecider.decide(
                elapsedMs = 30_000, silentForMs = 0, heardSpeech = true,
                sampleCount = 480_000, manualStop = false, options = longDictation
            )
        )
    }

    @Test
    fun manualStopBeatsHardCapAndTimeout() {
        assertEquals(
            EndReason.MANUAL_END,
            EndpointDecider.decide(
                elapsedMs = 30_000, silentForMs = 5_000, heardSpeech = false,
                sampleCount = 480_000, manualStop = true, options = silence
            )
        )
    }
}
