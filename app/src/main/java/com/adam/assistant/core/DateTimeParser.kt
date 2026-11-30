package com.adam.assistant.core

import java.time.DayOfWeek
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZonedDateTime
import java.time.temporal.TemporalAdjusters
import java.util.Locale

/**
 * Turns the natural-language date/time phrase in a command ("tomorrow at
 * 1pm", "on Friday 10:30", "in 3 days at 9", "December 5 at 8pm") into epoch
 * millis for a calendar event.
 *
 * Pure java.time so it runs in JVM unit tests; the caller passes the wall
 * clock and zone so results stay deterministic.
 *
 * Nothing here invents a time: a bare "at 9:30" with no am/pm is treated as
 * ambiguous (no time), so the caller asks instead of guessing.
 */
object DateTimeParser {

    data class EventTime(
        /** Epoch millis, or null when no time-of-day could be determined. */
        val startMillis: Long? = null,
        val endMillis: Long? = null,
        /** True when the text named a day (so only the time is missing). */
        val explicitDate: Boolean = false,
        val hasTime: Boolean = false
    )

    private val ignore = RegexOption.IGNORE_CASE

    private val ampm = Regex(
        "\\b(?:at\\s+)?(\\d{1,2})(?::(\\d{2}))?\\s*(a\\.?m\\.?|p\\.?m\\.?)\\b",
        ignore
    )
    private val clock24 = Regex("\\b(?:at\\s+)?(\\d{1,2}):(\\d{2})\\b")
    private val duration = Regex(
        "\\bfor\\s+(\\d+)\\s*(minutes?|mins?|hours?|hrs?)\\b",
        ignore
    )

    private val weekday = Regex(
        "\\b(?:(next|this|on)\\s+)?(monday|mon|tuesday|tue|tues|" +
            "wednesday|wed|thursday|thu|thur|thurs|friday|fri|" +
            "saturday|sat|sunday|sun)\\b",
        ignore
    )

    private val months = linkedMapOf(
        "january" to 1, "jan" to 1,
        "february" to 2, "feb" to 2,
        "march" to 3, "mar" to 3,
        "april" to 4, "apr" to 4,
        "may" to 5,
        "june" to 6, "jun" to 6,
        "july" to 7, "jul" to 7,
        "august" to 8, "aug" to 8,
        "september" to 9, "sep" to 9, "sept" to 9,
        "october" to 10, "oct" to 10,
        "november" to 11, "nov" to 11,
        "december" to 12, "dec" to 12
    )

    private val monthAlt: String =
        months.keys.sortedByDescending { it.length }.joinToString("|")

    private val monthDay = Regex(
        "\\b($monthAlt)\\.?\\s+(\\d{1,2})(?:st|nd|rd|th)?(?:,?\\s+(\\d{4}))?\\b",
        ignore
    )
    private val dayMonth = Regex(
        "\\b(\\d{1,2})(?:st|nd|rd|th)?\\s+(?:of\\s+)?($monthAlt)\\.?(?:,?\\s+(\\d{4}))?\\b",
        ignore
    )
    private val iso = Regex("\\b(\\d{4})-(\\d{1,2})-(\\d{1,2})\\b")
    private val slash = Regex("\\b(\\d{1,2})/(\\d{1,2})(?:/(\\d{2,4}))?\\b")
    private val inDays = Regex("\\bin\\s+(\\d+)\\s+(days?|weeks?)\\b", ignore)
    private val relative = Regex(
        "\\b(day\\s+after\\s+tomorrow|tomorrow|today|tonight)\\b",
        ignore
    )

    fun parse(text: String, now: ZonedDateTime): EventTime {
        val lower = text.lowercase(Locale.ROOT)
        val date = findDate(lower, now.toLocalDate())
        val time = findTime(lower)
        val minutes = findDurationMinutes(lower)

        if (time == null) {
            return EventTime(explicitDate = date != null, hasTime = false)
        }
        val baseDate = date ?: now.toLocalDate()
        var start = ZonedDateTime.of(baseDate, time, now.zone)
        // A time with no day means the next occurrence: today if still ahead,
        // otherwise tomorrow. Never silently schedule in the past.
        if (date == null && !start.isAfter(now)) {
            start = start.plusDays(1)
        }
        return EventTime(
            startMillis = start.toInstant().toEpochMilli(),
            endMillis = minutes?.let { start.plusMinutes(it).toInstant().toEpochMilli() },
            explicitDate = date != null,
            hasTime = true
        )
    }

    /** The text with any recognised date/time phrase removed (for a title). */
    fun stripWhen(text: String): String {
        var out = text
        out = relative.replace(out, " ")
        out = inDays.replace(out, " ")
        out = iso.replace(out, " ")
        out = slash.replace(out, " ")
        out = monthDay.replace(out, " ")
        out = dayMonth.replace(out, " ")
        out = weekday.replace(out, " ")
        out = duration.replace(out, " ")
        out = ampm.replace(out, " ")
        out = clock24.replace(out, " ")
        out = out.replace(Regex("\\s+"), " ").trim()
        out = out.replace(Regex("^(?:at|on|for)\\b\\s*", ignore), "")
        out = out.replace(Regex("\\s+\\b(?:at|on|for)\\b\\s*$", ignore), "")
        return out.trim().trim(',', '.', ';', ':').trim()
    }

    private fun findTime(lower: String): LocalTime? {
        ampm.find(lower)?.let { m ->
            var hour = m.groupValues[1].toIntOrNull() ?: return@let
            val minute = m.groupValues[2].toIntOrNull() ?: 0
            val ap = m.groupValues[3].replace(".", "").lowercase(Locale.ROOT)
            if (ap.startsWith("p") && hour in 1..11) hour += 12
            if (ap.startsWith("a") && hour == 12) hour = 0
            if (hour in 0..23 && minute in 0..59) return LocalTime.of(hour, minute)
        }
        clock24.find(lower)?.let { m ->
            val hour = m.groupValues[1].toIntOrNull() ?: return@let
            val minute = m.groupValues[2].toIntOrNull() ?: return@let
            // A bare "at 9:30" is ambiguous (am/pm); only accept unambiguous
            // 24-hour values (13-23, or the 0 hour).
            if (hour in 0..23 && minute in 0..59 && (hour >= 13 || hour == 0)) {
                return LocalTime.of(hour, minute)
            }
        }
        return null
    }

    private fun findDurationMinutes(lower: String): Long? {
        val m = duration.find(lower) ?: return null
        val n = m.groupValues[1].toLongOrNull() ?: return null
        return if (m.groupValues[2].startsWith("h")) n * 60 else n
    }

    private fun findDate(lower: String, today: LocalDate): LocalDate? {
        relative.find(lower)?.let { m ->
            return when (m.groupValues[1].replace(Regex("\\s+"), " ")) {
                "day after tomorrow" -> today.plusDays(2)
                "tomorrow" -> today.plusDays(1)
                else -> today // today / tonight
            }
        }
        inDays.find(lower)?.let { m ->
            val n = m.groupValues[1].toLongOrNull() ?: return@let
            return if (m.groupValues[2].startsWith("week")) today.plusWeeks(n)
            else today.plusDays(n)
        }
        iso.find(lower)?.let { m ->
            return safeDate(
                m.groupValues[1].toIntOrNull(),
                m.groupValues[2].toIntOrNull(),
                m.groupValues[3].toIntOrNull()
            )
        }
        slash.find(lower)?.let { m ->
            val month = m.groupValues[1].toIntOrNull() ?: return@let
            val day = m.groupValues[2].toIntOrNull() ?: return@let
            val explicit = m.groupValues[3].toIntOrNull()
                ?.let { if (it < 100) 2000 + it else it }
            val date = if (explicit != null) {
                safeDate(explicit, month, day)
            } else {
                safeDate(today.year, month, day)
                    ?.let { if (it.isBefore(today)) it.plusYears(1) else it }
            }
            if (date != null) return date
        }
        weekday.find(lower)?.let { m ->
            val day = dayOfWeek(m.groupValues[2]) ?: return@let
            return today.with(TemporalAdjusters.next(day))
        }
        monthDay.find(lower)?.let { m ->
            val date = monthYearDay(
                m.groupValues[1],
                m.groupValues[2].toIntOrNull(),
                m.groupValues[3].toIntOrNull(),
                today
            )
            if (date != null) return date
        }
        dayMonth.find(lower)?.let { m ->
            val date = monthYearDay(
                m.groupValues[2],
                m.groupValues[1].toIntOrNull(),
                m.groupValues[3].toIntOrNull(),
                today
            )
            if (date != null) return date
        }
        return null
    }

    private fun monthYearDay(
        monthName: String,
        day: Int?,
        explicitYear: Int?,
        today: LocalDate
    ): LocalDate? {
        val month = months[monthName.lowercase(Locale.ROOT)] ?: return null
        if (day == null) return null
        if (explicitYear != null) return safeDate(explicitYear, month, day)
        return safeDate(today.year, month, day)
            ?.let { if (it.isBefore(today)) it.plusYears(1) else it }
    }

    private fun safeDate(year: Int?, month: Int?, day: Int?): LocalDate? {
        if (year == null || month == null || day == null) return null
        return try {
            LocalDate.of(year, month, day)
        } catch (_: Exception) {
            null
        }
    }

    private fun dayOfWeek(token: String): DayOfWeek? =
        when (token.lowercase(Locale.ROOT)) {
            "monday", "mon" -> DayOfWeek.MONDAY
            "tuesday", "tue", "tues" -> DayOfWeek.TUESDAY
            "wednesday", "wed" -> DayOfWeek.WEDNESDAY
            "thursday", "thu", "thur", "thurs" -> DayOfWeek.THURSDAY
            "friday", "fri" -> DayOfWeek.FRIDAY
            "saturday", "sat" -> DayOfWeek.SATURDAY
            "sunday", "sun" -> DayOfWeek.SUNDAY
            else -> null
        }
}
