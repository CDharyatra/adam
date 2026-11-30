package com.adam.assistant.llm

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ModelImportTest {

    @Test
    fun keepsAPlainDisplayName() {
        assertEquals("small.en-tokens.txt", ModelImport.safeName("small.en-tokens.txt"))
    }

    @Test
    fun stripsDirectoryComponentsFromUntrustedProviders() {
        assertEquals("model.zip", ModelImport.safeName("../../model.zip"))
        assertEquals("model.zip", ModelImport.safeName("C:\\Users\\me\\model.zip"))
        assertEquals("task.task", ModelImport.safeName("/sdcard/Download/task.task"))
    }

    @Test
    fun rejectsBlankAndDotNames() {
        assertNull(ModelImport.safeName(null))
        assertNull(ModelImport.safeName(""))
        assertNull(ModelImport.safeName("   "))
        assertNull(ModelImport.safeName("/"))
        assertNull(ModelImport.safeName(".."))
        assertNull(ModelImport.safeName("."))
    }

    @Test
    fun trimsSurroundingWhitespace() {
        assertEquals("encoder.onnx", ModelImport.safeName("  encoder.onnx  "))
    }

    @Test
    fun artifactNamesMatchExactly() {
        assertEquals(true, ModelImport.matchesArtifact("tokens.txt", "tokens.txt"))
        assertEquals(false, ModelImport.matchesArtifact("Tokens.txt", "tokens.txt"))
        assertEquals(false, ModelImport.matchesArtifact("../tokens.txt", "tokens.txt"))
    }
}
