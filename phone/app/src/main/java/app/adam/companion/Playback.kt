package app.adam.companion

import android.app.SearchManager
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.media.AudioManager
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.provider.MediaStore
import android.view.KeyEvent

/**
 * The phone's media keys and media volume. No permission is needed; in exchange the app can
 * only tell whether something is making sound, not what it is or how far along.
 */
class Playback(context: Context) {
    private val audio = context.getSystemService(AudioManager::class.java)
    private val main = Handler(Looper.getMainLooper())

    /** A conversation holds the music paused while it listens. */
    var held: () -> Boolean = { false }
    var release: () -> Unit = {}

    fun run(command: String, report: (Outcome) -> Unit) {
        when (command) {
            "pause" -> if (held()) {  // make it stay paused after the conversation
                    press(KeyEvent.KEYCODE_MEDIA_PAUSE)
                    report(Outcome("done"))
                }
                else if (!audio.isMusicActive) report(Outcome("nothing"))
                else key(KeyEvent.KEYCODE_MEDIA_PAUSE, false, report)
            "play" -> if (held()) {
                    release()
                    key(KeyEvent.KEYCODE_MEDIA_PLAY, true, report)
                }
                else if (audio.isMusicActive) report(Outcome("already"))
                else key(KeyEvent.KEYCODE_MEDIA_PLAY, true, report)
            "next", "previous" -> if (!audio.isMusicActive) report(Outcome("nothing")) else {
                press(if (command == "next") KeyEvent.KEYCODE_MEDIA_NEXT
                      else KeyEvent.KEYCODE_MEDIA_PREVIOUS)
                report(Outcome("sent"))
            }
            "playing" -> report(Outcome(if (audio.isMusicActive) "playing_unknown" else "nothing"))
            "volume_up", "volume_down" -> report(volume(command))
            "mute", "unmute" -> report(mute(command == "mute"))
            else -> report(Outcome(if (audio.isMusicActive || command != "seek") "unsupported"
                                   else "nothing"))
        }
    }

    /** Android's standard "play this" request, sent to Spotify. No permission or API. */
    fun search(context: Context, query: String, report: (Outcome) -> Unit) {
        release()
        val intent = Intent(MediaStore.INTENT_ACTION_MEDIA_PLAY_FROM_SEARCH)
            .setPackage("com.spotify.music")
            .putExtra(MediaStore.EXTRA_MEDIA_FOCUS, "vnd.android.cursor.item/*")
            .putExtra(SearchManager.QUERY, query)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        try {
            context.startActivity(intent)
        } catch (e: ActivityNotFoundException) {
            return report(Outcome("missing"))
        } catch (e: RuntimeException) {
            return report(Outcome("failed"))
        }
        val deadline = SystemClock.elapsedRealtime() + 5000
        fun look() {
            when {
                audio.isMusicActive -> report(Outcome("done"))
                SystemClock.elapsedRealtime() > deadline -> report(Outcome("sent"))
                else -> main.postDelayed({ look() }, 250)
            }
        }
        main.postDelayed({ look() }, 1000)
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

    private fun mute(wanted: Boolean): Outcome {
        val stream = AudioManager.STREAM_MUSIC
        if (audio.isStreamMute(stream) == wanted) return Outcome("already")
        audio.adjustStreamVolume(
            stream, if (wanted) AudioManager.ADJUST_MUTE else AudioManager.ADJUST_UNMUTE,
            AudioManager.FLAG_SHOW_UI)
        return Outcome(if (audio.isStreamMute(stream) == wanted) "done" else "sent")
    }

    private fun volume(command: String): Outcome {
        val stream = AudioManager.STREAM_MUSIC
        val before = audio.getStreamVolume(stream) to audio.isStreamMute(stream)
        val direction = if (command == "volume_up") AudioManager.ADJUST_RAISE
            else AudioManager.ADJUST_LOWER
        repeat(2) {
            audio.adjustStreamVolume(stream, direction, AudioManager.FLAG_SHOW_UI)
        }
        val after = audio.getStreamVolume(stream) to audio.isStreamMute(stream)
        return Outcome(if (after != before) "done" else "sent")
    }
}
