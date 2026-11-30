package com.adam.assistant.ui

import android.os.Bundle
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import com.adam.assistant.R
import com.adam.assistant.core.AssistantService
import com.adam.assistant.databinding.ActivityDiagnosticsBinding
import com.adam.assistant.diagnostics.AudioSourceChoice
import com.adam.assistant.diagnostics.CaptureKind
import com.adam.assistant.diagnostics.ClipPlayer
import com.adam.assistant.diagnostics.DiagnosticCaptureOptions
import com.adam.assistant.diagnostics.DiagnosticsCapture
import com.adam.assistant.diagnostics.DiagnosticsStore
import com.adam.assistant.diagnostics.EvalRunner
import com.adam.assistant.diagnostics.ReplayRunner
import com.adam.assistant.llm.ModelDownloader
import kotlinx.coroutines.launch
import java.io.File
import java.util.Locale

/**
 * Local capture diagnostics + canonical replay (Task 8).
 *
 * Everything here is app-owned and offline: capture shares the process audio
 * owner with the live pipeline, saving is opt-in per clip, and replay only ever
 * touches the recognizer + mock executor. Nothing is uploaded.
 */
class DiagnosticsActivity : AppCompatActivity() {

    private lateinit var b: ActivityDiagnosticsBinding
    private lateinit var store: DiagnosticsStore
    private lateinit var capture: DiagnosticsCapture
    private lateinit var replay: ReplayRunner
    private lateinit var evalRunner: EvalRunner
    private val downloader by lazy { ModelDownloader.get(this) }
    private val player = ClipPlayer()

    private var clips: List<DiagnosticsStore.SavedClip> = emptyList()
    private var selectedIndex = -1

    /** Last capture kept in memory so "save" can persist it without re-recording. */
    private var lastResult: DiagnosticsCapture.Result? = null
    private var manualActive = false
    private var capturing = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        b = ActivityDiagnosticsBinding.inflate(layoutInflater)
        setContentView(b.root)

        store = DiagnosticsStore.get(this)
        capture = DiagnosticsCapture(this)
        replay = ReplayRunner(this)
        evalRunner = EvalRunner(this)

        b.btnCapShort.setOnClickListener {
            startCapture(DiagnosticCaptureOptions.shortCommand(source()))
        }
        b.btnCapLong.setOnClickListener {
            startCapture(DiagnosticCaptureOptions.longDictation(source()))
        }
        b.btnCapSilence.setOnClickListener {
            startCapture(DiagnosticCaptureOptions.genuineSilence(source()))
        }
        b.btnCapManual.setOnClickListener { toggleManual() }

        b.btnDeleteSelected.setOnClickListener { deleteSelected() }
        b.btnDeleteAll.setOnClickListener { deleteAll() }
        b.btnPlay.setOnClickListener { playSelected() }
        b.btnReplay.setOnClickListener { replaySelected() }
        b.btnEvalProvision.setOnClickListener { provisionEvalModels() }
        b.btnEvalRun.setOnClickListener { runEvaluation() }

        refreshClips()
    }

    override fun onResume() {
        super.onResume()
        refreshClips()
    }

    override fun onDestroy() {
        // Never let raw playback outlive the screen.
        player.stop()
        super.onDestroy()
    }

    private fun source(): AudioSourceChoice =
        if (b.rbSourceVoice.isChecked) AudioSourceChoice.VOICE_RECOGNITION
        else AudioSourceChoice.MIC

    private fun setStatus(text: String) {
        b.tvDiagStatus.text = text
    }

    // ── Capture ──────────────────────────────────────────────────────────────

    private fun startCapture(options: DiagnosticCaptureOptions) {
        if (capturing) {
            toast("A capture is already running.")
            return
        }
        if (!serviceQuiet()) return
        capturing = true
        setBusy(true)
        setStatus("Capturing ${options.kind} via ${options.source}…")
        lifecycleScope.launch {
            val result = try {
                capture.capture(options)
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (t: Throwable) {
                setStatus("Capture failed: ${t.javaClass.simpleName}")
                capturing = false
                setBusy(false)
                return@launch
            }
            lastResult = result
            // Log-safe: kind/source/end/duration/lengths only, never audio.
            android.util.Log.i("Adam", "CAP result ${result.report(null).summary()}")
            setStatus(formatReport(result))
            if (b.cbSaveClip.isChecked) saveLast(result)
            capturing = false
            manualActive = false
            b.btnCapManual.text = getString(R.string.diagnostics_manual_start)
            setBusy(false)
        }
    }

    private fun toggleManual() {
        if (manualActive) {
            capture.requestManualStop()
            b.btnCapManual.text = getString(R.string.diagnostics_manual_start)
            manualActive = false
            return
        }
        if (capturing) {
            toast("A capture is already running.")
            return
        }
        if (!serviceQuiet()) return
        manualActive = true
        b.btnCapManual.text = getString(R.string.diagnostics_manual_end)
        // Long cap so the user's End tap is what stops it.
        startCapture(
            DiagnosticCaptureOptions(
                kind = CaptureKind.MANUAL,
                source = source(),
                maxMs = 120_000L,
                noSpeechTimeoutMs = 120_000L
            )
        )
    }

    /** Capture must not overlap live wake/TTS; require the service to be IDLE. */
    private fun serviceQuiet(): Boolean {
        val state = AssistantService.state.value
        if (state != AssistantService.State.IDLE) {
            toast("Adam is $state. Stop Adam (or wait) before capturing.")
            setStatus("Capture blocked: assistant state is $state")
            return false
        }
        return true
    }

    private fun saveLast(result: DiagnosticsCapture.Result) {
        try {
            val name = "${result.kind.name.lowercase(Locale.ROOT)}_" +
                System.currentTimeMillis()
            val wav = store.save(name, result.samples, result.report(null))
            setStatus("Saved ${wav.name} (${wav.length()} bytes)")
            refreshClips()
        } catch (t: Throwable) {
            setStatus("Save failed: ${t.javaClass.simpleName}")
        }
    }

    private fun formatReport(result: DiagnosticsCapture.Result): String {
        val r = result.report(null)
        return "Last capture: kind=${r.kind} source=${r.source} end=${r.endReason} " +
            "dur=${r.durationMs}ms samples=${r.totalSamples} peak=${r.peak} " +
            "rms=${r.rms} speech=${r.speechDetected}"
    }

    private fun setBusy(busy: Boolean) {
        b.btnCapShort.isEnabled = !busy
        b.btnCapLong.isEnabled = !busy
        b.btnCapSilence.isEnabled = !busy
        // The manual button is deliberately NOT disabled while busy: during a
        // manual capture it must stay tappable so the user can End.
    }

    // ── Clips ────────────────────────────────────────────────────────────────

    private fun refreshClips() {
        clips = store.list()
        b.listClips.removeAllViews()
        clips.forEachIndexed { index, clip ->
            val end = clip.report?.let { runCatching { it.readText() }.getOrNull() }
                ?.let { endReasonOf(it) } ?: "?"
            val label = String.format(
                Locale.US,
                "%s\n%d bytes · end=%s",
                clip.name, clip.sizeBytes, end
            )
            val row = TextView(this).apply {
                text = label
                textSize = 12f
                setTextColor(ContextCompat.getColor(this@DiagnosticsActivity, R.color.adam_text))
                setPadding(24, 20, 24, 20)
                isClickable = true
                layoutParams = LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT
                )
                setOnClickListener {
                    selectedIndex = index
                    paintSelection()
                    setStatus("Selected ${clip.name}")
                }
            }
            b.listClips.addView(row)
        }
        b.tvClipCount.text = if (clips.isEmpty()) {
            getString(R.string.diagnostics_no_clips)
        } else {
            "Saved clips: ${clips.size} (${store.totalBytes()} bytes)"
        }
        if (selectedIndex !in clips.indices) selectedIndex = -1
        paintSelection()
    }

    private fun paintSelection() {
        val highlight = ContextCompat.getColor(this, R.color.adam_green_faint)
        for (i in 0 until b.listClips.childCount) {
            val row = b.listClips.getChildAt(i) as? TextView ?: continue
            row.setBackgroundColor(if (i == selectedIndex) highlight else 0x00000000)
        }
    }

    private fun deleteSelected() {
        val clip = clips.getOrNull(selectedIndex)
        if (clip == null) {
            toast("Select a clip first.")
            return
        }
        store.delete(clip.name)
        selectedIndex = -1
        refreshClips()
        setStatus("Deleted ${clip.name}")
    }

    private fun deleteAll() {
        val n = store.deleteAll()
        selectedIndex = -1
        refreshClips()
        setStatus("Deleted $n clip(s)")
    }

    // ── Replay ───────────────────────────────────────────────────────────────

    /**
     * Emits the selected clip on the speaker as raw PCM at its own rate. This is
     * audibly how the human confirms real-time speed; the logged wall-time vs
     * expected duration is the objective check (Task 8 item 2).
     */
    private fun playSelected() {
        val clip = clips.getOrNull(selectedIndex) ?: clips.lastOrNull()
        if (clip == null) {
            toast("No clip to play.")
            return
        }
        b.btnPlay.isEnabled = false
        setStatus("Playing ${clip.name}...")
        lifecycleScope.launch {
            val summary = try {
                kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                    player.play(clip.wav)
                }
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (t: Throwable) {
                "PLAY failed: ${t.javaClass.simpleName}"
            }
            android.util.Log.i("Adam", summary)
            setStatus(summary)
            b.btnPlay.isEnabled = true
        }
    }

    private fun replaySelected() {
        val clip = clips.getOrNull(selectedIndex) ?: clips.lastOrNull()
        if (clip == null) {
            toast("No clip to replay.")
            return
        }
        setStatus("Replaying ${clip.name} (mock)…")
        b.btnReplay.isEnabled = false
        lifecycleScope.launch {
            val outcome = try {
                replay.replay(clip.wav)
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (t: Throwable) {
                setStatus("Replay failed: ${t.javaClass.simpleName}")
                b.btnReplay.isEnabled = true
                return@launch
            }
            val a = outcome.analysis
            b.tvReplayOutput.text = buildString {
                appendLine("Clip: ${clip.name}")
                appendLine("Note: ${outcome.note}")
                appendLine("Raw recognition: ${outcome.recognition.ifEmpty { "—" }}")
                appendLine("Normalized policy: ${a?.normalizedPolicy ?: "—"}")
                appendLine("Decision: ${a?.policyDecision ?: "—"}")
                appendLine("Mock plan: ${a?.mockPlan?.ifEmpty { "—" } ?: "—"}")
                appendLine("Mock result: ${a?.mockResult?.ifEmpty { "—" } ?: "—"}")
                append("Executed: ${a?.executed ?: false}")
            }
            setStatus("Replay done (mock only; nothing executed)")
            b.btnReplay.isEnabled = true
        }
    }

    private fun toast(message: String) =
        Toast.makeText(this, message, Toast.LENGTH_SHORT).show()

    // ── STT branch evaluation (Task 10) ──────────────────────────────────────

    /**
     * Downloads every evaluation candidate that is not already installed, using
     * the same hardened provisioning path as production models (staged,
     * verified, native-smoke, atomic activate). Requires the assistant IDLE so a
     * live capture and a model download never race on the shared job signal.
     */
    private fun provisionEvalModels() {
        if (!serviceQuiet()) return
        b.btnEvalProvision.isEnabled = false
        b.btnEvalRun.isEnabled = false
        setStatus("Provisioning evaluation models (Branch A/C + Hindi)...")
        lifecycleScope.launch {
            val steps: List<Pair<String, suspend () -> File?>> = listOf(
                "whisper-small.en" to { downloader.ensureSherpaModel() },
                "moonshine-tiny" to { downloader.ensureMoonshineModel() },
                "zipformer-20m" to { downloader.ensureZipformerModel() },
                "whisper-tiny-hi" to { downloader.ensureMultilingualWhisperModel() }
            )
            val lines = ArrayList<String>(steps.size)
            for ((name, run) in steps) {
                b.tvEvalStatus.text = "Provisioning $name..."
                val dir = try {
                    run()
                } catch (e: kotlinx.coroutines.CancellationException) {
                    throw e
                } catch (t: Throwable) {
                    android.util.Log.e("Adam", "EVAL provision $name failed", t)
                    null
                }
                lines += if (dir != null) "$name: ready" else "$name: FAILED (see log)"
            }
            b.tvEvalStatus.text = lines.joinToString("\n")
            b.btnEvalProvision.isEnabled = true
            b.btnEvalRun.isEnabled = true
        }
    }

    /** Runs the held-out corpus through every installed branch and shows the report. */
    private fun runEvaluation() {
        b.btnEvalRun.isEnabled = false
        b.btnEvalProvision.isEnabled = false
        setStatus("Running STT evaluation...")
        lifecycleScope.launch {
            val text = try {
                evalRunner.run().toText()
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (t: Throwable) {
                "Evaluation failed: ${t.message ?: t.javaClass.simpleName}\n" +
                    "Expected corpus at .../files/${EvalRunner.EVAL_DIR}/" +
                    EvalRunner.CORPUS_FILE
            }
            b.tvEvalOutput.text = text
            setStatus("Evaluation finished")
            b.btnEvalRun.isEnabled = true
            b.btnEvalProvision.isEnabled = true
        }
    }

    /** Pulls one field out of a clip's report sidecar without a JSON dep here. */
    private fun endReasonOf(json: String): String {
        val m = Regex("\"endReason\"\\s*:\\s*\"([A-Z_]+)\"").find(json)
        return m?.groupValues?.get(1) ?: "?"
    }
}
