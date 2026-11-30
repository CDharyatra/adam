package com.adam.assistant.diagnostics

import com.adam.assistant.llm.ModelDownloader
import com.adam.assistant.stt.SherpaModelFactory
import org.vosk.Model
import java.io.File

/**
 * The installed STT branches Task 10 can compare, resolved without any network
 * or provisioning side effects: a candidate only appears if its model directory
 * is already fully present (see the `existing*ModelDir` accessors). This is what
 * makes "missing artifacts stay unavailable" true — an absent branch is simply
 * not offered, never faked.
 */
object EvalCandidates {

    data class Candidate(
        val id: String,
        val label: String,
        val modelDir: File,
        /** Builds the native transcriber; may throw, which the runner records. */
        val build: () -> EvalTranscriber
    )

    fun installed(downloader: ModelDownloader): List<Candidate> {
        val out = ArrayList<Candidate>()

        downloader.existingSpeechModelDir()?.let { dir ->
            out += Candidate("vosk", "Vosk en-us-lgraph (streaming)", dir) {
                VoskEvalTranscriber("vosk", Model(dir.absolutePath))
            }
        }
        downloader.existingSherpaModelDir()?.let { dir ->
            out += Candidate("whisper-small-en", "sherpa Whisper small.en int8 (batch)", dir) {
                SherpaOfflineTranscriber("whisper-small-en", SherpaModelFactory.buildWhisperRecognizer(dir))
            }
        }
        downloader.existingMoonshineModelDir()?.let { dir ->
            out += Candidate("moonshine-tiny", "Moonshine tiny v2 int8 (batch, Branch A)", dir) {
                SherpaOfflineTranscriber("moonshine-tiny", SherpaModelFactory.buildMoonshineRecognizer(dir))
            }
        }
        downloader.existingZipformerModelDir()?.let { dir ->
            out += Candidate("zipformer-20m", "sherpa online Zipformer en 20M int8 (streaming, Branch C)", dir) {
                SherpaOnlineTranscriber("zipformer-20m", SherpaModelFactory.buildOnlineZipformerRecognizer(dir))
            }
        }
        downloader.existingMultilingualWhisperModelDir()?.let { dir ->
            out += Candidate("whisper-tiny-hi", "Whisper tiny multilingual int8 (Hindi, hi)", dir) {
                SherpaOfflineTranscriber(
                    "whisper-tiny-hi",
                    SherpaModelFactory.buildMultilingualWhisperRecognizer(dir, language = "hi")
                )
            }
        }
        return out
    }
}
