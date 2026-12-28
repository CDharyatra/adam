package app.adam.companion

import android.os.Build
import android.os.Handler
import android.os.Looper
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import okio.ByteString.Companion.toByteString

sealed interface Status {
    data object NotPaired : Status
    data object Connecting : Status
    data class Connected(val laptop: String) : Status
    data class Unreachable(val why: String) : Status
}

data class Line(val mine: Boolean, val text: String)

/**
 * Keeps the connection to the paired laptop while the app is on screen.
 * All state changes happen on the main thread. What the screen shows is Compose state: a plain
 * variable would leave the message list showing what it showed before.
 */
class LinkClient(private val paired: Paired,
                 private val act: (Protocol.Incoming.Do, (Outcome) -> Unit) -> Unit) : VoiceLink {
    var status by mutableStateOf<Status>(Status.NotPaired); private set
    var lines by mutableStateOf(emptyList<Line>()); private set
    var awaitingAnswer by mutableStateOf(false); private set
    var thinking by mutableStateOf(false); private set

    /** The conversation in progress, if any. */
    var voice: Voice? = null
    /** Something the user must be told that the laptop cannot say. */
    var onLost: (String) -> Unit = {}

    private val main = Handler(Looper.getMainLooper())
    @Volatile private var socket: WebSocket? = null
    private var pairing: PairingCode? = null
    private var attempt = 0  // anything from an older connection is ignored
    private var next = 0
    private var active = false
    private var answering = false  // the last line is a reply still being spoken
    private val retry = Runnable { connect() }
    private val leave = Runnable { disconnect() }

    fun start() {
        main.removeCallbacks(leave)
        if (active && status is Status.Connected) return  // we only stepped away for a moment
        active = true
        connect()
    }

    /** Stay connected briefly, so that the reply to "open YouTube" still arrives. */
    fun stopSoon() { main.postDelayed(leave, 15_000) }

    private fun disconnect() {
        active = false
        attempt++
        main.removeCallbacks(retry)
        socket?.close(1000, null)
        socket = null
        update(if (paired.load() == null) Status.NotPaired else Status.Connecting)
    }

    fun pair(code: PairingCode) { pairing = code; connect() }

    fun forget() {
        // tell the laptop first, so it deletes this phone and its copy of the contacts
        if (status is Status.Connected) {
            socket?.send(Protocol.unpair())
            socket?.close(1000, null)  // unlike cancel, this sends what is waiting
            socket = null
        }
        paired.forget(); pairing = null; lines = emptyList(); connect()
    }

    /** The names and numbers to copy, or an empty list once access is refused. */
    var contacts: () -> List<Contacts.Person> = { emptyList() }

    fun shareContacts() {
        val ws = socket ?: return
        if (status !is Status.Connected) return
        thread { ws.send(Protocol.contacts(contacts())) }
    }

    fun say(text: String) {
        if (status !is Status.Connected || text.isBlank()) return
        lines = lines + Line(true, text.trim())
        awaitingAnswer = false
        thinking = true
        socket?.send(Protocol.say((next++).toString(), text.trim()))
    }

    fun stop() {
        voice?.end()
        socket?.send(Protocol.stop()); thinking = false; awaitingAnswer = false
    }

    override fun send(json: String) { socket?.send(json) }

    override fun send(audio: ByteArray) { socket?.send(audio.toByteString()) }

    private fun update(new: Status) {
        status = new
        if (new !is Status.Connected) thinking = false
    }

    private fun connect(found: Pair<String, Int>? = null) {
        main.removeCallbacks(retry)
        val mine = ++attempt
        socket?.cancel()
        socket = null
        val wanted = pairing
        val saved = paired.load()
        if (!active || (wanted == null && saved == null)) return update(Status.NotPaired)
        val host = wanted?.host ?: found?.first ?: saved!!.host
        val port = wanted?.port ?: found?.second ?: saved!!.port
        val cert = wanted?.cert ?: saved!!.cert
        update(Status.Connecting)
        val client = OkHttpClient.Builder()
            .pinnedTo(cert)
            .connectTimeout(4, TimeUnit.SECONDS)
            .pingInterval(2, TimeUnit.SECONDS)  // notice a sleeping laptop within seconds
            .build()
        socket = client.newWebSocket(
            Request.Builder().url("https://$host:$port/").build(),
            object : WebSocketListener() {
                private fun here(work: () -> Unit) { main.post { if (mine == attempt) work() } }

                override fun onMessage(webSocket: WebSocket, text: String) =
                    here { receive(webSocket, text, host, port, cert) }

                override fun onMessage(webSocket: WebSocket, bytes: ByteString) =
                    here { voice?.audioIn(bytes.toByteArray()) }

                override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) =
                    here { lost(t.message ?: t.javaClass.simpleName, cert) }

                override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                    webSocket.close(1000, null)
                    here { if (status !is Status.Unreachable) lost("the laptop closed it", cert) }
                }
            })
    }

    private fun receive(ws: WebSocket, text: String, host: String, port: Int, cert: String) {
        when (val message = Protocol.parse(text)) {
            is Protocol.Incoming.Challenge -> {
                ws.send(Protocol.hello(BuildInfo.VERSION, Build.VERSION.SDK_INT))
                val signature = DeviceKey.sign(message.nonce)
                val wanted = pairing
                ws.send(
                    if (wanted != null) Protocol.pair(
                        wanted.code, "${Build.MANUFACTURER} ${Build.MODEL}",
                        DeviceKey.publicKey(), signature)
                    else Protocol.auth(paired.load()!!.device, signature))
            }
            is Protocol.Incoming.Welcome -> {
                pairing = null
                paired.save(Laptop(host, port, cert, message.device, message.laptop))
                update(Status.Connected(message.laptop))
                shareContacts()
            }
            is Protocol.Incoming.Reply -> {
                thinking = false
                awaitingAnswer = message.awaiting
                lines = lines + Line(false, message.text)
            }
            is Protocol.Incoming.Error -> {
                thinking = false
                if (message.code == "unpaired" || message.code == "bad_code") {
                    pairing = null
                    paired.forget()
                }
                if (message.code == "failed") {
                    lines = lines + Line(false, message.message)
                } else {
                    attempt++  // retrying would not help
                    socket?.close(1000, null)
                    update(Status.Unreachable(message.message))
                }
            }
            is Protocol.Incoming.Heard -> {
                voice?.receive(message)
                if (message.final) { lines = lines + Line(true, message.text); answering = false }
            }
            is Protocol.Incoming.Speak -> {  // show it as it is said
                voice?.receive(message)
                val last = lines.lastOrNull()
                lines = if (answering && last != null && !last.mine)
                    lines.dropLast(1) + Line(false, last.text + " " + message.text)
                else lines + Line(false, message.text)
                answering = true
            }
            is Protocol.Incoming.State -> {
                voice?.receive(message)
                if (message.state == "listening") answering = false
                if (message.reason == "lost" || message.reason == "error" ||
                    message.reason == "no_speech") onLost(
                    if (message.reason == "no_speech") "My laptop can't do voice yet."
                    else "Sorry, the conversation broke off.")
            }
            Protocol.Incoming.Pause, Protocol.Incoming.Resume, Protocol.Incoming.Flush ->
                voice?.receive(message)
            is Protocol.Incoming.Do -> {
                val answer = { outcome: Outcome ->
                    ws.send(Protocol.result(message.id, outcome)); Unit
                }
                if (message.action in setOf("open_app", "open_link", "media", "find_contact", "call", "clock",
                        "whatsapp", "play_search")) act(message, answer)
                else answer(Outcome("failed"))  // never anything outside the list
            }
            null -> Unit
        }
    }

    private fun lost(why: String, cert: String) {
        attempt++
        if (voice?.state.let { it != null && it != VoiceState.Off }) {
            voice?.end()
            onLost("I can't reach your laptop.")
        }
        val reason = if ("not the laptop" in why) "That is not the laptop you paired with." else
            "Can't reach your laptop. Is it awake, running Adam, and on the same Wi-Fi?"
        update(Status.Unreachable(reason))
        if (!active) return
        val mine = attempt
        thread {  // its address may have changed
            val found = Discovery.find(cert)
            main.post {
                if (mine != attempt || !active) return@post
                if (found != null && pairing == null) connect(found)
                else main.postDelayed(retry, 3000)
            }
        }
    }
}
