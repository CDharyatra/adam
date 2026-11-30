package com.adam.assistant.diagnostics

/** Why a diagnostic capture stopped. Kept explicit so tests can assert each path. */
enum class EndReason {
    /** The user tapped manual end. */
    MANUAL_END,

    /** Speech was heard, then [DiagnosticCaptureOptions.silenceMs] of silence. */
    ENDPOINT_SILENCE,

    /** No speech above threshold before [DiagnosticCaptureOptions.noSpeechTimeoutMs]. */
    NO_SPEECH_TIMEOUT,

    /** Hit [DiagnosticCaptureOptions.maxMs] (long dictation). */
    HARD_CAP,

    /** Stopped almost immediately with no usable audio. */
    TOO_SHORT,

    /** RECORD_AUDIO is not granted. */
    PERMISSION_DENIED,

    /** AudioRecord failed to initialise/start or the device errored. */
    DEVICE_ERROR
}

/** What the clip is meant to exercise (Task 8 item 1). */
enum class CaptureKind { SHORT_COMMAND, LONG_DICTATION, GENUINE_SILENCE, MANUAL }

/** Which `MediaRecorder.AudioSource` the diagnostic used (Task 8 item 6). */
enum class AudioSourceChoice { MIC, VOICE_RECOGNITION }

/**
 * Capture parameters. Defaults follow the production one-shot path (energy
 * endpointing, 1.2 s silence tail, 15 s cap) so diagnostics measure the same
 * path the assistant uses, not a parallel one.
 */
data class DiagnosticCaptureOptions(
    val kind: CaptureKind,
    val source: AudioSourceChoice = AudioSourceChoice.MIC,
    val maxMs: Long = 15_000L,
    val silenceMs: Long = 1_200L,
    val noSpeechTimeoutMs: Long = 7_000L,
    val speechThreshold: Int = 800
) {
    companion object {
        fun shortCommand(source: AudioSourceChoice = AudioSourceChoice.MIC) =
            DiagnosticCaptureOptions(CaptureKind.SHORT_COMMAND, source, maxMs = 12_000L)

        fun longDictation(source: AudioSourceChoice = AudioSourceChoice.MIC) =
            DiagnosticCaptureOptions(
                CaptureKind.LONG_DICTATION, source,
                maxMs = 30_000L, silenceMs = 2_000L, noSpeechTimeoutMs = 15_000L
            )

        /** Genuine silence must end on the no-speech timeout, never a 15 s decode. */
        fun genuineSilence(source: AudioSourceChoice = AudioSourceChoice.MIC) =
            DiagnosticCaptureOptions(
                CaptureKind.GENUINE_SILENCE, source,
                maxMs = 15_000L, noSpeechTimeoutMs = 5_000L
            )
    }
}

/** Peak/RMS of a PCM16 buffer plus a coarse "was there speech" flag. */
data class AudioMetrics(val peak: Int, val rms: Int, val speechDetected: Boolean) {
    companion object {
        fun of(samples: ShortArray, speechThreshold: Int = 800): AudioMetrics {
            if (samples.isEmpty()) return AudioMetrics(0, 0, false)
            var peak = 0
            var sumSq = 0.0
            for (s in samples) {
                val v = s.toInt()
                val a = if (v < 0) -v else v
                if (a > peak) peak = a
                sumSq += (v.toDouble() * v.toDouble())
            }
            val rms = kotlin.math.sqrt(sumSq / samples.size).toInt()
            return AudioMetrics(peak, rms, peak > speechThreshold)
        }
    }
}

/** Result of one diagnostic capture. Pure data so it is easy to serialise/log. */
data class CaptureReport(
    val kind: CaptureKind,
    val source: AudioSourceChoice,
    val endReason: EndReason,
    val sampleRate: Int,
    val channels: Int,
    val totalSamples: Int,
    val durationMs: Long,
    val speechDetected: Boolean,
    val peak: Int,
    val rms: Int,
    /** Absolute path of the saved WAV, or null when not persisted. */
    val wavPath: String?
) {
    /** One-line, transcript-free summary safe for normal logs (Task 8 item 7). */
    fun summary(): String =
        "kind=$kind source=$source end=$endReason dur=${durationMs}ms " +
            "samples=$totalSamples peak=$peak rms=$rms speech=$speechDetected"
}
