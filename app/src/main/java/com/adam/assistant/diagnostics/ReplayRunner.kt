package com.adam.assistant.diagnostics

import android.content.Context
import com.adam.assistant.core.CommandPolicy
import com.adam.assistant.llm.DeterministicRouter
import com.adam.assistant.llm.ModelDownloader
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.vosk.Model
import java.io.File

/**
 * Android half of Task 8's replay feature: read a saved WAV, run it through the
 * offline recognizer, and hand the text to the pure [ReplayAnalysis].
 *
 * Hard guarantees (Task 8 item 3):
 *  - **no microphone** — it only reads a file; [DiagnosticsCapture] is never
 *    touched and no `AudioRecord` is created.
 *  - **no wake, no TTS** — neither [com.adam.assistant.stt.SttEngine] nor
 *    [com.adam.assistant.tts.TtsEngine] is involved.
 *  - **no real executor** — the plan path uses [com.adam.assistant.executor.MockActionPort]
 *    only, and confirmation-gated actions are never executed.
 *
 * The recognizer runs on already-canonical (16 kHz mono) samples, the same form
 * the live Vosk path consumes.
 */
class ReplayRunner(
    context: Context,
    private val downloader: ModelDownloader = ModelDownloader.get(context)
) {

    data class Outcome(
        val recognition: String,
        val analysis: ReplayAnalysis.Report?,
        /** Human-readable status (never audio/transcript in logs; here for UI). */
        val note: String
    )

    suspend fun replay(file: File): Outcome = withContext(Dispatchers.IO) {
        val audio = try {
            WavIo.readWav(file)
        } catch (e: Exception) {
            return@withContext Outcome("", null, "unreadable WAV: ${e.javaClass.simpleName}")
        }

        val canonical = WavIo.canonicalize(audio.samples, audio.sampleRate, audio.channels)
        if (canonical.isEmpty()) {
            return@withContext Outcome("", null, "clip contains no samples")
        }

        val modelDir = downloader.existingSpeechModelDir()
            ?: return@withContext Outcome(
                "", null,
                "no installed speech model — replay recognises nothing (capture itself is unaffected)"
            )

        val model = try {
            Model(modelDir.absolutePath)
        } catch (t: Throwable) {
            return@withContext Outcome("", null, "model load failed: ${t.javaClass.simpleName}")
        }

        try {
            val recognizer = VoskStreamingRecognizer(
                model,
                WavIo.CANONICAL_SAMPLE_RATE.toFloat()
            )
            val text = try {
                ReplayDecoder.decodeText(recognizer, canonical)
            } finally {
                recognizer.close()
            }
            val report = ReplayAnalysis.analyze(text, DeterministicRouter(), CommandPolicy())
            android.util.Log.i("Adam", "REPLAY ${report.summary()}")
            Outcome(
                recognition = text,
                analysis = report,
                note = "decoded ${canonical.size} samples deterministically"
            )
        } finally {
            try { model.close() } catch (_: Throwable) { }
        }
    }
}
