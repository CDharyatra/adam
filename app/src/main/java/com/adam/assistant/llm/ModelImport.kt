package com.adam.assistant.llm

import android.net.Uri

/** What the user chose in the import dialog. */
enum class ImportFormat { VOSK_ZIP, SHERPA_FILES, KWS_TARBALL, LLM_TASK }

/**
 * One SAF selection. [uri] is a content URI; it is only ever opened with
 * `ContentResolver` and is never converted to a filesystem path.
 */
data class ImportFile(
    val uri: Uri,
    val displayName: String?,
    val sizeBytes: Long = -1L
)

/**
 * Pure naming rules for SAF imports (Task 9). Kept separate from the
 * downloader so the traversal/blank-name cases are JVM-tested.
 */
object ModelImport {

    /**
     * The safest basename of a picker display name, or null when the picker
     * returned nothing usable. Strips any directory part supplied by a
     * provider — an imported file may never choose its own destination path.
     */
    fun safeName(displayName: String?): String? {
        val raw = displayName?.trim().orEmpty()
        if (raw.isEmpty()) return null
        val base = raw.replace('\\', '/').substringAfterLast('/').trim()
        if (base.isEmpty() || base == "." || base == "..") return null
        return base
    }

    /** True when [name] is the exact artifact filename the registry expects. */
    fun matchesArtifact(name: String, artifact: String): Boolean = name == artifact
}
