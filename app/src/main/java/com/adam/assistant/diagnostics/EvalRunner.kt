package com.adam.assistant.diagnostics

import android.content.Context
import android.os.Build
import android.os.SystemClock
import com.adam.assistant.core.AssistantCommand
import com.adam.assistant.core.CommandRouter
import com.adam.assistant.llm.DeterministicRouter
import com.adam.assistant.llm.ModelDownloader
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.withContext
import java.io.File
import java.util.Locale
import java.util.concurrent.Executors

/**
 * On-device Task 10 evaluation harness: runs one held-out corpus through every
 * installed STT branch and scores them identically.
 *
 * Fairness rules baked in here:
 *  - Audio is decoded and canonicalised **once**; every candidate sees byte-for-
 *    byte the same 16 kHz mono samples.
 *  - Each candidate runs on its own single dedicated thread, because sherpa-onnx
 *    has crashed (SIGSEGV) when native decodes arrive from different pool
 *    threads.
 *  - Routing is the production [DeterministicRouter]; a branch is scored on the
 *    recognised text, not on any eval-only shortcut.
 *
 * The harness makes **no** accuracy claim by itself. Authoritative WER/CER must
 * come from held-out speech the user records; a synthetic clip only proves the
 * plumbing runs.
 */
class EvalRunner(
    private val context: Context,
    private val downloader: ModelDownloader = ModelDownloader.get(context)
) {

    data class CandidateReport(
        val id: String,
        val label: String,
        val loadMillis: Long,
        val summary: TranscriptionEval.Summary?,
        val latencyP50Ms: Double,
        val latencyP95Ms: Double,
        val error: String? = null
    )

    data class Report(
        val clips: Int,
        val decodedClips: Int,
        val candidates: List<CandidateReport>,
        val notes: List<String>
    ) {
        fun toText(): String = buildString {
            appendLine("== Adam STT branch evaluation (Task 10) ==")
            appendLine("device: ${Build.MANUFACTURER} ${Build.MODEL} (${Build.DEVICE})")
            appendLine("android: SDK ${Build.VERSION.SDK_INT} (${Build.VERSION.RELEASE})")
            appendLine("abi: ${Build.SUPPORTED_ABIS.firstOrNull() ?: "?"}")
            appendLine("clips: $clips (decoded $decodedClips)")
            if (notes.isNotEmpty()) {
                appendLine("notes:")
                notes.forEach { appendLine("  - $it") }
            }
            if (candidates.isEmpty()) {
                appendLine("no installed candidates were available to evaluate")
            }
            candidates.forEach { c ->
                appendLine()
                appendLine("[${c.id}] ${c.label}")
                if (c.error != null) {
                    appendLine("  LOAD FAILED: ${c.error}")
                    return@forEach
                }
                val s = c.summary ?: return@forEach
                appendLine("  cold load: ${c.loadMillis} ms")
                appendLine(
                    "  WER: ${fmt(s.corpusWer)}  CER: ${fmt(s.corpusCer)}"
                )
                appendLine(
                    "  intent exact: ${fmt(s.intentExact)}  entity exact: ${fmt(s.entityExact)}"
                )
                appendLine(
                    "  abstention: ${s.abstentionCases} cases, correct " +
                        "${fmt(s.abstentionCorrect)}  false-actionable: " +
                        "${s.falseActionableNegatives}  missed: ${s.missedActions}"
                )
                appendLine(
                    "  latency p50/p95: ${fmt(c.latencyP50Ms)} / ${fmt(c.latencyP95Ms)} ms"
                )
                appendLine("  per-case (WER, intent, entity, flags):")
                s.results.forEach { r ->
                    val ent = when (r.entityCorrect) {
                        null -> "n/a"
                        true -> "ok"
                        false -> "MISS"
                    }
                    val flags = buildList {
                        if (r.falseActionableNegative) add("FALSE_ACTION")
                        if (r.missedAction) add("MISSED")
                    }.joinToString(",")
                    appendLine(
                        "    ${r.id}: wer=${fmt(r.wer)} intent=" +
                            "${if (r.intentCorrect) "ok" else "MISS"} entity=$ent" +
                            (if (flags.isNotEmpty()) " [$flags]" else "")
                    )
                }
            }
        }
    }

    private val evalDir: File
        get() = File(context.getExternalFilesDir(null), EVAL_DIR)

    /** Runs the corpus at `.../files/eval/corpus.tsv`. */
    suspend fun run(candidateIds: Set<String>? = null): Report = withContext(Dispatchers.IO) {
        val dir = evalDir
        val manifest = File(dir, CORPUS_FILE)
        require(manifest.isFile) { "no corpus at ${manifest.absolutePath}" }
        val clips = EvalCorpus.parse(manifest.readText())
        require(clips.isNotEmpty()) { "corpus is empty" }

        val notes = ArrayList<String>()
        val audio = HashMap<String, FloatArray>()
        for (clip in clips) {
            val wav = File(dir, clip.audio)
            if (!wav.isFile) {
                notes += "missing audio '${clip.audio}' for clip ${clip.id}"
                continue
            }
            try {
                val parsed = WavIo.readWav(wav)
                audio[clip.id] = WavIo.pcm16ToFloat(
                    WavIo.canonicalize(parsed.samples, parsed.sampleRate, parsed.channels)
                )
            } catch (t: Throwable) {
                notes += "unreadable '${clip.audio}': ${t.message ?: t.javaClass.simpleName}"
            }
        }
        val usable = clips.filter { audio.containsKey(it.id) }
        if (usable.isEmpty()) {
            return@withContext Report(
                clips = clips.size,
                decodedClips = 0,
                candidates = emptyList(),
                notes = notes + "no decodable audio; evaluation not run"
            ).also { writeReport(it) }
        }
        val cases = EvalCorpus.toCases(usable)

        val candidates = EvalCandidates.installed(downloader)
            .filter { candidateIds == null || it.id in candidateIds }

        val reports = ArrayList<CandidateReport>(candidates.size)
        for (candidate in candidates) {
            reports += runCandidate(candidate, usable, audio, cases)
        }
        Report(
            clips = clips.size,
            decodedClips = usable.size,
            candidates = reports,
            notes = notes
        ).also { writeReport(it) }
    }

    private suspend fun runCandidate(
        candidate: EvalCandidates.Candidate,
        clips: List<EvalCorpus.EvalClip>,
        audio: Map<String, FloatArray>,
        cases: List<TranscriptionEval.Case>
    ): CandidateReport {
        val dispatcher = Executors
            .newSingleThreadExecutor { r -> Thread(r, "eval-${candidate.id}") }
            .asCoroutineDispatcher()
        try {
            return withContext(dispatcher) {
                val t0 = SystemClock.elapsedRealtime()
                val transcriber = try {
                    candidate.build()
                } catch (t: Throwable) {
                    return@withContext emptyReport(candidate, "load failed: ${t.message ?: t.javaClass.simpleName}")
                }
                val loadMillis = SystemClock.elapsedRealtime() - t0

                val router: CommandRouter = DeterministicRouter()
                val predictions = HashMap<String, TranscriptionEval.Prediction>()
                val latencies = ArrayList<Double>()
                for (clip in clips) {
                    val samples = audio[clip.id] ?: continue
                    val t1 = SystemClock.elapsedRealtime()
                    val text = try {
                        transcriber.transcribe(samples, WavIo.CANONICAL_SAMPLE_RATE)
                    } catch (t: Throwable) {
                        ""
                    }
                    latencies += (SystemClock.elapsedRealtime() - t1).toDouble()
                    predictions[clip.id] = predict(router, clip.id, text)
                }
                try { transcriber.close() } catch (_: Throwable) { }

                val summary = TranscriptionEval.score(cases, predictions)
                CandidateReport(
                    id = candidate.id,
                    label = candidate.label,
                    loadMillis = loadMillis,
                    summary = summary,
                    latencyP50Ms = EvalMetrics.percentile(latencies, 0.50),
                    latencyP95Ms = EvalMetrics.percentile(latencies, 0.95)
                )
            }
        } finally {
            try { dispatcher.close() } catch (_: Throwable) { }
        }
    }

    /**
     * Routes one hypothesis with the production router. `UNKNOWN` means the
     * router produced no executable plan, so it maps to a null action (abstain);
     * everything else is a real route the scorer compares against expectation.
     */
    private suspend fun predict(
        router: CommandRouter,
        id: String,
        text: String
    ): TranscriptionEval.Prediction {
        val match = try {
            router.route(text)
        } catch (e: kotlinx.coroutines.CancellationException) {
            throw e
        } catch (_: Throwable) {
            null
        }
        val action = match?.command?.action?.takeIf { it != AssistantCommand.Action.UNKNOWN }
        return TranscriptionEval.Prediction(
            id = id,
            hypothesis = text,
            action = action,
            target = match?.command?.target.orEmpty(),
            params = match?.command?.params.orEmpty(),
            confidence = match?.confidence ?: 0f,
            source = match?.source?.name.orEmpty()
        )
    }

    private fun emptyReport(candidate: EvalCandidates.Candidate, error: String): CandidateReport =
        CandidateReport(
            id = candidate.id,
            label = candidate.label,
            loadMillis = 0L,
            summary = null,
            latencyP50Ms = Double.NaN,
            latencyP95Ms = Double.NaN,
            error = error
        )

    private fun writeReport(report: Report) {
        try {
            val dir = evalDir.also { it.mkdirs() }
            val out = File(dir, "report-${System.currentTimeMillis()}.txt")
            out.writeText(report.toText())
            android.util.Log.i("Adam", "EVAL report written: ${out.name}")
        } catch (t: Throwable) {
            android.util.Log.w("Adam", "EVAL report write failed: ${t.javaClass.simpleName}")
        }
    }

    companion object {
        const val EVAL_DIR = "eval"
        const val CORPUS_FILE = "corpus.tsv"

        private fun fmt(v: Double): String =
            if (v.isNaN()) "n/a" else String.format(Locale.US, "%.3f", v)
    }
}
