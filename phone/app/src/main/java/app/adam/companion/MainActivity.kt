package app.adam.companion

import android.content.pm.PackageManager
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
            else if (order.action == "open_link") opener.link(order.name, order.url, report)
            else opener.open(order.name, order.url, report)
        }
        setContent {
            MaterialTheme(if (isSystemInDarkTheme()) darkColorScheme() else lightColorScheme()) {
                Surface(Modifier.fillMaxSize()) { Screen() }
            }
        }
    }

    override fun onStart() {
        super.onStart()
        if (Paired(applicationContext).load() != null) withLocalNetwork { link.start() }
        else link.start()
    }

    override fun onPause() { opener.leftTheScreen(); super.onPause() }

    override fun onStop() { link.stopSoon(); super.onStop() }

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
