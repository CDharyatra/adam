package app.adam.companion

import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.media.AudioAttributes
import android.media.AudioDeviceInfo
import android.media.AudioFocusRequest
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import android.media.audiofx.NoiseSuppressor
import android.os.Build
import android.os.Handler
import android.os.Looper
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.concurrent.LinkedBlockingDeque
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

enum class VoiceState { Off, Listening, Thinking, Speaking }

/** What a conversation needs from the connection. */
interface VoiceLink {
    fun send(json: String)
    fun send(audio: ByteArray)
}

private const val MIC_RATE = 16000
private const val SPEECH_RATE = 24000
private const val BLOCK = 1280        // 40 ms of microphone
private const val SLICE = 960         // 20 ms of speech: how finely playback can be cut

/**
 * The phone's half of a conversation: a microphone and a speaker for the laptop. No speech is
 * recognised or made here. Everything public is called on the main thread.
 */
class Voice(private val context: Context, private val link: VoiceLink) {
    var state by mutableStateOf(VoiceState.Off); private set
    var hearing by mutableStateOf(""); private set  // the words so far

    /** Music this conversation silenced by taking audio focus; it would come back afterwards. */
    var heldMusic = false

    private val audio = context.getSystemService(AudioManager::class.java)
    private val main = Handler(Looper.getMainLooper())
    @Volatile private var running = false
    private var recorder: AudioRecord? = null
    private var player: Speech? = null
    private var focus: AudioFocusRequest? = null

    /** False if the microphone could not be opened. Call with the permission granted. */
    @SuppressLint("MissingPermission")
    fun start(): Boolean {
        if (running) return true
        heldMusic = audio.isMusicActive
        focus = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
            .setAudioAttributes(attributes()).build().also { audio.requestAudioFocus(it) }
        audio.mode = AudioManager.MODE_IN_COMMUNICATION  // lets the phone cancel its own voice
        route()
        val least = AudioRecord.getMinBufferSize(
            MIC_RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val mic = AudioRecord(
            MediaRecorder.AudioSource.VOICE_COMMUNICATION, MIC_RATE, AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT, maxOf(least, BLOCK * 8))
        if (mic.state != AudioRecord.STATE_INITIALIZED) {
            mic.release()
            release()
            return false
        }
        if (AcousticEchoCanceler.isAvailable())
            AcousticEchoCanceler.create(mic.audioSessionId)?.enabled = true
        if (NoiseSuppressor.isAvailable()) NoiseSuppressor.create(mic.audioSessionId)?.enabled = true
        recorder = mic
        running = true
        state = VoiceState.Listening
        hearing = ""
        player = Speech(attributes()) { id, what -> link.send(Protocol.played(id, what)) }
        context.startForegroundService(Intent(context, VoiceService::class.java))
        link.send(Protocol.voiceStart())
        mic.startRecording()
        thread(name = "adam-mic") { capture(mic) }
        return true
    }

    private fun capture(mic: AudioRecord) {
        val block = ByteArray(BLOCK)
        while (running) {
            var filled = 0
            while (filled < BLOCK && running) {
                val read = mic.read(block, filled, BLOCK - filled)
                if (read <= 0) break
                filled += read
            }
            if (filled < BLOCK) break
            link.send(block.copyOf())
            if (audio.mode == AudioManager.MODE_RINGTONE || audio.mode == AudioManager.MODE_IN_CALL) {
                main.post { end() }  // a phone call has the microphone now
                break
            }
        }
        mic.release()
    }

    /** The user ended it, or nothing more can be heard. */
    fun end() {
        if (!running) return
        link.send(Protocol.voiceStop())
        finish()
    }

    /** The conversation is over; what is already being said is allowed to finish. */
    private fun finish() {
        if (!running) return
        running = false
        recorder = null  // the capture thread releases it
        player?.close()
        player = null
        release()
        state = VoiceState.Off
        hearing = ""
        context.stopService(Intent(context, VoiceService::class.java))
    }

    fun releaseMusic() {
        focus?.let { audio.abandonAudioFocusRequest(it) }
        focus = null
        heldMusic = false
    }

    private fun release() {
        releaseMusic()
        if (Build.VERSION.SDK_INT >= 31) audio.clearCommunicationDevice()
        audio.mode = AudioManager.MODE_NORMAL
    }

    fun receive(message: Protocol.Incoming) {
        if (!running) return
        when (message) {
            is Protocol.Incoming.Heard -> hearing = if (message.final) "" else message.text
            is Protocol.Incoming.State -> when (message.state) {
                "listening" -> state = VoiceState.Listening
                "thinking" -> state = VoiceState.Thinking
                "speaking" -> state = VoiceState.Speaking
                "ended" -> finish()
            }
            is Protocol.Incoming.Speak -> player?.expect(message.id)
            Protocol.Incoming.Pause -> player?.pause()
            Protocol.Incoming.Resume -> player?.resume()
            Protocol.Incoming.Flush -> player?.flush()
            else -> Unit
        }
    }

    fun audioIn(data: ByteArray) {
        if (data.size <= 4) return
        val id = ByteBuffer.wrap(data, 0, 4).order(ByteOrder.LITTLE_ENDIAN).int
        player?.add(id, data.copyOfRange(4, data.size))
    }

    /** Headset if there is one, else the loudspeaker (not the earpiece). */
    @Suppress("DEPRECATION")
    private fun route() {
        if (Build.VERSION.SDK_INT < 31) {  // Android 10 and 11: headset if plugged in, else loud
            audio.isSpeakerphoneOn = !audio.isWiredHeadsetOn
            return
        }
        val preferred = listOf(
            AudioDeviceInfo.TYPE_BLE_HEADSET, AudioDeviceInfo.TYPE_BLUETOOTH_SCO,
            AudioDeviceInfo.TYPE_WIRED_HEADSET, AudioDeviceInfo.TYPE_USB_HEADSET,
            AudioDeviceInfo.TYPE_BUILTIN_SPEAKER)
        val available = audio.availableCommunicationDevices
        val device = preferred.firstNotNullOfOrNull { kind -> available.firstOrNull { it.type == kind } }
        if (device != null) audio.setCommunicationDevice(device)
    }

    private fun attributes() = AudioAttributes.Builder()
        .setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION)
        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()
}

/** Plays numbered chunks in order, can be cut off at once, and says what has been heard. */
private class Speech(attributes: AudioAttributes, private val report: (Int, String) -> Unit) {
    private class Chunk(val id: Int, val pcm: ByteArray, val round: Int)

    private val queue = LinkedBlockingDeque<Chunk>()
    @Volatile private var paused = false
    @Volatile private var closed = false
    @Volatile private var round = 0  // goes up on every flush: older audio is dead
    private val track = AudioTrack.Builder()
        .setAudioAttributes(attributes)
        .setAudioFormat(AudioFormat.Builder().setSampleRate(SPEECH_RATE)
            .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
            .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
        .setBufferSizeInBytes(maxOf(SLICE * 4, AudioTrack.getMinBufferSize(
            SPEECH_RATE, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT)))
        .build()

    init {
        track.play()
        thread(name = "adam-speaker") { run() }
    }

    fun expect(id: Int) = Unit  // its sound follows

    fun add(id: Int, pcm: ByteArray) { queue.add(Chunk(id, pcm, round)) }

    fun pause() { paused = true; track.pause() }

    fun resume() { paused = false; track.play() }

    fun flush() {
        round++
        queue.clear()
        track.pause()
        track.flush()
        paused = false
        track.play()
    }

    fun close() { closed = true }

    private fun run() {
        while (true) {
            val chunk = queue.poll(100, TimeUnit.MILLISECONDS)
            if (chunk == null) {
                if (closed) break
                continue
            }
            var at = 0
            var told = false
            while (at < chunk.pcm.size && chunk.round == round) {
                if (paused) { Thread.sleep(10); continue }
                val written = track.write(chunk.pcm, at, minOf(SLICE, chunk.pcm.size - at))
                if (written < 0) break
                if (!told && written > 0) { report(chunk.id, "started"); told = true }
                at += written
                if (written == 0) Thread.sleep(5)
            }
            if (at >= chunk.pcm.size && chunk.round == round) report(chunk.id, "done")
        }
        Thread.sleep(200)  // let the last of it out
        track.release()
    }
}
