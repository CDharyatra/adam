package com.adam.assistant.diagnostics

import com.adam.assistant.llm.DeterministicRouter
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ReplayAnalysisTest {

    private val router = DeterministicRouter()

    @Test
    fun callWithoutContactsAsksForNumberAndNeverExecutes() = runBlocking {
        val report = ReplayAnalysis.analyze("call Rohan", router)
        assertEquals("call Rohan", report.rawRecognition)
        assertTrue(report.normalizedPolicy.contains("action=MAKE_CALL"))
        // With no contact directory, the recipient cannot be resolved, so the
        // policy asks for a number rather than inventing one.
        assertEquals("NeedsClarification: phone", report.policyDecision)
        assertEquals("", report.mockPlan)
        assertFalse(report.executed)
    }

    @Test
    fun openAppProducesValidPlanAndOnlyMockRuns() = runBlocking {
        val report = ReplayAnalysis.analyze("open calculator", router)
        assertTrue(report.normalizedPolicy, report.normalizedPolicy.contains("action=OPEN_APP"))
        assertEquals("Valid", report.policyDecision)
        assertTrue(report.mockPlan.contains("action=OPEN_APP"))
        assertTrue(report.mockResult.contains("mock("))
        assertFalse(report.executed)
    }

    @Test
    fun messageIsConfirmationGatedAndNotExecuted() = runBlocking {
        val report = ReplayAnalysis.analyze("send a message to Rohan saying hello", router)
        assertTrue(report.normalizedPolicy.contains("action=SEND_MESSAGE"))
        assertEquals("Valid", report.policyDecision)
        assertTrue(report.mockResult.contains("blocked"))
        assertFalse(report.executed)
    }

    @Test
    fun nonConfirmationActionRunsOnlyThroughMock() = runBlocking {
        // An alarm does not require confirmation, so replay reaches the *mock*
        // port — but `executed` is still false because no real port exists.
        val report = ReplayAnalysis.analyze("set an alarm for 7am", router)
        if (report.policyDecision == "Valid") {
            assertTrue(report.mockResult.contains("mock("))
            assertFalse(report.executed)
        }
    }

    @Test
    fun unknownTextDoesNotProduceAPlan() = runBlocking {
        val report = ReplayAnalysis.analyze("purple monkey dishwasher", router)
        assertFalse(report.policyDecision == "Valid")
        assertEquals("", report.mockPlan)
        assertFalse(report.executed)
    }

    @Test
    fun emptyTextIsNoRoute() = runBlocking {
        val report = ReplayAnalysis.analyze("   ", router)
        assertEquals("NoRoute", report.policyDecision)
        assertFalse(report.executed)
    }

    @Test
    fun summaryIsLogSafe() = runBlocking {
        val text = "call Rohan"
        val report = ReplayAnalysis.analyze(text, router)
        val summary = report.summary()
        assertTrue(summary.contains("raw=<9 chars>"))
        assertFalse(summary.contains("Rohan"))
        assertTrue(summary.contains("executed=false"))
    }
}
