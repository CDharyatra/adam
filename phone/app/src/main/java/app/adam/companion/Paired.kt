package app.adam.companion

import android.content.Context

/** The one laptop this phone is paired with. Holds no secret: the key is in the Keystore. */
data class Laptop(val host: String, val port: Int, val cert: String, val device: String,
                  val name: String)

class Paired(context: Context) {
    private val prefs = context.getSharedPreferences("laptop", Context.MODE_PRIVATE)

    fun load(): Laptop? {
        val device = prefs.getString("device", null) ?: return null
        return Laptop(
            prefs.getString("host", "")!!, prefs.getInt("port", 0), prefs.getString("cert", "")!!,
            device, prefs.getString("name", "")!!)
    }

    fun save(laptop: Laptop) = prefs.edit()
        .putString("host", laptop.host).putInt("port", laptop.port)
        .putString("cert", laptop.cert).putString("device", laptop.device)
        .putString("name", laptop.name).apply()

    fun forget() = prefs.edit().clear().apply()
}
