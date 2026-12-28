package app.adam.companion

import org.json.JSONArray
import org.json.JSONObject

/** The messages shared with the laptop. See docs/app-plan.md. */
object Protocol {
    const val LOWEST = 1
    const val HIGHEST = 1

    private fun message(type: String) = JSONObject().put("v", HIGHEST).put("type", type)

    fun hello(appVersion: String, androidSdk: Int): String = message("hello")
        .put("app", appVersion)
        .put("protocol", JSONArray().put(LOWEST).put(HIGHEST))
        .put("android", androidSdk)
        .put("actions", JSONArray().put("open_app").put("open_link").put("media").put("call").put("clock").put("find_contact").put("whatsapp").put("play_search"))  // only what is listed may be asked for
        .toString()

    fun pair(code: String, name: String, publicKey: String, signature: String): String =
        message("pair").put("code", code).put("name", name).put("public_key", publicKey)
            .put("signature", signature).toString()

    fun auth(device: String, signature: String): String =
        message("auth").put("device", device).put("signature", signature).toString()

    fun say(id: String, text: String): String =
        message("say").put("id", id).put("text", text).toString()

    fun result(id: String, outcome: Outcome): String = message("result").put("id", id)
        .put("status", outcome.status).put("label", outcome.label)
        .put("options", JSONArray(outcome.options)).toString()

    /** The whole list each time, so that edits and deletions follow. */
    fun contacts(people: List<Contacts.Person>): String = message("contacts")
        .put("people", JSONArray(people.map {
            JSONObject().put("name", it.name).put("number", it.number)
        })).toString()

    fun unpair(): String = message("unpair").toString()

    fun stop(): String = message("stop").toString()

    fun voiceStart(): String = message("voice_start").toString()

    fun voiceStop(): String = message("voice_stop").toString()

    fun played(id: Int, what: String): String =
        message("played").put("id", id).put("what", what).toString()

    sealed interface Incoming {
        data class Challenge(val nonce: String) : Incoming
        data class Welcome(val device: String, val laptop: String) : Incoming
        data class Reply(val id: String, val text: String, val awaiting: Boolean) : Incoming
        data class Error(val code: String, val message: String) : Incoming
        data class Do(val id: String, val action: String, val name: String = "",
                      val url: String? = null, val command: String = "",
                      val seconds: Int = 0, val hour: Int = 0, val minute: Int = 0,
                      val text: String = "") : Incoming
        data class State(val state: String, val reason: String = "") : Incoming
        data class Heard(val text: String, val final: Boolean) : Incoming
        data class Speak(val id: Int, val text: String) : Incoming
        data object Pause : Incoming
        data object Resume : Incoming
        data object Flush : Incoming
    }

    /** null for anything this version does not know; it is ignored, never guessed at. */
    fun parse(text: String): Incoming? = runCatching {
        val json = JSONObject(text)
        when (json.getString("type")) {
            "challenge" -> Incoming.Challenge(json.getString("nonce"))
            "welcome" -> Incoming.Welcome(json.getString("device"), json.optString("laptop"))
            "reply" -> Incoming.Reply(
                json.optString("id"), json.getString("text"), json.optBoolean("awaiting"))
            "do" -> Incoming.Do(
                json.getString("id"), json.getString("action"), json.optString("name"),
                if (json.isNull("url")) null else json.getString("url"),
                json.optString("command"), json.optInt("seconds"),
                json.optInt("hour"), json.optInt("minute"), json.optString("text"))
            "voice" -> Incoming.State(json.getString("state"), json.optString("reason"))
            "heard" -> Incoming.Heard(json.getString("text"), json.optBoolean("final"))
            "speak" -> Incoming.Speak(json.getInt("id"), json.getString("text"))
            "pause" -> Incoming.Pause
            "resume" -> Incoming.Resume
            "flush" -> Incoming.Flush
            "error" -> Incoming.Error(json.getString("code"), json.getString("message"))
            else -> null
        }
    }.getOrNull()
}
