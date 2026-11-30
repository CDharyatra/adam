package com.adam.assistant.llm

/**
 * Outcome of asking the real native runtime to load a staged model (Task 9).
 *
 * [Skipped] is not a pass: the caller must log the reason and must never claim
 * the model was smoke-tested. It exists because a few paths (e.g. the optional
 * disabled LLM) have no safe way to construct the runtime here yet.
 */
sealed interface SmokeOutcome {
    data object Passed : SmokeOutcome
    data class Failed(val reason: String) : SmokeOutcome
    data class Skipped(val reason: String) : SmokeOutcome
}

/** Whether a staged profile may replace the current one. */
sealed interface PromotionDecision {
    data class Promote(val smoke: SmokeOutcome) : PromotionDecision
    data class Reject(val reason: String) : PromotionDecision
}

/**
 * Pure promotion gate: manifest verification must pass, and a native failure
 * always wins even if the files matched. Kept free of Android so it is
 * JVM-tested; [NativeModelSmoke] supplies the real outcome on device.
 */
object ModelPromotion {

    fun decide(verification: ModelVerification, smoke: SmokeOutcome): PromotionDecision {
        if (verification !is ModelVerification.Ready) {
            val detail = if (verification is ModelVerification.Incomplete) {
                "missing=${verification.missing} failed=${verification.failed}"
            } else {
                "not ready"
            }
            return PromotionDecision.Reject("Staged model failed verification: $detail")
        }
        return when (smoke) {
            SmokeOutcome.Passed -> PromotionDecision.Promote(smoke)
            is SmokeOutcome.Failed ->
                PromotionDecision.Reject("Native smoke test failed: ${smoke.reason}")
            is SmokeOutcome.Skipped -> PromotionDecision.Promote(smoke)
        }
    }
}
