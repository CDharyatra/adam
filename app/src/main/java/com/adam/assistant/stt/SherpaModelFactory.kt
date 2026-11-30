package com.adam.assistant.stt

import com.adam.assistant.llm.ModelDownloader
import com.k2fsa.sherpa.onnx.FeatureConfig
import com.k2fsa.sherpa.onnx.KeywordSpotter
import com.k2fsa.sherpa.onnx.KeywordSpotterConfig
import com.k2fsa.sherpa.onnx.OfflineModelConfig
import com.k2fsa.sherpa.onnx.OfflineMoonshineModelConfig
import com.k2fsa.sherpa.onnx.OfflineRecognizer
import com.k2fsa.sherpa.onnx.OfflineRecognizerConfig
import com.k2fsa.sherpa.onnx.OfflineWhisperModelConfig
import com.k2fsa.sherpa.onnx.OnlineModelConfig
import com.k2fsa.sherpa.onnx.OnlineRecognizer
import com.k2fsa.sherpa.onnx.OnlineRecognizerConfig
import com.k2fsa.sherpa.onnx.OnlineTransducerModelConfig
import java.io.File

/**
 * Single source of the sherpa-onnx native configurations (Task 9).
 *
 * Both the runtime engines and the provisioning smoke test build from here, so
 * the model that is smoke-tested is loaded with exactly the same files and
 * options as the model that will later run. Disk paths (not APK assets) mean
 * the AssetManager argument MUST stay null: passing it makes sherpa resolve
 * absolute paths as assets and abort the process.
 */
object SherpaModelFactory {

    fun buildWhisperRecognizer(dir: File): OfflineRecognizer = buildWhisperRecognizer(
        dir = dir,
        encoderFile = ModelDownloader.SHERPA_ENCODER_FILE,
        decoderFile = ModelDownloader.SHERPA_DECODER_FILE,
        tokensFile = ModelDownloader.SHERPA_TOKENS_FILE,
        language = "en"
    )

    /**
     * Multilingual Whisper tiny (Hindi/Hinglish eval). [language] is a Whisper
     * language code or "auto"; `task` stays `transcribe` (never translate).
     */
    fun buildMultilingualWhisperRecognizer(dir: File, language: String = "auto"): OfflineRecognizer =
        buildWhisperRecognizer(
            dir = dir,
            encoderFile = ModelDownloader.MULTILINGUAL_WHISPER_ENCODER_FILE,
            decoderFile = ModelDownloader.MULTILINGUAL_WHISPER_DECODER_FILE,
            tokensFile = ModelDownloader.MULTILINGUAL_WHISPER_TOKENS_FILE,
            language = language
        )

    /** Shared Whisper construction for any (encoder, decoder, tokens) file set. */
    fun buildWhisperRecognizer(
        dir: File,
        encoderFile: String,
        decoderFile: String,
        tokensFile: String,
        language: String
    ): OfflineRecognizer {
        val whisper = OfflineWhisperModelConfig().apply {
            encoder = File(dir, encoderFile).absolutePath
            decoder = File(dir, decoderFile).absolutePath
            this.language = language
            task = "transcribe"
        }
        val model = OfflineModelConfig().apply {
            this.whisper = whisper
            tokens = File(dir, tokensFile).absolutePath
            modelType = "whisper"
            // 2 intra-op threads: plenty for short commands on a flagship,
            // lower memory, and less exposure to onnxruntime threading bugs.
            numThreads = 2
        }
        val config = OfflineRecognizerConfig().apply {
            featConfig = FeatureConfig().apply {
                sampleRate = 16000
                featureDim = 80
            }
            modelConfig = model
        }
        return OfflineRecognizer(null, config)
    }

    /**
     * Branch A evaluation recognizer (Task 10): Moonshine tiny v2 (en) via
     * sherpa-onnx. Moonshine v2 uses encoder + merged decoder and no separate
     * preprocessor. Same disk-path/null-AssetManager rule as Whisper.
     */
    fun buildMoonshineRecognizer(dir: File): OfflineRecognizer {
        val moonshine = OfflineMoonshineModelConfig().apply {
            encoder = File(dir, ModelDownloader.MOONSHINE_ENCODER_FILE).absolutePath
            mergedDecoder = File(dir, ModelDownloader.MOONSHINE_MERGED_DECODER_FILE).absolutePath
        }
        val model = OfflineModelConfig().apply {
            this.moonshine = moonshine
            tokens = File(dir, ModelDownloader.MOONSHINE_TOKENS_FILE).absolutePath
            modelType = "moonshine"
            numThreads = 2
        }
        val config = OfflineRecognizerConfig().apply {
            featConfig = FeatureConfig().apply {
                sampleRate = 16000
                featureDim = 80
            }
            modelConfig = model
        }
        return OfflineRecognizer(null, config)
    }

    /**
     * Branch C evaluation recognizer (Task 10): sherpa *online* streaming
     * Zipformer en 20M. Greedy search, endpointing on (so the eval harness can
     * cut segments). Same disk-path/null-AssetManager rule as the others.
     */
    fun buildOnlineZipformerRecognizer(dir: File): OnlineRecognizer {
        val transducer = OnlineTransducerModelConfig().apply {
            encoder = File(dir, ModelDownloader.ZIPFORMER_ENCODER_FILE).absolutePath
            decoder = File(dir, ModelDownloader.ZIPFORMER_DECODER_FILE).absolutePath
            joiner = File(dir, ModelDownloader.ZIPFORMER_JOINER_FILE).absolutePath
        }
        val model = OnlineModelConfig().apply {
            this.transducer = transducer
            tokens = File(dir, ModelDownloader.ZIPFORMER_TOKENS_FILE).absolutePath
            numThreads = 2
            debug = false
            provider = "cpu"
            modelType = "zipformer"
        }
        val config = OnlineRecognizerConfig().apply {
            featConfig = FeatureConfig().apply {
                sampleRate = 16000
                featureDim = 80
            }
            modelConfig = model
            enableEndpoint = true
            decodingMethod = "greedy_search"
        }
        return OnlineRecognizer(null, config)
    }

    fun buildKwsSpotter(dir: File): KeywordSpotter {
        val transducer = OnlineTransducerModelConfig().apply {
            encoder = File(dir, ModelDownloader.KWS_ENCODER_FILE).absolutePath
            decoder = File(dir, ModelDownloader.KWS_DECODER_FILE).absolutePath
            joiner = File(dir, ModelDownloader.KWS_JOINER_FILE).absolutePath
        }
        val model = OnlineModelConfig().apply {
            this.transducer = transducer
            tokens = File(dir, ModelDownloader.KWS_TOKENS_FILE).absolutePath
            numThreads = 1
            debug = false
            provider = "cpu"
            modelType = "zipformer"
        }
        val config = KeywordSpotterConfig().apply {
            featConfig = FeatureConfig().apply {
                sampleRate = 16000
                featureDim = 80
            }
            modelConfig = model
            maxActivePaths = 4
            keywordsFile = File(dir, ModelDownloader.KWS_KEYWORDS_FILE).absolutePath
            keywordsScore = SherpaKeywordSpotter.KEYWORDS_SCORE
            keywordsThreshold = SherpaKeywordSpotter.KEYWORDS_THRESHOLD
            numTrailingBlanks = 1
        }
        return KeywordSpotter(null, config)
    }
}
