package com.adam.assistant.llm

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.Uri
import com.adam.assistant.BuildConfig
import com.adam.assistant.core.ArtifactCheck
import com.adam.assistant.core.CancelSignal
import com.adam.assistant.core.HttpDownloadContract
import com.adam.assistant.core.ModelArtifact
import com.adam.assistant.core.ProvisionBudget
import com.adam.assistant.core.ProvisionSafety
import com.adam.assistant.core.ProvisionVerifier
import com.adam.assistant.core.RangePlan
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.util.zip.ZipInputStream

/**
 * One-time on-device model downloader.
 *
 * Handles two models:
 *  - **LLM** — multi-file directory fetched from Hugging Face (resumable per file)
 *  - **Speech** — single zip from alphacephei.com, unzipped on device
 *
 * The downloader is:
 *  - Idempotent — if the target directory already contains the marker file,
 *    no download happens.
 *  - Resumable (LLM only) — partial files kept in `.partial` and resumed via
 *    HTTP Range on retry.
 *  - Observable — exposes [progress] as a StateFlow tagged with [Kind] so the
 *    UI can label "Downloading AI model" vs "Downloading speech model".
 *  - Transparent — the source URLs are returned by [sourceUrl] / [speechSourceUrl].
 */
class ModelDownloader private constructor(private val context: Context) {

    companion object {
        const val HF_BASE = "https://huggingface.co"

        val DEFAULT_MODEL_ID = "mlc-ai/Qwen2.5-3B-Instruct-q4f16_1-MLC"

        const val DEFAULT_SPEECH_MODEL_URL =
            "https://alphacephei.com/vosk/models/vosk-model-en-us-0.22-lgraph.zip"
        const val DEFAULT_SPEECH_MODEL_BYTES = 128_000_000L   // ~128 MB compressed

        const val SPEECH_MODEL_DIR = "vosk-model-en-us-lgraph"
        private const val SPEECH_MARKER = "am/final.mdl"

        @JvmStatic val speechSourceUrl: String get() = DEFAULT_SPEECH_MODEL_URL

        // ── Accurate offline ASR: Whisper Small.en via sherpa-onnx ──
        // 244M params, multilingual training → best practical accuracy on
        // Indian accents + names. ~350 MB int8, still ~half of Parakeet.
        // Vosk stays for wake-word. Files from HuggingFace (resumable each).
        const val SHERPA_HF_BASE =
            "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-small.en/resolve/main"
        const val SHERPA_ENCODER_FILE = "small.en-encoder.int8.onnx"
        const val SHERPA_DECODER_FILE = "small.en-decoder.int8.onnx"
        const val SHERPA_TOKENS_FILE = "small.en-tokens.txt"
        const val SHERPA_MODEL_BYTES = 400_000_000L   // ~400 MB total
        const val SHERPA_MODEL_DIR = "sherpa-whisper-small.en"
        const val SHERPA_VAD_URL =
            "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx"

        @JvmStatic val sherpaSourceUrl: String get() = "$SHERPA_HF_BASE/$SHERPA_ENCODER_FILE"

        // ── Branch A eval: Moonshine tiny v2 (en, quantized 2026-02-27) ──
        // Task 10 evaluation-only accurate-ASR candidate. Moonshine v2 needs no
        // separate preprocessor: encoder + mergedDecoder + tokens. The two .ort
        // files carry upstream HF LFS SHA-256; tokens.txt has no published digest.
        const val MOONSHINE_HF_BASE =
            "https://huggingface.co/csukuangfj2/sherpa-onnx-moonshine-tiny-en-quantized-2026-02-27/resolve/main"
        const val MOONSHINE_ENCODER_FILE = "encoder_model.ort"
        const val MOONSHINE_MERGED_DECODER_FILE = "decoder_model_merged.ort"
        const val MOONSHINE_TOKENS_FILE = "tokens.txt"
        const val MOONSHINE_MODEL_BYTES = 44_243_206L
        const val MOONSHINE_MODEL_DIR = "sherpa-moonshine-tiny-en"

        @JvmStatic val moonshineSourceUrl: String get() = "$MOONSHINE_HF_BASE/$MOONSHINE_ENCODER_FILE"

        // ── Branch C eval: sherpa *online* Zipformer en 20M (streaming) ──
        // Task 10 evaluation-only streaming candidate. Distributed upstream as
        // a .tar.bz2 (127,887,156 B) that also ships fp32 + test wavs; we pin the
        // int8 HF files instead so each download is resumable and exact.
        const val ZIPFORMER_HF_BASE =
            "https://huggingface.co/csukuangfj/sherpa-onnx-streaming-zipformer-en-20M-2023-02-17/resolve/main"
        const val ZIPFORMER_ENCODER_FILE = "encoder-epoch-99-avg-1.int8.onnx"
        const val ZIPFORMER_DECODER_FILE = "decoder-epoch-99-avg-1.int8.onnx"
        const val ZIPFORMER_JOINER_FILE = "joiner-epoch-99-avg-1.int8.onnx"
        const val ZIPFORMER_TOKENS_FILE = "tokens.txt"
        const val ZIPFORMER_MODEL_BYTES = 43_649_301L
        const val ZIPFORMER_MODEL_DIR = "sherpa-zipformer-en-20m"

        @JvmStatic val zipformerSourceUrl: String get() = "$ZIPFORMER_HF_BASE/$ZIPFORMER_ENCODER_FILE"

        // ── Hindi/Hinglish eval: multilingual Whisper tiny (int8) ─────────
        // English-only `.en` is wrong for Hindi; this is the multilingual build
        // so the eval can run language "hi" and "auto" with translate=false.
        const val MULTILINGUAL_WHISPER_HF_BASE =
            "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-tiny/resolve/main"
        const val MULTILINGUAL_WHISPER_ENCODER_FILE = "tiny-encoder.int8.onnx"
        const val MULTILINGUAL_WHISPER_DECODER_FILE = "tiny-decoder.int8.onnx"
        const val MULTILINGUAL_WHISPER_TOKENS_FILE = "tiny-tokens.txt"
        const val MULTILINGUAL_WHISPER_MODEL_BYTES = 103_609_903L
        const val MULTILINGUAL_WHISPER_MODEL_DIR = "sherpa-whisper-tiny-multilingual"

        // ── Keyword spotter (Zipformer transducer, ~10 MB) ──────────────
        // True wake-word spotting ("hey adam") without full speech decoding.
        const val KWS_TARBALL_URL =
            "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01.tar.bz2"
        const val KWS_MODEL_DIR = "sherpa-kws"
        const val KWS_ENCODER_FILE = "encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx"
        const val KWS_DECODER_FILE = "decoder-epoch-12-avg-2-chunk-16-left-64.onnx"
        const val KWS_JOINER_FILE = "joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx"
        const val KWS_TOKENS_FILE = "tokens.txt"
        const val KWS_KEYWORDS_FILE = "keywords.txt"
        const val KWS_TARBALL_BYTES = 15_000_000L

        // ── On-device LLM brain (Gemma3-1B int4 .task, ~750 MB) ──────────
        // Served by MediaPipe LLM Inference (tasks-genai, no native build).
        // Ungated LiteRT-community build so the app can fetch it directly.
        const val LLM_TASK_MODEL_ID = "litert-community/Gemma3-1B-IT"
        const val LLM_TASK_FILE = "gemma3-1b-it-int4.task"
        const val LLM_TASK_URL =
            "https://huggingface.co/litert-community/Gemma3-1B-IT/resolve/main/gemma3-1b-it-int4.task"
        const val LLM_TASK_BYTES = 800_000_000L
        const val LLM_TASK_DIR = "llm"

        // ── Silero VAD (lives inside the Sherpa model dir) ───────────────
        const val VAD_FILE = "silero_vad.onnx"

        private val SKIP_SUFFIXES = listOf(".md", ".gitattributes", ".DS_Store")

        @Volatile private var instance: ModelDownloader? = null

        fun get(context: Context): ModelDownloader =
            instance ?: synchronized(this) {
                instance ?: ModelDownloader(context.applicationContext).also { instance = it }
            }
    }

    enum class Kind { LLM, SPEECH, ASR, KWS }

    data class Progress(
        val state: State = State.IDLE,
        val kind: Kind = Kind.LLM,
        val totalBytes: Long = 0L,
        val downloadedBytes: Long = 0L,
        val currentFile: String = "",
        val fileIndex: Int = 0,
        val fileCount: Int = 0,
        val error: String? = null
    ) {
        val fraction: Float
            get() = if (totalBytes <= 0L) 0f else (downloadedBytes.toFloat() / totalBytes).coerceIn(0f, 1f)
    }

    enum class State { IDLE, LISTING, IMPORTING, DOWNLOADING, VERIFYING, EXTRACTING, COMPLETE, CANCELED, ERROR }

    private val _progress = MutableStateFlow(Progress())
    val progress: StateFlow<Progress> = _progress.asStateFlow()

    val sourceUrl: String get() = "$HF_BASE/$DEFAULT_MODEL_ID"

    /**
     * The job currently allowed to be cancelled. Each provisioning run owns a
     * fresh [CancelSignal], so cancelling a later job can never bleed into an
     * earlier one (the old instance-wide boolean did exactly that).
     */
    @Volatile private var currentJob: CancelSignal? = null

    fun cancel() {
        currentJob?.cancel()
    }

    private fun beginJob(): CancelSignal = CancelSignal().also { currentJob = it }

    private fun endJob(job: CancelSignal) {
        if (currentJob === job) currentJob = null
    }

    // ── LLM (Hugging Face) ───────────────────────────────────────────────────

    suspend fun ensureModel(modelId: String = DEFAULT_MODEL_ID): File? = withContext(Dispatchers.IO) {
        val job = beginJob()
        try {
        val modelDir = File(context.getExternalFilesDir("models"), modelId.substringAfterLast('/'))
        val configFile = File(modelDir, "mlc-chat-config.json")

        if (configFile.exists() && configFile.length() > 0L) {
            _progress.value = Progress(state = State.COMPLETE, kind = Kind.LLM)
            return@withContext modelDir
        }

        if (!hasNetwork()) return@withContext fail(Kind.LLM, "No internet connection.")

        try {
            _progress.value = Progress(state = State.LISTING, kind = Kind.LLM)
            val files = listModelFiles(modelId)
            if (files.isEmpty()) return@withContext fail(Kind.LLM, "Model has no files on Hugging Face.")

            val totalBytes = computeTotalSizes(modelId, files)
            val downloaded = existingBytes(modelDir, files)
            _progress.value = Progress(
                state = State.DOWNLOADING,
                kind = Kind.LLM,
                totalBytes = totalBytes,
                downloadedBytes = downloaded,
                fileCount = files.size
            )

            // Gate on the bytes still to write, not the whole model, so a
            // near-complete resume isn't blocked by its own partials.
            val remaining = (totalBytes - downloaded).coerceAtLeast(0L)
            if (insufficientSpace(remaining, ProvisionBudget.DOWNLOAD_HEADROOM_MULTIPLIER)) {
                return@withContext fail(Kind.LLM, lowSpaceMessage(remaining, ProvisionBudget.DOWNLOAD_HEADROOM_MULTIPLIER))
            }

            for ((index, filePath) in files.withIndex()) {
                if (job.isCancelled) return@withContext cancel(Kind.LLM)
                val target = File(modelDir, filePath)
                if (target.exists() && target.length() > 0L) {
                    _progress.value = _progress.value.copy(
                        currentFile = filePath,
                        fileIndex = index + 1
                    )
                    continue
                }
                downloadOneFile(modelId, filePath, target, job) { delta ->
                    _progress.value = _progress.value.copy(
                        downloadedBytes = _progress.value.downloadedBytes + delta,
                        currentFile = filePath,
                        fileIndex = index + 1
                    )
                }
            }

            _progress.value = _progress.value.copy(state = State.VERIFYING)
            if (!File(modelDir, "mlc-chat-config.json").exists()) {
                throw IOException("mlc-chat-config.json missing after download")
            }

            _progress.value = _progress.value.copy(state = State.COMPLETE)
            modelDir
        } catch (e: Exception) {
            fail(Kind.LLM, e.message ?: e.javaClass.simpleName)
        }
        } finally {
            endJob(job)
        }
    }

    // ── Speech model (alphacephei.com zip) ───────────────────────────────────

    suspend fun ensureSpeechModel(
        url: String = DEFAULT_SPEECH_MODEL_URL,
        totalBytes: Long = DEFAULT_SPEECH_MODEL_BYTES
    ): File? = withContext(Dispatchers.IO) {
        val job = beginJob()
        try {
        val modelDir = File(context.getExternalFilesDir(null), SPEECH_MODEL_DIR)
        val marker = File(modelDir, SPEECH_MARKER)

        // One-time migration from older models: don't leave ~40-70 MB
        // of stale files behind when we switch models.
        val legacyDirs = listOf("vosk-model", "vosk-model-en-in")
        for (legacyName in legacyDirs) {
            val legacy = File(context.getExternalFilesDir(null), legacyName)
            if (!marker.exists() && legacy.exists() &&
                legacy.canonicalPath != modelDir.canonicalPath) {
                try { legacy.deleteRecursively() } catch (_: Exception) { }
            }
        }

        if (marker.exists() && marker.length() > 0L) {
            _progress.value = Progress(state = State.COMPLETE, kind = Kind.SPEECH)
            return@withContext modelDir
        }

        if (!hasNetwork()) return@withContext fail(Kind.SPEECH, "No internet connection.")

        if (insufficientSpace(totalBytes, ProvisionBudget.EXTRACTION_HEADROOM_MULTIPLIER)) {
            return@withContext fail(Kind.SPEECH, lowSpaceMessage(totalBytes, ProvisionBudget.EXTRACTION_HEADROOM_MULTIPLIER))
        }

        try {
            // Extract into a staging dir and only then swap it in, so a
            // failed/interrupted run leaves any working model untouched and
            // never promotes a partial extraction.
            val staging = stagingDirFor(modelDir)
            prepareStaging(staging)

            _progress.value = Progress(
                state = State.DOWNLOADING,
                kind = Kind.SPEECH,
                totalBytes = totalBytes,
                downloadedBytes = 0L,
                currentFile = url.substringAfterLast('/')
            )

            val zipFile = File(modelDir.parentFile, "vosk-model.zip.tmp")
            downloadZip(url, zipFile, job) { delta ->
                _progress.value = _progress.value.copy(
                    downloadedBytes = _progress.value.downloadedBytes + delta
                )
            }
            if (job.isCancelled) {
                zipFile.delete()
                return@withContext cancel(Kind.SPEECH)
            }

            _progress.value = _progress.value.copy(
                state = State.EXTRACTING,
                currentFile = "Extracting…"
            )
            unzipStripTopFolder(zipFile, staging)
            zipFile.delete()

            if (!File(staging, SPEECH_MARKER).exists()) {
                throw IOException("Extracted archive is missing $SPEECH_MARKER")
            }
            // Full manifest check + native load before the working profile is
            // replaced (Task 9). A corrupt extraction can never become Ready.
            _progress.value = _progress.value.copy(state = State.VERIFYING)
            promoteVerified(ModelRegistry.VOSK_SPEECH, staging, modelDir)
            _progress.value = _progress.value.copy(state = State.COMPLETE)
            modelDir
        } catch (e: Exception) {
            fail(Kind.SPEECH, e.message ?: e.javaClass.simpleName)
        }
        } finally {
            endJob(job)
        }
    }

    // ── Accurate ASR model (Whisper Small.en int8 + Silero VAD) ─────────────
    //
    // Three files from HuggingFace, each resumable. Idempotent via markers.
    // Migrates away the old Parakeet dir (~630 MB) when present.

    /**
     * An already-installed speech model directory, or null. Unlike
     * [ensureSpeechModel] this **never** downloads — diagnostics replay must be
     * usable offline and must not trigger provisioning.
     */
    fun existingSpeechModelDir(): File? {
        val dir = File(context.getExternalFilesDir(null), SPEECH_MODEL_DIR)
        val marker = File(dir, SPEECH_MARKER)
        return if (marker.exists() && marker.length() > 0L) dir else null
    }

    /** An already-installed Whisper small.en dir (never downloads). */
    fun existingSherpaModelDir(): File? = existingProfileDir(
        SHERPA_MODEL_DIR,
        listOf(SHERPA_ENCODER_FILE, SHERPA_DECODER_FILE, SHERPA_TOKENS_FILE)
    )

    suspend fun ensureSherpaModel(): File? = withContext(Dispatchers.IO) {
        val job = beginJob()
        try {
        val modelDir = File(context.getExternalFilesDir(null), SHERPA_MODEL_DIR)

        // One-time migration from Parakeet (~630 MB) to Whisper Small.
        val legacyParakeet = File(context.getExternalFilesDir(null), "sherpa-parakeet-0.6b-int8")
        if (legacyParakeet.exists() && legacyParakeet.canonicalPath != modelDir.canonicalPath) {
            try { legacyParakeet.deleteRecursively() } catch (_: Exception) { }
        }
        try {
            File(modelDir.parentFile, "sherpa-parakeet.tar.bz2.tmp").delete()
        } catch (_: Exception) { }

        if (sherpaFilesValid(modelDir)) {
            ensureSherpaVad(modelDir, job)
            _progress.value = Progress(state = State.COMPLETE, kind = Kind.ASR)
            return@withContext modelDir
        }

        if (!hasNetwork()) return@withContext fail(Kind.ASR, "No internet connection.")

        if (insufficientSpace(SHERPA_MODEL_BYTES, ProvisionBudget.DOWNLOAD_HEADROOM_MULTIPLIER)) {
            return@withContext fail(Kind.ASR, lowSpaceMessage(SHERPA_MODEL_BYTES, ProvisionBudget.DOWNLOAD_HEADROOM_MULTIPLIER))
        }

        try {
            // Stage the whole profile: an interrupted retry resumes its
            // .partial files, and the working model is replaced only after
            // every required file verifies and loads natively (Task 9).
            val staging = stagingDirFor(modelDir)
            prepareStaging(staging, keepPartials = true)
            val files = listOf(SHERPA_ENCODER_FILE, SHERPA_DECODER_FILE, SHERPA_TOKENS_FILE)
            _progress.value = Progress(
                state = State.DOWNLOADING,
                kind = Kind.ASR,
                totalBytes = SHERPA_MODEL_BYTES,
                downloadedBytes = 0L,
                fileCount = files.size,
                currentFile = files.first()
            )
            var done = 0L
            for ((index, name) in files.withIndex()) {
                if (job.isCancelled) return@withContext cancel(Kind.ASR)
                _progress.value = _progress.value.copy(
                    currentFile = name,
                    fileIndex = index + 1
                )
                downloadUrlToFile("$SHERPA_HF_BASE/$name", File(staging, name), job) { delta ->
                    done += delta
                    _progress.value = _progress.value.copy(downloadedBytes = done)
                }
            }
            if (job.isCancelled) return@withContext cancel(Kind.ASR)
            ensureSherpaVad(staging, job)

            _progress.value = _progress.value.copy(state = State.VERIFYING)
            promoteVerified(ModelRegistry.SHERPA_ASR, staging, modelDir)
            _progress.value = _progress.value.copy(state = State.COMPLETE)
            modelDir
        } catch (e: Exception) {
            fail(Kind.ASR, e.message ?: e.javaClass.simpleName)
        }
        } finally {
            endJob(job)
        }
    }

    // ── Branch A eval: Moonshine tiny v2 (en) ─────────────────────────────
    //
    // Evaluation-only candidate (Task 10). Same hardened staging + verify +
    // native smear + atomic activate path as Whisper; kept off the production
    // service path so it cannot change command routing until it wins.

    /** An already-installed Moonshine dir (no network HEAD, never downloads). */
    fun existingMoonshineModelDir(): File? {
        val dir = File(context.getExternalFilesDir(null), MOONSHINE_MODEL_DIR)
        val ok = listOf(
            MOONSHINE_ENCODER_FILE, MOONSHINE_MERGED_DECODER_FILE, MOONSHINE_TOKENS_FILE
        ).all { File(dir, it).let { f -> f.isFile && f.length() > 0L } }
        return if (ok) dir else null
    }

    suspend fun ensureMoonshineModel(): File? = withContext(Dispatchers.IO) {
        val job = beginJob()
        try {
            val modelDir = File(context.getExternalFilesDir(null), MOONSHINE_MODEL_DIR)
            if (moonshineFilesValid(modelDir)) {
                _progress.value = Progress(state = State.COMPLETE, kind = Kind.ASR)
                return@withContext modelDir
            }
            if (!hasNetwork()) return@withContext fail(Kind.ASR, "No internet connection.")
            if (insufficientSpace(MOONSHINE_MODEL_BYTES, ProvisionBudget.DOWNLOAD_HEADROOM_MULTIPLIER)) {
                return@withContext fail(
                    Kind.ASR,
                    lowSpaceMessage(MOONSHINE_MODEL_BYTES, ProvisionBudget.DOWNLOAD_HEADROOM_MULTIPLIER)
                )
            }
            try {
                val staging = stagingDirFor(modelDir)
                prepareStaging(staging, keepPartials = true)
                val files = listOf(
                    MOONSHINE_ENCODER_FILE, MOONSHINE_MERGED_DECODER_FILE, MOONSHINE_TOKENS_FILE
                )
                _progress.value = Progress(
                    state = State.DOWNLOADING,
                    kind = Kind.ASR,
                    totalBytes = MOONSHINE_MODEL_BYTES,
                    downloadedBytes = 0L,
                    fileCount = files.size,
                    currentFile = files.first()
                )
                var done = 0L
                for ((index, name) in files.withIndex()) {
                    if (job.isCancelled) return@withContext cancel(Kind.ASR)
                    _progress.value = _progress.value.copy(currentFile = name, fileIndex = index + 1)
                    downloadUrlToFile("$MOONSHINE_HF_BASE/$name", File(staging, name), job) { delta ->
                        done += delta
                        _progress.value = _progress.value.copy(downloadedBytes = done)
                    }
                }
                if (job.isCancelled) return@withContext cancel(Kind.ASR)
                _progress.value = _progress.value.copy(state = State.VERIFYING)
                promoteVerified(ModelRegistry.SHERPA_MOONSHINE, staging, modelDir)
                _progress.value = _progress.value.copy(state = State.COMPLETE)
                modelDir
            } catch (e: Exception) {
                fail(Kind.ASR, e.message ?: e.javaClass.simpleName)
            }
        } finally {
            endJob(job)
        }
    }

    /** True when the Moonshine files exist and (online) match the server length. */
    private fun moonshineFilesValid(dir: File): Boolean {
        val names = listOf(
            MOONSHINE_ENCODER_FILE, MOONSHINE_MERGED_DECODER_FILE, MOONSHINE_TOKENS_FILE
        )
        for (name in names) {
            val f = File(dir, name)
            if (!f.exists() || f.length() <= 0L) return false
        }
        if (!hasNetwork()) return true
        for (name in names) {
            val expected = headSize("$MOONSHINE_HF_BASE/$name")
            if (expected <= 0L) continue
            val local = File(dir, name).length()
            val check = ProvisionVerifier.check(
                exists = true,
                actualBytes = local,
                actualHash = null,
                artifact = ModelArtifact(name, bytes = expected)
            )
            if (check is ArtifactCheck.SizeMismatch) {
                android.util.Log.w("Adam", "Moonshine $name size mismatch (local=$local server=$expected), re-downloading")
                return false
            }
        }
        return true
    }

    // ── Branch C eval: sherpa online Zipformer en 20M ─────────────────────
    //
    // Streaming candidate (Task 10). Uses the shared hardened provisioning
    // helper below; off the production service path so routing is unchanged.

    /** An already-installed online Zipformer dir (never downloads). */
    fun existingZipformerModelDir(): File? = existingProfileDir(
        ZIPFORMER_MODEL_DIR,
        listOf(ZIPFORMER_ENCODER_FILE, ZIPFORMER_DECODER_FILE, ZIPFORMER_JOINER_FILE, ZIPFORMER_TOKENS_FILE)
    )

    suspend fun ensureZipformerModel(): File? = ensureHfProfile(
        model = ModelRegistry.SHERPA_ZIPFORMER,
        modelDir = File(context.getExternalFilesDir(null), ZIPFORMER_MODEL_DIR),
        hfBase = ZIPFORMER_HF_BASE,
        files = listOf(
            ZIPFORMER_ENCODER_FILE, ZIPFORMER_DECODER_FILE, ZIPFORMER_JOINER_FILE, ZIPFORMER_TOKENS_FILE
        ),
        totalBytes = ZIPFORMER_MODEL_BYTES
    )

    // ── Hindi/Hinglish eval: multilingual Whisper tiny ─────────────────────

    /** An already-installed multilingual Whisper dir (never downloads). */
    fun existingMultilingualWhisperModelDir(): File? = existingProfileDir(
        MULTILINGUAL_WHISPER_MODEL_DIR,
        listOf(
            MULTILINGUAL_WHISPER_ENCODER_FILE,
            MULTILINGUAL_WHISPER_DECODER_FILE,
            MULTILINGUAL_WHISPER_TOKENS_FILE
        )
    )

    suspend fun ensureMultilingualWhisperModel(): File? = ensureHfProfile(
        model = ModelRegistry.SHERPA_WHISPER_MULTILINGUAL,
        modelDir = File(context.getExternalFilesDir(null), MULTILINGUAL_WHISPER_MODEL_DIR),
        hfBase = MULTILINGUAL_WHISPER_HF_BASE,
        files = listOf(
            MULTILINGUAL_WHISPER_ENCODER_FILE,
            MULTILINGUAL_WHISPER_DECODER_FILE,
            MULTILINGUAL_WHISPER_TOKENS_FILE
        ),
        totalBytes = MULTILINGUAL_WHISPER_MODEL_BYTES
    )

    /** Directory that exists with every named file present and non-empty. */
    private fun existingProfileDir(name: String, files: List<String>): File? {
        val dir = File(context.getExternalFilesDir(null), name)
        return if (files.all { File(dir, it).let { f -> f.isFile && f.length() > 0L } }) dir else null
    }

    /**
     * Shared hardened provisioning for a HuggingFace file-set profile: idempotent
     * presence check, network + space guards, staged per-file resumable download,
     * then verify + native smoke + atomic activation (Task 9 path). The Task 10
     * evaluation candidates use exactly this so they are as durable as the
     * production models.
     */
    private suspend fun ensureHfProfile(
        model: ProvisionedModel,
        modelDir: File,
        hfBase: String,
        files: List<String>,
        totalBytes: Long
    ): File? = withContext(Dispatchers.IO) {
        val job = beginJob()
        try {
            if (localFilesValid(modelDir, files, hfBase)) {
                _progress.value = Progress(state = State.COMPLETE, kind = model.kind)
                return@withContext modelDir
            }
            if (!hasNetwork()) return@withContext fail(model.kind, "No internet connection.")
            if (insufficientSpace(totalBytes, ProvisionBudget.DOWNLOAD_HEADROOM_MULTIPLIER)) {
                return@withContext fail(
                    model.kind,
                    lowSpaceMessage(totalBytes, ProvisionBudget.DOWNLOAD_HEADROOM_MULTIPLIER)
                )
            }
            try {
                val staging = stagingDirFor(modelDir)
                prepareStaging(staging, keepPartials = true)
                _progress.value = Progress(
                    state = State.DOWNLOADING,
                    kind = model.kind,
                    totalBytes = totalBytes,
                    downloadedBytes = 0L,
                    fileCount = files.size,
                    currentFile = files.first()
                )
                var done = 0L
                for ((index, name) in files.withIndex()) {
                    if (job.isCancelled) return@withContext cancel(model.kind)
                    _progress.value = _progress.value.copy(currentFile = name, fileIndex = index + 1)
                    downloadUrlToFile("$hfBase/$name", File(staging, name), job) { delta ->
                        done += delta
                        _progress.value = _progress.value.copy(downloadedBytes = done)
                    }
                }
                if (job.isCancelled) return@withContext cancel(model.kind)
                _progress.value = _progress.value.copy(state = State.VERIFYING)
                promoteVerified(model, staging, modelDir)
                _progress.value = _progress.value.copy(state = State.COMPLETE)
                modelDir
            } catch (e: Exception) {
                fail(model.kind, e.message ?: e.javaClass.simpleName)
            }
        } finally {
            endJob(job)
        }
    }

    /** Presence + (online) server-length check shared by the eval candidates. */
    private fun localFilesValid(dir: File, names: List<String>, hfBase: String): Boolean {
        for (name in names) {
            val f = File(dir, name)
            if (!f.exists() || f.length() <= 0L) return false
        }
        if (!hasNetwork()) return true
        for (name in names) {
            val expected = headSize("$hfBase/$name")
            if (expected <= 0L) continue
            val local = File(dir, name).length()
            val check = ProvisionVerifier.check(
                exists = true,
                actualBytes = local,
                actualHash = null,
                artifact = ModelArtifact(name, bytes = expected)
            )
            if (check is ArtifactCheck.SizeMismatch) {
                android.util.Log.w("Adam", "Eval model $name size mismatch (local=$local server=$expected), re-downloading")
                return false
            }
        }
        return true
    }

    /**
     * Local Sherpa files are trusted only if every file exists, is non-empty,
     * and (when online) byte-matches the server's Content-Length. A truncated
     * download must never reach the native recognizer: sherpa-onnx
     * LOG(FATAL)-aborts the whole process on unreadable models, which is
     * uncatchable from Kotlin. HEAD failures / unknown lengths fall back to
     * trusting the local files rather than forcing a re-download.
     */
    private fun sherpaFilesValid(dir: File): Boolean {
        val names = listOf(SHERPA_ENCODER_FILE, SHERPA_DECODER_FILE, SHERPA_TOKENS_FILE)
        for (name in names) {
            val f = File(dir, name)
            if (!f.exists() || f.length() <= 0L) return false
        }
        if (!hasNetwork()) return true
        for (name in names) {
            val expected = headSize("$SHERPA_HF_BASE/$name")
            if (expected <= 0L) continue // HEAD unknown → trust local, don't force re-download
            val local = File(dir, name).length()
            val check = ProvisionVerifier.check(
                exists = true,
                actualBytes = local,
                actualHash = null,
                artifact = ModelArtifact(name, bytes = expected)
            )
            if (check is ArtifactCheck.SizeMismatch) {
                android.util.Log.w("Adam", "Sherpa $name size mismatch (local=$local server=$expected), re-downloading")
                return false
            }
        }
        return true
    }

    /** Resumable single-file GET (Range + .partial), for HuggingFace blobs. */
    private fun downloadUrlToFile(
        url: String,
        target: File,
        job: CancelSignal,
        onChunk: (Int) -> Unit
    ) = resumableDownload(url, target, job, onChunk)

    /** A planned HTTP response whose body is safe to append at [appendAt]. */
    private class PlannedConnection(
        val conn: HttpURLConnection,
        val appendAt: Long,
        val contentLength: Long,
        val expectedTotal: Long?
    )

    /**
     * Opens [url] asking for bytes from [requestedFrom] and applies
     * [HttpDownloadContract]: a server that ignores the Range (200), a stale
     * partial (416), or a mismatched `Content-Range` can never silently corrupt
     * the file. A restart is retried exactly once from byte 0; everything else
     * fails closed.
     */
    private fun openPlanned(
        url: String,
        requestedFrom: Long,
        readTimeoutMs: Int
    ): PlannedConnection {
        fun request(from: Long): PlannedConnection {
            val conn = (URL(url).openConnection() as HttpURLConnection).apply {
                connectTimeout = 20_000
                readTimeout = readTimeoutMs
                if (from > 0L) setRequestProperty("Range", "bytes=$from-")
                doInput = true
            }
            val code = conn.responseCode
            val contentRange = conn.getHeaderField("Content-Range")
            val length = conn.contentLengthLong
            return when (val plan = HttpDownloadContract.plan(code, from, contentRange, length)) {
                is RangePlan.Proceed -> PlannedConnection(
                    conn = conn,
                    appendAt = plan.appendAt,
                    contentLength = length,
                    expectedTotal = when (code) {
                        HttpURLConnection.HTTP_OK -> length.takeIf { it >= 0L }
                        HttpURLConnection.HTTP_PARTIAL ->
                            HttpDownloadContract.totalLength(contentRange)
                        else -> null
                    }
                )
                RangePlan.Restart -> {
                    conn.disconnect()
                    if (from > 0L) {
                        request(0L)
                    } else {
                        throw IOException("HTTP $code for ${url.substringAfterLast('/')}")
                    }
                }
                is RangePlan.Fail -> {
                    conn.disconnect()
                    throw IOException(plan.reason)
                }
            }
        }
        return request(requestedFrom)
    }

    /** Copies the response body, stopping promptly on a per-job cancel. */
    private fun pumpBody(
        conn: HttpURLConnection,
        out: FileOutputStream,
        job: CancelSignal,
        onChunk: (Int) -> Unit
    ): Long {
        var received = 0L
        conn.inputStream.use { input ->
            val buffer = ByteArray(64 * 1024)
            while (!job.isCancelled) {
                val read = input.read(buffer)
                if (read <= 0) break
                out.write(buffer, 0, read)
                received += read
                onChunk(read)
            }
        }
        return received
    }

    /**
     * A cleanup that runs before a restart must also reset the progress the UI
     * already counted for the discarded bytes.
     */
    private fun resetProgressForRestart() {
        try {
            _progress.value = _progress.value.copy(downloadedBytes = 0L)
        } catch (_: Exception) { }
    }

    /**
     * Shared resumable single-file download. Honors HTTP Range, restarts from
     * scratch when the server ignores it (200) or our cached partial is stale
     * (416), and rejects a truncated stream (premature EOF keeps the partial
     * for resume). So a partial file is never promoted into a target that later
     * fails natively.
     */
    private fun resumableDownload(
        url: String,
        target: File,
        job: CancelSignal,
        onChunk: (Int) -> Unit
    ) {
        target.parentFile?.mkdirs()
        val partial = File(target.parentFile, target.name + ".partial")
        val existing = if (partial.exists()) partial.length() else 0L

        val planned = openPlanned(url, existing, 120_000)
        try {
            val startAt = planned.appendAt
            if (startAt == 0L) {
                if (existing > 0L) resetProgressForRestart()
                if (partial.exists()) partial.delete()
            } else if (partial.length() != startAt) {
                throw IOException("Partial changed while resuming ${target.name}")
            }
            val received = FileOutputStream(partial, startAt > 0L).use { out ->
                pumpBody(planned.conn, out, job, onChunk)
            }
            if (job.isCancelled) return
            checkComplete(target.name, startAt, received, planned.contentLength, planned.expectedTotal)
            if (!partial.renameTo(target)) {
                partial.copyTo(target, overwrite = true)
                partial.delete()
            }
        } finally {
            planned.conn.disconnect()
        }
    }

    private fun checkComplete(
        name: String,
        startAt: Long,
        received: Long,
        contentLength: Long,
        expectedTotal: Long?
    ) {
        if (!HttpDownloadContract.bodyComplete(received, contentLength)) {
            throw IOException("Incomplete download for $name")
        }
        val total = startAt + received
        if (expectedTotal != null && total != expectedTotal) {
            throw IOException("Incomplete download for $name ($total/$expectedTotal bytes)")
        }
    }

    private fun ensureSherpaVad(modelDir: File, job: CancelSignal) {
        // Best-effort endpointing nicety — the energy gate covers for it.
        try {
            val vad = File(modelDir, VAD_FILE)
            if (vad.exists() && vad.length() > 0L) return
            downloadFileSimple(SHERPA_VAD_URL, vad, job)
        } catch (_: Exception) {
        }
    }

    /**
     * Public VAD fetch for [com.adam.assistant.stt.VadGate]: ensures the
     * Silero model exists and returns it, or null when offline/failing.
     */
    suspend fun ensureVadModel(): File? = withContext(Dispatchers.IO) {
        val job = beginJob()
        try {
            val modelDir = File(context.getExternalFilesDir(null), SHERPA_MODEL_DIR)
            val vad = File(modelDir, VAD_FILE)
            if (vad.exists() && vad.length() > 0L) return@withContext vad
            if (!hasNetwork()) return@withContext null
            return@withContext try {
                modelDir.mkdirs()
                downloadFileSimple(SHERPA_VAD_URL, vad, job)
                if (vad.exists() && vad.length() > 0L) vad else null
            } catch (_: Exception) {
                null
            }
        } finally {
            endJob(job)
        }
    }

    // ── Keyword-spotter model (release tarball) ──────────────────────────

    suspend fun ensureKwsModel(): File? = withContext(Dispatchers.IO) {
        val job = beginJob()
        try {
        val modelDir = File(context.getExternalFilesDir(null), KWS_MODEL_DIR)

        if (File(modelDir, KWS_TOKENS_FILE).let { it.exists() && it.length() > 0L } &&
            File(modelDir, KWS_ENCODER_FILE).let { it.exists() && it.length() > 0L }
        ) {
            _progress.value = Progress(state = State.COMPLETE, kind = Kind.KWS)
            return@withContext modelDir
        }

        if (!hasNetwork()) return@withContext fail(Kind.KWS, "No internet connection.")

        if (insufficientSpace(KWS_TARBALL_BYTES, ProvisionBudget.EXTRACTION_HEADROOM_MULTIPLIER)) {
            return@withContext fail(Kind.KWS, lowSpaceMessage(KWS_TARBALL_BYTES, ProvisionBudget.EXTRACTION_HEADROOM_MULTIPLIER))
        }

        try {
            // Staging + atomic activation (see ensureSpeechModel): never delete
            // a working KWS model before a fresh one is fully extracted.
            val staging = stagingDirFor(modelDir)
            prepareStaging(staging)

            _progress.value = Progress(
                state = State.DOWNLOADING,
                kind = Kind.KWS,
                totalBytes = KWS_TARBALL_BYTES,
                downloadedBytes = 0L,
                currentFile = KWS_TARBALL_URL.substringAfterLast('/')
            )

            val archive = File(modelDir.parentFile, "sherpa-kws.tar.bz2.tmp")
            downloadToFile(KWS_TARBALL_URL, archive, job) { delta ->
                _progress.value = _progress.value.copy(
                    downloadedBytes = _progress.value.downloadedBytes + delta
                )
            }
            if (job.isCancelled) {
                archive.delete()
                return@withContext cancel(Kind.KWS)
            }

            _progress.value = _progress.value.copy(
                state = State.EXTRACTING,
                currentFile = "Extracting…"
            )
            extractTarBz2(archive, staging)
            archive.delete()

            if (!File(staging, KWS_TOKENS_FILE).exists() ||
                !File(staging, KWS_ENCODER_FILE).exists()
            ) {
                throw IOException("KWS archive is missing model files")
            }
            _progress.value = _progress.value.copy(state = State.VERIFYING)
            promoteVerified(ModelRegistry.SHERPA_KWS, staging, modelDir)

            _progress.value = _progress.value.copy(state = State.COMPLETE)
            modelDir
        } catch (e: Exception) {
            fail(Kind.KWS, e.message ?: e.javaClass.simpleName)
        }
        } finally {
            endJob(job)
        }
    }

    // ── LLM brain model (single .task file) ──────────────────────────────

    suspend fun ensureLlmTask(
        url: String = LLM_TASK_URL,
        file: String = LLM_TASK_FILE,
        totalBytes: Long = LLM_TASK_BYTES
    ): File? = withContext(Dispatchers.IO) {
        val job = beginJob()
        try {
        val modelDir = File(context.getExternalFilesDir(null), LLM_TASK_DIR)
        val target = File(modelDir, file)

        if (target.exists() && target.length() > 0L) {
            // Byte-match against the server when online: a truncated .task
            // would fail inside MediaPipe with an opaque native error.
            if (hasNetwork()) {
                val expected = headSize(url)
                if (expected > 0L) {
                    val check = ProvisionVerifier.check(
                        exists = true,
                        actualBytes = target.length(),
                        actualHash = null,
                        artifact = ModelArtifact(file, bytes = expected)
                    )
                    if (check is ArtifactCheck.SizeMismatch) {
                        android.util.Log.w(
                            "Adam",
                            "LLM task size mismatch (local=${target.length()} server=$expected), re-downloading"
                        )
                        try { target.delete() } catch (_: Throwable) { }
                    } else {
                        _progress.value = Progress(state = State.COMPLETE, kind = Kind.LLM)
                        return@withContext target
                    }
                } else {
                    _progress.value = Progress(state = State.COMPLETE, kind = Kind.LLM)
                    return@withContext target
                }
            } else {
                _progress.value = Progress(state = State.COMPLETE, kind = Kind.LLM)
                return@withContext target
            }
        }

        if (!hasNetwork()) return@withContext fail(Kind.LLM, "No internet connection.")

        if (insufficientSpace(totalBytes, ProvisionBudget.DOWNLOAD_HEADROOM_MULTIPLIER)) {
            return@withContext fail(Kind.LLM, lowSpaceMessage(totalBytes, ProvisionBudget.DOWNLOAD_HEADROOM_MULTIPLIER))
        }

        try {
            val staging = stagingDirFor(modelDir)
            prepareStaging(staging, keepPartials = true)
            _progress.value = Progress(
                state = State.DOWNLOADING,
                kind = Kind.LLM,
                totalBytes = totalBytes,
                downloadedBytes = 0L,
                fileCount = 1,
                fileIndex = 1,
                currentFile = file
            )
            // Resumable via .partial (same helper as the ASR blobs).
            downloadUrlToFile(url, File(staging, file), job) { delta ->
                _progress.value = _progress.value.copy(
                    downloadedBytes = _progress.value.downloadedBytes + delta
                )
            }
            if (job.isCancelled) return@withContext cancel(Kind.LLM)

            _progress.value = _progress.value.copy(state = State.VERIFYING)
            if (file == LLM_TASK_FILE && url == LLM_TASK_URL) {
                // Upstream publishes the LFS SHA-256 for this exact file.
                promoteVerified(ModelRegistry.GEMMA_LLM, staging, modelDir)
            } else if (!activateStaging(staging, modelDir)) {
                throw IOException("Could not activate the AI model.")
            }
            _progress.value = _progress.value.copy(state = State.COMPLETE)
            target
        } catch (e: Exception) {
            fail(Kind.LLM, e.message ?: e.javaClass.simpleName)
        }
        } finally {
            endJob(job)
        }
    }

    // ── SAF import (independently offline provisioning) ──────────────────

    /**
     * Imports user-selected model files without any network access (Task 9).
     *
     * SAF gives a content URI, never a path: every byte is opened through
     * `ContentResolver` and copied into app-private staging. The registry
     * verifies the staged files, the native runtime loads them, and only then
     * is the previous profile replaced. Cancel/failure leaves the old profile
     * untouched.
     */
    suspend fun importModel(format: ImportFormat, files: List<ImportFile>): File? =
        withContext(Dispatchers.IO) {
            val job = beginJob()
            val extDir = context.getExternalFilesDir(null)
            if (extDir == null) {
                endJob(job)
                return@withContext fail(Kind.SPEECH, "External storage is not available.")
            }
            val target = importTarget(format, extDir)
            val kind = target.model.kind
            val upload = File(extDir, "${target.dir.name}.import")
            // Declared outside try so the finally block can clean a rejected
            // staging directory.
            var stagingDir: File? = null
            var activated = false
            try {
                if (files.isEmpty()) throw IOException("No files were selected.")
                validateImportSelection(format, files, target.model)
                try { upload.deleteRecursively() } catch (_: Exception) { }
                upload.mkdirs()

                val total = files.sumOf { if (it.sizeBytes > 0L) it.sizeBytes else 0L }
                _progress.value = Progress(
                    state = State.IMPORTING,
                    kind = kind,
                    totalBytes = total,
                    downloadedBytes = 0L,
                    fileCount = files.size,
                    currentFile = ModelImport.safeName(files.first().displayName).orEmpty()
                )

                var copied = 0L
                for ((index, file) in files.withIndex()) {
                    if (job.isCancelled) return@withContext cancel(kind)
                    val name = ModelImport.safeName(file.displayName)
                        ?: throw IOException("A selected file has no usable name.")
                    // The LLM file is renamed to its manifest name: its content
                    // is still pinned by the published SHA-256, so the name
                    // cannot be used to smuggle a different file in.
                    val destName = if (format == ImportFormat.LLM_TASK) LLM_TASK_FILE else name
                    val dest = File(upload, destName)
                    if (dest.exists()) throw IOException("Duplicate selected file: $destName")
                    copyUriToFile(file.uri, dest, job) { delta ->
                        copied += delta
                        _progress.value = _progress.value.copy(
                            downloadedBytes = copied,
                            currentFile = destName,
                            fileIndex = index + 1
                        )
                    }
                }
                if (job.isCancelled) return@withContext cancel(kind)

                val staging = when (format) {
                    // The copied files are already the final layout.
                    ImportFormat.SHERPA_FILES, ImportFormat.LLM_TASK -> upload
                    ImportFormat.VOSK_ZIP, ImportFormat.KWS_TARBALL -> {
                        val archive = upload.listFiles()?.firstOrNull()
                            ?: throw IOException("The selected archive is missing.")
                        _progress.value = _progress.value.copy(
                            state = State.EXTRACTING,
                            currentFile = "Extracting…"
                        )
                        val stage = stagingDirFor(target.dir)
                        prepareStaging(stage)
                        if (format == ImportFormat.VOSK_ZIP) {
                            unzipStripTopFolder(archive, stage)
                        } else {
                            extractTarBz2(archive, stage)
                        }
                        stage
                    }
                }

                _progress.value = _progress.value.copy(
                    state = State.VERIFYING,
                    currentFile = "Verifying local files…"
                )
                stagingDir = staging
                promoteVerified(target.model, staging, target.dir)
                activated = true
                _progress.value = _progress.value.copy(state = State.COMPLETE)
                target.dir
            } catch (e: Exception) {
                fail(kind, e.message ?: e.javaClass.simpleName)
            } finally {
                // Source copies are staging inputs only — never leave hundreds
                // of MB of user-selected files behind. After activation the
                // upload dir has already been renamed and this is a no-op.
                // A rejected or failed import must not leave a large staging
                // directory behind either.
                if (!activated) try { stagingDir?.deleteRecursively() } catch (_: Exception) { }
                try { upload.deleteRecursively() } catch (_: Exception) { }
                endJob(job)
            }
        }

    private class ImportTarget(val model: ProvisionedModel, val dir: File)

    private fun importTarget(format: ImportFormat, extDir: File): ImportTarget =
        when (format) {
            ImportFormat.VOSK_ZIP ->
                ImportTarget(ModelRegistry.VOSK_SPEECH, File(extDir, SPEECH_MODEL_DIR))
            ImportFormat.SHERPA_FILES ->
                ImportTarget(ModelRegistry.SHERPA_ASR, File(extDir, SHERPA_MODEL_DIR))
            ImportFormat.KWS_TARBALL ->
                ImportTarget(ModelRegistry.SHERPA_KWS, File(extDir, KWS_MODEL_DIR))
            ImportFormat.LLM_TASK ->
                ImportTarget(ModelRegistry.GEMMA_LLM, File(extDir, LLM_TASK_DIR))
        }

    private fun validateImportSelection(
        format: ImportFormat,
        files: List<ImportFile>,
        model: ProvisionedModel
    ) {
        val names = files.map {
            ModelImport.safeName(it.displayName)
                ?: throw IOException("A selected file has no usable name.")
        }
        if (names.size != names.toSet().size) {
            throw IOException("Duplicate files were selected.")
        }
        when (format) {
            ImportFormat.VOSK_ZIP -> {
                if (files.size != 1 || !names[0].endsWith(".zip", ignoreCase = true)) {
                    throw IOException("Select the Vosk model as a single .zip archive.")
                }
            }
            ImportFormat.KWS_TARBALL -> {
                if (files.size != 1 || !names[0].endsWith(".tar.bz2", ignoreCase = true)) {
                    throw IOException("Select the keyword-spotter model as a .tar.bz2 archive.")
                }
            }
            ImportFormat.LLM_TASK -> {
                if (files.size != 1 || !names[0].endsWith(".task", ignoreCase = true)) {
                    throw IOException("Select the Gemma model as a single .task file.")
                }
            }
            ImportFormat.SHERPA_FILES -> {
                val allowed = model.artifacts.map { it.name }.toSet()
                val unknown = names.filter { it !in allowed }
                if (unknown.isNotEmpty()) {
                    throw IOException(
                        "Unexpected file(s): ${unknown.joinToString()}. " +
                            "Select the exact Whisper model files."
                    )
                }
                val missing = model.artifacts
                    .filter { !it.optional && it.name !in names }
                    .map { it.name }
                if (missing.isNotEmpty()) {
                    throw IOException("Missing required file(s): ${missing.joinToString()}.")
                }
            }
        }
    }

    private fun copyUriToFile(
        uri: Uri,
        dest: File,
        job: CancelSignal,
        onProgress: (Long) -> Unit
    ) {
        dest.parentFile?.mkdirs()
        val input = context.contentResolver.openInputStream(uri)
            ?: throw IOException("Could not open the selected file.")
        input.use { source ->
            FileOutputStream(dest).use { out ->
                val buffer = ByteArray(128 * 1024)
                while (!job.isCancelled) {
                    val read = source.read(buffer)
                    if (read <= 0) break
                    out.write(buffer, 0, read)
                    onProgress(read.toLong())
                }
            }
        }
        if (!job.isCancelled && dest.length() == 0L) {
            throw IOException("The selected file is empty.")
        }
    }

    fun freeSpaceBytes(): Long = context.getExternalFilesDir(null)?.usableSpace ?: 0L

    /**
     * True when there is not enough free space to download (and stage/extract)
     * an artifact of [downloadBytes]. Unknown sizes never block. Checked before
     * any write so a low disk fails cleanly instead of truncating a model.
     */
    private fun insufficientSpace(
        downloadBytes: Long,
        multiplier: Long = ProvisionBudget.DOWNLOAD_HEADROOM_MULTIPLIER
    ): Boolean = !ProvisionBudget.hasRoom(freeSpaceBytes(), downloadBytes, multiplier)

    private fun lowSpaceMessage(
        downloadBytes: Long,
        multiplier: Long = ProvisionBudget.DOWNLOAD_HEADROOM_MULTIPLIER
    ): String {
        val needMb = ProvisionBudget.requiredForDownload(downloadBytes, multiplier) / 1_048_576L
        return "Not enough free space. Free at least about $needMb MB and try again."
    }

    // ── Helpers ──────────────────────────────────────────────────────────────

    private fun fail(kind: Kind, msg: String): File? {
        android.util.Log.w("Adam", "Model provisioning failed (${kind.name}): $msg")
        _progress.value = Progress(state = State.ERROR, kind = kind, error = msg)
        return null
    }

    private fun cancel(kind: Kind): File? {
        android.util.Log.i("Adam", "Model provisioning canceled (${kind.name})")
        _progress.value = _progress.value.copy(state = State.CANCELED, kind = kind)
        return null
    }

    private fun hasNetwork(): Boolean {
        // Strict offline flavor: no download path runs (also has no INTERNET
        // permission), so model provisioning is import-only there.
        if (BuildConfig.OFFLINE_BUILD) return false
        val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val network = cm.activeNetwork ?: return false
        val caps = cm.getNetworkCapabilities(network) ?: return false
        return caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) &&
               caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
    }

    private fun listModelFiles(modelId: String): List<String> {
        val apiUrl = URL("$HF_BASE/api/models/$modelId")
        val conn = (apiUrl.openConnection() as HttpURLConnection).apply {
            connectTimeout = 15_000
            readTimeout = 15_000
        }
        val body = conn.inputStream.bufferedReader().use { it.readText() }
        val json = JSONObject(body)
        val siblings = json.optJSONArray("siblings") ?: return emptyList()
        val out = mutableListOf<String>()
        for (i in 0 until siblings.length()) {
            val name = siblings.getJSONObject(i).optString("rfilename")
            if (name.isBlank()) continue
            if (SKIP_SUFFIXES.any { name.endsWith(it) }) continue
            if (name.startsWith(".") || name.contains("/.")) continue
            out += name
        }
        return out.sorted()
    }

    private fun computeTotalSizes(modelId: String, files: List<String>): Long {
        var total = 0L
        for (f in files) {
            total += headSize("$HF_BASE/$modelId/resolve/main/$f")
        }
        return total
    }

    private fun headSize(urlStr: String): Long = try {
        val conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
            requestMethod = "HEAD"
            connectTimeout = 10_000
            readTimeout = 10_000
        }
        val size = conn.contentLengthLong
        conn.disconnect()
        if (size > 0) size else 0L
    } catch (e: Exception) { 0L }

    private fun existingBytes(modelDir: File, files: List<String>): Long {
        var sum = 0L
        for (f in files) {
            val file = File(modelDir, f)
            if (file.exists()) sum += file.length()
        }
        return sum
    }

    private fun downloadOneFile(
        modelId: String,
        filePath: String,
        target: File,
        job: CancelSignal,
        onChunk: (Int) -> Unit
    ) = resumableDownload("$HF_BASE/$modelId/resolve/main/$filePath", target, job, onChunk)

    private fun downloadZip(url: String, target: File, job: CancelSignal, onChunk: (Int) -> Unit) =
        downloadToFile(url, target, job, onChunk)

    /** Generic resumable GET (Range + append) for zips, tarballs, etc. */
    private fun downloadToFile(
        url: String,
        target: File,
        job: CancelSignal,
        onChunk: (Int) -> Unit
    ) {
        target.parentFile?.mkdirs()
        // Resumable: server must honour Range (GitHub + alphacephei do).
        // Progress resumes from existing bytes so a 600 MB retry doesn't restart.
        val existing = if (target.exists()) target.length() else 0L
        if (existing > 0L) {
            try {
                _progress.value = _progress.value.copy(downloadedBytes = existing)
            } catch (_: Exception) { }
        }
        val planned = openPlanned(url, existing, 120_000)
        try {
            val startAt = planned.appendAt
            if (startAt == 0L) {
                if (existing > 0L) resetProgressForRestart()
                if (target.exists()) target.delete()
            } else if (target.length() != startAt) {
                throw IOException("File changed while resuming ${target.name}")
            }
            val received = FileOutputStream(target, startAt > 0L).use { out ->
                pumpBody(planned.conn, out, job, onChunk)
            }
            if (job.isCancelled) return
            checkComplete(target.name, startAt, received, planned.contentLength, planned.expectedTotal)
        } finally {
            planned.conn.disconnect()
        }
    }

    /**
     * Small non-resumable GET (Silero VAD). Still goes through the same
     * range/identity/EOF contract, and promotes via a `.partial` so a canceled
     * or truncated fetch is never handed to the runtime as a valid file.
     */
    private fun downloadFileSimple(url: String, target: File, job: CancelSignal) {
        target.parentFile?.mkdirs()
        val partial = File(target.parentFile, target.name + ".partial")
        var promoted = false
        try {
            val planned = openPlanned(url, 0L, 60_000)
            try {
                val received = FileOutputStream(partial, false).use { out ->
                    pumpBody(planned.conn, out, job) { }
                }
                if (job.isCancelled) return
                checkComplete(
                    target.name,
                    startAt = 0L,
                    received = received,
                    contentLength = planned.contentLength,
                    expectedTotal = planned.expectedTotal
                )
            } finally {
                planned.conn.disconnect()
            }
            if (!partial.renameTo(target)) {
                partial.copyTo(target, overwrite = true)
                partial.delete()
            }
            promoted = true
        } finally {
            if (!promoted) try { partial.delete() } catch (_: Exception) { }
        }
    }

    /** Extracts a .tar.bz2 archive, stripping the top-level folder. */
    private fun extractTarBz2(archive: File, target: File) {
        val targetCanonical = target.canonicalPath
        java.io.FileInputStream(archive).use { fis ->
            org.apache.commons.compress.compressors.bzip2.BZip2CompressorInputStream(fis).use { bz ->
                org.apache.commons.compress.archivers.tar.TarArchiveInputStream(bz).use { tis ->
                    var entry = tis.nextEntry
                    while (entry != null) {
                        // Reject symlinks/special/absolute/traversal entries before
                        // touching the filesystem (Task 9: real descendant check,
                        // not string prefix).
                        ProvisionSafety.entryRejection(
                            entry.name,
                            isSymlink = entry.isSymbolicLink || entry.isLink
                        )?.let { throw IOException(it) }
                        // Archives contain a top folder (sherpa-onnx-.../encoder...):
                        // strip it so model files land directly in target.
                        val stripped = ProvisionSafety.stripLeadingComponent(entry.name)
                        if (stripped.isNotEmpty()) {
                            val outFile = File(target, stripped)
                            if (!ProvisionSafety.isDescendantOf(outFile.canonicalPath, targetCanonical)) {
                                throw IOException("Tar slip attempt: ${entry.name}")
                            }
                            if (entry.isDirectory) {
                                outFile.mkdirs()
                            } else {
                                outFile.parentFile?.mkdirs()
                                outFile.outputStream().use { os -> tis.copyTo(os) }
                            }
                        }
                        entry = tis.nextEntry
                    }
                }
            }
        }
    }

    private fun unzipStripTopFolder(zip: File, target: File) {
        val targetCanonical = target.canonicalPath
        ZipInputStream(FileInputStream(zip)).use { zis ->
            var entry = zis.nextEntry
            while (entry != null) {
                ProvisionSafety.entryRejection(entry.name)
                    ?.let { throw IOException(it) }
                val stripped = ProvisionSafety.stripLeadingComponent(entry.name)
                if (stripped.isNotEmpty()) {
                    val outFile = File(target, stripped)
                    if (!ProvisionSafety.isDescendantOf(outFile.canonicalPath, targetCanonical)) {
                        throw IOException("Zip slip attempt: ${entry.name}")
                    }
                    if (entry.isDirectory) {
                        outFile.mkdirs()
                    } else {
                        outFile.parentFile?.mkdirs()
                        outFile.outputStream().use { os -> zis.copyTo(os) }
                    }
                }
                entry = zis.nextEntry
            }
        }
    }

    // ── Atomic staging / activation ───────────────────────────────────────────

    private fun stagingDirFor(target: File): File =
        File(target.parentFile, target.name + ".staging")

    private fun prepareStaging(staging: File, keepPartials: Boolean = false) {
        if (keepPartials && staging.exists()) {
            // Keep *.partial so an interrupted resume does not throw away
            // hundreds of MB; remove anything that was already promoted.
            staging.walkTopDown()
                .filter { it.isFile && !it.name.endsWith(".partial") }
                .forEach { try { it.delete() } catch (_: Exception) { } }
        } else {
            try { staging.deleteRecursively() } catch (_: Exception) { }
        }
        staging.mkdirs()
    }

    /**
     * Verifies a staged profile against its [ProvisionedModel], then asks the
     * real native runtime to load it, and only then replaces [target]. A
     * missing/short/hash-mismatched artifact or a native load failure leaves
     * the previous working profile untouched and keeps the job failed (Task 9).
     */
    private fun promoteVerified(model: ProvisionedModel, staging: File, target: File) {
        val verification = ModelRegistry.verifyDir(model, staging)
        val smoke = if (verification is ModelVerification.Ready) {
            NativeModelSmoke.probe(model, staging)
        } else {
            SmokeOutcome.Skipped("staged files failed verification")
        }
        when (val decision = ModelPromotion.decide(verification, smoke)) {
            is PromotionDecision.Reject -> throw IOException(decision.reason)
            is PromotionDecision.Promote -> {
                when (val result = decision.smoke) {
                    is SmokeOutcome.Passed ->
                        android.util.Log.i("Adam", "MODEL smoke pass ${model.id}")
                    is SmokeOutcome.Skipped ->
                        android.util.Log.w("Adam", "MODEL smoke skipped ${model.id}: ${result.reason}")
                    is SmokeOutcome.Failed ->
                        throw IOException("Native smoke test failed for ${model.id}: ${result.reason}")
                }
                if (!activateStaging(staging, target)) {
                    throw IOException("Could not activate ${model.id}.")
                }
            }
        }
    }

    /**
     * Promotes a fully-extracted [staging] dir to [target] atomically. The old
     * profile is replaced only now — after extraction and marker checks — so an
     * interrupted or failed run never deletes a working model and never promotes
     * a partial one (Task 9). Returns false (leaving [staging]) if activation
     * itself fails.
     */
    private fun activateStaging(staging: File, target: File): Boolean {
        if (!staging.exists()) return false
        try { if (target.exists()) target.deleteRecursively() } catch (_: Exception) { }
        if (staging.renameTo(target)) return true
        return try {
            staging.copyRecursively(target, overwrite = true)
            staging.deleteRecursively()
            true
        } catch (_: Exception) {
            false
        }
    }
}
