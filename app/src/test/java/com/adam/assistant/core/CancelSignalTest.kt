package com.adam.assistant.core

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class CancelSignalTest {

    @Test
    fun startsUncancelled() {
        assertFalse(CancelSignal().isCancelled)
    }

    @Test
    fun cancelIsStickyAndIdempotent() {
        val signal = CancelSignal()
        signal.cancel()
        signal.cancel()
        assertTrue(signal.isCancelled)
    }

    @Test
    fun jobsAreIndependent() {
        // The whole point of Task 9's change: cancelling one job must not
        // cancel a different (e.g. newer) job.
        val first = CancelSignal()
        val second = CancelSignal()
        first.cancel()
        assertTrue(first.isCancelled)
        assertFalse(second.isCancelled)
    }
}
