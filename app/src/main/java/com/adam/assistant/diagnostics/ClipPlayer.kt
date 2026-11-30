package com.adam.assistant.diagnostics

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import java.io.File

/**
 * Plays a saved diagnostics clip through [AudioTrack] at the clip's **own**
 * sample rate — raw PCM only. It is offline, uses no TTS engine and no network,
 * and exists so Task 8 item 2's "plays at correct speed" can be checked: the
 * measured wall time is compared against the audio's own duration.
 *
 * It is deliberately separate from [ReplayRunner]: replay *recognises* the file
 * (never emits sound), [ClipPlayer] *emits* it (never recognises).
 */
class ClipPlayer {

    @Volatile private var track: AudioTrack? = null
    @Volatile private var stopped = false

    /** True while a clip is being emitted. */
    val isPlaying: Boolean get() = track != null

    /**
     * Plays [file] to completion, or until [stop].
     *
     * @return a log-safe summary (rates/lengths/durations only — never audio or
     *         transcript): sample rate, channels, frame count, the audio's own
     *         duration and the measured wall-clock duration.
     */
    fun play(file: File): String {
        val audio = WavIo.readWav(file)
        val frames = audio.frameCount
        if (frames <= 0 || audio.sampleRate <= 0) return "PLAY empty"

        val channelMask =
            if (audio.channels >= 2) AudioFormat.CHANNEL_OUT_STEREO
            else AudioFormat.CHANNEL_OUT_MONO
        val minBytes = AudioTrack.getMinBufferSize(
            audio.sampleRate, channelMask, AudioFormat.ENCODING_PCM_16BIT
        ).coerceAtLeast(4096)

        val at = AudioTrack.Builder()
            .setAudioAttributes(
                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                    .build()
            )
            .setAudioFormat(
                AudioFormat.Builder()
                    .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                    .setSampleRate(audio.sampleRate)
                    .setChannelMask(channelMask)
                    .build()
            )
            .setBufferSizeInBytes(minBytes * 2)
            .setTransferMode(AudioTrack.MODE_STREAM)
            .build()

        stopped = false
        track = at
        val expectedMs = audio.durationMs
        val startNs = System.nanoTime()
        var written = 0
        try {
            at.play()
            var offset = 0
            while (offset < audio.samples.size && !stopped) {
                val n = at.write(audio.samples, offset, audio.samples.size - offset)
                if (n <= 0) break
                offset += n
            }
            written = offset
            // Drain: wait until the output has consumed every frame.
            while (!stopped && at.playbackHeadPosition < frames) {
                Thread.sleep(10)
            }
        } finally {
            try { at.pause() } catch (_: Throwable) { }
            try { at.flush() } catch (_: Throwable) { }
            try { at.release() } catch (_: Throwable) { }
            track = null
        }
        val wallMs = (System.nanoTime() - startNs) / 1_000_000
        return "PLAY rate=${audio.sampleRate} ch=${audio.channels} frames=$frames " +
            "expectedMs=$expectedMs wallMs=$wallMs written=$written"
    }

    /** Stops any in-flight playback immediately. */
    fun stop() {
        stopped = true
        try { track?.pause() } catch (_: Throwable) { }
        try { track?.flush() } catch (_: Throwable) { }
    }
}
