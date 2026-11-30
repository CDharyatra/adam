package com.adam.assistant.diagnostics

import android.content.Context
import org.json.JSONObject
import java.io.File

/**
 * App-private storage for diagnostic clips (Task 8).
 *
 * Everything lives under `filesDir/diagnostics`, so it is removed on uninstall
 * and never world-readable. A capture writes `<name>.wav` plus a transcript-free
 * `<name>.json` sidecar holding the [CaptureReport]. Deletion is explicit and
 * total-uninstall-safe.
 */
class DiagnosticsStore(private val dir: File) {

    data class SavedClip(
        val name: String,
        val wav: File,
        val report: File?,
        val sizeBytes: Long,
        val lastModified: Long
    )

    val directory: File get() = dir

    /** Writes [samples] as canonical WAV plus a report sidecar. Returns the WAV. */
    fun save(name: String, samples: ShortArray, report: CaptureReport): File {
        dir.mkdirs()
        val safe = sanitize(name)
        val wav = File(dir, "$safe.wav")
        WavIo.writeWav(wav, samples)
        val json = JSONObject().apply {
            put("kind", report.kind.name)
            put("source", report.source.name)
            put("endReason", report.endReason.name)
            put("sampleRate", report.sampleRate)
            put("channels", report.channels)
            put("totalSamples", report.totalSamples)
            put("durationMs", report.durationMs)
            put("speechDetected", report.speechDetected)
            put("peak", report.peak)
            put("rms", report.rms)
        }
        File(dir, "$safe.json").writeText(json.toString())
        return wav
    }

    fun list(): List<SavedClip> =
        (dir.listFiles { f -> f.isFile && f.name.endsWith(".wav") } ?: emptyArray())
            .sortedBy { it.name }
            .map { wav ->
                val base = wav.name.removeSuffix(".wav")
                val report = File(dir, "$base.json").takeIf { it.isFile }
                SavedClip(base, wav, report, wav.length(), wav.lastModified())
            }

    fun delete(name: String): Boolean {
        val safe = sanitize(name)
        val wav = File(dir, "$safe.wav").delete()
        File(dir, "$safe.json").delete()
        return wav
    }

    /** Deletes every clip. Returns how many WAVs were removed. */
    fun deleteAll(): Int {
        val clips = list()
        clips.forEach { delete(it.name) }
        return clips.size
    }

    fun totalBytes(): Long = list().sumOf { it.sizeBytes }

    private fun sanitize(name: String): String =
        name.map { if (it.isLetterOrDigit() || it == '_' || it == '-') it else '_' }
            .joinToString("")
            .ifBlank { "clip" }

    companion object {
        fun get(context: Context): DiagnosticsStore =
            DiagnosticsStore(File(context.filesDir, "diagnostics"))
    }
}
