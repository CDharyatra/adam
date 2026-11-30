package com.adam.assistant.diagnostics

import com.adam.assistant.core.CandidatePlan
import com.adam.assistant.core.CommandMode
import com.adam.assistant.core.CommandPolicy
import com.adam.assistant.core.CommandRouter
import com.adam.assistant.core.SafeLog
import com.adam.assistant.core.ValidatedPlan
import com.adam.assistant.core.ValidationDecision
import com.adam.assistant.executor.MockActionPort

/**
 * Analysis half of Task 8's replay feature, with no Android dependency so the
 * whole raw -> policy -> plan path is JVM-testable.
 *
 * Replay is deliberately split into three *separate*, labelled outputs so a
 * capture failure can never be mistaken for an ASR error or a policy rejection:
 *
 *  1. **raw** — the recognizer's own text, untouched.
 *  2. **normalized policy** — what the deterministic router classifies and what
 *     [CommandPolicy] decides (Valid / Rejected / NeedsClarification).
 *  3. **mock plan** — the [ValidatedPlan] the policy would hand onward, plus a
 *     mock-only result.
 *
 * Replay can never send or launch anything: it only ever uses [MockActionPort]
 * (constructed here, never injected), and actions that require live
 * confirmation are reported as blocked without any execution attempt. The
 * [Report] is a user-facing diagnostic view (like the main screen's "last
 * heard"), so it may show the recognised text; [Report.summary] is the
 * log-safe projection that carries lengths and action names only.
 */
object ReplayAnalysis {

    data class Report(
        val rawRecognition: String,
        /** e.g. `action=MAKE_CALL target=… source=TEMPLATE conf=0.90`. */
        val normalizedPolicy: String,
        /** `Valid` / `Rejected: …` / `NeedsClarification: …` / `NoRoute`. */
        val policyDecision: String,
        /** Human-readable command + params, or "" when nothing was planned. */
        val mockPlan: String,
        /** Mock-only outcome; never a real side effect. */
        val mockResult: String,
        /** Always false — replay has no real executor. */
        val executed: Boolean = false
    ) {
        /**
         * Log-safe projection: raw text becomes a length, params never appear.
         * Safe to hand to logcat.
         */
        fun summary(): String =
            "raw=${SafeLog.text(rawRecognition)} " +
                "action=${actionName()} decision=${policyDecision.substringBefore(':')} " +
                "hasPlan=${mockPlan.isNotBlank()} executed=$executed"

        private fun actionName(): String =
            normalizedPolicy.substringAfter("action=", "none").substringBefore(' ')
    }

    suspend fun analyze(
        rawText: String,
        router: CommandRouter,
        policy: CommandPolicy = CommandPolicy()
    ): Report {
        val trimmed = rawText.trim()
        if (trimmed.isEmpty()) {
            return Report("", "action=none", "NoRoute", "", "nothing recognised", false)
        }

        val match = try {
            router.route(trimmed)
        } catch (e: kotlinx.coroutines.CancellationException) {
            throw e
        } catch (_: Throwable) {
            null
        } ?: return Report(
            rawRecognition = trimmed,
            normalizedPolicy = "action=none reason=no-route",
            policyDecision = "NoRoute",
            mockPlan = "",
            mockResult = "router abstained (no executable match)",
            executed = false
        )

        val candidate = CandidatePlan(
            rawText = trimmed,
            command = match.command,
            confidence = match.confidence,
            source = match.source,
            reasonCode = match.reasonCode,
            recipient = null
        )
        val normalized = "action=${match.command.action} " +
            "target='${match.command.target}' source=${match.source} " +
            "conf=${"%.2f".format(match.confidence)}"

        val decision = policy.validate(candidate, CommandMode.DRY_RUN, "replay", 1)
        return when (decision) {
            is ValidationDecision.Valid -> {
                val plan = decision.plan
                // Confirmation-gated actions are never even mock-executed: the
                // real policy would stop for consent first, and replay must not
                // pretend otherwise.
                if (policy.requiresConfirmation(plan.command.action)) {
                    Report(
                        rawRecognition = trimmed,
                        normalizedPolicy = normalized,
                        policyDecision = "Valid",
                        mockPlan = describePlan(plan),
                        mockResult = "blocked: confirmation required (mock only)",
                        executed = false
                    )
                } else {
                    val port = MockActionPort()
                    val result = port.execute(plan)
                    Report(
                        rawRecognition = trimmed,
                        normalizedPolicy = normalized,
                        policyDecision = "Valid",
                        mockPlan = describePlan(plan),
                        mockResult = "mock(${result.javaClass.simpleName}) " +
                            "ops=${port.operations.size}",
                        executed = false
                    )
                }
            }
            is ValidationDecision.Rejected -> Report(
                rawRecognition = trimmed,
                normalizedPolicy = normalized,
                policyDecision = "Rejected: ${decision.reason}",
                mockPlan = "",
                mockResult = "",
                executed = false
            )
            is ValidationDecision.NeedsClarification -> Report(
                rawRecognition = trimmed,
                normalizedPolicy = normalized,
                policyDecision = "NeedsClarification: ${decision.field}",
                mockPlan = "",
                mockResult = "would ask: ${decision.question}",
                executed = false
            )
        }
    }

    private fun describePlan(plan: ValidatedPlan): String {
        val params = plan.command.params.entries
            .sortedBy { it.key }
            .joinToString(",") { "${it.key}=${it.value}" }
        return "action=${plan.command.action} target='${plan.command.target}' " +
            "mode=${plan.mode} source=${plan.source} params={$params}"
    }
}
