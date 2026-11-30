package com.adam.assistant.llm

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ModelPromotionTest {

    private val ready = ModelVerification.Ready(
        ProvisionedModel(id = "m", kind = ModelDownloader.Kind.ASR, version = "v1")
    )
    private val incomplete = ModelVerification.Incomplete(
        missing = listOf("encoder.onnx"),
        failed = listOf("tokens.txt")
    )

    @Test
    fun verifiedAndSmokedPromotes() {
        assertEquals(
            PromotionDecision.Promote(SmokeOutcome.Passed),
            ModelPromotion.decide(ready, SmokeOutcome.Passed)
        )
    }

    @Test
    fun verifiedButNativeFailureRejects() {
        val decision = ModelPromotion.decide(
            ready,
            SmokeOutcome.Failed("recognizer load failed")
        )
        assertTrue(decision is PromotionDecision.Reject)
        assertTrue((decision as PromotionDecision.Reject).reason.contains("recognizer load failed"))
    }

    @Test
    fun unverifiedFilesRejectEvenWhenSmokePassed() {
        // A native load can succeed on a truncated file whose lazy reads were
        // never exercised; the manifest check must still win.
        val decision = ModelPromotion.decide(incomplete, SmokeOutcome.Passed)
        assertTrue(decision is PromotionDecision.Reject)
        val reason = (decision as PromotionDecision.Reject).reason
        assertTrue(reason.contains("encoder.onnx"))
        assertTrue(reason.contains("tokens.txt"))
    }

    @Test
    fun skippedSmokePromotesButStaysLabelledSkipped() {
        val decision = ModelPromotion.decide(
            ready,
            SmokeOutcome.Skipped("no native runtime in this build")
        )
        assertEquals(
            PromotionDecision.Promote(SmokeOutcome.Skipped("no native runtime in this build")),
            decision
        )
    }

    @Test
    fun skippedSmokeStillRejectsUnverifiedFiles() {
        val decision = ModelPromotion.decide(
            incomplete,
            SmokeOutcome.Skipped("no native runtime")
        )
        assertTrue(decision is PromotionDecision.Reject)
    }
}
