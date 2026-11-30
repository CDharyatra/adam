package com.adam.assistant.diagnostics

import com.k2fsa.sherpa.onnx.OfflineRecognizer
import com.k2fsa.sherpa.onnx.OfflineStream
import com.k2fsa.sherpa.onnx.OnlineRecognizer
import org.json.JSONObject
import org.vosk.Model
import org.vosk.Recognizer

/**
 * Model-agnostic seam so Task 10 can run the **same** held-out corpus through
 * every STT branch and compare them on equal footing.
 *
 * Every implementation consumes canonical 16 kHz mono float samples and returns
 * plain recognised text. Native libraries here are single-thread sensitive
 * (sherpa-onnx's onnxruntime session has crashed with SIGSEGV when decodes
 * arrive from different pool threads), so [EvalRunner] invokes one transcriber
 * from one dedicated thread; the interface is therefore synchronous and does no
 * threading of its own.
 */
interface EvalTranscriber : AutoCloseable {
    /** Stable, human-readable candidate name for the report. */
    val label: String

    /** Recognises one whole clip. Never throws for empty input; returns "". */
    fun transcribe(samples: FloatArray, sampleRate: Int): String
}

/** Offline (batch) sherpa recognizer: Whisper and Moonshine both build one. */
class SherpaOfflineTranscriber(
    override val label: String,
    private val recognizer: OfflineRecognizer
) : EvalTranscriber {

    override fun transcribe(samples: FloatArray, sampleRate: Int): String {
        if (samples.isEmpty()) return ""
        var stream: OfflineStream? = null
        return try {
            stream = recognizer.createStream()
            stream.acceptWaveform(samples, sampleRate)
            recognizer.decode(stream)
            recognizer.getResult(stream).text.orEmpty().trim()
        } finally {
            try { stream?.release() } catch (_: Throwable) { }
        }
    }

    override fun close() {
        try { recognizer.release() } catch (_: Throwable) { }
    }
}

/**
 * Online (streaming) sherpa recognizer — Branch C's Zipformer. Feeds the clip in
 * frames, drains the decoder, and cuts a segment on each endpoint. Deduplicates
 * consecutive identical segments (endpointing can re-emit the same tail) and
 * never exposes partials: only completed endpoint segments plus the EOF tail.
 */
class SherpaOnlineTranscriber(
    override val label: String,
    private val recognizer: OnlineRecognizer,
    private val frameSamples: Int = 8_000
) : EvalTranscriber {

    override fun transcribe(samples: FloatArray, sampleRate: Int): String {
        val stream = recognizer.createStream()
        try {
            val segments = ArrayList<String>()
            var i = 0
            while (i < samples.size) {
                val n = minOf(frameSamples, samples.size - i)
                stream.acceptWaveform(samples.copyOfRange(i, i + n), sampleRate)
                while (recognizer.isReady(stream)) recognizer.decode(stream)
                if (recognizer.isEndpoint(stream)) {
                    addSegment(segments, recognizer.getResult(stream).text)
                    recognizer.reset(stream)
                }
                i += n
            }
            // Half a second of tail silence so trailing frames are flushed, then
            // an explicit EOF before the final result is read.
            stream.acceptWaveform(FloatArray(sampleRate / 2), sampleRate)
            stream.inputFinished()
            while (recognizer.isReady(stream)) recognizer.decode(stream)
            addSegment(segments, recognizer.getResult(stream).text)
            return segments.joinToString(" ").trim()
        } finally {
            try { stream.release() } catch (_: Throwable) { }
        }
    }

    override fun close() {
        try { recognizer.release() } catch (_: Throwable) { }
    }

    private fun addSegment(out: MutableList<String>, text: String) {
        val t = text.trim()
        if (t.isEmpty()) return
        if (out.lastOrNull() == t) return
        out.add(t)
    }
}

/** Vosk streaming reference (the existing production wake/fallback model). */
class VoskEvalTranscriber(
    override val label: String,
    private val model: Model,
    private val frameSamples: Int = 4_000
) : EvalTranscriber {

    override fun transcribe(samples: FloatArray, sampleRate: Int): String {
        val recognizer = Recognizer(model, sampleRate.toFloat())
        try {
            val finals = ArrayList<String>()
            var i = 0
            while (i < samples.size) {
                val n = minOf(frameSamples, samples.size - i)
                val bytes = ByteArray(n * 2)
                for (j in 0 until n) {
                    val s = (samples[i + j] * 32767f).toInt().coerceIn(-32768, 32767)
                    bytes[j * 2] = (s and 0xFF).toByte()
                    bytes[j * 2 + 1] = (s shr 8 and 0xFF).toByte()
                }
                if (recognizer.acceptWaveForm(bytes, bytes.size)) {
                    addFinal(finals, recognizer.result)
                }
                i += n
            }
            addFinal(finals, recognizer.finalResult)
            return finals.joinToString(" ").trim()
        } finally {
            try { recognizer.close() } catch (_: Throwable) { }
        }
    }

    override fun close() {
        try { model.close() } catch (_: Throwable) { }
    }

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
