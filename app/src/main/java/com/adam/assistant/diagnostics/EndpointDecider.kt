package com.adam.assistant.diagnostics

/**
 * Pure endpoint decision for diagnostics capture (Task 8 item 5).
 *
 * Extracted from the Android capture loop so the four terminal conditions —
 * manual end, hard cap, endpoint silence and the no-speech timeout — plus
 * "too short" are decided by one small, deterministic function that is
 * exhaustively JVM-tested. The device loop only supplies the numbers.
 *
 * Priority matters: an explicit manual stop always wins, then the hard cap,
 * then endpointing. Genuine silence therefore terminates on the **no-speech
 * timeout**, never by running out the hard cap into a full-length decode.
 */
object EndpointDecider {

    /** ~150 ms at the canonical rate; below this a manual clip is unusable. */
    const val MIN_SAMPLES = 16_000 / 7

    /**
     * @param elapsedMs total recording time so far
     * @param silentForMs time since the last above-threshold peak
     * @param heardSpeech whether any peak exceeded the threshold
     * @param manualStop whether the user tapped End
     * @return the [EndReason] to stop with, or null to keep recording
     */
    fun decide(
        elapsedMs: Long,
        silentForMs: Long,
        heardSpeech: Boolean,
        sampleCount: Int,
        manualStop: Boolean,
        options: DiagnosticCaptureOptions,
        minSamples: Int = MIN_SAMPLES
    ): EndReason? {
        if (manualStop) {
            return if (sampleCount < minSamples) EndReason.TOO_SHORT else EndReason.MANUAL_END
        }
        if (elapsedMs >= options.maxMs) return EndReason.HARD_CAP
        if (heardSpeech && silentForMs > options.silenceMs) return EndReason.ENDPOINT_SILENCE
        if (!heardSpeech && elapsedMs > options.noSpeechTimeoutMs) return EndReason.NO_SPEECH_TIMEOUT
        return null
    }
}
