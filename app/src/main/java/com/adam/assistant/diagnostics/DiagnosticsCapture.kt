package com.adam.assistant.diagnostics

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.SystemClock
import com.adam.assistant.stt.AudioOwner
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.IOException
import kotlin.coroutines.coroutineContext

/**
 * App-owned diagnostic capture (Task 8 items 1, 2, 5, 6).
 *
 * It shares [AudioOwner] with the live STT path, so it is part of the *one*
 * capture path — a diagnostic clip can never open a second `AudioRecord` while
 * a listen is running (and vice versa). It uses the same 16 kHz mono PCM16
 * configuration and the same energy endpointing constants as production, so the
 * diagnostics measure the real path, not a parallel one.
 *
 * It never plays a cue or speaks, so a clip cannot contain Adam's own audio. It
 * only returns raw samples + metrics + an [EndReason]; saving is the caller's
 * decision (consent), via [DiagnosticsStore].
 */
class DiagnosticsCapture(private val context: Context) {

    data class Result(
        val kind: CaptureKind,
        val source: AudioSourceChoice,
        val samples: ShortArray,
        val metrics: AudioMetrics,
        val endReason: EndReason
    ) {
        fun report(wavPath: String?): CaptureReport = CaptureReport(
            kind = kind,
            source = source,
            endReason = endReason,
            sampleRate = WavIo.CANONICAL_SAMPLE_RATE,
            channels = WavIo.CANONICAL_CHANNELS,
            totalSamples = samples.size,
            durationMs = samples.size * 1000L / WavIo.CANONICAL_SAMPLE_RATE,
            speechDetected = metrics.speechDetected,
            peak = metrics.peak,
            rms = metrics.rms,
            wavPath = wavPath
        )
    }

    /** Minimum usable length; shorter clips are [EndReason.TOO_SHORT]. */
    private val minSamples = EndpointDecider.MIN_SAMPLES

    @Volatile private var stopRequested = false

    /** Ask an in-flight capture to end now (manual end button). */
    fun requestManualStop() {
        stopRequested = true
    }

    suspend fun capture(options: DiagnosticCaptureOptions): Result = withContext(Dispatchers.IO) {
        stopRequested = false
        AudioOwner.mutex.withLock {
            try {
                record(options)
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (t: Throwable) {
                android.util.Log.e("Adam", "CAP device error kind=${options.kind}", t)
                Result(
                    options.kind, options.source, ShortArray(0),
                    AudioMetrics(0, 0, false), EndReason.DEVICE_ERROR
                )
            }
        }
    }

    private suspend fun record(options: DiagnosticCaptureOptions): Result {
        // Permission is checked here (not just in capture) so lint sees the
        // guarded construction site and runtime revocation is handled.
        if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            android.util.Log.i("Adam", "CAP denied kind=${options.kind} (no RECORD_AUDIO)")
            return Result(
                options.kind, options.source, ShortArray(0),
                AudioMetrics(0, 0, false), EndReason.PERMISSION_DENIED
            )
        }

        val sampleRate = WavIo.CANONICAL_SAMPLE_RATE
        val bufferSize = AudioRecord.getMinBufferSize(
            sampleRate,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT
        ).coerceAtLeast(2048)

        val audioSource = when (options.source) {
            AudioSourceChoice.MIC -> MediaRecorder.AudioSource.MIC
            AudioSourceChoice.VOICE_RECOGNITION -> MediaRecorder.AudioSource.VOICE_RECOGNITION
        }

        val recorder = AudioRecord(
            audioSource,
            sampleRate,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT,
            bufferSize * 4
        )
        if (recorder.state != AudioRecord.STATE_INITIALIZED) {
            try { recorder.release() } catch (_: Exception) { }
            return Result(
                options.kind, options.source, ShortArray(0),
                AudioMetrics(0, 0, false), EndReason.DEVICE_ERROR
            )
        }
        recorder.startRecording()
        if (recorder.recordingState != AudioRecord.RECORDSTATE_RECORDING) {
            try { recorder.stop() } catch (_: Exception) { }
            try { recorder.release() } catch (_: Exception) { }
            return Result(
                options.kind, options.source, ShortArray(0),
                AudioMetrics(0, 0, false), EndReason.DEVICE_ERROR
            )
        }

        val out = ArrayList<Short>(sampleRate * 8)
        val chunk = ShortArray(bufferSize)
        val startMs = SystemClock.elapsedRealtime()
        var lastSpeechMs = startMs
        var heardSpeech = false
        var end = EndReason.HARD_CAP
        var readFailures = 0

        try {
            android.util.Log.i(
                "Adam",
                "CAP open #${AudioOwner.liveRecorders.incrementAndGet()} " +
                    "kind=${options.kind} source=${options.source}"
            )
            while (true) {
                coroutineContext.ensureActive()
                val now = SystemClock.elapsedRealtime()

                val read = recorder.read(chunk, 0, chunk.size)
                if (read <= 0) {
                    readFailures++
                    if (readFailures >= 50) {
                        end = EndReason.DEVICE_ERROR
                        break
                    }
                    continue
                }
                readFailures = 0
                var peak = 0
                for (i in 0 until read) {
                    val v = chunk[i].toInt()
                    out.add(chunk[i])
                    val a = if (v < 0) -v else v
                    if (a > peak) peak = a
                }
                if (peak > options.speechThreshold) {
                    heardSpeech = true
                    lastSpeechMs = now
                }

                // One pure decision point for manual end / hard cap / endpoint
                // silence / no-speech timeout (Task 8 item 5).
                val reason = EndpointDecider.decide(
                    elapsedMs = now - startMs,
                    silentForMs = now - lastSpeechMs,
                    heardSpeech = heardSpeech,
                    sampleCount = out.size,
                    manualStop = stopRequested,
                    options = options,
                    minSamples = minSamples
                )
                if (reason != null) {
                    end = reason
                    break
                }
            }
        } finally {
            try { recorder.stop() } catch (_: Exception) { }
            try { recorder.release() } catch (_: Exception) { }
            android.util.Log.i(
                "Adam",
                "CAP close -> ${AudioOwner.liveRecorders.decrementAndGet()} live " +
                    "kind=${options.kind} end=$end samples=${out.size}"
            )
        }

        val samples = ShortArray(out.size) { out[it] }
        if (end != EndReason.DEVICE_ERROR && samples.size < minSamples) {
            end = if (end == EndReason.MANUAL_END) EndReason.TOO_SHORT else end
        }
        return Result(options.kind, options.source, samples, AudioMetrics.of(samples, options.speechThreshold), end)
    }
}
