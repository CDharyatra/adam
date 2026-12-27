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
        .put("actions", JSONArray())  // none yet: the laptop must not promise any
        .toString()

    fun pair(code: String, name: String, publicKey: String, signature: String): String =
        message("pair").put("code", code).put("name", name).put("public_key", publicKey)
            .put("signature", signature).toString()

    fun auth(device: String, signature: String): String =
        message("auth").put("device", device).put("signature", signature).toString()

    fun say(id: String, text: String): String =
        message("say").put("id", id).put("text", text).toString()

    fun stop(): String = message("stop").toString()

    sealed interface Incoming {
        data class Challenge(val nonce: String) : Incoming
        data class Welcome(val device: String, val laptop: String) : Incoming
        data class Reply(val id: String, val text: String, val awaiting: Boolean) : Incoming
        data class Error(val code: String, val message: String) : Incoming
    }

    /** null for anything this version does not know; it is ignored, never guessed at. */
    fun parse(text: String): Incoming? = runCatching {
        val json = JSONObject(text)
        when (json.getString("type")) {
            "challenge" -> Incoming.Challenge(json.getString("nonce"))
            "welcome" -> Incoming.Welcome(json.getString("device"), json.optString("laptop"))
            "reply" -> Incoming.Reply(
                json.optString("id"), json.getString("text"), json.optBoolean("awaiting"))
            "error" -> Incoming.Error(json.getString("code"), json.getString("message"))
            else -> null
        }
    }.getOrNull()
}
