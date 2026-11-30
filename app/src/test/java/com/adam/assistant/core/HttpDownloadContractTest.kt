package com.adam.assistant.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class HttpDownloadContractTest {

    @Test
    fun freshGetProceedsFromZero() {
        assertEquals(
            RangePlan.Proceed(0L),
            HttpDownloadContract.plan(status = 200, requestedFrom = 0L, contentRange = null)
        )
    }

    @Test
    fun serverIgnoringOurRangeRestartsInsteadOfAppending() {
        // We asked for bytes=1024- but got 200 (the whole file). Appending would
        // corrupt it, so the contract forces a restart.
        assertEquals(
            RangePlan.Restart,
            HttpDownloadContract.plan(status = 200, requestedFrom = 1024L, contentRange = null)
        )
    }

    @Test
    fun stalePartialRestarts() {
        assertEquals(
            RangePlan.Restart,
            HttpDownloadContract.plan(status = 416, requestedFrom = 999L, contentRange = null)
        )
    }

    @Test
    fun matchingPartialRangeProceedsAtOffset() {
        assertEquals(
            RangePlan.Proceed(1024L),
            HttpDownloadContract.plan(
                status = 206,
                requestedFrom = 1024L,
                contentRange = "bytes 1024-2047/4096",
                contentLength = 1024L
            )
        )
    }

    @Test
    fun partialFromZeroIsAccepted() {
        assertEquals(
            RangePlan.Proceed(0L),
            HttpDownloadContract.plan(
                status = 206,
                requestedFrom = 0L,
                contentRange = "bytes 0-99/100",
                contentLength = 100L
            )
        )
    }

    @Test
    fun wrongContentRangeOffsetRestarts() {
        assertEquals(
            RangePlan.Restart,
            HttpDownloadContract.plan(
                status = 206,
                requestedFrom = 1024L,
                contentRange = "bytes 0-1023/4096",
                contentLength = 1024L
            )
        )
    }

    @Test
    fun partialWithoutContentRangeFails() {
        val plan = HttpDownloadContract.plan(
            status = 206, requestedFrom = 0L, contentRange = null
        )
        assertTrue(plan is RangePlan.Fail)
    }

    @Test
    fun partialWithGarbageContentRangeFails() {
        val plan = HttpDownloadContract.plan(
            status = 206, requestedFrom = 0L, contentRange = "not-a-range"
        )
        assertTrue(plan is RangePlan.Fail)
    }

    @Test
    fun partialContentRangeSpanMustMatchContentLength() {
        // Says 1024-2047 (1024 bytes) but the body length contradicts it.
        val plan = HttpDownloadContract.plan(
            status = 206,
            requestedFrom = 1024L,
            contentRange = "bytes 1024-2047/4096",
            contentLength = 500L
        )
        assertTrue(plan is RangePlan.Fail)
    }

    @Test
    fun reversedRangeFails() {
        val plan = HttpDownloadContract.plan(
            status = 206,
            requestedFrom = 0L,
            contentRange = "bytes 10-5/100"
        )
        assertTrue(plan is RangePlan.Fail)
    }

    @Test
    fun authAndServerErrorsFail() {
        for (code in listOf(401, 403, 404, 429, 500, 503)) {
            val plan = HttpDownloadContract.plan(code, requestedFrom = 0L, contentRange = null)
            assertTrue("HTTP $code should fail", plan is RangePlan.Fail)
        }
    }

    @Test
    fun bodyCompleteness() {
        assertTrue(HttpDownloadContract.bodyComplete(received = 100L, contentLength = 100L))
        assertFalse(HttpDownloadContract.bodyComplete(received = 99L, contentLength = 100L))
        assertTrue(HttpDownloadContract.bodyComplete(received = 99L, contentLength = -1L))
    }

    @Test
    fun totalLengthParsing() {
        assertEquals(4096L, HttpDownloadContract.totalLength("bytes 1024-2047/4096"))
        assertEquals(null, HttpDownloadContract.totalLength("bytes 1024-2047/*"))
        assertEquals(null, HttpDownloadContract.totalLength(null))
        assertEquals(null, HttpDownloadContract.totalLength("garbage"))
    }
}
