package com.adam.assistant.diagnostics

import org.vosk.Model
import org.vosk.Recognizer

/**
 * [StreamingRecognizer] backed by a real Vosk recognizer, used only by
 * diagnostics replay.
 *
 * It is fed pre-recorded PCM from a WAV file — never from a microphone — so
 * replay exercises the recognizer deterministically without any capture.
 */
class VoskStreamingRecognizer(model: Model, sampleRate: Float) : StreamingRecognizer {

    private val recognizer = Recognizer(model, sampleRate)

    override fun acceptWaveform(samples: ShortArray, length: Int): Boolean {
        val bytes = ByteArray(length * 2)
        for (i in 0 until length) {
            val v = samples[i].toInt()
            bytes[i * 2] = (v and 0xFF).toByte()
            bytes[i * 2 + 1] = (v shr 8 and 0xFF).toByte()
        }
        return recognizer.acceptWaveForm(bytes, bytes.size)
    }

    override fun resultJson(): String = recognizer.result

    override fun finalResultJson(): String = recognizer.finalResult

    override fun close() {
        try { recognizer.close() } catch (_: Throwable) { }
    }
}
