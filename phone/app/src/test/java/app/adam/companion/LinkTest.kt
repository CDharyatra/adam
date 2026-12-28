package app.adam.companion

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

class LinkTest {
    private val cert = "ab".repeat(32)
    private fun code(host: String, fingerprint: String = cert, adam: Int = 1) =
        """{"adam":$adam,"host":"$host","port":8443,"cert":"$fingerprint","code":"abc"}"""

    @Test fun acceptsTheLaptopsCode() {
        assertEquals(PairingCode("192.168.1.5", 8443, cert, "abc"),
                     PairingCode.parse(code("192.168.1.5")))
    }

    @Test fun refusesCodesThatPointAnywhereElse() {
        for (host in listOf("8.8.8.8", "100.64.0.1", "example.com", "192.168.1", "10.0.0.999")) {
            assertNull(host, PairingCode.parse(code(host)))
        }
        assertNull(PairingCode.parse(code("192.168.1.5", "short")))
        assertNull(PairingCode.parse(code("192.168.1.5", adam = 2)))
        assertNull(PairingCode.parse("https://example.com"))
    }

    @Test fun readsRepliesAndIgnoresWhatItDoesNotKnow() {
        assertEquals(Protocol.Incoming.Reply("1", "Done", true),
                     Protocol.parse("""{"v":1,"type":"reply","id":"1","text":"Done","awaiting":true}"""))
        assertNull(Protocol.parse("""{"type":"run_shell","command":"x"}"""))
        assertNull(Protocol.parse("not json"))
    }

    @Test fun promisesOnlyTheActionsItCanDo() {
        val hello = JSONObject(Protocol.hello("0.1", 37))
        assertEquals("[\"open_app\",\"open_link\",\"media\",\"call\",\"clock\",\"find_contact\",\"whatsapp\",\"play_search\"]", hello.getJSONArray("actions").toString())
        assertNotNull(hello.getJSONArray("protocol"))
    }

    @Test fun fingerprintIsSha256InHex() {
        assertEquals("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
                     fingerprint("abc".toByteArray()))
    }
}
