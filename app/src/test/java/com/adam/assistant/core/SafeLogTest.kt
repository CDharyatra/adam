package com.adam.assistant.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SafeLogTest {

    @Test
    fun textKeepsLengthNotContent() {
        val secret = "call Rohan at 555 0100"
        val out = SafeLog.text(secret)
        assertEquals("<21 chars>", out)
        assertTrue(out.matches(Regex("<\\d+ chars>"))) // no content leaked
    }

    @Test
    fun nullIsEmptyLength() {
        assertEquals("<0 chars>", SafeLog.text(null))
    }

    @Test
    fun countFormatsNumber() {
        assertEquals("<3>", SafeLog.count(3))
        assertEquals("<0>", SafeLog.count(0))
    }

    @Test
    fun transcriptShapedInputNeverSurvives() {
        // A guard against re-introducing the exact leak fixed in Task 8: the
        // output must never contain any run of the input longer than a digit.
        val samples = listOf(
            "hey adam what's the weather",
            "send a message to Rohan saying dinner at eight",
            "+1 (555) 010-0199",
            "remind me to call mom"
        )
        for (s in samples) {
            val out = SafeLog.text(s)
            assertTrue("leaked: $out", out.matches(Regex("<\\d+ chars>")))
        }
    }
}
