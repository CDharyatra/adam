package app.adam.companion

import android.content.Context
import android.content.Intent
import android.provider.AlarmClock

/**
 * Timers and alarms are kept by the phone's own clock app, so they ring with the laptop off.
 * The clock app gives no answer back, so all that can be reported is that it was sent.
 */
object Clock {
    fun run(context: Context, order: Protocol.Incoming.Do): Outcome {
        val intent = when (order.command) {
            "timer" -> Intent(AlarmClock.ACTION_SET_TIMER)
                .putExtra(AlarmClock.EXTRA_LENGTH, order.seconds.takeIf { it in 1..86_400 }
                    ?: return Outcome("failed"))
                .putExtra(AlarmClock.EXTRA_SKIP_UI, true)
            "alarm" -> Intent(AlarmClock.ACTION_SET_ALARM)
                .putExtra(AlarmClock.EXTRA_HOUR, order.hour)
                .putExtra(AlarmClock.EXTRA_MINUTES, order.minute)
                .putExtra(AlarmClock.EXTRA_SKIP_UI, true)
            "show_alarms" -> Intent(AlarmClock.ACTION_SHOW_ALARMS)
            else -> return Outcome("failed")
        }
        if (order.name.isNotEmpty()) intent.putExtra(AlarmClock.EXTRA_MESSAGE, order.name)
        return try {
            context.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            Outcome("sent")
        } catch (e: RuntimeException) {
            Outcome("failed")
        }
    }
}
