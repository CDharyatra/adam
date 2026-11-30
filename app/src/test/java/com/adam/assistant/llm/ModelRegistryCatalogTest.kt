package com.adam.assistant.llm

import com.adam.assistant.core.ModelArtifact
import com.adam.assistant.core.ProvisionHashes
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

class ModelRegistryCatalogTest {

    @Test
    fun catalogCoversEveryProvisionedKind() {
        val kinds = ModelRegistry.catalog.map { it.kind }.toSet()
        assertTrue(kinds.containsAll(ModelDownloader.Kind.values().toList()))
    }

    @Test
    fun idsAreUnique() {
        val ids = ModelRegistry.catalog.map { it.id }
        assertEquals(ids.size, ids.toSet().size)
    }

    @Test
    fun everyEntryIsFullyDescribed() {
        for (model in ModelRegistry.catalog) {
            assertTrue("${model.id}: version", model.version.isNotBlank())
            assertTrue("${model.id}: revision", !model.revision.isNullOrBlank())
            assertTrue("${model.id}: runtime", !model.runtime.isNullOrBlank())
            assertTrue("${model.id}: license", !model.license.isNullOrBlank())
            assertTrue("${model.id}: notice", !model.notice.isNullOrBlank())
            assertTrue("${model.id}: tokenizer compat", !model.tokenizerCompat.isNullOrBlank())
            assertTrue("${model.id}: template compat", !model.templateCompat.isNullOrBlank())
            assertTrue("${model.id}: artifacts", model.artifacts.isNotEmpty())
            for (a in model.artifacts) {
                assertTrue("${model.id}: artifact name", a.name.isNotBlank())
                assertTrue(
                    "${model.id}/${a.name}: size floor",
                    (a.bytes ?: 0L) > 0L || a.minBytes > 0L
                )
                a.sha256?.let {
                    assertEquals("${model.id}/${a.name}: sha256 length", 64, it.length)
                    assertTrue(
                        "${model.id}/${a.name}: sha256 hex",
                        it.all { c -> c in "0123456789abcdefABCDEF" }
                    )
                }
            }
        }
    }

    @Test
    fun handlesTheRealDownloaderFilenames() {
        // The catalog must describe the names the downloader actually writes.
        assertTrue(
            ModelRegistry.VOSK_SPEECH.artifacts.any { it.name == "am/final.mdl" }
        )
        assertTrue(
            ModelRegistry.SHERPA_ASR.artifacts.any {
                it.name == ModelDownloader.SHERPA_ENCODER_FILE
            }
        )
        assertTrue(
            ModelRegistry.SHERPA_ASR.artifacts.any { it.name == ModelDownloader.VAD_FILE }
        )
        assertTrue(
            ModelRegistry.SHERPA_KWS.artifacts.any {
                it.name == ModelDownloader.KWS_ENCODER_FILE
            }
        )
        assertEquals(
            ModelDownloader.LLM_TASK_FILE,
            ModelRegistry.GEMMA_LLM.artifacts.single().name
        )
    }

    @Test
    fun publishedDigestsAreOnlyClaimedWhereUpstreamPublishesThem() {
        // Encoder/decoder + Gemma .task have upstream LFS digests; tokens/VAD do not.
        val sherpa = ModelRegistry.SHERPA_ASR.artifacts.associateBy { it.name }
        assertNotNull(sherpa.getValue("small.en-encoder.int8.onnx").sha256)
        assertNotNull(sherpa.getValue("small.en-decoder.int8.onnx").sha256)
        assertEquals(null, sherpa.getValue("small.en-tokens.txt").sha256)
        assertEquals(null, sherpa.getValue(ModelDownloader.VAD_FILE).sha256)
        assertNotNull(ModelRegistry.GEMMA_LLM.artifacts.single().sha256)
    }

    @Test
    fun verifyDirReadyWhenEveryFileMatches() {
        val dir = Files.createTempDirectory("registry-ready").toFile()
        try {
            val payloadA = "encoder-payload".toByteArray()
            val payloadB = "tokens-payload".toByteArray()
            File(dir, "a.bin").writeBytes(payloadA)
            File(dir, "b.txt").writeBytes(payloadB)
            val model = ProvisionedModel(
                id = "fixture",
                kind = ModelDownloader.Kind.ASR,
                version = "v1",
                artifacts = listOf(
                    ModelArtifact("a.bin", bytes = payloadA.size.toLong()),
                    ModelArtifact("b.txt", bytes = payloadB.size.toLong())
                )
            )
            assertTrue(ModelRegistry.verifyDir(model, dir) is ModelVerification.Ready)
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test
    fun verifyDirReportsMissingAndSizeMismatch() {
        val dir = Files.createTempDirectory("registry-bad").toFile()
        try {
            File(dir, "a.bin").writeBytes(ByteArray(3))
            val model = ProvisionedModel(
                id = "fixture",
                kind = ModelDownloader.Kind.ASR,
                version = "v1",
                artifacts = listOf(
                    ModelArtifact("a.bin", bytes = 10L),
                    ModelArtifact("missing.bin", bytes = 1L)
                )
            )
            val result = ModelRegistry.verifyDir(model, dir)
            assertTrue(result is ModelVerification.Incomplete)
            result as ModelVerification.Incomplete
            assertEquals(listOf("missing.bin"), result.missing)
            assertEquals(listOf("a.bin"), result.failed)
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test
    fun verifyDirFailsOnWrongDigest() {
        val dir = Files.createTempDirectory("registry-hash").toFile()
        try {
            val payload = "real-payload".toByteArray()
            File(dir, "a.bin").writeBytes(payload)
            val wrong = ProvisionHashes.sha256Hex("different".toByteArray())
            val model = ProvisionedModel(
                id = "fixture",
                kind = ModelDownloader.Kind.KWS,
                version = "v1",
                artifacts = listOf(
                    ModelArtifact("a.bin", sha256 = wrong, bytes = payload.size.toLong())
                )
            )
            val result = ModelRegistry.verifyDir(model, dir)
            assertTrue(result is ModelVerification.Incomplete)
            assertEquals(listOf("a.bin"), (result as ModelVerification.Incomplete).failed)
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test
    fun missingOptionalArtifactDoesNotBlockActivation() {
        val dir = Files.createTempDirectory("registry-optional").toFile()
        try {
            val payload = "required-payload".toByteArray()
            File(dir, "a.bin").writeBytes(payload)
            val model = ProvisionedModel(
                id = "fixture",
                kind = ModelDownloader.Kind.ASR,
                version = "v1",
                artifacts = listOf(
                    ModelArtifact("a.bin", bytes = payload.size.toLong()),
                    ModelArtifact("vad.onnx", bytes = 10L, optional = true)
                )
            )
            assertTrue(ModelRegistry.verifyDir(model, dir) is ModelVerification.Ready)
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test
    fun presentOptionalArtifactIsStillChecked() {
        val dir = Files.createTempDirectory("registry-optional-bad").toFile()
        try {
            File(dir, "a.bin").writeBytes(ByteArray(4))
            File(dir, "vad.onnx").writeBytes(ByteArray(3))
            val model = ProvisionedModel(
                id = "fixture",
                kind = ModelDownloader.Kind.ASR,
                version = "v1",
                artifacts = listOf(
                    ModelArtifact("a.bin", bytes = 4L),
                    ModelArtifact("vad.onnx", bytes = 10L, optional = true)
                )
            )
            val result = ModelRegistry.verifyDir(model, dir)
            assertTrue(result is ModelVerification.Incomplete)
            assertEquals(listOf("vad.onnx"), (result as ModelVerification.Incomplete).failed)
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test
    fun verifyDirPassesWithCorrectDigest() {        val dir = Files.createTempDirectory("registry-hash-ok").toFile()
        try {
            val payload = "real-payload".toByteArray()
            File(dir, "a.bin").writeBytes(payload)
            val good = ProvisionHashes.sha256Hex(payload)
            val model = ProvisionedModel(
                id = "fixture",
                kind = ModelDownloader.Kind.KWS,
                version = "v1",
                artifacts = listOf(
                    ModelArtifact("a.bin", sha256 = good, bytes = payload.size.toLong())
                )
            )
            assertTrue(ModelRegistry.verifyDir(model, dir) is ModelVerification.Ready)
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test
    fun lookupHelpers() {
        assertEquals(
            ModelRegistry.SHERPA_ASR,
            ModelRegistry.forId(ModelDownloader.SHERPA_MODEL_DIR)
        )
        assertTrue(ModelRegistry.forKind(ModelDownloader.Kind.ASR).isNotEmpty())
        assertFalse(ModelRegistry.forKind(ModelDownloader.Kind.SPEECH).isEmpty())
    }
}
