package com.adam.assistant.executor

import android.Manifest
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioManager
import android.net.Uri
import android.provider.AlarmClock
import android.provider.CalendarContract
import android.provider.MediaStore
import android.provider.Settings
import com.adam.assistant.accessibility.AdamAccessibilityService
import com.adam.assistant.core.AssistantCommand
import com.adam.assistant.core.AssistantCommand.Action
import com.adam.assistant.core.ConsentCheck
import com.adam.assistant.core.ConsentRules
import com.adam.assistant.core.KnownApps
import com.adam.assistant.core.NumberWords
import com.adam.assistant.core.ValidatedPlan
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone

class CommandExecutor(
    private val context: Context,
    private val nowMs: () -> Long = { System.nanoTime() / 1_000_000L }
) {

    companion object {
        /** Hard ceiling for a typed timer (24h) so absurd input is refused. */
        const val MAX_TIMER_SECONDS = 86_400L
    }

    suspend fun execute(plan: ValidatedPlan): String = withContext(Dispatchers.Main) {
        when (val consent = ConsentRules.verify(plan, nowMs())) {
            is ConsentCheck.Denied -> "Blocked: ${consent.reason}."
            ConsentCheck.Allowed -> dispatch(plan)
        }
    }

    private suspend fun dispatch(plan: ValidatedPlan): String {
        val cmd = plan.command
        return when (cmd.action) {
            Action.OPEN_APP            -> openApp(cmd.target)
            Action.PLAY_MUSIC          -> playMusic(cmd)
            Action.SEND_MESSAGE        -> sendMessage(cmd)
            Action.MAKE_CALL           -> makeCall(
                plan.recipient?.displayName ?: cmd.target,
                plan.recipient?.number ?: cmd.params["phone"]
            )
            Action.OPEN_URL            -> openUrl(cmd.target)
            Action.SEARCH_WEB          -> searchWeb(cmd.target)
            Action.SET_ALARM           -> setAlarm(cmd)
            Action.SET_TIMER           -> setTimer(cmd)
            Action.ADD_CALENDAR_EVENT  -> addCalendarEvent(cmd)
            Action.SEND_EMAIL          -> sendEmail(cmd)
            Action.TAKE_PHOTO          -> takePhoto()
            Action.NAVIGATE            -> navigate(cmd.target)
            Action.OPEN_SETTINGS       -> openSettings(cmd.target)
            Action.ADJUST_VOLUME       -> adjustVolume(cmd.params["direction"] ?: cmd.target)
            Action.READ_SCREEN         -> readScreen()
            Action.LONG_CLICK          -> longClick(cmd.target)
            Action.OPEN_NOTIFICATIONS  -> openNotifications()
            Action.CLOSE_NOTIFICATIONS -> closeNotifications()
            Action.SWIPE               -> swipe(cmd.params["direction"] ?: cmd.target)
            Action.CALCULATE           -> calculate(cmd.target)
            Action.NOTE                -> takeNote(cmd.target)
            Action.CLICK               -> clickElement(cmd.target)
            Action.SCROLL              -> scroll(cmd.params["direction"] ?: "down")
            Action.TYPE                -> typeText(cmd.target)
            Action.BACK                -> back()
            Action.HOME                -> home()
            Action.RECENTS             -> recents()
            Action.REPLY               -> cmd.params["message"] ?: "Done."
            Action.UNKNOWN             -> "Sorry, I didn't understand that command."
        }
    }

    private fun openApp(appName: String): String {
        val pm = context.packageManager
        val intent = pm.getLaunchIntentForPackage(resolvePackage(appName))
            ?: pm.queryIntentActivities(
                Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0
            ).firstOrNull { it.loadLabel(pm).toString().equals(appName, ignoreCase = true) }
             ?.let { pm.getLaunchIntentForPackage(it.activityInfo.packageName) }

        if (intent == null) return "$appName is not installed."
        return try {
            context.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            "Opening $appName."
        } catch (_: Exception) {
            "Could not open $appName. Android denied the launch."
        }
    }

    private fun makeCall(contact: String, phone: String?): String {
        if (phone.isNullOrBlank()) return "I need a phone number to call."
        if (context.checkSelfPermission(Manifest.permission.CALL_PHONE) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            return "I need phone-call permission before I can call $contact."
        }
        val intent = Intent(Intent.ACTION_CALL, Uri.parse("tel:$phone"))
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (intent.resolveActivity(context.packageManager) == null) {
            return "No phone app is available to call $contact."
        }
        return try {
            context.startActivity(intent)
            "Calling $contact. If your phone asks again, confirm the call."
        } catch (e: SecurityException) {
            "I need phone-call permission before I can call $contact."
        } catch (e: Exception) {
            "Could not start the call to $contact."
        }
    }

    private fun openUrl(text: String): String {
        val url = extractUrl(text)
        val intent = Intent(Intent.ACTION_VIEW, Uri.parse(url))
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        return try {
            context.startActivity(intent)
            "Opening $url."
        } catch (e: Exception) {
            "Could not open $url."
        }
    }

    private fun searchWeb(query: String): String {
        val intent = Intent(Intent.ACTION_WEB_SEARCH).putExtra("query", query)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        return try {
            context.startActivity(intent)
            "Searching the web for $query."
        } catch (e: Exception) {
            openUrl("https://www.google.com/search?q=${Uri.encode(query)}")
        }
    }

    private fun extractUrl(text: String): String {
        val t = text.trim()
        Regex("""https?://\S+""").find(t)?.value?.let { return it.trimEnd('.', ',', '!', '?') }
        Regex("""\b([a-z0-9-]+\.(com|org|net|io|co|ai|app|dev|me|info|biz|us|uk))\b""", RegexOption.IGNORE_CASE)
            .find(t)?.value?.let { return "https://$it" }
        val host = t.substringAfter("go to ", "").substringAfter("open ", "").trim()
        return if (host.isNotBlank() && !host.contains(' ')) "https://$host"
        else "https://www.google.com/search?q=${Uri.encode(t)}"
    }

    private fun setAlarm(cmd: AssistantCommand): String {
        // ACTION_SET_ALARM needs no permission from the caller; the historical
        // SET_ALARM permission is the clock app's, not ours, and is no longer
        // grantable on recent Android. Dispatch and let the clock app decide.
        val text = listOfNotNull(cmd.target.takeIf { it.isNotBlank() }, cmd.params["hour"], cmd.params["minute"]).joinToString(" ")
        val (h, m) = parseTime(text) ?: return "Could not understand the time. Say something like 'set alarm for 7 30 AM'."
        val intent = Intent(AlarmClock.ACTION_SET_ALARM).apply {
            putExtra(AlarmClock.EXTRA_HOUR, h)
            putExtra(AlarmClock.EXTRA_MINUTES, m)
            putExtra(AlarmClock.EXTRA_MESSAGE, cmd.target.ifBlank { "Alarm" })
            putExtra(AlarmClock.EXTRA_SKIP_UI, true)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        return try {
            context.startActivity(intent)
            "Alarm request sent for ${"%02d:%02d".format(h, m)}."
        } catch (e: Exception) {
            "No alarm app available."
        }
    }

    private fun setTimer(cmd: AssistantCommand): String {
        // See setAlarm: the clock intents require no caller permission.
        // Prefer the typed seconds slot; never silently ignore it. Bound the
        // value so an absurd number can't be handed to the clock app.
        val explicit = cmd.params["seconds"]?.toLongOrNull()
        val seconds = explicit ?: parseDurationSeconds(cmd.target)?.toLong()
            ?: return "Could not understand duration. Say 'set timer for 5 minutes'."
        if (seconds < 1L) return "Timer needs at least one second."
        if (seconds > MAX_TIMER_SECONDS) {
            return "That's over ${formatDuration(MAX_TIMER_SECONDS)} — pick a shorter timer."
        }
        val intent = Intent(AlarmClock.ACTION_SET_TIMER).apply {
            putExtra(AlarmClock.EXTRA_LENGTH, seconds.toInt())
            putExtra(AlarmClock.EXTRA_MESSAGE, cmd.target.ifBlank { "Timer" })
            putExtra(AlarmClock.EXTRA_SKIP_UI, true)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        return try {
            context.startActivity(intent)
            "Timer request sent for ${formatDuration(seconds)}."
        } catch (e: Exception) {
            "No clock app available."
        }
    }

    private fun addCalendarEvent(cmd: AssistantCommand): String {
        val title = cmd.target.ifBlank { cmd.params["title"] ?: "New event" }
        val desc  = cmd.params["description"] ?: ""
        // No invented date: a missing/invalid start must be asked for rather
        // than silently defaulted, so nothing gets created at a made-up time.
        val start = cmd.params["start"]?.trim()?.toLongOrNull()
        if (start == null || start <= 0L) {
            return "When should the event start? Tell me a date and time."
        }
        if (!hasCalendarWritePermission()) {
            return "I need calendar permission before I can save that event."
        }
        val calendarId = writableCalendarId()
            ?: return "I couldn't find a writable calendar to save the event."
        val end = cmd.params["end"]?.trim()?.toLongOrNull()?.takeIf { it > start }
            ?: (start + 60 * 60 * 1000L)
        val values = ContentValues().apply {
            put(CalendarContract.Events.CALENDAR_ID, calendarId)
            put(CalendarContract.Events.TITLE, title)
            put(CalendarContract.Events.DESCRIPTION, desc)
            put(CalendarContract.Events.DTSTART, start)
            put(CalendarContract.Events.DTEND, end)
            put(CalendarContract.Events.EVENT_TIMEZONE, TimeZone.getDefault().id)
        }
        val created = try {
            context.contentResolver.insert(CalendarContract.Events.CONTENT_URI, values)
        } catch (e: Exception) {
            null
        }
        return if (created == null) {
            "I couldn't save the calendar event."
        } else {
            "Saved calendar event: $title at " +
                SimpleDateFormat("MMM d, HH:mm", Locale.US).format(Date(start)) + "."
        }
    }

    private fun hasCalendarWritePermission(): Boolean =
        context.checkSelfPermission(Manifest.permission.WRITE_CALENDAR) ==
            PackageManager.PERMISSION_GRANTED &&
            context.checkSelfPermission(Manifest.permission.READ_CALENDAR) ==
            PackageManager.PERMISSION_GRANTED

    private fun writableCalendarId(): Long? {
        val projection = arrayOf(CalendarContract.Calendars._ID)
        val selection = "${CalendarContract.Calendars.VISIBLE} = 1 AND " +
            "${CalendarContract.Calendars.CALENDAR_ACCESS_LEVEL} >= 500"
        return try {
            context.contentResolver.query(
                CalendarContract.Calendars.CONTENT_URI,
                projection,
                selection,
                null,
                CalendarContract.Calendars.IS_PRIMARY + " DESC"
            )?.use { c -> if (c.moveToFirst()) c.getLong(0) else null }
        } catch (e: Exception) {
            null
        }
    }

    private fun sendEmail(cmd: AssistantCommand): String {
        val to      = cmd.target
        val subject = cmd.params["subject"] ?: ""
        val body    = cmd.params["body"] ?: ""
        // Build the mailto string directly. Uri.Builder over an opaque mailto
        // part drops the address the moment a query parameter is added (build()
        // switches to hierarchical mode), which left Gmail's recipient blank.
        // A parsed string keeps the address in the path and encodes only the
        // subject/body query values.
        val uri = Uri.parse(
            "mailto:$to?subject=${Uri.encode(subject)}&body=${Uri.encode(body)}"
        )
        val intent = Intent(Intent.ACTION_SENDTO, uri).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        return try {
            context.startActivity(intent)
            "Composing email to $to."
        } catch (e: Exception) {
            "No email app available."
        }
    }

    private fun takePhoto(): String {
        val intent = Intent(MediaStore.ACTION_IMAGE_CAPTURE).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        return try {
            context.startActivity(intent)
            "Opening camera."
        } catch (e: Exception) {
            "No camera app available."
        }
    }

    private fun navigate(query: String): String {
        if (query.isBlank()) return "Tell me where to navigate."
        val uri = Uri.parse("geo:0,0?q=${Uri.encode(query)}")
        val intent = Intent(Intent.ACTION_VIEW, uri).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        return try {
            context.startActivity(intent)
            "Navigating to $query."
        } catch (e: Exception) {
            "No maps app available."
        }
    }

    private fun openSettings(target: String): String {
        val action = when (target.lowercase()) {
            "", "settings"        -> Settings.ACTION_SETTINGS
            "wifi"                -> Settings.ACTION_WIFI_SETTINGS
            "bluetooth"           -> Settings.ACTION_BLUETOOTH_SETTINGS
            "location"            -> Settings.ACTION_LOCATION_SOURCE_SETTINGS
            "display"             -> Settings.ACTION_DISPLAY_SETTINGS
            "sound", "volume"     -> Settings.ACTION_SOUND_SETTINGS
            "apps", "applications"-> Settings.ACTION_APPLICATION_SETTINGS
            "battery"             -> Settings.ACTION_BATTERY_SAVER_SETTINGS
            "storage"             -> Settings.ACTION_INTERNAL_STORAGE_SETTINGS
            "date", "time"        -> Settings.ACTION_DATE_SETTINGS
            "accessibility"       -> Settings.ACTION_ACCESSIBILITY_SETTINGS
            "developer", "dev"    -> Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS
            "network"             -> Settings.ACTION_NETWORK_OPERATOR_SETTINGS
            "nfc"                 -> Settings.ACTION_NFC_SETTINGS
            "security"            -> Settings.ACTION_SECURITY_SETTINGS
            "language"            -> Settings.ACTION_LOCALE_SETTINGS
            "accounts"            -> Settings.ACTION_SYNC_SETTINGS
            else                  -> Settings.ACTION_SETTINGS
        }
        val intent = Intent(action).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        return try {
            context.startActivity(intent)
            "Opening ${target.ifBlank { "Settings" }}."
        } catch (e: Exception) {
            "Could not open that settings page."
        }
    }

    private fun adjustVolume(direction: String): String {
        val am = context.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        val stream = AudioManager.STREAM_MUSIC
        val flag = AudioManager.FLAG_SHOW_UI
        when (direction.lowercase()) {
            "up", "raise", "louder", "increase" -> am.adjustStreamVolume(stream, AudioManager.ADJUST_RAISE, flag)
            "down", "lower", "quieter", "decrease" -> am.adjustStreamVolume(stream, AudioManager.ADJUST_LOWER, flag)
            "mute"      -> am.adjustStreamVolume(stream, AudioManager.ADJUST_MUTE, flag)
            "unmute"    -> am.adjustStreamVolume(stream, AudioManager.ADJUST_UNMUTE, flag)
            "max", "full" -> {
                am.setStreamVolume(stream, am.getStreamMaxVolume(stream), flag)
                return "Volume at maximum."
            }
            else -> return "Unknown volume direction: $direction."
        }
        return "Volume $direction."
    }

    private fun readScreen(): String {
        val svc = AdamAccessibilityService.instance.value
            ?: return "Please enable Adam's Accessibility Service."
        val text = svc.readScreenText()
        return if (text.isBlank()) "I couldn't read anything on screen."
        else text.take(2000)
    }

    private fun longClick(label: String): String {
        val svc = AdamAccessibilityService.instance.value
            ?: return "Accessibility Service not connected."
        return if (svc.longClickNodeWithText(label)) "Long-pressed $label."
        else "Could not find '$label' on screen."
    }

    private fun openNotifications(): String {
        AdamAccessibilityService.instance.value?.openNotifications()
            ?: return "Accessibility Service not connected."
        return "Opening notifications."
    }

    private fun closeNotifications(): String {
        AdamAccessibilityService.instance.value?.closeNotifications()
            ?: return "Accessibility Service not connected."
        return "Closing notifications."
    }

    private fun swipe(direction: String): String {
        val svc = AdamAccessibilityService.instance.value
            ?: return "Accessibility Service not connected."
        return if (svc.swipe(direction)) "Swiped $direction."
        else "Could not swipe."
    }

    private fun playMusic(cmd: AssistantCommand): String {
        val song   = cmd.target
        val artist = cmd.params["artist"] ?: ""
        val app    = cmd.params["app"] ?: "Spotify"
        val query  = if (artist.isNotBlank()) "$song $artist" else song

        // Spotify means open/search, never auto-playback (Task 6). The deep
        // link lands on Spotify's own search screen; playing a track is a
        // deliberate user tap, so Adam never claims it is "playing".
        if (app.equals("Spotify", ignoreCase = true) && query.isNotBlank()) {
            return try {
                val uri = Uri.parse("spotify:search:${Uri.encode(query)}")
                val search = Intent(Intent.ACTION_VIEW, uri)
                    .setPackage(KnownApps.staticPackage("spotify"))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                if (search.resolveActivity(context.packageManager) != null) {
                    context.startActivity(search)
                    "Searching \"$query\" on Spotify — pick a track to play it."
                } else {
                    "Spotify isn't installed."
                }
            } catch (_: Exception) {
                "Couldn't open Spotify search."
            }
        }

        // Other players: open the app and hand off; playback stays manual.
        val openResult = openApp(app)
        if (openResult.contains("not installed")) return openResult
        return "Opening $app to search \"$query\" — pick a track to play it."
    }

    private fun sendMessage(cmd: AssistantCommand): String {
        val contact = cmd.target
        val body = cmd.params["body"] ?: return "No message body provided."
        val app = cmd.params["app"] ?: "WhatsApp"
        val phone = cmd.params["phone"]
        if (phone.isNullOrBlank()) return "I need a phone number for $contact."

        val packageName = cmd.params["package"] ?: KnownApps.staticPackage(app)
        val whatsApp = app.equals("WhatsApp", ignoreCase = true) ||
            app.equals("WhatsApp Business", ignoreCase = true) ||
            packageName == "com.whatsapp" || packageName == "com.whatsapp.w4b"

        if (whatsApp) {
            // Canonical-number prefilled draft only. There is deliberately no
            // accessibility fallback that types into an uncertain chat window.
            val uri = Uri.parse("https://wa.me/$phone?text=${Uri.encode(body)}")
            val deepLink = Intent(Intent.ACTION_VIEW, uri)
                .setPackage(packageName ?: KnownApps.staticPackage("whatsapp"))
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            if (deepLink.resolveActivity(context.packageManager) == null) {
                return "$app is not installed or cannot open message drafts."
            }
            return try {
                context.startActivity(deepLink)
                "I opened $app for $contact. If a chat opened, your draft " +
                    "is prefilled; nothing is sent until you press send yourself."
            } catch (_: Exception) {
                "Couldn't open $app for that number."
            }
        }

        if (app.equals("Messages", ignoreCase = true) ||
            packageName == "com.google.android.apps.messaging"
        ) {
            val sms = Intent(
                Intent.ACTION_SENDTO,
                Uri.fromParts("smsto", phone, null)
            ).putExtra("sms_body", body).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            if (!packageName.isNullOrBlank()) sms.setPackage(packageName)
            if (sms.resolveActivity(context.packageManager) == null) {
                return "No SMS compose app is available."
            }
            return try {
                context.startActivity(sms)
                "I opened Messages with a draft to $contact. " +
                    "Review it and press send yourself."
            } catch (_: Exception) {
                "Couldn't open SMS compose for $contact."
            }
        }

        return "I can prepare message drafts only in WhatsApp or Messages right now."
    }

    private fun calculate(expression: String): String =
        // Pure logic lives in ArithmeticEvaluator (unit-tested); this stays
        // a thin delegate so device execution never duplicates parsing.
        ArithmeticEvaluator.evaluate(expression)

    private fun takeNote(text: String): String {
        if (text.isBlank()) return "Tell me what to note."
        return try {
            val dir = File(context.getExternalFilesDir(null), "notes").apply { mkdirs() }
            val file = File(dir, "notes.txt")
            val stamp = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(Date())
            file.appendText("[$stamp] $text\n")
            "Note saved."
        } catch (e: Exception) {
            "Could not save note."
        }
    }

    private fun clickElement(label: String): String {
        val svc = AdamAccessibilityService.instance.value
            ?: return "Accessibility Service not connected."
        return if (svc.clickNodeWithText(label)) "Clicked $label."
        else "Could not find '$label' on screen."
    }

    private fun scroll(direction: String): String {
        val svc = AdamAccessibilityService.instance.value
            ?: return "Accessibility Service not connected."
        return if (svc.scroll(direction)) "Scrolled $direction."
        else "Nothing to scroll."
    }

    private fun typeText(text: String): String {
        val svc = AdamAccessibilityService.instance.value
            ?: return "Accessibility Service not connected."
        return if (svc.typeText(text)) "Typed: $text"
        else "No text field found."
    }

    private fun back(): String {
        AdamAccessibilityService.instance.value?.performBack()
        return "Going back."
    }

    private fun home(): String {
        AdamAccessibilityService.instance.value?.performHome()
        return "Going home."
    }

    private fun recents(): String {
        AdamAccessibilityService.instance.value?.performRecents()
        return "Opening recent apps."
    }

    private fun parseTime(text: String): Pair<Int, Int>? {
        val t = text.lowercase()
        val match = Regex("""(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?""")
            .find(t) ?: return null
        var h = match.groupValues[1].toIntOrNull() ?: return null
        val m = match.groupValues[2].toIntOrNull() ?: 0
        val ampm = match.groupValues[3].replace(".", "")
        when (ampm) {
            "pm" -> if (h < 12) h += 12
            "am" -> if (h == 12) h = 0
        }
        if (h !in 0..23 || m !in 0..59) return null
        return h to m
    }

    private fun parseDurationSeconds(text: String): Int? {
        val t = text.lowercase()
        var total = 0; var found = false
        Regex("""(\d+)\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?)""")
            .findAll(t).forEach { m ->
                val n = m.groupValues[1].toIntOrNull() ?: return@forEach
                val u = m.groupValues[2]
                total += when {
                    u.startsWith("hour") || u.startsWith("hr") -> n * 3600
                    u.startsWith("min")                       -> n * 60
                    else                                      -> n
                }
                found = true
            }
        if (!found) {
            Regex("""(\d+)""").find(t)?.groupValues?.get(1)?.toIntOrNull()?.let {
                total = it * 60; found = true
            }
        }
        return if (found) total else null
    }

    private fun formatDuration(seconds: Long): String {
        val h = seconds / 3600; val m = (seconds % 3600) / 60; val s = seconds % 60
        return when {
            h > 0 -> "${h}h ${m}m"
            m > 0 -> "${m}m ${s}s"
            else  -> "${s}s"
        }
    }

    private fun resolvePackage(appName: String): String {
        KnownApps.staticPackage(appName)?.let { return it }

        val pm = context.packageManager
        return pm.queryIntentActivities(
            Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0
        ).firstOrNull { it.loadLabel(pm).toString().equals(appName, ignoreCase = true) }
            ?.activityInfo?.packageName ?: appName
    }
}
