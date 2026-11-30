package com.adam.assistant.diagnostics

import com.adam.assistant.core.AssistantCommand

/**
 * Task 10 intent/entity/abstention scoring over already-routed predictions.
 *
 * Kept free of coroutines and Android so it is JVM-testable: the device runner
 * does the routing (via the production [com.adam.assistant.core.CommandRouter])
 * and hands a [Prediction] per clip; this object only compares predictions
 * against the human-authored expectations.
 *
 * Two failure directions are tracked separately because they mean opposite
 * things for safety:
 *  - **false actionable negative** — a non-command was turned into an action
 *    (dangerous: the assistant would *do* something nobody asked for).
 *  - **missed action** — a real command produced no action (an accuracy miss).
 */
object TranscriptionEval {

    /** One human-authored test sentence and what it should produce. */
    data class Case(
        val id: String,
        val reference: String,
        /** null means "no executable route expected" (abstain / not a command). */
        val expectedAction: AssistantCommand.Action?,
        /** Compared only when non-null; case/punctuation-insensitive. */
        val expectedTarget: String? = null,
        /** Every expected param must be present with the same value. */
        val expectedParams: Map<String, String> = emptyMap()
    )

    /** What a recognizer + router produced for one clip. */
    data class Prediction(
        val id: String,
        val hypothesis: String,
        /** null means the router abstained or returned UNKNOWN. */
        val action: AssistantCommand.Action?,
        val target: String = "",
        val params: Map<String, String> = emptyMap(),
        val confidence: Float = 0f,
        val source: String = ""
    )

    data class CaseResult(
        val id: String,
        val reference: String,
        val hypothesis: String,
        val wer: Double,
        val cer: Double,
        val expectedAction: AssistantCommand.Action?,
        val predictedAction: AssistantCommand.Action?,
        val intentCorrect: Boolean,
        /** null when the case expects no action (entity comparison is N/A). */
        val entityCorrect: Boolean?,
        val falseActionableNegative: Boolean,
        val missedAction: Boolean
    )

    data class Summary(
        val cases: Int,
        val corpusWer: Double,
        val corpusCer: Double,
        val intentExact: Double,
        /** Over cases that expect an action; NaN when there are none. */
        val entityExact: Double,
        val abstentionCases: Int,
        /** Of the abstention cases, fraction correctly left inert; NaN when none. */
        val abstentionCorrect: Double,
        val falseActionableNegatives: Int,
        val missedActions: Int,
        val results: List<CaseResult>
    )

    fun score(cases: List<Case>, predictions: Map<String, Prediction>): Summary {
        require(cases.isNotEmpty()) { "no cases to score" }
        val metrics = EvalMetrics.Accumulator()
        val results = ArrayList<CaseResult>(cases.size)
        var intentCorrect = 0
        var entityCases = 0
        var entityCorrect = 0
        var abstentionCases = 0
        var abstentionCorrect = 0
        var falseActionable = 0
        var missed = 0

        for (case in cases) {
            val pred = predictions[case.id]
            val hypothesis = pred?.hypothesis.orEmpty()
            metrics.add(case.reference, hypothesis)
            val predictedAction = pred?.action

            val intentOk = predictedAction == case.expectedAction
            if (intentOk) intentCorrect++

            val entityOk: Boolean? = if (case.expectedAction == null) {
                null
            } else {
                entityCases++
                val targetOk = case.expectedTarget == null ||
                    normalizeEntity(pred?.target.orEmpty()) == normalizeEntity(case.expectedTarget)
                val paramsOk = case.expectedParams.all { (k, v) ->
                    normalizeEntity(pred?.params?.get(k).orEmpty()) == normalizeEntity(v)
                }
                (targetOk && paramsOk).also { if (it) entityCorrect++ }
            }

            val falseNeg = case.expectedAction == null && predictedAction != null
            val missedAction = case.expectedAction != null && predictedAction == null
            if (falseNeg) falseActionable++
            if (missedAction) missed++
            if (case.expectedAction == null) {
                abstentionCases++
                if (predictedAction == null) abstentionCorrect++
            }

            results += CaseResult(
                id = case.id,
                reference = case.reference,
                hypothesis = hypothesis,
                wer = EvalMetrics.wer(case.reference, hypothesis),
                cer = EvalMetrics.cer(case.reference, hypothesis),
                expectedAction = case.expectedAction,
                predictedAction = predictedAction,
                intentCorrect = intentOk,
                entityCorrect = entityOk,
                falseActionableNegative = falseNeg,
                missedAction = missedAction
            )
        }

        return Summary(
            cases = cases.size,
            corpusWer = metrics.wordRate(),
            corpusCer = metrics.charRate(),
            intentExact = intentCorrect.toDouble() / cases.size,
            entityExact = if (entityCases == 0) Double.NaN else entityCorrect.toDouble() / entityCases,
            abstentionCases = abstentionCases,
            abstentionCorrect = if (abstentionCases == 0) Double.NaN
                else abstentionCorrect.toDouble() / abstentionCases,
            falseActionableNegatives = falseActionable,
            missedActions = missed,
            results = results
        )
    }

    private fun normalizeEntity(value: String): String =
        value.lowercase().replace(Regex("[^\\p{L}\\p{N}]"), "").trim()
}