package com.adam.assistant.llm

import com.adam.assistant.core.ArtifactCheck
import com.adam.assistant.core.ModelArtifact
import com.adam.assistant.core.ProvisionHashes
import com.adam.assistant.core.ProvisionVerifier
import java.io.File

/**
 * Versioned manifest layer for provisioned models (Task 9).
 *
 * A [ProvisionedModel] records the metadata the brief requires (runtime,
 * version/revision, language, architecture, streaming/batch mode, exact
 * artifact filenames, license/NOTICE, tokenizer/template compatibility).
 * [ModelArtifact.sha256] is optional and must come from a real provenance
 * source — Adam never invents a digest; when it is absent, an artifact can still
 * pass a size check but is never claimed cryptographically verified
 * ([ArtifactCheck.Unverified]).
 */
data class ProvisionedModel(
    val id: String,
    val kind: ModelDownloader.Kind,
    val version: String,
    val revision: String? = null,
    val language: String? = null,
    val architecture: String? = null,
    val runtime: String? = null,
    val batchOrStreaming: String? = null,
    val license: String? = null,
    val notice: String? = null,
    /** Tokenizer files this runtime expects (compatibility note). */
    val tokenizerCompat: String? = null,
    /** Prompt/template compatibility note for this runtime. */
    val templateCompat: String? = null,
    /** True when the artifact is distributed as an archive the importer extracts. */
    val archive: Boolean = false,
    val artifacts: List<ModelArtifact> = emptyList()
)

sealed interface ModelVerification {
    data class Ready(val model: ProvisionedModel) : ModelVerification
    data class Incomplete(
        val missing: List<String>,
        val failed: List<String>
    ) : ModelVerification {
        val isUseful: Boolean get() = missing.isNotEmpty() || failed.isNotEmpty()
    }
}

object ModelRegistry {

    /**
     * Verifies every artifact of [model] from observed facts. [observed]
     * reports (exists, byteLength) per artifact; [hashes] supplies a computed
     * digest when one was obtainable (else null → Unverified by size). The
     * model is Ready only when no artifact is Missing/TooSmall/mismatched, so a
     * truncated file never reaches native init.
     */
    fun verify(
        model: ProvisionedModel,
        observed: (ModelArtifact) -> Pair<Boolean, Long>,
        hashes: (ModelArtifact) -> String? = { null }
    ): ModelVerification {
        val missing = ArrayList<String>()
        val failed = ArrayList<String>()
        for (artifact in model.artifacts) {
            val (exists, bytes) = observed(artifact)
            if (!exists && artifact.optional) continue
            when (ProvisionVerifier.check(exists, bytes, hashes(artifact), artifact)) {
                is ArtifactCheck.Ok, is ArtifactCheck.Unverified -> Unit
                is ArtifactCheck.Missing -> missing += artifact.name
                is ArtifactCheck.SizeMismatch -> failed += artifact.name
                is ArtifactCheck.HashMismatch -> failed += artifact.name
                is ArtifactCheck.TooSmall -> failed += artifact.name
            }
        }
        return if (missing.isEmpty() && failed.isEmpty()) {
            ModelVerification.Ready(model)
        } else {
            ModelVerification.Incomplete(missing, failed)
        }
    }

    /**
     * Verifies a model directory on disk. Digests are computed only for
     * artifacts that declare an expected [ModelArtifact.sha256] (kept cheap for
     * the ~400 MB ASR files when no digest is published); a read failure on a
     * digest-bearing artifact is a mismatch, never a silent pass.
     */
    fun verifyDir(model: ProvisionedModel, baseDir: File): ModelVerification = verify(
        model = model,
        observed = { a ->
            val f = File(baseDir, a.name)
            val ok = f.isFile
            ok to (if (ok) f.length() else 0L)
        },
        hashes = { a ->
            if (a.sha256 == null) {
                null
            } else {
                val f = File(baseDir, a.name)
                try {
                    if (f.isFile) f.inputStream().use { ProvisionHashes.sha256Hex(it) } else ""
                } catch (_: Throwable) {
                    ""
                }
            }
        }
    )

    fun forId(id: String): ProvisionedModel? = catalog.firstOrNull { it.id == id }

    fun forKind(kind: ModelDownloader.Kind): List<ProvisionedModel> =
        catalog.filter { it.kind == kind }

    // ── The real catalog ─────────────────────────────────────────────────────
    //
    // Byte lengths are the upstream artifact sizes (verified against the copies
    // installed on the test device). SHA-256 values are only set where the
    // upstream source publishes them (Hugging Face LFS); everything else is
    // honestly Unverified.

    /** Vosk US English lgraph model — the always-on speech/wake path. */
    val VOSK_SPEECH = ProvisionedModel(
        id = ModelDownloader.SPEECH_MODEL_DIR,
        kind = ModelDownloader.Kind.SPEECH,
        version = "0.22",
        revision = "0.22", // alphacephei publishes a named release, not a commit hash
        language = "en-us",
        architecture = "arm64-v8a",
        runtime = "vosk-android 0.3.75",
        batchOrStreaming = "streaming",
        license = "Apache-2.0",
        notice = "Kaldi/Vosk en-us lgraph model (alphacephei.com). " +
            "Byte lengths are the upstream archive contents; upstream publishes " +
            "no per-file digest, so these artifacts are Unverified by size only.",
        tokenizerCompat = "word graph (graph/words.txt)",
        templateCompat = "vosk-model lgraph",
        archive = true,
        artifacts = listOf(
            ModelArtifact("am/final.mdl", bytes = 73_728_293L),
            ModelArtifact("am/tree", bytes = 880_976L),
            ModelArtifact("conf/mfcc.conf", bytes = 154L),
            ModelArtifact("conf/model.conf", bytes = 293L),
            ModelArtifact("graph/HCLr.fst", bytes = 66_551_106L),
            ModelArtifact("graph/Gr.fst", bytes = 47_168_231L),
            ModelArtifact("graph/words.txt", bytes = 5_722_620L),
            ModelArtifact("graph/disambig_tid.int", bytes = 234L),
            ModelArtifact("graph/phones.txt", bytes = 2_176L),
            ModelArtifact("graph/phones/word_boundary.int", bytes = 2_454L),
            ModelArtifact("ivector/final.dubm", bytes = 168_048L),
            ModelArtifact("ivector/final.ie", bytes = 19_757_687L),
            ModelArtifact("ivector/final.mat", bytes = 44_975L),
            ModelArtifact("ivector/global_cmvn.stats", bytes = 1_080L),
            ModelArtifact("ivector/online_cmvn.conf", bytes = 95L),
            ModelArtifact("ivector/splice.conf", bytes = 35L),
            ModelArtifact("README", bytes = 159L)
        )
    )

    /** Whisper small.en int8 (sherpa-onnx) + Silero VAD — the accurate ASR path. */
    val SHERPA_ASR = ProvisionedModel(
        id = ModelDownloader.SHERPA_MODEL_DIR,
        kind = ModelDownloader.Kind.ASR,
        version = "small.en-int8",
        revision = "d9533f69affd85061aee349af7fea5cb2996dbbe",
        language = "en",
        architecture = "arm64-v8a",
        runtime = "sherpa-onnx 2.0.1",
        batchOrStreaming = "batch (offline)",
        license = "MIT (OpenAI Whisper)",
        notice = "Whisper small.en int8 converted by csukuangfj (HF revision pinned). " +
            "encoder/decoder carry upstream LFS SHA-256; tokens.txt and silero_vad.onnx " +
            "have no published digest (Unverified).",
        tokenizerCompat = "small.en-tokens.txt (BPE)",
        templateCompat = "whisper offline recognizer",
        artifacts = listOf(
            ModelArtifact(
                "small.en-encoder.int8.onnx",
                sha256 = "8bdac288f369aa94ee2194059238c465ed82ea9d47ee8fa4a8c0a891873e462f",
                bytes = 112_442_483L
            ),
            ModelArtifact(
                "small.en-decoder.int8.onnx",
                sha256 = "710ccf890e10f3faa15f51ec346081a2723c9f3adb6e4da81c6573a5a6f877fb",
                bytes = 262_223_042L
            ),
            ModelArtifact("small.en-tokens.txt", bytes = 835_554L),
            ModelArtifact(ModelDownloader.VAD_FILE, bytes = 643_854L, optional = true)
        )
    )

    /** Moonshine tiny v2 (en, quantized) — Branch A evaluation candidate. */
    val SHERPA_MOONSHINE = ProvisionedModel(
        id = ModelDownloader.MOONSHINE_MODEL_DIR,
        kind = ModelDownloader.Kind.ASR,
        version = "tiny-en-quantized-2026-02-27",
        revision = "d1e6c30921780b8508d04b492dfb3ce8a51605d4",
        language = "en",
        architecture = "arm64-v8a",
        runtime = "sherpa-onnx 2.0.1",
        batchOrStreaming = "batch (offline)",
        license = "MIT (Moonshine, Useful Sensors)",
        notice = "Moonshine tiny v2 int8 converted by csukuangfj (HF package pinned). " +
            "encoder/decoder carry upstream LFS SHA-256; tokens.txt has no published " +
            "digest (Unverified). Evaluation candidate (Task 10), not the default path.",
        tokenizerCompat = "tokens.txt (BPE)",
        templateCompat = "moonshine offline recognizer (mergedDecoder)",
        artifacts = listOf(
            ModelArtifact(
                ModelDownloader.MOONSHINE_ENCODER_FILE,
                sha256 = "94e90a4654fc45cdfedb77c4c08e1739f48862998e58fada384b25118134f221",
                bytes = 13_281_600L
            ),
            ModelArtifact(
                ModelDownloader.MOONSHINE_MERGED_DECODER_FILE,
                sha256 = "cf524c4862d36e9e5ab032eddc73637efd822d70e868ac575cf1a46e1e4708a0",
                bytes = 30_412_256L
            ),
            ModelArtifact(ModelDownloader.MOONSHINE_TOKENS_FILE, bytes = 549_350L)
        )
    )

    /** sherpa online Zipformer en 20M int8 — Branch C streaming evaluation candidate. */
    val SHERPA_ZIPFORMER = ProvisionedModel(
        id = ModelDownloader.ZIPFORMER_MODEL_DIR,
        kind = ModelDownloader.Kind.ASR,
        version = "streaming-zipformer-en-20M-2023-02-17",
        revision = "d42f2d9f7ca24806fb667456a18a9f1b60f70d16",
        language = "en",
        architecture = "arm64-v8a",
        runtime = "sherpa-onnx 2.0.1",
        batchOrStreaming = "streaming",
        license = "Apache-2.0 (icefall / k2-fsa)",
        notice = "Streaming Zipformer en 20M (HF mirror pinned). encoder/decoder/joiner " +
            "carry upstream LFS SHA-256; tokens.txt has no published digest (Unverified). " +
            "Evaluation candidate (Task 10), not the default path.",
        tokenizerCompat = "tokens.txt (BPE)",
        templateCompat = "zipformer streaming transducer (greedy_search)",
        artifacts = listOf(
            ModelArtifact(
                ModelDownloader.ZIPFORMER_ENCODER_FILE,
                sha256 = "3810755ce7c3ab26b42a8bcf39d191308fa27fb0f53358823ba46141d03b7eb3",
                bytes = 42_845_182L
            ),
            ModelArtifact(
                ModelDownloader.ZIPFORMER_DECODER_FILE,
                sha256 = "21e2a2acd961b3ac72f55be2f10f1a285e1b0b0ba010d7c0b6eab141411b163c",
                bytes = 539_499L
            ),
            ModelArtifact(
                ModelDownloader.ZIPFORMER_JOINER_FILE,
                sha256 = "e085d73b593cf9b0707f370dbd656d58327d3fe36d80d849202ef81df02cb01e",
                bytes = 259_572L
            ),
            ModelArtifact(ModelDownloader.ZIPFORMER_TOKENS_FILE, bytes = 5_048L)
        )
    )

    /** Multilingual Whisper tiny int8 — Hindi/Hinglish evaluation candidate. */
    val SHERPA_WHISPER_MULTILINGUAL = ProvisionedModel(
        id = ModelDownloader.MULTILINGUAL_WHISPER_MODEL_DIR,
        kind = ModelDownloader.Kind.ASR,
        version = "tiny-int8-multilingual",
        revision = "65176e2deb88badc814a94058666cadccc29b61c",
        language = "multilingual (incl. hi)",
        architecture = "arm64-v8a",
        runtime = "sherpa-onnx 2.0.1",
        batchOrStreaming = "batch (offline)",
        license = "MIT (OpenAI Whisper)",
        notice = "Multilingual Whisper tiny int8 converted by csukuangfj (HF revision " +
            "pinned). encoder/decoder carry upstream LFS SHA-256; tokens.txt has no " +
            "published digest (Unverified). Evaluation candidate (Task 10), not the default path.",
        tokenizerCompat = "tiny-tokens.txt (BPE)",
        templateCompat = "whisper offline recognizer (language hi|auto, translate=false)",
        artifacts = listOf(
            ModelArtifact(
                ModelDownloader.MULTILINGUAL_WHISPER_ENCODER_FILE,
                sha256 = "d24fb083ae3b1041fc24e97971d60e280c9342201fbb67b0ab428a8b4a51a434",
                bytes = 12_937_772L
            ),
            ModelArtifact(
                ModelDownloader.MULTILINGUAL_WHISPER_DECODER_FILE,
                sha256 = "d2fece8dd42771f1df975c6c0445770d0c292bf7547c2cae04a6c0cc57540925",
                bytes = 89_855_401L
            ),
            ModelArtifact(ModelDownloader.MULTILINGUAL_WHISPER_TOKENS_FILE, bytes = 816_730L)
        )
    )

    /** Zipformer KWS ("hey adam") — distributed as a .tar.bz2. */
    val SHERPA_KWS = ProvisionedModel(
        id = ModelDownloader.KWS_MODEL_DIR,
        kind = ModelDownloader.Kind.KWS,
        version = "gigaspeech-3.3M-2024-01-01",
        revision = "2024-01-01",
        language = "en",
        architecture = "arm64-v8a",
        runtime = "sherpa-onnx 2.0.1",
        batchOrStreaming = "streaming",
        license = "Apache-2.0",
        notice = "k2-fsa Zipformer KWS (GitHub release). No published per-file digest; " +
            "verified by conservative minimum sizes only (Unverified). keywords.txt is " +
            "generated by the app, not an upstream artifact.",
        tokenizerCompat = "tokens.txt (BPE)",
        templateCompat = "zipformer transducer streaming KWS",
        archive = true,
        artifacts = listOf(
            ModelArtifact(ModelDownloader.KWS_ENCODER_FILE, minBytes = 1_000_000L),
            ModelArtifact(ModelDownloader.KWS_DECODER_FILE, minBytes = 100_000L),
            ModelArtifact(ModelDownloader.KWS_JOINER_FILE, minBytes = 100_000L),
            ModelArtifact(ModelDownloader.KWS_TOKENS_FILE, minBytes = 1_000L)
        )
    )

    /** Gemma 3 1B IT int4 (.task) — the optional on-device LLM brain. */
    val GEMMA_LLM = ProvisionedModel(
        id = ModelDownloader.LLM_TASK_MODEL_ID,
        kind = ModelDownloader.Kind.LLM,
        version = "int4",
        revision = "a9bd85643f05cdb1e5cd5af7ba4e74b0e8210ca0",
        language = "en",
        architecture = "arm64-v8a",
        runtime = "MediaPipe tasks-genai 0.10.27",
        batchOrStreaming = "batch",
        license = "Gemma (Google)",
        notice = "Google Gemma 3 1B IT int4 .task from litert-community; use is " +
            "governed by the Gemma Terms of Use. Upstream LFS SHA-256 pinned.",
        tokenizerCompat = "SentencePiece (embedded in .task)",
        templateCompat = "MediaPipe LlmInference chat template",
        artifacts = listOf(
            ModelArtifact(
                ModelDownloader.LLM_TASK_FILE,
                sha256 = "e3d981c01aeaaac69a84ffa0d4be13281b3176731063f1bea1c9fe6887bd9dee",
                bytes = 554_661_243L
            )
        )
    )

    /** MLC Qwen2.5-3B q4f16_1 — present for completeness; provisioning is disabled. */
    val MLC_LLM = ProvisionedModel(
        id = ModelDownloader.DEFAULT_MODEL_ID,
        kind = ModelDownloader.Kind.LLM,
        version = "q4f16_1",
        revision = "7690aaaa46df36b1be0fe93b9c9abac0497eff6c",
        language = "en",
        architecture = "arm64-v8a",
        runtime = "MLC-LLM (native, currently disabled)",
        batchOrStreaming = "batch",
        license = "Apache-2.0",
        notice = "Qwen2.5-3B-Instruct q4f16_1 MLC weights. Provisioning is disabled " +
            "(NATIVE_LLM_ENABLED=false); the multi-shard repo publishes no per-file " +
            "digest here (Unverified).",
        tokenizerCompat = "tokenizer.json (Qwen2 BPE)",
        templateCompat = "mlc-chat-config.json chat template",
        artifacts = listOf(
            ModelArtifact("mlc-chat-config.json", minBytes = 1L),
            ModelArtifact("tokenizer.json", minBytes = 1L)
        )
    )

    val catalog: List<ProvisionedModel> =
        listOf(
            VOSK_SPEECH,
            SHERPA_ASR,
            SHERPA_MOONSHINE,
            SHERPA_ZIPFORMER,
            SHERPA_WHISPER_MULTILINGUAL,
            SHERPA_KWS,
            GEMMA_LLM,
            MLC_LLM
        )

    fun all(): List<ProvisionedModel> = catalog
}
