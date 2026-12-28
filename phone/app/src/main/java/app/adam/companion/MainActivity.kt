package app.adam.companion

import android.Manifest
import android.database.ContentObserver
import android.os.Handler
import android.os.Looper
import android.provider.ContactsContract
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.provider.Settings
import android.view.WindowManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions

class MainActivity : ComponentActivity() {
    private var notice by mutableStateOf("")
    private lateinit var link: LinkClient
    private lateinit var opener: Opener
    private lateinit var playback: Playback
    private lateinit var voice: Voice
    private lateinit var announcer: Announcer
    private var onScreen = false
    private var needOverlay by mutableStateOf(false)
    private var afterNetwork: (() -> Unit)? = null

    private val scanner = registerForActivityResult(ScanContract()) { result ->
        val contents = result.contents ?: return@registerForActivityResult
        val code = PairingCode.parse(contents)
        notice = if (code == null) "That is not a pairing code from your laptop." else ""
        if (code != null) link.pair(code)
    }

    private val askNetwork =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
            notice = if (granted) "" else
                "Without the local network permission the app can't reach your laptop."
            if (granted) afterNetwork?.invoke()
            afterNetwork = null
        }

    private val askMicrophone =
        registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { granted ->
            if (granted[Manifest.permission.RECORD_AUDIO] == true) talk()
            else tell("I need microphone permission.")
        }

    private val askContacts =
        registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
            watchContacts()
            link.shareContacts()
        }

    private val changed = object : ContentObserver(Handler(Looper.getMainLooper())) {
        override fun onChange(self: Boolean) {  // edits come in bursts
            handler.removeCallbacks(share)
            handler.postDelayed(share, 2000)
        }
    }
    private val handler = Handler(Looper.getMainLooper())
    private val share = Runnable { link.shareContacts() }
    private var watching = false

    private fun mayReadContacts() = checkSelfPermission(Manifest.permission.READ_CONTACTS) ==
        PackageManager.PERMISSION_GRANTED

    private fun watchContacts() {
        if (watching || !mayReadContacts()) return
        contentResolver.registerContentObserver(
            ContactsContract.Contacts.CONTENT_URI, true, changed)
        watching = true
    }

    /** Look someone up, or call them. Permission is asked for the first time it is needed. */
    private fun contacts(order: Protocol.Incoming.Do, report: (Outcome) -> Unit) {
        val needed = if (order.action == "call") arrayOf(
            Manifest.permission.READ_CONTACTS, Manifest.permission.CALL_PHONE)
        else arrayOf(Manifest.permission.READ_CONTACTS)
        if (needed.any { checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED }) {
            if (onScreen) askContacts.launch(needed)
            return report(Outcome("denied"))
        }
        if (order.action == "find_contact") return report(Contacts.find(this, order.name))
        if (!opener.canOpen()) { needOverlay = true; return report(Outcome("background")) }
        if (order.action == "call") return report(Contacts.call(this, order.name))
        val address = Contacts.chat(this, order.name, order.text)
            ?: return report(Outcome("no_number"))
        opener.link("whatsapp", address, report)
    }

    private fun tell(words: String) { notice = words; announcer.say(words) }

    private fun talk() {
        if (voice.state != VoiceState.Off) return voice.end()
        if (link.status !is Status.Connected) return tell("I can't reach your laptop.")
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED)
            return askMicrophone.launch(arrayOf(
                Manifest.permission.RECORD_AUDIO, Manifest.permission.POST_NOTIFICATIONS))
        notice = ""
        // ask before it is needed, not after something has failed
        if (!Settings.canDrawOverlays(this)) needOverlay = true
        if (!voice.start()) tell("I couldn't open the microphone.")
    }

    /** Android 17 asks before an app may talk to anything on the Wi-Fi. */
    private fun withLocalNetwork(work: () -> Unit) {
        val permission = "android.permission.ACCESS_LOCAL_NETWORK"
        if (Build.VERSION.SDK_INT < 37 ||
            checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED) return work()
        afterNetwork = work
        askNetwork.launch(permission)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        opener = Opener(this)
        playback = Playback(applicationContext)
        link = LinkClient(Paired(applicationContext)) { order, report ->
            if (order.action == "media") playback.run(order.command, report)
            else if (order.action in setOf("find_contact", "call", "whatsapp")) contacts(order, report)
            else if (order.action == "play_search") {
                if (!opener.canOpen()) { needOverlay = true; report(Outcome("background")) }
                else playback.search(this, order.text, report)
            } else if (order.action == "clock") {
                if (!opener.canOpen()) { needOverlay = true; report(Outcome("background")) }
                else report(Clock.run(this, order))
            } else {
                if (!opener.canOpen()) needOverlay = true
                if (order.action == "open_link") opener.link(order.name, order.url, report)
                else opener.open(order.name, order.url, report)
            }
        }
        announcer = Announcer(this)
        link.contacts = { if (mayReadContacts()) Contacts.export(applicationContext) else emptyList() }
        watchContacts()
        voice = Voice(applicationContext, link)
        link.voice = voice
        link.onLost = { tell(it) }
        playback.held = { voice.heldMusic }
        playback.release = { voice.releaseMusic() }
        setContent {
            MaterialTheme(if (isSystemInDarkTheme()) darkColorScheme() else lightColorScheme()) {
                Surface(Modifier.fillMaxSize()) { Screen() }
            }
        }
    }

    override fun onStart() {
        super.onStart()
        onScreen = true
        if (Paired(applicationContext).load() != null) withLocalNetwork { link.start() }
        else link.start()
    }

    override fun onPause() { opener.leftTheScreen(); super.onPause() }

    override fun onStop() {
        onScreen = false
        if (voice.state == VoiceState.Off) link.stopSoon()  // a conversation carries on
        super.onStop()
    }

    override fun onDestroy() {
        contentResolver.unregisterContentObserver(changed)
        voice.end()
        announcer.close()
        super.onDestroy()
    }

    private fun scan() = withLocalNetwork {
        scanner.launch(ScanOptions()
            .setDesiredBarcodeFormats(ScanOptions.QR_CODE)
            .setPrompt("Scan the code shown on your laptop")
            .setBeepEnabled(false)
            .setOrientationLocked(false))
    }

    @Composable
    private fun Screen() {
        val status = link.status
        val connected = status is Status.Connected
        var text by remember { mutableStateOf("") }
        val list = rememberLazyListState()
        LaunchedEffect(link.lines.size) {
            if (link.lines.isNotEmpty()) list.animateScrollToItem(link.lines.size - 1)
        }
        fun send(words: String) { link.say(words); text = "" }

        val speaking = voice.state
        LaunchedEffect(speaking) {
            if (speaking == VoiceState.Off) {
                window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                if (!onScreen) link.stopSoon()
            } else window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        }

        Column(
            Modifier.fillMaxSize().safeDrawingPadding().imePadding().padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Text(stringResource(R.string.app_name), style = MaterialTheme.typography.headlineMedium)
            Text(when (status) {
                Status.NotPaired -> "Not paired with a laptop yet."
                Status.Connecting -> "Connecting…"
                is Status.Connected -> "Connected to ${status.laptop}"
                is Status.Unreachable -> status.why
            })
            if (notice.isNotEmpty()) Text(notice, color = MaterialTheme.colorScheme.error)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (!connected) Button(onClick = { scan() }) { Text("Scan pairing code") }
                if (status != Status.NotPaired) TextButton(onClick = { link.forget() }) {
                    Text("Forget this laptop")
                }
            }
            LazyColumn(Modifier.weight(1f).fillMaxWidth(), state = list,
                       verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(link.lines) { line ->
                    Text((if (line.mine) "You: " else "") + line.text,
                         style = MaterialTheme.typography.bodyLarge)
                }
            }
            if (link.thinking) Text("Working…")
            if (voice.hearing.isNotEmpty()) Text("You: " + voice.hearing)
            if (needOverlay && !Settings.canDrawOverlays(this@MainActivity)) {
                Text("To open apps while you're in another app, Android needs you to allow " +
                     "Adam to appear on top.")
                Button(onClick = {
                    startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                                         Uri.parse("package:$packageName")))
                }) { Text("Allow") }
            }
            Button(onClick = { talk() }, enabled = connected || speaking != VoiceState.Off,
                   modifier = Modifier.fillMaxWidth()) {
                Text(when {
                    !connected -> "Disconnected"
                    speaking == VoiceState.Off -> "🎤  Tap to talk"
                    speaking == VoiceState.Listening -> "Listening… (tap to stop)"
                    speaking == VoiceState.Thinking -> "Thinking… (tap to stop)"
                    else -> "Speaking… (tap to stop)"
                })
            }
            if (link.awaitingAnswer) Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { send("yes") }) { Text("Yes") }
                OutlinedButton(onClick = { send("no") }) { Text("No") }
            }
            Row(verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(text, { text = it }, Modifier.weight(1f),
                                  enabled = connected, label = { Text("Type a command") })
                Button(onClick = { send(text) }, enabled = connected && text.isNotBlank()) {
                    Text("Send")
                }
            }
            OutlinedButton(onClick = { link.stop() }, enabled = connected,
                           modifier = Modifier.fillMaxWidth()) { Text("Stop") }
        }
    }
}
