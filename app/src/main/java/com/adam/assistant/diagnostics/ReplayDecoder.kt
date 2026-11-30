package com.adam.assistant.diagnostics

import org.json.JSONObject

/**
 * Minimal seam over a streaming recognizer so replay aggregation is
 * JVM-testable without the native Vosk library.
 *
 * Implementations return Vosk-shaped JSON (`{"text": "..."}`), exactly as the
 * real recognizer does, so [ReplayDecoder] parses identically in tests and on
 * device.
 */
interface StreamingRecognizer {
    /** Feeds PCM16. Returns true when a complete final was produced. */
    fun acceptWaveform(samples: ShortArray, length: Int): Boolean

    /** Result of the last completed final, as Vosk JSON. */
    fun resultJson(): String

    /** Flush: EOF final for whatever audio is still buffered, as Vosk JSON. */
    fun finalResultJson(): String

    fun close()
}

/**
 * Feeds a whole clip through a recognizer and returns the ordered finals.
 *
 * Vosk accumulates finals as it detects endpoints and needs an explicit EOF
 * flush (`finalResult`); naive loops duplicate the tail (the flushed final
 * repeats the last segment). [addFinal] collapses consecutive duplicates, and
 * the EOF flush is always attempted exactly once. This is the "accumulates
 * finals and flushes EOF without duplication" guarantee of Task 8 item 4.
 */
object ReplayDecoder {

    const val DEFAULT_FRAME_SAMPLES = 4_000

    fun decode(
        recognizer: StreamingRecognizer,
        samples: ShortArray,
        frameSize: Int = DEFAULT_FRAME_SAMPLES
    ): List<String> {
        require(frameSize > 0) { "frameSize must be > 0" }
        val finals = ArrayList<String>()
        var i = 0
        while (i < samples.size) {
            val n = minOf(frameSize, samples.size - i)
            val frame = samples.copyOfRange(i, i + n)
            if (recognizer.acceptWaveform(frame, n)) {
                addFinal(finals, recognizer.resultJson())
            }
            i += n
        }
        // EOF flush: always run once, even for empty input, so a recognizer
        // that only emits on flush still yields its final.
        addFinal(finals, recognizer.finalResultJson())
        return finals
    }

    /** Full recognised text, finals joined by a single space. */
    fun decodeText(
        recognizer: StreamingRecognizer,
        samples: ShortArray,
        frameSize: Int = DEFAULT_FRAME_SAMPLES
    ): String = decode(recognizer, samples, frameSize).joinToString(" ").trim()

    private fun addFinal(out: MutableList<String>, json: String) {
        val text = try {
            JSONObject(json).optString("text").trim()
        } catch (_: Throwable) {
            ""
        }
        if (text.isEmpty()) return
        if (out.lastOrNull() == text) return
        out.add(text)
    }
}
