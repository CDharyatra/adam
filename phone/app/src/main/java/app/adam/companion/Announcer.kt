package app.adam.companion

import android.content.Context
import android.speech.tts.TextToSpeech

/**
 * The few things that must be said when the laptop cannot say them. Uses the phone's own speech
 * synthesis, and only a voice that works without the network; nothing is recognised here.
 */
class Announcer(context: Context) {
    private var ready = false
    private val tts: TextToSpeech = TextToSpeech(context.applicationContext) { status ->
        ready = status == TextToSpeech.SUCCESS
    }

    fun say(text: String) {
        if (!ready) return
        val offline = tts.voices?.firstOrNull {
            it.locale.language == "en" && !it.isNetworkConnectionRequired &&
                TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED !in it.features
        } ?: return
        tts.voice = offline
        tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "adam")
    }

    fun close() = tts.shutdown()
}
