package app.adam.companion

import org.json.JSONObject

/** What the laptop's QR code says. */
data class PairingCode(val host: String, val port: Int, val cert: String, val code: String) {
    companion object {
        private val SHA256 = Regex("[0-9a-f]{64}")

        /** null unless it is one of ours and points at a local network address. */
        fun parse(text: String): PairingCode? = runCatching {
            val json = JSONObject(text)
            require(json.getInt("adam") == 1)
            val found = PairingCode(
                json.getString("host"), json.getInt("port"),
                json.getString("cert").lowercase(), json.getString("code"))
            require(isLocal(found.host) && found.port in 1..65535)
            require(SHA256.matches(found.cert) && found.code.isNotEmpty())
            found
        }.getOrNull()

        fun isLocal(host: String): Boolean {
            val parts = host.split(".").map { it.toIntOrNull() ?: return false }
            if (parts.size != 4 || parts.any { it !in 0..255 }) return false
            val (a, b) = parts
            return a == 10 || (a == 172 && b in 16..31) || (a == 192 && b == 168) ||
                (a == 169 && b == 254)
        }
    }
}
