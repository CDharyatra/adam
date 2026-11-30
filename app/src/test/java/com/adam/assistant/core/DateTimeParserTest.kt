package com.adam.assistant.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.Instant
import java.time.ZoneId
import java.time.ZonedDateTime

class DateTimeParserTest {

    // Wednesday, 25 November 2026, 09:00 UTC.
    private val zone: ZoneId = ZoneId.of("UTC")
    private val now: ZonedDateTime =
        ZonedDateTime.of(2026, 11, 25, 9, 0, 0, 0, zone)

    private fun start(text: String): Long? = DateTimeParser.parse(text, now).startMillis

    private fun epoch(iso: String): Long = Instant.parse(iso).toEpochMilli()

    @Test
    fun tomorrowAtOnePm() {
        assertEquals(epoch("2026-11-26T13:00:00Z"), start("Lunch tomorrow at 1pm"))
    }

    @Test
    fun todayAtSixPm() {
        assertEquals(epoch("2026-11-25T18:00:00Z"), start("Dinner today at 6pm"))
    }

    @Test
    fun weekdayResolvesToNextOccurrence() {
        assertEquals(epoch("2026-11-27T10:00:00Z"), start("Standup on friday at 10am"))
    }

    @Test
    fun nextWeekdaySkipsAhead() {
        assertEquals(epoch("2026-11-30T09:30:00Z"), start("Review next monday at 9:30am"))
    }

    @Test
    fun relativeDaysWithTime() {
        assertEquals(epoch("2026-11-28T08:00:00Z"), start("Trip in 3 days at 8am"))
    }

    @Test
    fun monthNameDayUsesNextOccurrence() {
        assertEquals(epoch("2026-12-05T20:00:00Z"), start("Party december 5 at 8pm"))
    }

    @Test
    fun isoDateWithTime() {
        assertEquals(epoch("2026-12-25T09:00:00Z"), start("Holiday on 2026-12-25 at 9am"))
    }

    @Test
    fun unambiguous24HourTime() {
        assertEquals(epoch("2026-11-25T17:30:00Z"), start("Call at 17:30"))
    }

    @Test
    fun timeOnlyRollsForwardWhenAlreadyPassed() {
        // 8am has passed at 09:00, so the next occurrence is tomorrow.
        assertEquals(epoch("2026-11-26T08:00:00Z"), start("Gym at 8am"))
    }

    @Test
    fun bareHourWithoutMeridiemIsAmbiguous() {
        val result = DateTimeParser.parse("Meeting at 9", now)
        assertNull(result.startMillis)
        assertTrue(!result.hasTime)
    }

    @Test
    fun dateWithoutTimeLeavesStartNullButFlagsDate() {
        val result = DateTimeParser.parse("Dentist tomorrow", now)
        assertNull(result.startMillis)
        assertTrue(result.explicitDate)
        assertTrue(!result.hasTime)
    }

    @Test
    fun durationSetsEnd() {
        val result = DateTimeParser.parse("Class tomorrow at 1pm for 90 minutes", now)
        assertEquals(epoch("2026-11-26T13:00:00Z"), result.startMillis)
        assertEquals(epoch("2026-11-26T14:30:00Z"), result.endMillis)
    }

    @Test
    fun stripWhenRemovesDateAndTime() {
        assertEquals("Lunch", DateTimeParser.stripWhen("Lunch tomorrow at 1pm"))
        assertEquals("Dinner with Bob", DateTimeParser.stripWhen("Dinner with Bob on friday 7pm"))
    }
}
