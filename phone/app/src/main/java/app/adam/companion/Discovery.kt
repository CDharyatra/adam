package app.adam.companion

import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import org.json.JSONObject

/** Find the paired laptop again after its address changed. */
object Discovery {
    private const val PORT = 8444

    /** The laptop's address and port, only if it names the certificate we pinned. */
    fun find(cert: String, timeoutMs: Int = 1500): Pair<String, Int>? = runCatching {
        DatagramSocket().use { socket ->
            socket.broadcast = true
            socket.soTimeout = timeoutMs
            val ask = "ADAM?1".toByteArray()
            socket.send(DatagramPacket(
                ask, ask.size, InetAddress.getByName("255.255.255.255"), PORT))
            val answer = DatagramPacket(ByteArray(256), 256)
            socket.receive(answer)
            val json = JSONObject(String(answer.data, 0, answer.length))
            val host = answer.address.hostAddress ?: return null
            if (json.getString("cert") == cert) host to json.getInt("port") else null
        }
    }.getOrNull()
}
