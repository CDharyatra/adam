package app.adam.companion

import android.content.Context
import android.media.AudioManager
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.KeyEvent

/**
 * The phone's media keys and media volume. No permission is needed; in exchange the app can
 * only tell whether something is making sound, not what it is or how far along.
 */
class Playback(context: Context) {
    private val audio = context.getSystemService(AudioManager::class.java)
    private val main = Handler(Looper.getMainLooper())

    fun run(command: String, report: (Outcome) -> Unit) {
        when (command) {
            "pause" -> if (!audio.isMusicActive) report(Outcome("nothing"))
                else key(KeyEvent.KEYCODE_MEDIA_PAUSE, false, report)
            "play" -> if (audio.isMusicActive) report(Outcome("already"))
                else key(KeyEvent.KEYCODE_MEDIA_PLAY, true, report)
            "next", "previous" -> if (!audio.isMusicActive) report(Outcome("nothing")) else {
                press(if (command == "next") KeyEvent.KEYCODE_MEDIA_NEXT
                      else KeyEvent.KEYCODE_MEDIA_PREVIOUS)
                report(Outcome("sent"))
            }
            "playing" -> report(Outcome(if (audio.isMusicActive) "playing_unknown" else "unsupported"))
            "volume_up", "volume_down", "mute" -> report(volume(command))
            else -> report(Outcome(if (audio.isMusicActive || command != "seek") "unsupported"
                                   else "nothing"))
        }
    }

    private fun press(code: Int) {
        audio.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, code))
        audio.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_UP, code))
    }

    /** Press, then watch for the sound to start or stop before saying it worked. */
    private fun key(code: Int, soundExpected: Boolean, report: (Outcome) -> Unit) {
        press(code)
        val deadline = SystemClock.elapsedRealtime() + 3000
        fun look() {
            when {
                audio.isMusicActive == soundExpected -> report(Outcome("done"))
                SystemClock.elapsedRealtime() > deadline -> report(Outcome("sent"))
                else -> main.postDelayed({ look() }, 150)
            }
        }
        look()
    }

    private fun volume(command: String): Outcome {
        val stream = AudioManager.STREAM_MUSIC
        val before = audio.getStreamVolume(stream) to audio.isStreamMute(stream)
        val direction = when (command) {
            "volume_up" -> AudioManager.ADJUST_RAISE
            "volume_down" -> AudioManager.ADJUST_LOWER
            else -> AudioManager.ADJUST_TOGGLE_MUTE
        }
        repeat(if (command == "mute") 1 else 2) {
            audio.adjustStreamVolume(stream, direction, AudioManager.FLAG_SHOW_UI)
        }
        val after = audio.getStreamVolume(stream) to audio.isStreamMute(stream)
        return Outcome(if (after != before) "done" else "sent")
    }
}
