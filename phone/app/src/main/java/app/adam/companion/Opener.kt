package app.adam.companion

import android.content.Intent
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.lifecycle.Lifecycle

/**
 * Opens what the laptop asked for, and reports only what was seen to happen: this screen giving
 * way to another. Android blocks opening apps from the background, so that is reported too.
 */
class Opener(private val activity: ComponentActivity) {
    private val main = Handler(Looper.getMainLooper())
    private var left: (() -> Unit)? = null

    private fun onScreen() = activity.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)

    /** Android lets an app open another from the background only with "appear on top". */
    fun canOpen() = onScreen() || Settings.canDrawOverlays(activity)

    /** Call from onPause. */
    fun leftTheScreen() { left?.invoke() }

    fun open(name: String, website: String?, report: (Outcome) -> Unit) {
        if (!canOpen()) return report(Outcome("background"))
        when (val match = Apps.match(name, Apps.installed(activity))) {
            is Match.One -> {
                val start = activity.packageManager.getLaunchIntentForPackage(match.app.pkg)
                if (start == null) report(Outcome("failed", match.app.label))
                else launch(start, Outcome("opened", match.app.label), report)
            }
            is Match.Several ->
                report(Outcome("ambiguous", options = match.apps.map { it.label }))
            Match.Nothing ->
                if (website != null && website.startsWith("https://")) {
                    launch(Intent(Intent.ACTION_VIEW, Uri.parse(website)), Outcome("website"), report)
                } else report(Outcome("missing"))
        }
    }

    /** Open a web address, in the named app if it is installed. */
    fun link(name: String, url: String?, report: (Outcome) -> Unit) {
        if (!canOpen()) return report(Outcome("background"))
        if (url == null || !url.startsWith("https://")) return report(Outcome("failed"))
        val intent = Intent(Intent.ACTION_VIEW, Uri.parse(url))
        val match = Apps.match(name, Apps.installed(activity))
        if (match is Match.One) intent.setPackage(match.app.pkg)
        launch(intent, Outcome("opened", name), report)
    }

    private fun launch(intent: Intent, opened: Outcome, report: (Outcome) -> Unit) {
        val failed = Outcome("failed", opened.label)
        if (!onScreen()) {  // nothing of ours will leave the screen, so nothing can be seen
            return try {
                activity.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                report(Outcome("launched", opened.label))
            } catch (e: RuntimeException) {
                report(failed)
            }
        }
        val giveUp = Runnable { left = null; report(failed) }
        left = { left = null; main.removeCallbacks(giveUp); report(opened) }
        main.postDelayed(giveUp, 3000)
        try {
            activity.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (e: RuntimeException) {  // nothing to handle it, or not allowed
            main.removeCallbacks(giveUp)
            left = null
            report(failed)
        }
    }
}

data class Outcome(val status: String, val label: String? = null,
                   val options: List<String> = emptyList())
